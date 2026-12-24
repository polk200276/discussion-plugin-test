#!/usr/bin/env python3
"""文件對照檢查：PRD 的每條規則，在原型、規格、WBS、測試案例、工單裡是不是都還在、說法一致。

用法：python3 -I check_docs.py <議題資料夾> --discussion <討論資料夾>
讀 文件對照表.md（在討論資料夾；格式見 references/ref_doc_map.md，檔名相對於議題資料夾）。每寫完一份文件就跑一次。
結束碼：0＝通過（可能有「要問使用者」的）；1＝有不通過；2＝參數錯誤
"""
import argparse, glob, html, importlib.util, json, os, re, sys

sys.dont_write_bytecode = True

RULE_SECTION = r'期待做法|期望做法|功能需求'
DOC_NAMES = {'原型': r'^prototype.*\.html$', '規格': r'^規格.*\.md$', 'WBS': r'^WBS.*\.md$', 'QC': r'^QC.*\.md$',
             '工單': r'^工單(?!.*留言).*\.(md|html)$'}
NEED = r'底線|條件|既有規則|待真人決策'


def read(p):
    return open(p, encoding='utf-8').read()


def show(k):
    return re.sub(r'(\d+)$', lambda m: m.group(1).zfill(2), k)


def norm(s):
    return re.sub(r'[\s`*「」\\]', '', html.unescape(s))


def cells(row):
    return [c.strip() for c in re.split(r'(?<!\\)\|', row.strip().strip('|'))]


def table(text):
    rows = [l for l in text.splitlines() if l.strip().startswith('|')]
    if len(rows) < 2: return [], []
    return cells(rows[0]), [cells(r) for r in rows[1:] if not re.fullmatch(r'\|?[\s:\-|]+\|?', r.strip())]


def ids(s):
    """編號照整個字比，T-01 與 C-01 是不同項；1 與 01 視為相同"""
    return {re.sub(r'(?<!\d)0+(?=\d)', '', x).upper() for x in re.findall(r'[A-Za-z]*-?\d+', s)}


def prd_rules(md):
    on, level, out = False, 0, []
    for l in md.splitlines():
        m = re.match(r'(#{1,5})\s+(.*)', l)
        if m:
            if re.search(RULE_SECTION, m.group(2)): on, level = True, len(m.group(1))
            elif on and len(m.group(1)) <= level: on = False
        elif on and re.match(r'(\d+\.|[-*])\s+\S', l):
            out.append(re.sub(r'^(\d+\.|[-*])\s+', '', l))
    return out


def out_of_scope(discussion):
    """範圍外清單：{編號: (內容, 第三者判斷, 使用者決定)}"""
    p = os.path.join(discussion, '範圍外清單.md')
    if not os.path.exists(p): return {}
    head, rows = table(read(p))
    col = lambda k: next((i for i, c in enumerate(head) if c.startswith(k)), None)
    get = lambda r, i: r[i] if i is not None and i < len(r) else ''
    return {next(iter(ids(r[0])), r[0]): (get(r, col('內容')), get(r, col('第三者判斷')), get(r, col('使用者決定'))) for r in rows}


def supports(head, rows, discussion, prd):
    """每條規則靠什麼才成立。靠範圍外的事，就要使用者決定納入、或把規則拿掉、或明說接受缺口"""
    fails, warns, holds = [], [], {}
    i = next((k for k, c in enumerate(head) if c.startswith('靠什麼成立')), None)
    if i is None:
        return ['對照表沒有「靠什麼成立」這一欄（格式見 ref_doc_map.md）'], warns, holds
    outs, plain = out_of_scope(discussion), 0
    for r in rows:
        c = (r + [''] * len(head))[i].strip()
        if c in ('', '—', '-'):
            fails.append(f'第 {r[0]} 列沒有填「靠什麼成立」（真的不靠別的事才寫「無」）'); continue
        plain += c == '無'
        if '開發前確認' in c and not re.search(r'^#+\s*開發前要先確認', prd, re.M):
            fails.append(f'第 {r[0]} 列靠「開發前確認」，但 PRD 沒有「開發前要先確認」這一段')
        for x in re.findall(r'O-0*\d+', c, re.I):
            k = re.sub(r'(?<!\d)0+(?=\d)', '', x).upper()
            if k not in outs: fails.append(f'第 {r[0]} 列靠 {x} 才成立，但範圍外清單沒有這一項'); continue
            what, _, dec = outs[k]
            if re.match(r'納入', dec) or '接受缺口' in dec: continue
            if re.match(r'不納入|另開議題', dec):
                fails.append(f'第 {r[0]} 列靠 {x} 才成立，但使用者決定「{dec[:12]}」—把這條規則拿掉或改寫成不靠它也成立；使用者明說接受缺口的，決定寫「不納入（接受缺口）」')
            else: holds.setdefault(k, (what, []))[1].append(r[0])
    # 還沒決定的事不能悄悄變成 PRD 的做法
    used = {re.sub(r'(?<!\d)0+(?=\d)', '', x).upper() for r in rows for x in re.findall(r'O-0*\d+', (r + [''] * len(head))[i], re.I)}
    for k, (what, judge, dec) in outs.items():
        if not re.match(r'納入', dec) and re.search(r'(?:寫進|寫入|併入) ?PRD|PRD ?第 ?\d+ ?[條點]', what + judge) and k not in used:
            fails.append(f'範圍外清單 {show(k)} 使用者還沒決定要納入，卻已經寫進 PRD。本來就在範圍內的定義：改記到追蹤表「待真人決策」並列進 PRD「開發前要先確認」，從範圍外清單拿掉；真的在範圍外：在對照表那一條的「靠什麼成立」填 {show(k)}，等他決定')
    if rows and plain == len(rows): warns.append('每一條都寫「無」，請再想一次：沒有這件事，這條規則還成立嗎？')
    return fails, warns, holds


# 篇幅上限：期待做法幾條、共幾個字、開發前要先確認幾列。小需求寫太長，讀的人找不到重點，工程師也估不出來
LIMIT = {'small': (15, 1200, 6), 'full': (30, 2500, 8)}


def size(prd, discussion):
    """回傳 (不通過, 提醒)。小議題超過就擋；完整流程只提醒"""
    p = next((x for x in (os.path.join(discussion, '進度.json'), os.path.join(os.path.dirname(os.path.abspath(discussion)), '進度.json')) if os.path.exists(x)), None)
    d = json.loads(read(p)) if p else {}
    if d.get('level') not in LIMIT: return [], []
    most, words, ask = LIMIT[d['level']]
    rules = prd_rules(prd)
    m = re.search(r'^#+[^\n]*開發前要先確認[^\n]*\n(.*?)(?=^#|\Z)', prd, re.M | re.S)
    n_ask, out = len(table(m.group(1))[1]) if m else 0, []
    if len(rules) > most or sum(map(len, rules)) > words:
        out.append(f'PRD 的期待做法有 {len(rules)} 條、{sum(map(len, rules))} 字，這種規模最多 {most} 條、{words} 字—照 ref_audit.md「篇幅」刪減：'
                   '工程師不問也會這樣做的拿掉，能用算例講清楚的移到算例；底線和「不做就不能上線」的條件要留。不要把幾條硬接成一條')
    if n_ask > ask:
        out.append(f'PRD「開發前要先確認」有 {n_ask} 列，最多 {ask} 列—照 ref_audit.md「篇幅」處理：改了只動一個數字或一個字的小事合成一列；做出來量就知道的，移到「給工程的備註」')
    return (out, []) if d['level'] == 'small' and d.get('ver') else ([], out)


def extra(prd, head, rows, discussion):
    """稽核說「可以拿掉」的做法，不能還留在 PRD；使用者說要納入的（範圍欄寫 O-NN）除外"""
    p = os.path.join(discussion, '稽核報告.md')
    text = read(p) if os.path.exists(p) else ''
    said = re.findall(r'^[-*\s]*可以拿掉[：:]\s*(.*)$', text, re.M)
    stay = [norm(x) for x in re.findall(r'^[-*\s]*留下[：:]\s*「(.{6,}?)」\s*(?:—|--)\s*\S', text, re.M)]
    if not said: return ['稽核報告沒有「可以拿掉：」（請稽核逐條看哪些做法拿掉也不影響場景；沒有就寫「可以拿掉：無」，見 ref_audit.md）']
    i, i_prd, out = next((k for k, c in enumerate(head) if c.startswith('範圍')), None), head.index('PRD') if 'PRD' in head else None, []
    ok = [norm(r[i_prd]) for r in rows if i is not None and i_prd is not None and len(r) > max(i, i_prd) and re.search(r'O-\d+', r[i])]
    for s in said:
        if s.startswith('無'): continue
        m = re.match(r'「((?:[^「」]|「[^」]*」)+)」', s)
        q = norm(m.group(1) if m else re.split('—|--', s)[0]).rstrip('。，')
        hit = next((r for r in prd_rules(prd) if len(q) >= 6 and q in norm(r)), None)
        if hit and not any(o and o in norm(hit) for o in ok + stay):
            out.append(f'稽核說拿掉也不影響場景，PRD 卻還留著：「{hit[:40]}」—從 PRD 拿掉、記進範圍外清單，讓使用者決定要不要加回來')
    return out


def in_scope(head, rows, discussion):
    """每條做法都要指得出是為了範圍的哪一項；指不出來的就是越談越多的東西"""
    p = next((x for x in (os.path.join(discussion, '進度.json'), os.path.join(os.path.dirname(os.path.abspath(discussion)), '進度.json')) if os.path.exists(x)), None)
    if not p or not json.loads(read(p)).get('ver'): return None
    spec = importlib.util.spec_from_file_location('brief', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brief.py'))
    br = importlib.util.module_from_spec(spec); spec.loader.exec_module(br)
    n, i = br.scope(discussion)[1], next((k for k, c in enumerate(head) if c.startswith('範圍')), None)
    if i is None: return ['對照表沒有「範圍」這一欄（每條做法是為了受理卡「要改什麼」的第幾項，見 ref_doc_map.md）']
    out = []
    for r in rows:
        if not re.fullmatch(r'\d+', r[0]): continue  # 算例、備註這幾列不是做法
        c = (r + [''] * len(head))[i]; k = re.search(r'第\s*(\d+)\s*項', c)
        added = [o for o, (_, _, dec) in out_of_scope(discussion).items() if o in {re.sub(r'(?<!\d)0+(?=\d)', '', x).upper() for x in re.findall(r'O-0*\d+', c, re.I)} and re.match('納入', dec)]
        if not added and not (k and 1 <= int(k.group(1)) <= n):
            out.append(f'第 {r[0]} 列的「範圍」沒有指出是為了哪一項（受理卡「要改什麼」有 {n} 項；使用者說要納入的寫 O-NN）—指不出來就從 PRD 拿掉，記進範圍外清單')
    return out


def run(folder, discussion):
    """回傳 (不通過, 提醒, 要問使用者 {編號: (內容, [規則編號])}, 規則數, 文件數)"""
    mp = next((p for p in (os.path.join(discussion, '文件對照表.md'), os.path.join(folder, '文件對照表.md')) if os.path.exists(p)), None)
    fails, warns = [], []
    if not mp:
        return ['沒有 文件對照表.md（格式見 references/ref_doc_map.md）'], [], {}, 0, 0
    text = read(mp)
    files = {m.group(1).strip(): m.group(2).strip() for m in re.finditer(r'^- ([^：:\n]+)[：:]\s*(\S.*)$', text, re.M)}
    body = {}
    for n, f in files.items():
        p = os.path.join(folder, f)
        if os.path.isfile(p): body[n] = norm(read(p))
        else: fails.append(f'對照表列的「{n}」檔案不存在：{f}')
    head, rows = table(text)
    more = in_scope(head, rows, discussion)  # None＝舊版開的議題，不檢查
    fails += more or []
    if 'PRD' not in files: fails.append('對照表上方要有一行「- PRD：檔名」')
    for n in files:
        if n not in head: fails.append(f'對照表沒有「{n}」這一欄')
    # 資料夾裡有、但沒列進對照表的文件
    for p in glob.glob(os.path.join(folder, '**', '*'), recursive=True):
        for n, pat in DOC_NAMES.items():
            if re.match(pat, os.path.basename(p)) and n not in files:
                fails.append(f'資料夾裡有{n}（{os.path.basename(p)}），但對照表沒有列，等於沒核對')
    seen = set()
    i_tr = head.index('追蹤表') if '追蹤表' in head else None
    i_prd = head.index('PRD') if 'PRD' in head else None
    for r in rows:
        r += [''] * (len(head) - len(r))
        if i_tr is not None: seen |= ids(r[i_tr])
        for n in body:
            if n not in head: continue
            c = r[head.index(n)]
            if re.match(r'不適用[：:]\s*\S', c):
                if n == '工單' and i_tr is not None and re.search(r'\d', r[i_tr]):
                    fails.append(f'第 {r[0]} 列對應到角色的底線或條件，工單不能標不適用：{c[:50]}'); continue
                warns.append(f'第 {r[0]} 列在「{n}」標不適用：{c[4:].strip()[:50]}')
                continue
            q = norm(c)
            if len(q) < 4: fails.append(f'第 {r[0]} 列的「{n}」沒有填原文片段（不適用要寫「不適用：原因」）')
            elif q not in body[n]: fails.append(f'第 {r[0]} 列在「{n}」找不到這段原文：{c[:50]}')
    # PRD 的每條規則都要有一列
    if 'PRD' in body and i_prd is not None:
        rules = prd_rules(read(os.path.join(folder, files['PRD'])))
        if not rules: warns.append('PRD 裡找不到條列的規則（期待做法／功能需求），請人工核對')
        quotes = [norm(r[i_prd]) for r in rows if len(norm(r[i_prd])) >= 4]
        for x in rules:
            if not any(q in norm(x) for q in quotes): fails.append(f'PRD 這條規則沒有列進對照表：{x[:50]}')
    # 追蹤表的底線與條件都要對得到
    tp = os.path.join(discussion, '追蹤表.md')
    if os.path.exists(tp):
        th, tr = table(read(tp))
        col = lambda k: next((i for i, c in enumerate(th) if c.startswith(k)), None)
        it, idc, ip = col('類型'), col('使用者決定'), col('寫進')
        for r in tr:
            r += [''] * (len(th) - len(r))
            num = ids(r[0])
            if it is None or not re.search(NEED, r[it]) or not num: continue
            skip = (idc is not None and re.search(r'之後再決定|不納入', r[idc])) or (ip is not None and re.search(r'不寫進|不進', r[ip]))
            if not skip and not num & seen:
                fails.append(f'追蹤表 {r[0]} 項沒有出現在對照表，下游文件可能漏了：{r[3][:40] if len(r) > 3 else ""}')
    else:
        fails.append('討論資料夾沒有 追蹤表.md')
    if 'PRD' in body:
        f3, w3 = size(read(os.path.join(folder, files['PRD'])), discussion)
        fails += f3; warns += w3
        if more is not None and os.path.exists(os.path.join(discussion, '稽核報告.md')): fails += extra(read(os.path.join(folder, files['PRD'])), head, rows, discussion)
    f2, w2, holds = supports(head, rows, discussion, read(os.path.join(folder, files['PRD'])) if 'PRD' in body else '')
    return fails + f2, warns + w2, holds, len(rows), len(body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder'); ap.add_argument('--discussion', required=True)
    a = ap.parse_args()
    if not os.path.isdir(a.folder) or not os.path.isdir(a.discussion):
        print('找不到議題資料夾或討論資料夾'); sys.exit(2)
    fails, warns, holds, n, m = run(a.folder, a.discussion)
    print(f'文件對照檢查：{n} 條規則 × {m} 份文件')
    for f in fails: print('  ✗ 不通過｜' + f)
    for w in warns: print('  △ 請確認｜' + w)
    for k, (what, rs) in holds.items(): print(f'  ？ 要問使用者｜第 {"、".join(rs)} 點要靠 {show(k)} 才成立：{what[:60]}')
    if not fails: print('  ✓ 全部對得上')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
