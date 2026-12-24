#!/usr/bin/env python3
"""定稿前檢查：討論產物齊不齊、PRD 有沒有違反寫法規則。有任何「不通過」就不能定稿。
檢查完會自動把「狀態：草稿／定稿」寫進 PRD 與 先看這份.md 開頭，並記進 進度.json；狀態不要手改。

用法（每場跑兩次）：
  第一次・簽核前：python3 -I check_final.py <討論資料夾> --prd <PRD 檔> --before-signoff [--small] [--requester]
      不要求決策摘要；通過後才寫決策摘要、請使用者簽核
  第二次・定稿前：python3 -I check_final.py <討論資料夾> --prd <PRD 檔> [--small] [--requester]
      全部檢查，含決策摘要存在、有「值不值得做」「影響與配套」、已簽核、使用者的決定都有他的回答當依據
      （不帶參數就是這種，避免漏帶參數就放行）
    --before-signoff  簽核前模式
    --small           小議題（只檢查小議題必備的產物）
    --requester       這場有需求者（代言），另外檢查交回清單與定稿驗收
    --first-only      只檢查「先看這份.md」（快速檢視用，第一個參數給議題資料夾，不用 --prd）
  結束碼：0＝通過（看印出的狀態，可能還是草稿：有事等使用者決定）；1＝有不通過項目；2＝參數錯誤
"""
import argparse, hashlib, importlib.util, json, os, re, sys, time

sys.dont_write_bytecode = True


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

# 底線、條件、方案的覆核都記在「追蹤表.md」；討論規則寫在會議紀錄開頭；投票紀錄有投票才開；
# 指標寫在決策摘要最後一段；範圍外的事記在「範圍外清單.md」，收尾由第三者篩選、使用者簽核時看一次
FULL = ['會議紀錄.md', '現況查證.md', '出處對照.md', '追蹤表.md', '範圍外清單.md', '審閱紀錄.md', '工程確認清單.md',
        '稽核報告.md', '決策摘要.md']
SMALL = ['會議紀錄.md', '現況查證.md', '出處對照.md', '追蹤表.md', '範圍外清單.md', '審閱紀錄.md', '工程確認清單.md',
         '稽核報告.md', '決策摘要.md']
REQUESTER = ['交回PM清單.md']

# PRD 不放的代號（讀者看不懂）
CODES = [(r'§\s*\d', '章節符號 §'), (r'第\s*\d+\s*(?:～|~|-)?\s*\d*\s*輪', '輪次「第 N 輪」'),
         (r'(?<![A-Za-z0-9])R\d{1,2}(?![A-Za-z0-9])', '輪次代號 R<N>'),
         (r'(?<![A-Za-z0-9])V\d{1,2}(?![A-Za-z0-9.])', '版本／條目代號 V<N>'),
         (r'(?<![A-Za-z0-9])L\d{1,2}(?![A-Za-z0-9])', '代號 L<N>'),
         (r'規則\s*\d{1,2}(?!\d)', '規則編號'), (r'條件\s*[A-Z]?\d{1,2}(?!\d)', '條件編號')]
# 分階段
PHASES = r'(?<!不)分階段|(?<!不分)第[一二三四1-4]階段|階段[一二三四]|[Pp]hase\s*\d|一期上線|二期上線|下一階段|後續再做|之後再做'
# 營收決定（只能出現在「期待」段落）
REVENUE = r'不扣款|暫停扣款|免扣|退款|退費|補償|折讓|免費延長|延長權益|贈送'
# 營收字眼可以出現的段落：只有「各方的期待」這一類（「期待做法／期望做法」不算，照樣檢查）
EXPECT_SECTIONS = r'的期待|各方期待|在意的|開發前要先確認'
# 定稿時不能殘留的標記
LEFTOVER = r'【新增】|【主持人補充】'
# PRD 一定要有的段落（標題含這些字）
SECTIONS = [('User Story', r'User Story|使用者故事'), ('期待做法', r'期待做法|期望做法'), ('現況與這次的改動', r'現況')]
# PRD 不能有的待決章節（待決的事在討論中問完；工程待查在 工程確認清單.md）
PENDING_SECTIONS = r'交給 ?PM|真人確認|預設值與覆核|AI ?討論的方案|待真人決策|技術未確認|要請 ?RD|待確認事項'
# 決策摘要裡換了名字的待決章節（待決的事只能放在「還沒決定的事」）
SUMMARY_PENDING = r'需要你決定|還要你決定|要你決定的事|待決|待你|待確認|待使用者'
# 「期待做法」不該出現的討論經過字眼（提醒）
NARRATIVE = r'主持人預設|明確接受|只同意|沒有表態|沒有同意|原始需求(?:寫|要求)|討論時|角色的表態'


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def body_lines(text):
    """去掉標題、引言、表頭分隔線後，還有實質內容的行數。"""
    n = 0
    for l in text.splitlines():
        s = l.strip()
        if not s or s.startswith('#') or s.startswith('>') or re.fullmatch(r'\|?[\s:\-|]+\|?', s):
            continue
        n += 1
    return n


def table_rows(text):
    rows = [l for l in text.splitlines() if l.strip().startswith('|')]
    return [r for r in rows[2:] if not re.fullmatch(r'\|?[\s:\-|]+\|?', r.strip())] if len(rows) > 2 else []


def sections(md):
    """依 markdown 標題切段：[(標題, 內文)]"""
    out, title, buf = [], '（開頭）', []
    for l in md.splitlines():
        if re.match(r'#{1,4}\s', l):
            out.append((title, '\n'.join(buf)))
            title, buf = l.lstrip('#').strip(), []
        else:
            buf.append(l)
    out.append((title, '\n'.join(buf)))
    return out


def progress_of(folder):
    """這一場的 進度.json（在 過程/、這一層或上一層）；沒有就回空的"""
    up = os.path.dirname(os.path.abspath(folder))
    p = next((x for x in (os.path.join(folder, '過程', '進度.json'), os.path.join(folder, '進度.json'), os.path.join(up, '進度.json')) if os.path.exists(x)), None)
    return (os.path.dirname(p), json.loads(read(p))) if p else (folder, {})


# 沒有給出做法的建議
NO_ANSWER = r'先想好|再(?:評估|討論|研究|想想?|看看|決定)|看情況|由?你(?:自己)?決定'
LEAN = r'先(?:用|做|選|照|以|從|找|放|寫|定成|設)|用「|採用|不做|不要|改成|拿掉|納入'


def vague(s):
    """建議裡看不到具體做法：叫人再想，或只列幾種來比較"""
    return bool(re.search(NO_ANSWER + '|比較|評估', s) and not re.search(LEAN, s))


def check_keys(folder):
    """成敗關鍵：沒有答案就等於做了也沒用的事，一定要討論出一個可以照做的建議"""
    proc, d = progress_of(folder)
    if not d.get('ver'): return []  # 舊版開的議題
    br = load('brief'); ks, out = br.keys(proc), br.check(proc, d)
    if ks is None: return out + ['受理卡沒有「成敗關鍵」那一行（沒有就寫「成敗關鍵：無（原因）」，見 ref_triage.md）']
    rec = ''.join(read(p) for p in (os.path.join(proc, '會議紀錄.md'), os.path.join(os.path.dirname(os.path.abspath(proc)), 'README.md')) if os.path.exists(p))
    for n, q in ks.items():
        m = re.search(r'【成敗關鍵\s*' + n + r'[｜|]建議】(.*?)(?=【|^#|\Z)', rec, re.M | re.S)
        if not m:
            out.append(f'成敗關鍵 {n}「{q[:24]}」沒有討論出建議—會議紀錄要有【成敗關鍵 {n}｜建議】（快速檢視寫在 README；格式見 ref_discussion_standard.md「二之一」）'); continue
        for k in ('建議怎麼做', '第一步', '怎麼知道有沒有用', '還有誰不同意'):
            v = re.search(re.escape(k) + r'[*]*[：:][*]*[ \t]*(\S.*)', m.group(1))
            if not v: out.append(f'【成敗關鍵 {n}｜建議】沒有寫「{k}」')
            elif k == '建議怎麼做' and vague(v.group(1)): out.append(f'【成敗關鍵 {n}｜建議】只叫人再想或再比較，不是做法：「{v.group(1)[:40]}」—請角色選一個，寫成可以直接照做的')
    first = next((read(p) for p in (os.path.join(folder, '先看這份.md'), os.path.join(os.path.dirname(os.path.abspath(proc)), '先看這份.md')) if os.path.exists(p)), '')
    if ks and first and not re.search(r'^[-*\s]*成敗關鍵[*]*[：:][*]*[ \t]*[^\s<無]', first, re.M):
        out.append('先看這份.md「解決方案」沒有寫「成敗關鍵」（這件事是什麼、團隊建議怎麼做）')
    todo = next((b for h, b in sections(first) if '還要你決定' in h), '')
    i = cols_of(todo)('建議')
    for r in table_rows(todo):
        c = split(r)
        if vague(cell(c, i)): out.append(f'先看這份.md「還要你決定的」：「{c[0][:20]}」的建議不是具體做法：「{cell(c, i)[:40]}」—寫傾向哪一種、為什麼；要問專業的人就寫先照哪一種準備、問誰')
    return out


def check_scope(folder, rec):
    """範圍在第一關定好之後不能自己變大；每一輪都要檢查有沒有越談越多"""
    proc, d = progress_of(folder)
    if not d.get('ver'): return [], []
    out, warn, now = [], [], load('brief').scope(proc)[0]
    if d.get('scope') is None: out.append('進度沒有「第一關」完成的紀錄，範圍沒有鎖定—第一關確認範圍後要跑 done 第一關')
    elif flat(d['scope']) != flat(now) and not re.search(r'【使用者決定[｜|]改範圍】', rec):
        out.append('受理卡「這次的範圍」在第一關之後被改過，但沒有【使用者決定｜改範圍】—只有使用者能改範圍；改回來，多出來的記進範圍外清單')
    rounds = sorted({int(n) for n in re.findall(r'【第\s*(\d+)\s*輪[｜|]', rec)})
    for n in rounds:
        if n > 1 and not re.search(r'【範圍檢查[｜|]第\s*' + str(n) + r'\s*輪】\s*\S', rec):
            out.append(f'第 {n} 輪沒有【範圍檢查｜第 {n} 輪】—整理完要寫這一輪多了哪些做法、各自為了範圍第幾項、哪些移到範圍外')
    most = load('progress').ROUNDS.get(d.get('level'), 9)
    if rounds and max(rounds) > most: warn.append(f'討論了 {max(rounds)} 輪，這種規模最多 {most} 輪—看一下後面幾輪是不是在加東西')
    return out, warn


def check_first(folder):
    """先看這份.md：解決方案放最前面、待決定、三題、下一步看哪份、AI 標示。格式見 references/ref_first_page.md"""
    p = os.path.join(folder, '先看這份.md')
    if not os.path.exists(p):
        return ['沒有「先看這份.md」（使用者打開資料夾第一個要看的檔，格式見 ref_first_page.md）']
    t, out = read(p), []
    if '沒有問過真人' not in '\n'.join(t.splitlines()[:6]):
        out.append('先看這份.md 開頭沒有寫明「AI 模擬，沒有問過真人」')
    secs = sections(t)
    qs = [(h, b) for h, b in secs if re.match(r'\d[.、]', h)]
    if not 1 <= len(qs) <= 3:
        out.append(f'先看這份.md 的「可能被問倒」要有 1～3 題，現在是 {len(qs)} 題')
    for h, b in qs:
        for k in ('誰會問', '為什麼會被問', '會前先確認', '現在能怎麼答'):
            if not re.search(re.escape(k) + r'[：:]\s*\S', b):
                out.append(f'先看這份.md「{h[:20]}」沒有寫「{k}」')
    names = [h for h, _ in secs]
    sol = next((i for i, h in enumerate(names) if h.startswith('解決方案')), None)
    if sol is None:
        out.append('先看這份.md 沒有「解決方案」這一段（使用者要先看到方案，不是先看到問題）')
    else:
        if any('還要你決定' in h or '被問倒' in h for h in names[:sol]):
            out.append('先看這份.md 的「解決方案」要放在最前面，在「還要你決定的」和「可能被問倒的」之前')
        for k in ('怎麼做', '為什麼選它', '沒選的做法', '靠什麼成立'):
            if not re.search(r'^[-*\s]*' + k + r'[*]*[：:][*]*[ \t]*[^\s<]', secs[sol][1], re.M):
                out.append(f'先看這份.md「解決方案」沒有寫「{k}」')
    # 引用的原話要真的在紀錄裡（README 或會議紀錄），避免 AI 改寫後當成角色說的
    src = ''
    for root, _, files in os.walk(folder):
        src += ''.join(read(os.path.join(root, f)) for f in files if f in ('README.md', '會議紀錄.md'))
    up = os.path.join(os.path.dirname(os.path.abspath(folder)), 'README.md')
    if os.path.basename(os.path.abspath(folder)).startswith('討論') and os.path.exists(up): src += read(up)
    quoted = [l for _, b in qs for l in b.splitlines() if '為什麼會被問' in l]
    for l in quoted:
        for q in re.findall(r'「((?:[^「」]|「[^」]*」)+)」', l):
            for part in re.split(r'…+|\.\.\.', q):
                if len(flat(part)) >= 8 and flat(part).rstrip('。，！？') not in flat(src):
                    out.append(f'先看這份.md 引的這句原話，在紀錄裡找不到：「{part[:40]}」—照抄原話，或不要加引號')
    todo = '\n'.join(b for h, b in secs if '還要你決定' in h)
    if table_rows(todo) and cols_of(todo)('建議') is None:
        out.append('先看這份.md「還要你決定的」沒有「我的建議」這一欄')
    for k in ('還要你決定', '要看更多'):
        if not any(k in h for h, _ in secs):
            out.append(f'先看這份.md 沒有「{k}」這一段')
    return out


def cols_of(text):
    head = next((l for l in text.splitlines() if l.strip().startswith('|')), '')
    names = [c.strip() for c in head.strip().strip('|').split('|')]
    return lambda k: next((i for i, c in enumerate(names) if k in c), None)


def split(row):
    return [c.strip() for c in re.split(r'(?<!\\)\|', row.strip().strip('|'))]


def cell(cells, i):
    return cells[i] if i is not None and i < len(cells) else ''


flat = lambda s: re.sub(r'[\s「」『』*`>]', '', s)
key = lambda s: re.sub(r'(?<!\d)0+(?=\d)', '', s).upper()
# 只表示同意、沒有說出要不要的回答，不能記成「不納入」
BARE_YES = r'(?:使用者)?(?:回答)?[：:]?(?:我)?(?:都)?(?:同意|好的?|可以|沒問題|嗯|對|是|OK|ok|簽核)[。.！!]*'


def check_decisions(folder, summary):
    """範圍外清單的使用者決定，要有他回答過的紀錄；沒回答的寫「還沒決定」，而且列進決策摘要"""
    p = os.path.join(folder, '範圍外清單.md')
    if not os.path.exists(p): return []
    t, out = read(p), []
    col = cols_of(t); i_judge, i_dec = col('第三者判斷'), col('使用者決定')
    rec = read(os.path.join(folder, '會議紀錄.md')) if os.path.exists(os.path.join(folder, '會議紀錄.md')) else ''
    said = {}
    for block in re.split(r'(?=【)', rec):
        if not re.match(r'【使用者決定[｜|]逐項】', block): continue
        for row in table_rows(block):
            c = split(row)
            if len(c) >= 4:
                for x in re.findall(r'O-\d+', c[0], re.I): said[key(x)] = c
    pend = '\n'.join(b for h, b in sections(summary) if '還沒決定' in h)
    for row in table_rows(t):
        c = split(row); no, judge, dec = c[0], cell(c, i_judge), cell(c, i_dec)
        if dec in ('', '—', '-'):
            if '建議納入' in judge: out.append(f'範圍外清單 {no} 建議納入，但「使用者決定」是空的（沒回答就寫「還沒決定」，不要替他決定）')
            continue
        if dec.startswith('還沒決定'):
            if key(no) not in key(pend): out.append(f'範圍外清單 {no} 還沒決定，但決策摘要「還沒決定的事」沒有列（在那一項後面註明 {no}）')
            continue
        s = said.get(key(no))
        if not s:
            out.append(f'範圍外清單 {no} 記成「{dec[:16]}」，但會議紀錄的【使用者決定｜逐項】沒有他的回答—沒回答就寫「還沒決定」')
        elif not flat(s[2]):
            out.append(f'【使用者決定｜逐項】{no} 沒有照抄使用者的回答')
        elif re.match(r'不納入|另開議題', dec) and re.fullmatch(BARE_YES, flat(s[2])):
            out.append(f'範圍外清單 {no}：使用者只回「{s[2][:12]}」，不能記成「{dec[:12]}」—改成「還沒決定」')
        elif flat(s[3])[:2] != flat(dec)[:2]:
            out.append(f'範圍外清單 {no} 記成「{dec[:12]}」，跟【使用者決定｜逐項】記的「{s[3][:12]}」不一樣')
    return out


def check_same(first, summary):
    """先看這份.md「還要你決定的」跟決策摘要「還沒決定的事」要是同一批"""
    a = '\n'.join(b for h, b in sections(first) if '還要你決定' in h)
    b = '\n'.join(b for h, b in sections(summary) if '還沒決定' in h)
    things = [split(r)[0] for r in table_rows(a)]
    left = [l for l in b.splitlines() if re.match(r'\s*(?:[-*]|\d+\.)\s', l) and not re.match(r'\s*[-*]?\s*無', l)]
    out = [f'「{x[:30]}」在 先看這份.md 還要你決定，決策摘要「還沒決定的事」卻沒有（兩邊的事情名稱要一樣）' for x in things if flat(x) not in flat(b)]
    if len(left) > len(things):
        out.append(f'決策摘要「還沒決定的事」有 {len(left)} 件，先看這份.md 只列 {len(things)} 件—兩份要一樣')
    return out


def check_kept(folder, prd):
    """角色在審閱時要求寫進去的句子，定稿時要還在"""
    p = os.path.join(folder, '審閱紀錄.md')
    if not os.path.exists(p): return []
    t, out = read(p), []
    secs = sections(t)
    kept = [b for h, b in secs if '必須留著的句子' in h]
    rows = [split(x) for b in kept for x in table_rows(b)]
    who_no = {split(l)[0] for h, b in secs if '必須留著的句子' not in h for l in table_rows(b) if '不同意' in l}
    for w in sorted(who_no):
        if not any(w in c[0] for c in rows):
            out.append(f'審閱紀錄：{w}不同意過，但「必須留著的句子」沒有列照{w}的意見改成哪一句')
    for c in rows:
        s, gone = cell(c, 1), cell(c, 2)
        if flat(s) and flat(s) not in flat(prd) and '本人同意' not in gone:
            out.append(f'{c[0]}在審閱時要求的這句話，PRD 裡不見了：「{s[:40]}」—補回去，或先給{c[0]}看過、同意拿掉（寫「本人同意拿掉：理由」）')
    return out


def check_confirm(folder, prd):
    """還沒有真人確認、程式碼也查不到的事，PRD 要有「開發前要先確認」"""
    body = '\n'.join(b for h, b in sections(prd) if '開發前要先確認' in h)
    n, need = len(table_rows(body)), []
    p = os.path.join(folder, '追蹤表.md'); out = []
    if os.path.exists(p):
        t = read(p); col = cols_of(t)
        for row in table_rows(t):
            c = split(row); kind, dec, at = cell(c, col('類型')), cell(c, col('使用者決定')), cell(c, col('寫進'))
            if '既有規則' in kind and '不在場' in dec and not re.search('不寫進|不進', at):
                out.append(f'追蹤表 {c[0]} 會改到既有做法，使用者不在場、還沒答，不能寫進 PRD')
            if '待真人決策' in kind and re.search('AI 討論的方案|照建議|照 ?AI', dec):
                need.append(c[0])
                if '開發前要先確認' not in at: out.append(f'追蹤表 {c[0]} 照 AI 的方案先做、還沒有真人確認，要列進 PRD「開發前要先確認」，並寫在「寫進 PRD 的位置」')
    p = os.path.join(folder, '工程確認清單.md')
    if os.path.exists(p): need += table_rows(read(p))
    if need and not n:
        out.append(f'有 {len(need)} 件還沒確認的事（待真人決策、工程確認清單），但 PRD 沒有「開發前要先確認」的表')
    return out, n


def print_of(prd):
    """PRD 內容的指紋；狀態那一行、版本號、空白不算"""
    t = '\n'.join(l for l in prd.splitlines() if not l.startswith('> 狀態：'))
    return hashlib.sha256(re.sub(r'版本\s*v?[\d.]+|\s', '', t).encode()).hexdigest()[:12]


def check_since(folder, prd, seen, before_signoff):
    """稽核、簽核之後 PRD 又改過，就不算數；項目也不能靠刪掉或改類型來過檢查。seen 存在 進度.json"""
    out, now = [], print_of(prd)
    get = lambda f: read(os.path.join(folder, f)) if os.path.exists(os.path.join(folder, f)) else ''
    ends = re.findall(r'^\W*結論[：:]\s*(.*)$', get('稽核報告.md'), re.M)
    if ends and ends[-1].startswith('通過'):
        if seen.get('audit', [0])[0] != len(ends): seen['audit'] = [len(ends), now]
        said, cur = re.search(r'PRD\s*v([\d.]*\d)', ends[-1]), re.search(r'版本\s*v?([\d.]*\d)', prd)
        if seen['audit'][1] != now or (said and cur and said.group(1) != cur.group(1)):
            out.append('稽核通過之後 PRD 又改過，現在這一版沒有人查過—請同一個稽核 agent 只看差異再查一次，把回覆與新的「結論：」接在 稽核報告.md 最後（這種複查不算次數）')
    sign = re.search(r'使用者簽核[：:][ \t]*(\S.*)', get('決策摘要.md'))
    if sign and not before_signoff:
        n = len(re.findall('【使用者決定[｜|]簽核】', get('會議紀錄.md')))
        key = f'#{n}' if n else sign.group(1).strip()  # 只改簽核欄的字不算重新簽過
        if seen.get('sign', [''])[0] != key: seen['sign'] = [key, now]
        if seen['sign'][1] != now:
            out.append('使用者簽核之後 PRD 又改過，現在這一版他還沒同意—改完、稽核過之後再問一次「這個版本可以嗎？」，會議紀錄再記一段【使用者決定｜簽核】')
    # 待決的項目不能刪掉或換類型
    kinds, track = {}, get('追蹤表.md')
    head = split(next((l for l in track.splitlines() if l.strip().startswith('|')), ''))
    col = lambda k: next((i for i, c in enumerate(head) if c.startswith(k)), None)
    for r in table_rows(track):
        c = split(r); kinds[c[0]] = (cell(c, col('類型')), cell(c, col('使用者決定')))
    for no in seen.get('wait', []):
        kind, dec = kinds.get(no, ('', ''))
        if '待真人決策' not in kind and dec in ('', '—', '-'):
            out.append(f'追蹤表 {no} 本來是「待真人決策」，使用者還沒回答就被改類型或刪掉了—改回來，使用者決定寫「之後再決定」或「還沒決定」')
    seen['wait'] = sorted({*seen.get('wait', []), *(n for n, (k, _) in kinds.items() if '待真人決策' in k)})
    outs = [split(r)[0] for r in table_rows(get('範圍外清單.md'))]
    for no in seen.get('out', []):
        if no not in outs and no not in track:
            out.append(f'範圍外清單 {no} 不見了—移到追蹤表的，在那一列的內容後面註明「（原 {no}）」，類型用「待真人決策」；不要直接刪掉')
    seen['out'] = sorted({*seen.get('out', []), *outs})
    return out


def set_status(path, line):
    """把狀態寫在檔案開頭（標題下一行），由程式寫，不由 AI 填"""
    ls = read(path).splitlines()
    ls = [l for l in ls if not l.startswith('> 狀態：')]
    at = next((i + 1 for i, l in enumerate(ls) if l.startswith('# ')), 0)
    ls.insert(at, line)
    with open(path, 'w', encoding='utf-8') as f: f.write('\n'.join(ls) + '\n')


def check_talk(rec):
    """第 2 輪起要真的互相回應：同一輪第二位起的發言，要有「回應〇〇：」"""
    out, rounds = [], {}
    parts = re.split(r'(【第\s*\d+\s*輪[｜|][^】]+】)', rec)
    for tag, text in zip(parts[1::2], parts[2::2]):
        m = re.match(r'【第\s*(\d+)\s*輪[｜|]([^】]+)】', tag)
        text = re.split(r'【(?:主持人|使用者|AI 討論|投票|收尾|範圍外)', text)[0]
        rounds.setdefault(int(m.group(1)), []).append((m.group(2), text))
    if rounds and max(rounds) < 2:
        out.append('會議紀錄只有第 1 輪，角色沒有互相回應過')
    for n, says in sorted(rounds.items()):
        if n < 2: continue
        for who, text in says[1:]:
            if not re.search(r'回應[^\n：:]{1,14}[：:]', text):
                out.append(f'第 {n} 輪「{who}」沒有回應前面的人（要有「回應〇〇：」）—請照順序一位一位問，讓後面的人讀得到前面的話')
    return out


def check_order(folder):
    """進度.json 由 progress.py 記，用來確認順序：第三者盲看要在討論之前"""
    p = next((x for x in (os.path.join(os.path.dirname(os.path.abspath(folder)), '進度.json'), os.path.join(folder, '進度.json'))
              if os.path.exists(x)), None)
    if not p:
        return ['沒有 進度.json—每一步開始與結束要跑 scripts/progress.py']
    ev = json.load(open(p, encoding='utf-8'))['events']
    at = lambda do, what: next((e['t'] for e in ev if e['do'] == do and e['what'] == what), None)
    blind, talk = at('done', '盲看'), at('start', '討論')
    if blind is None:
        return ['進度沒有「盲看」—第三者要在討論前先寫最小做法']
    if talk is not None and blind > talk:
        return ['「盲看」在討論開始之後才做，失去先畫範圍的作用—請在決策摘要「稽核與檢查」照實寫明，並請使用者決定接不接受']
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder')
    ap.add_argument('--prd')
    ap.add_argument('--first-only', action='store_true')
    ap.add_argument('--small', action='store_true')
    ap.add_argument('--requester', action='store_true')
    ap.add_argument('--before-signoff', action='store_true', help='簽核前模式：不要求決策摘要與簽核')
    a = ap.parse_args()
    if a.first_only:
        if not os.path.isdir(a.folder): print('找不到資料夾'); sys.exit(2)
        out = check_first(a.folder) + check_keys(a.folder)
        print('先看這份.md 檢查')
        for f in out: print('  ✗ 不通過｜' + f)
        if not out: print('  ✓ 通過')
        sys.exit(1 if out else 0)
    if not a.prd or not os.path.isdir(a.folder) or not os.path.isfile(a.prd):
        print('找不到討論資料夾或 PRD 檔'); sys.exit(2)

    fails, warns, later = [], [], {}

    top = os.path.dirname(os.path.abspath(a.folder)) if os.path.basename(os.path.abspath(a.folder)) == '過程' else a.folder
    left = [f for x in {top, a.folder} for f in sorted(os.listdir(x)) if f.endswith('.py')]
    if left: fails.append(f'議題資料夾裡有暫用的程式：{"、".join(left)}—是你這一場自己寫的就刪掉；使用者放的不要動，問他要放哪裡')

    # 1. 產物齊全
    need = (SMALL if a.small else FULL) + (REQUESTER if a.requester else [])
    if a.before_signoff:
        need = [f for f in need if f != '決策摘要.md']
    for f in need:
        p = os.path.join(a.folder, f)
        if not os.path.exists(p):
            fails.append(f'缺少產物：{f}')
        elif body_lines(read(p)) == 0:
            fails.append(f'產物是空的：{f}（沒有內容也要寫一句原因，例如「本場沒有投票：沒有分歧」）')

    # 2. 追蹤表：最後一欄「定稿核對」都要填；類型是「待真人決策」的列，「使用者決定」要填
    #    （舊場次的 底線清單.md、條件追蹤表.md 還在的話，照樣檢查定稿核對）
    for f in ('追蹤表.md', '底線清單.md', '條件追蹤表.md'):
        p = os.path.join(a.folder, f)
        if os.path.exists(p):
            t = read(p)
            head = next((l for l in t.splitlines() if l.strip().startswith('|')), '')
            cols = [c.strip() for c in head.strip().strip('|').split('|')]
            i_type = next((i for i, c in enumerate(cols) if c.startswith('類型')), None)
            i_dec = next((i for i, c in enumerate(cols) if c.startswith('使用者決定')), None)
            for r in table_rows(t):
                cells = [c.strip() for c in r.strip().strip('|').split('|')]
                last = cells[-1]
                if not last or re.search(r'待|未|TODO|\?|？', last):
                    fails.append(f'{f} 有條目還沒做定稿核對：{r.strip()[:80]}')
                if i_type is not None and i_dec is not None and len(cells) > max(i_type, i_dec) \
                        and re.search('待真人決策|既有規則', cells[i_type]) and cells[i_dec] in ('', '—', '-', '待回覆'):
                    fails.append(f'{f} 有「{cells[i_type]}」的項目還沒問使用者（使用者決定欄是空的）：{r.strip()[:80]}')
                if i_dec is not None and len(cells) > i_dec and re.search('之後再決定|還沒決定', cells[i_dec]) \
                        and not re.search('不寫進|不進', cells[-2]):
                    if '開發前要先確認' not in cells[-2]:
                        fails.append(f'{f} 有「之後再決定」的項目寫進了 PRD，但「開發前要先確認」沒有列—列進去並填在「寫進 PRD 的位置」，不要改類型、不要刪掉已經寫好的提醒：{r.strip()[:80]}')
                    elif '期待做法' in cells[-2]: later[cells[0]] = (cells[3] if len(cells) > 3 else '', [])
            if f == '追蹤表.md' and i_type is not None:
                n_rule = sum('既有規則' in r.split('|')[i_type + 1] for r in table_rows(t) if r.count('|') > i_type + 1)
                n_prd = sum(bool(re.search(r'\|\s*改既有\s*\|', l)) for l in read(a.prd).splitlines())
                if n_prd > n_rule:
                    fails.append(f'PRD 有 {n_prd} 項「改既有」，追蹤表只登記 {n_rule} 項「既有規則」—每一項都要登記並有使用者決定（第一關就確認過的寫「第一關已確認」）')

    # 3. 稽核報告要寫「結論：通過」；決策摘要要有使用者簽核
    p = os.path.join(a.folder, '稽核報告.md')
    if os.path.exists(p):
        ends = re.findall(r'^\W*結論[：:]\s*(.*)$', read(p), re.M)
        if not ends or not ends[-1].startswith('通過'):
            fails.append('稽核報告最後一個結論不是「通過」（照 ref_audit.md 處理；改完要請同一個稽核再看那幾項，不能改完就算；複查完還有問題，就維持草稿，不要改寫結論）')
    p = os.path.join(a.folder, '決策摘要.md')
    if not a.before_signoff and os.path.exists(p):
        t = read(p)
        m = re.search(r'使用者簽核[：:]\s*(.*)', t)
        if not m or not m.group(1).strip() or re.search(r'待|未|還沒|＿|_', m.group(1)):
            fails.append('決策摘要還沒有使用者簽核（「使用者簽核：」後面要寫日期與「同意」或修改意見）')

    # 3b. 受理卡（議題資料夾＝討論資料夾的上一層，或討論資料夾本身）與決策摘要的「值不值得做」
    cards = [p for p in (os.path.join(os.path.dirname(os.path.abspath(a.folder)), '受理卡.md'),
                         os.path.join(a.folder, '受理卡.md')) if os.path.exists(p)]
    if not cards:
        fails.append('找不到受理卡.md（議題資料夾或討論資料夾）—受理判斷要在討論前做（見 ref_triage.md）')
    else:
        card = read(cards[0])
        m = re.search(r'建議[：:]\s*(不做|拿不準|做)', card)
        if not m:
            fails.append('受理卡.md 沒有「建議：」（做／不做／拿不準＋理由）')
        elif m.group(1) in ('不做', '拿不準') and not re.search(r'使用者決定[：:][ \t]*[^\s（(]', card):
            fails.append(f'受理卡建議「{m.group(1)}」，但沒有「使用者決定：」（受理時要停下來問使用者，並把決定寫在卡片最後）')
        if re.search(r'使用者決定[：:][ \t]*先驗證', card) and not re.search(r'驗證結果[：:]\s*[^\s（(]', card):
            fails.append('受理卡的使用者決定是「先驗證」，但沒有「驗證結果：」—驗證回來、重寫建議後才能開討論')
    p = os.path.join(a.folder, '決策摘要.md')
    if not a.before_signoff and os.path.exists(p) and '值不值得做' not in read(p):
        fails.append('決策摘要沒有「值不值得做（定稿時再看一次）」這一段')
    if not a.before_signoff and os.path.exists(p):
        secs = sections(read(p))
        if not any('還沒決定' in t for t, _ in secs):
            fails.append('決策摘要沒有「還沒決定的事」這一段（沒有就寫「無」）')
        if not any('影響與配套' in t for t, _ in secs):
            fails.append('決策摘要沒有「影響與配套（範圍外清單）」這一段（照 範圍外清單.md 列建議納入與記錄不處理的項目；沒有就寫「無」）')
        if not any('主持人提出' in t for t, _ in secs):
            fails.append('決策摘要沒有「主持人提出、沒有角色反對的項目」這一段（照抄稽核報告；沒有就寫「無」）')
        for t, text in secs:
            if '還沒決定' in t:
                continue
            if re.search(SUMMARY_PENDING, t) and '決定過' not in t:
                fails.append(f'決策摘要有待決章節「{t}」—只能放在「還沒決定的事」')

    # 3c. 開第 1 輪前，範圍、角色與候選做法要給使用者確認過
    rec = os.path.join(a.folder, '會議紀錄.md')
    if os.path.exists(rec) and not re.search(r'【使用者確認[｜|]範圍、角色與候選做法】', read(rec)):
        if re.search(r'【使用者確認[｜|]角色與候選做法】', read(rec)):
            fails.append('會議紀錄只有「【使用者確認｜角色與候選做法】」—這次的範圍（要改什麼、不改什麼）要跟角色、候選做法一起給使用者確認，標「【使用者確認｜範圍、角色與候選做法】」')
        else:
            fails.append('會議紀錄沒有「【使用者確認｜範圍、角色與候選做法】」—開第 1 輪前，範圍、角色名單與候選做法要一起給使用者確認')
    if cards and '這次的範圍' not in read(cards[0]):
        fails.append('受理卡.md 沒有「這次的範圍」（要改什麼、不改什麼）—範圍要在開場定好（見 ref_triage.md）')

    if os.path.exists(rec):
        fails += check_talk(read(rec))
        f, w = check_scope(a.folder, read(rec)); fails += f; warns += w
    fails += check_order(a.folder)
    if not a.before_signoff:
        up = os.path.dirname(os.path.abspath(a.folder))
        fails += check_first(up if os.path.exists(os.path.join(up, '先看這份.md')) else a.folder)
    fails += check_keys(a.folder)

    # 3d. 範圍外清單：每一列都要有第三者判斷；簽核後，「建議納入」的列要有使用者決定
    p = os.path.join(a.folder, '範圍外清單.md')
    if os.path.exists(p):
        t = read(p)
        head = next((l for l in t.splitlines() if l.strip().startswith('|')), '')
        cols = [c.strip() for c in head.strip().strip('|').split('|')]
        i_judge = next((i for i, c in enumerate(cols) if c.startswith('第三者判斷')), None)
        i_dec = next((i for i, c in enumerate(cols) if c.startswith('使用者決定')), None)
        for r in table_rows(t):
            cells = [c.strip() for c in r.strip().strip('|').split('|')]
            if i_judge is None or len(cells) <= i_judge:
                continue
            judge = cells[i_judge]
            if not re.search(r'建議納入|記錄不處理', judge):
                fails.append(f'範圍外清單有項目還沒有第三者判斷（建議納入／記錄不處理）：{r.strip()[:80]}')
    up = os.path.dirname(os.path.abspath(a.folder))
    p = os.path.join(a.folder, '決策摘要.md')
    if not a.before_signoff and os.path.exists(p):
        summary = read(p)
        fails += check_decisions(a.folder, summary)
        fp = next((x for x in (os.path.join(up, '先看這份.md'), os.path.join(a.folder, '先看這份.md')) if os.path.exists(x)), None)
        if fp: fails += check_same(read(fp), summary)
        rp = os.path.join(up, 'README.md')
        if os.path.exists(rp) and re.search('等待簽核|待簽核|還沒簽核', read(rp)):
            fails.append('README.md 還寫著等待簽核，簽核後要更新')

    # 3e. 文件對照與「靠什麼成立」、角色要求的句子、開發前要先確認
    docs = load('check_docs')
    f2, w2, holds, _, _ = docs.run(up, a.folder)
    fails += f2; warns += w2
    for no, (what, judge, dec) in docs.out_of_scope(a.folder).items():
        if '場景解決不了' in judge and no not in holds and not re.match('納入', dec) and '接受缺口' not in dec:
            holds[no] = (what, [])
    holds.update(later)  # 已經寫成做法、使用者說之後再決定的
    # 不在場時先照建議走的範圍，他確認過才能定稿
    if os.path.exists(rec):
        ok = [l for l in read(rec).splitlines() if re.search(r'【使用者確認[｜|]範圍、角色與候選做法】', l)]
        if ok and '不在場' in ok[-1]: holds = {'範圍': ('這次的範圍、角色與候選做法是先照建議走的，還沒有他的確認', []), **holds}
    fails += check_kept(a.folder, read(a.prd))
    f3, n_confirm = check_confirm(a.folder, read(a.prd)); fails += f3
    p = os.path.join(a.folder, '追蹤表.md')
    if os.path.exists(p) and not any('例外' in r for r in table_rows(read(p))):
        warns.append('追蹤表沒有「例外」—角色第 1 輪講的例外情況要逐項登記，寫明做或不做，不然會漏')

    # 4. 需求者：定稿驗收與交回清單
    if a.requester:
        rec = os.path.join(a.folder, '會議紀錄.md')
        if os.path.exists(rec) and '定稿驗收' not in read(rec):
            fails.append('會議紀錄沒有需求者（代言）的定稿驗收')
        p = os.path.join(a.folder, '交回PM清單.md')
        if os.path.exists(p):
            for r in table_rows(read(p)):
                state = r.split('|')[-2] if r.count('|') >= 2 else r
                if re.search(r'待|未回|未處理', state) and '之後再決定' not in state:
                    fails.append(f'交回 PM（人）清單還有沒答案的—會改變做法的當輪要問完，其餘狀態寫「簽核時看」；使用者說之後再決定的，狀態寫「之後再決定」並列進決策摘要「還沒決定的事」：{r.strip()[:80]}')
                elif not a.before_signoff and '簽核時看' in state:
                    fails.append(f'交回 PM（人）清單還有「簽核時看」的項目—簽核後要改成使用者的答案或「之後再決定」：{r.strip()[:80]}')

    # 5. PRD 寫法
    prd = read(a.prd)
    def grouped(pat, msg):
        hits = [(prd[:m.start()].count('\n') + 1, m.group(0)) for m in re.finditer(pat, prd)]
        if hits:
            lines = sorted({h[0] for h in hits})
            ex = '、'.join(sorted({h[1] for h in hits})[:5])
            more = f' 等 {len(lines)} 行' if len(lines) > 8 else ''
            fails.append(f'{msg}：{len(hits)} 處（例：{ex}；第 {"、".join(map(str, lines[:8]))} 行{more}）')
    for pat, name in CODES:
        grouped(pat, f'PRD 有代號（{name}），出處要改寫到 出處對照.md')
    grouped(PHASES, 'PRD 像是分階段，需求一次上線；只是開發順序要寫在給工程的備註並註明一次上線')
    for title, text in sections(prd):
        if re.search(EXPECT_SECTIONS, title):
            continue
        for l in text.splitlines():
            if re.search(r'不是這次|不在(?:本次|這次)?範圍|不能決定|不由 ?AI|交給 ?PM|撤回|不寫進', l):
                continue  # 寫明「不由這次決定」的句子不算
            for m in re.finditer(REVENUE, l):
                fails.append(f'PRD「{title}」段有營收決定字眼「{m.group(0)}」：{l.strip()[:60]}—只能列在「各方的期待」，除非是使用者主動提出（要在出處對照註明）')
    grouped(LEFTOVER, 'PRD 還有【新增】／【主持人補充】標記，要回到討論確認後才能拿掉')
    head = '\n'.join(prd.splitlines()[:6])
    body = '\n'.join(prd.splitlines()[6:])
    if 'AI' not in head:
        fails.append('PRD 開頭沒有一句標明是 AI 訪談討論後的產出')
    n_mark = len(re.findall(r'AI ?模擬|（人）|\(人\)|【推論】', body))
    if n_mark:
        warns.append(f'PRD 內文還有 {n_mark} 處「AI 模擬／（人）／【推論】」標記—只在開頭寫一句就好')
    for t, _ in sections(prd):
        if re.search(PENDING_SECTIONS, t):
            fails.append(f'PRD 有待決章節「{t}」—要使用者決定的事在討論中問完；工程待查放 工程確認清單.md')
    nar = sorted(set(re.findall(NARRATIVE, prd)))
    if nar:
        warns.append(f'PRD 有討論經過的字眼（{"、".join(nar)}）—只寫結論，經過放出處對照與會議紀錄')
    titles = ' '.join(t for t, _ in sections(prd))
    for name, pat in SECTIONS:
        if not re.search(pat, titles):
            warns.append(f'PRD 沒有「{name}」這一段（沒有內容也寫「無」）')
    if re.search(r'#\d{2,4}', prd):
        warns.append('PRD 有「#數字」編號（例如知識庫條目）—讀者看得懂嗎？看不懂就附原文或改寫')

    # 6. 出處對照不能是空的；條數不能明顯少於 PRD 的規則條數
    p = os.path.join(a.folder, '出處對照.md')
    if os.path.exists(p):
        n_src = len(table_rows(read(p))) or body_lines(read(p))
        n_rule = len(re.findall(r'^\s*(?:[-*]|\d+\.)\s+\S', prd, re.M)) + len(table_rows(prd))
        if n_src and n_rule and n_src * 3 < n_rule:
            warns.append(f'出處對照只有 {n_src} 條，PRD 約有 {n_rule} 條條列／表格列—確認每條規則都有出處')

    pj = next((x for x in (os.path.join(a.folder, '進度.json'), os.path.join(up, '進度.json')) if os.path.exists(x)), None)
    d = json.load(open(pj, encoding='utf-8')) if pj else {}
    fails += check_since(a.folder, read(a.prd), d.setdefault('seen', {}), a.before_signoff)

    # 狀態由程式決定並寫進檔案：有不通過、還沒簽核、有規則等使用者決定才成立，都是草稿
    signed = not a.before_signoff and not any('使用者簽核' in f for f in fails) and os.path.exists(os.path.join(a.folder, '決策摘要.md'))
    n_bad = sum('使用者簽核' not in f for f in fails)  # 只差簽核不算檢查沒過
    why = ([f'檢查有 {n_bad} 項沒通過'] if n_bad else []) + ([] if signed else ['還沒簽核']) \
        + ([f'有 {len(holds)} 件事要你決定，相關的做法才成立'] if holds else [])
    line = '> 狀態：' + ('草稿，先不要交給工程師（' + '；'.join(why) + '）' if why else
                         '定稿' + (f'（開發前還要先確認 {n_confirm} 件事，見文末）' if n_confirm else ''))
    for x in (a.prd, os.path.join(up, '先看這份.md'), os.path.join(a.folder, '先看這份.md')):
        if x.endswith('.md') and os.path.exists(x): set_status(x, line)
    if not a.prd.endswith('.md'): warns.append(f'PRD 不是 .md，請把這行放到畫面最上面：{line[2:]}')
    if pj:
        d['events'].append({'t': time.time(), 'do': 'check', 'what': f'{"簽核前" if a.before_signoff else "定稿前"}：' + (f'{len(fails)} 項不通過' if fails else '通過')})
        load('progress').save(os.path.dirname(pj), d, time.time())

    print(f'定稿前檢查（{"簽核前" if a.before_signoff else "定稿前・含簽核"}）：{a.prd}')
    for f in fails:
        print('  ✗ 不通過｜' + f)
    for w in warns:
        print('  △ 提醒｜' + w)
    for no, (what, rs) in holds.items():
        print(f'  ？ 先單獨問使用者｜{docs.show(no)} {what[:50]}' + (f'（第 {"、".join(rs)} 點要靠它才成立）' if rs else '' if no == '範圍' else '（已經寫進 PRD，他還沒說可以）' if no in later else '（不處理，場景解決不了）'))
    if not fails:
        print('  ✓ 全部通過' + ('（有提醒，請看過）' if warns else ''))
    print('  ' + line[2:])
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
