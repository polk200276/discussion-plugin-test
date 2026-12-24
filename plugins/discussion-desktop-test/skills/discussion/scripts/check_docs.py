#!/usr/bin/env python3
"""文件對照檢查：PRD 的每條規則，在原型、規格、WBS、測試案例、工單裡是不是都還在、說法一致。

用法：python3 -I check_docs.py <議題資料夾> --discussion <討論資料夾>
讀 <議題資料夾>/文件對照表.md（格式見 references/ref_doc_map.md）。每寫完一份文件就跑一次。
結束碼：0＝通過；1＝有不通過；2＝參數錯誤
"""
import argparse, glob, html, os, re, sys

RULE_SECTION = r'期待做法|期望做法|功能需求'
DOC_NAMES = {'原型': r'^prototype.*\.html$', '規格': r'^規格.*\.md$', 'WBS': r'^WBS.*\.md$', 'QC': r'^QC.*\.md$',
             '工單': r'^工單(?!.*留言).*\.(md|html)$'}
NEED = r'底線|條件|既有規則|待真人決策'


def read(p):
    return open(p, encoding='utf-8').read()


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder'); ap.add_argument('--discussion', required=True)
    a = ap.parse_args()
    mp = os.path.join(a.folder, '文件對照表.md')
    if not os.path.isdir(a.folder) or not os.path.isdir(a.discussion):
        print('找不到議題資料夾或討論資料夾'); sys.exit(2)
    fails, warns = [], []
    if not os.path.exists(mp):
        print('文件對照檢查\n  ✗ 不通過｜沒有 文件對照表.md（格式見 references/ref_doc_map.md）'); sys.exit(1)
    text = read(mp)
    files = {m.group(1).strip(): m.group(2).strip() for m in re.finditer(r'^- ([^：:\n]+)[：:]\s*(\S.*)$', text, re.M)}
    body = {}
    for n, f in files.items():
        p = os.path.join(a.folder, f)
        if os.path.isfile(p): body[n] = norm(read(p))
        else: fails.append(f'對照表列的「{n}」檔案不存在：{f}')
    head, rows = table(text)
    if 'PRD' not in files: fails.append('對照表上方要有一行「- PRD：檔名」')
    for n in files:
        if n not in head: fails.append(f'對照表沒有「{n}」這一欄')
    # 資料夾裡有、但沒列進對照表的文件
    for p in glob.glob(os.path.join(a.folder, '**', '*'), recursive=True):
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
        rules = prd_rules(read(os.path.join(a.folder, files['PRD'])))
        if not rules: warns.append('PRD 裡找不到條列的規則（期待做法／功能需求），請人工核對')
        quotes = [norm(r[i_prd]) for r in rows if len(norm(r[i_prd])) >= 4]
        for x in rules:
            if not any(q in norm(x) for q in quotes): fails.append(f'PRD 這條規則沒有列進對照表：{x[:50]}')
    # 追蹤表的底線與條件都要對得到
    tp = os.path.join(a.discussion, '追蹤表.md')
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
    print(f'文件對照檢查：{len(rows)} 條規則 × {len(body)} 份文件')
    for f in fails: print('  ✗ 不通過｜' + f)
    for w in warns: print('  △ 請確認｜' + w)
    if not fails: print('  ✓ 全部對得上')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
