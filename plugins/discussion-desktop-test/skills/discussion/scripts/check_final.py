#!/usr/bin/env python3
"""定稿前檢查：討論產物齊不齊、PRD 有沒有違反寫法規則。有任何「不通過」就不能定稿。

用法（每場跑兩次）：
  第一次・簽核前：python3 -I check_final.py <討論資料夾> --prd <PRD 檔> --before-signoff [--small] [--requester]
      不要求決策摘要；通過後才寫決策摘要、請使用者簽核
  第二次・定稿前：python3 -I check_final.py <討論資料夾> --prd <PRD 檔> [--small] [--requester]
      全部檢查，含決策摘要存在、有「值不值得做」「影響與配套」、已簽核、範圍外清單「建議納入」的項目有使用者決定
      （不帶參數就是這種，避免漏帶參數就放行）
    --before-signoff  簽核前模式
    --small           小議題（只檢查小議題必備的產物）
    --requester       這場有需求者（代言），另外檢查交回清單與定稿驗收
    --first-only      只檢查「先看這份.md」（快速檢視用，第一個參數給議題資料夾，不用 --prd）
  結束碼：0＝通過；1＝有不通過項目；2＝參數錯誤
"""
import argparse, json, os, re, sys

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
EXPECT_SECTIONS = r'的期待|各方期待|在意的'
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


def check_first(folder):
    """先看這份.md：三題、待決定、下一步看哪份、AI 標示。格式見 references/ref_first_page.md"""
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
    # 引用的原話要真的在紀錄裡（README 或會議紀錄），避免 AI 改寫後當成角色說的
    src = ''
    for root, _, files in os.walk(folder):
        src += ''.join(read(os.path.join(root, f)) for f in files if f in ('README.md', '會議紀錄.md'))
    up = os.path.join(os.path.dirname(os.path.abspath(folder)), 'README.md')
    if os.path.basename(os.path.abspath(folder)).startswith('討論') and os.path.exists(up): src += read(up)
    flat = lambda s: re.sub(r'[\s「」『』*`]', '', s)
    quoted = [l for _, b in qs for l in b.splitlines() if '為什麼會被問' in l]
    for l in quoted:
        for q in re.findall(r'「((?:[^「」]|「[^」]*」)+)」', l):
            for part in re.split(r'…+|\.\.\.', q):
                if len(flat(part)) >= 8 and flat(part).rstrip('。，！？') not in flat(src):
                    out.append(f'先看這份.md 引的這句原話，在紀錄裡找不到：「{part[:40]}」—照抄原話，或不要加引號')
    for k in ('還要你決定', '要看更多'):
        if not any(k in h for h, _ in secs):
            out.append(f'先看這份.md 沒有「{k}」這一段')
    return out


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
        out = check_first(a.folder)
        print('先看這份.md 檢查')
        for f in out: print('  ✗ 不通過｜' + f)
        if not out: print('  ✓ 通過')
        sys.exit(1 if out else 0)
    if not a.prd or not os.path.isdir(a.folder) or not os.path.isfile(a.prd):
        print('找不到討論資料夾或 PRD 檔'); sys.exit(2)

    fails, warns = [], []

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
                if i_dec is not None and len(cells) > i_dec and '之後再決定' in cells[i_dec] \
                        and not re.search('不寫進|不進', cells[-2]):
                    fails.append(f'{f} 有「之後再決定」的項目寫進了 PRD（沒決定的不能寫成定案，只列在 先看這份.md「還要你決定的」）：{r.strip()[:80]}')
            if f == '追蹤表.md' and i_type is not None:
                n_rule = sum('既有規則' in r.split('|')[i_type + 1] for r in table_rows(t) if r.count('|') > i_type + 1)
                n_prd = sum(bool(re.search(r'\|\s*改既有\s*\|', l)) for l in read(a.prd).splitlines())
                if n_prd > n_rule:
                    fails.append(f'PRD 有 {n_prd} 項「改既有」，追蹤表只登記 {n_rule} 項「既有規則」—每一項都要登記並有使用者決定（第一關就確認過的寫「第一關已確認」）')

    # 3. 稽核報告要寫「結論：通過」；決策摘要要有使用者簽核
    p = os.path.join(a.folder, '稽核報告.md')
    if os.path.exists(p):
        t = read(p)
        if not re.search(r'結論[：:]\s*通過', t):
            fails.append('稽核報告的結論不是「通過」（有問題要先修 PRD 再請稽核重看）')
    p = os.path.join(a.folder, '決策摘要.md')
    if not a.before_signoff and os.path.exists(p):
        t = read(p)
        m = re.search(r'使用者簽核[：:]\s*(.*)', t)
        if not m or not m.group(1).strip() or re.search(r'待|未|＿|_', m.group(1)):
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
                left = [l for l in text.splitlines() if re.match(r'\s*[-*\d]', l)
                        and not re.search(r'^\s*[-*]?\s*無|之後再決定', l)]
                if left:
                    fails.append(f'決策摘要「還沒決定的事」有 {len(left)} 項不是「之後再決定」—簽核前要問完')
            elif re.search(SUMMARY_PENDING, t) and '決定過' not in t:
                fails.append(f'決策摘要有待決章節「{t}」—要使用者決定的事在簽核前問完；使用者說之後再決定的，只能放在「還沒決定的事」')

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
    fails += check_order(a.folder)
    if not a.before_signoff:
        up = os.path.dirname(os.path.abspath(a.folder))
        fails += check_first(up if os.path.exists(os.path.join(up, '先看這份.md')) else a.folder)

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
            elif not a.before_signoff and '建議納入' in judge and i_dec is not None and len(cells) > i_dec \
                    and cells[i_dec] in ('', '—', '-'):
                fails.append(f'範圍外清單有「建議納入」的項目還沒有使用者決定（簽核時要填納入／不納入／另開議題）：{r.strip()[:80]}')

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

    print(f'定稿前檢查（{"簽核前" if a.before_signoff else "定稿前・含簽核"}）：{a.prd}')
    for f in fails:
        print('  ✗ 不通過｜' + f)
    for w in warns:
        print('  △ 提醒｜' + w)
    if not fails:
        print('  ✓ 全部通過' + ('（有提醒，請看過）' if warns else ''))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
