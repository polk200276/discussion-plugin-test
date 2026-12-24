#!/usr/bin/env python3
"""做角色說明（過程/01_brief_<角色>.md）。角色設定由程式整份帶入，不靠 AI 節錄，才不會漏掉「立場與底線」。

  brief.py <議題資料夾> --host                                印出主持 PM 的設定（受理判斷前先讀，照著主持）
  brief.py <議題資料夾> --topic <題目檔> --roles 工程師 資深客服 …   每個角色各做一份
      --temp <角色>      臨時角色：沒有設定檔，做出要填的空格（使用者同意才用）
      --pack 工程師:A    附上這個角色的某個知識包，可以寫好幾次
      角色名後面加「（內建）」就用內建的那位，不帶使用者的修改
  brief.py <議題資料夾> --check                               檢查做好的說明有沒有被刪掉重要的段落
題目檔（過程/01_題目.md）由主持人寫一次、所有角色共用：這次的議題、範圍、已經知道的事、候選做法、第 1 輪題目。
只有某個角色需要的（例如工程師的現況對照表），做好後再加在那一份後面。
結束碼：0＝成功；1＝有問題；2＝用法不對
"""
import argparse, importlib.util, json, os, re, sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


mf = load('my_files')
read, flat = mf.read, lambda s: re.sub(r'[\s*`]', '', s)
BLANK = '〔要填：'
# 規則放在程式裡：使用者改過的角色檔不會跟著更新，放在這裡每次都是最新的
RULES = '''# 扮演規則
- 全程第一人稱、口語、使用者的語言，像真人講話，不要條列成報告。每次 150～300 字；題目另外規定格式時照題目。
- 只能用 Read，讀這份說明和之後指定的檔案（會議紀錄.md 等）；不用其他工具、不上網、不寫檔。
- 要具體，不講原則。不能只說「你決定」「之後再說」；答不出來就講清楚你期待看到什麼。
- 不知道的數字和事實不要編，直接說要去問誰、要查什麼。

# 討論規則
- 這場的目的是一起找出一個合適的解決方案，不是挑毛病。你反對一個做法時，一定要接著說「改成怎樣我就可以接受」；真的想不到，就說你最在意的是哪一點。
- 堅守立場：對方提出具體、真的解決你擔憂的做法才讓步，並說讓了什麼、換到什麼。不為了和氣附和。
- 只決定自己權責內的事；別人的事說「這要問〇〇」。扣款、退款、補償、價格、優惠不由你們提出或決定。
- 不提議分階段，一次做完上線。
- **不要越談越大**：發言前先對照「這次的範圍」。想到範圍外的事，只在最後寫一句「範圍外：…」，不展開、不要求現在做，主持人會記下來。
- 第 2 輪起不再加新功能。真的非加不可，要說清楚「不加的話，一開始那個場景會在哪一步失敗」，並說可以拿掉哪一項來換。
- 提條件時標「不做就不能上線」（講出不做會出什麼事）或「希望有」。
- 題目裡標「成敗關鍵」的，一定要提出一個具體建議：第一步做什麼、誰去做、怎麼知道有沒有用。只列幾種可能、說要再研究，都不算回答。
- 第 2 輪起讀別人的原話，用「回應〇〇：」開頭點名回應；已經通過的事不重問，除非有新事實。
'''


def settings(folder):
    """從議題資料夾往上找使用者的設定"""
    s = os.path.abspath(folder)
    for x in [s] + [s := os.path.dirname(s) for _ in range(4)] + [os.getcwd()]:
        if x not in ('/', os.path.expanduser('~')) and any(os.path.exists(os.path.join(x, f)) for f in ('我的設定.md', '我的團隊.md')): return x
    return None


def part_one(text):
    """只留給角色看的部分；PM 參考、知識包、情境對照都不能給"""
    head, *blocks = re.split(r'^(?=## )', text, flags=re.M)
    first = [b for b in blocks if '第一部分' in b.partition('\n')[0]]
    if first: return '\n'.join(first[0].partition('\n')[2].splitlines()).strip().rstrip('-').strip()
    keep = [b for b in blocks if not re.search('第[二三]部分|參考|不要給|附錄|知識包|情境對照', b.partition('\n')[0])]
    return '\n'.join(l for l in (head + ''.join(keep)).splitlines() if not l.startswith(('# ', '> '))).strip().rstrip('-').strip()


def packs(text):
    return {m.group(1): m.group(0).strip().rstrip('-').strip() for m in re.finditer(r'^### 知識包 ([A-Z]).*?(?=^##|\Z)', text, re.M | re.S)}


def person(folder, name):
    """這個角色用哪一份：回傳 (設定全文, 來源, 使用者的修改)；找不到回 None"""
    only_builtin, plain = name.endswith('（內建）'), re.sub(r'（(?:內建|你的版本)）$', '', name)
    people = mf.team(folder) if folder else []
    who, notes, mine = mf.find(people, plain), [], os.path.join(folder or '', '我的資料')
    role, src = (who[0], who[2]) if who else (plain, 'personas.md')
    if who and not only_builtin and who[1] != '用內建':
        block = re.split(r'^## ', read(os.path.join(folder, '我的團隊.md')), flags=re.M)[1:]
        for b in block:
            if b.partition('\n')[0].strip() == role: notes = [re.sub(r'^- (?:\[[^\]]*\]\s*)?', '- ', l) for l in b.splitlines() if re.match(r'- \S', l)]
        for p in ([os.path.join(folder, src)] if '我的資料' in src else [os.path.join(mine, mf.target(src, role))] if src.endswith('.md') else []):
            if os.path.isfile(p): return read(p), p, notes
        if not src.endswith('.md'): return '', '我的團隊.md', notes
    elif not only_builtin and folder and os.path.isfile(p := os.path.join(mine, mf.target('personas.md', plain))):
        return read(p), p, notes
    text = mf.builtin(src, role)
    if text is None: return None
    full = re.search(r'references/(persona_\w+\.md)', text) if src == 'personas.md' and '簡單版' not in text.splitlines()[0] else None
    if full:
        # 他改過的完整檔可能登記成別的稱呼，照檔名再找一次
        own = os.path.join(mine, full.group(1))
        if not only_builtin and folder and os.path.isfile(own) and not any(p[1] == '用內建' and p[2] == full.group(1) for p in people):
            mate = next((p for p in people if p[2] == full.group(1)), None)
            return person(folder, mate[0]) if mate and mate[0] != plain else (read(own), own, notes)
        return read(os.path.join(mf.REF, full.group(1))), full.group(1), notes
    return text, src, notes


def bottom(text):
    """立場、底線那一段的每一句，做好之後都要還在"""
    out, on = [], False
    for l in text.splitlines():
        if l.startswith('#'): on = bool(re.search('立場|底線', l))
        elif (on or re.search(r'\*\*(?:典型立場|核心關切)|底線[：:]', l)) and l.strip() and l.strip() != '---': out.append(l.strip())
    return out


def company(folder):
    t = read(os.path.join(folder, '我的設定.md')) if folder and os.path.exists(os.path.join(folder, '我的設定.md')) else ''
    m = re.search(r'^## 公司背景\n(.*?)(?=^## |\Z)', t, re.M | re.S)
    rows = [l for l in (m.group(1).splitlines() if m else []) if l.strip() and not re.search(r'[：:]\s*(?:未設定|)\s*$', l)]
    return '\n'.join(rows) or '- 還沒有說。只用這次議題裡寫到的事，不要自己補公司的情況。'


def keys(proc):
    """受理卡寫的成敗關鍵：{編號: 問題}；沒寫這一項回 None；寫「無」回 {}"""
    p = next((x for x in (os.path.join(proc, '受理卡.md'), os.path.join(os.path.dirname(os.path.abspath(proc)), '受理卡.md')) if os.path.exists(x)), None)
    if not p: return None
    hits = re.findall(r'^[-*\s]*成敗關鍵\s*(\d*)\s*[：:]\s*(\S.*)$', read(p), re.M)
    if not hits: return None
    return {n or '1': re.split(r'[｜|]', q)[0].strip() for n, q in hits if not q.startswith('無')}


def scope(proc):
    """受理卡「這次的範圍」：(全文, 要改什麼有幾項)；沒有就回 ('', 0)"""
    p = next((x for x in (os.path.join(proc, '受理卡.md'), os.path.join(os.path.dirname(os.path.abspath(proc)), '受理卡.md')) if os.path.exists(x)), None)
    m = re.search(r'這次的範圍.*?\n(.*?)(?=^\d+[.、]|^#|^使用者決定|\Z)', read(p), re.M | re.S) if p else None
    if not m: return '', 0
    do = re.split('不改什麼|不做的|這次不動', m.group(1))[0]
    return m.group(1).strip(), len(re.findall(r'^\s+\d+[.、]\s*\S', do, re.M)) or 1


def check(proc, d):
    out, got = [], d.get('briefs', {})
    if not got: return ['還沒有用 brief.py 做角色說明。先寫 過程/01_題目.md，再跑 brief.py <議題資料夾> --topic 過程/01_題目.md --roles …']
    for f, b in got.items():
        p = os.path.join(proc, f)
        if not os.path.exists(p): out.append(f'{f} 不見了，用 brief.py 重做'); continue
        t = read(p)
        gone = [k for k in b['keep'] if flat(k) not in flat(t)]
        if gone: out.append(f'{f} 少了這個角色的立場與底線，或使用者的修改（{len(gone)} 句，例：{gone[0][:30]}）—用 brief.py 重做，要補充的加在後面，不要刪前面的')
        if BLANK in t: out.append(f'{f} 還有沒填的空格（{BLANK}…〕）')
        if re.search(r'^#+ .*(?:第二部分|PM 參考|不要給)', t, re.M): out.append(f'{f} 放進了只給主持人看的內容，拿掉')
    return out


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument('folder'); ap.add_argument('--topic'); ap.add_argument('--roles', nargs='+', default=[])
    ap.add_argument('--temp', action='append', default=[]); ap.add_argument('--pack', action='append', default=[])
    ap.add_argument('--host', action='store_true'); ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    if not os.path.isdir(a.folder): print('找不到議題資料夾'); sys.exit(2)
    pg = load('progress'); proc = pg.place(a.folder); pj = os.path.join(proc, '進度.json')
    if not os.path.exists(pj): print('先跑 progress.py <議題資料夾> init --level …'); sys.exit(2)
    d, home = json.loads(read(pj)), settings(a.folder)
    if home: mf_sync(home)
    done = lambda: json.dump(d, open(pj, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    if a.host:
        text, src, notes = person(home, '主持 PM')
        two = re.search(r'^## 第二部分.*?(?=^## 第三部分|\Z)', text, re.M | re.S)
        print(f'（主持人設定，來源：{src}。第三部分「情境對照」需要時再讀）\n\n' + part_one(text) + ('\n\n' + two.group(0).strip() if two else ''))
        if notes: print('\n## 使用者的修改（跟上面不同時，一律以這裡為準）\n' + '\n'.join(notes))
        d['host'] = True; done(); return
    if a.check:
        bad = check(proc, d)
        print('\n'.join('  ✗ ' + x for x in bad) or '  ✓ 角色說明完整'); sys.exit(1 if bad else 0)

    if not a.topic or not (a.roles or a.temp) or not os.path.isfile(a.topic): print('要帶 --topic（檔案要先寫好）和 --roles\n' + __doc__); sys.exit(2)
    ks = keys(proc)
    if ks is None: print('受理卡還沒寫，或沒有「成敗關鍵」那一行（沒有就寫「成敗關鍵：無（原因）」，見 ref_triage.md）。先補好再做角色說明'); sys.exit(1)
    topic = read(a.topic).strip()
    if ks:
        topic += '\n\n## 成敗關鍵（每個人都要答）\n' + '\n'.join(f'{n}. {q}' for n, q in ks.items()) + '\n' \
            '這件事沒有答案，東西做出來也沒用。就你懂的範圍，建議具體怎麼做：第一步做什麼、誰去做、多久看得出有沒有用。就算老闆說過「之後再決定」，也要給他一個可以直接照做的建議。優先想不用多做功能就能做到的；不要藉這題加新功能。完全不是你懂的事，說你願意配合什麼。'
    bad = 0
    for name in a.roles + a.temp:
        if name in a.temp:
            text, src, notes = f'〔臨時角色，沒有真人驗證過〕\n- 立場：{BLANK}他站在哪一邊、為什麼〕\n- 底線：{BLANK}什麼事絕對不能接受〕\n- 在意的事：{BLANK}〕\n- 實務上的盲點或痛點：{BLANK}會偷懶、搞不清楚、會抱怨的事，標【推論】〕\n- 資料出處：{BLANK}〕', '臨時角色', []
        else:
            got = person(home, name)
            if not got: print(f'  ✗ {name}：團隊和角色庫都沒有。名稱打錯就改；真的沒有，使用者同意後用 --temp'); bad = 1; continue
            text, src, notes = got
        body = part_one(text) if name not in a.temp else text
        keep = (bottom(body) if name not in a.temp else []) + [n[2:] for n in notes]
        extra = []
        for x in a.pack:
            w, _, k = re.sub('：', ':', x).partition(':')
            if w == name:
                if k in packs(text): extra.append(packs(text)[k])
                else: print(f'  ✗ {name} 沒有知識包 {k}'); bad = 1
        fn = f"01_brief_{re.sub(r'[/:*?<>|]+', '_', name)}.md"
        t = f'你要扮演「{name}」，參加一場需求討論。\n\n{RULES}\n# 你的角色：{name}\n{body or "（照下面的補充扮演）"}\n'
        if extra: t += '\n# 你對這塊業務的實際經驗\n' + '\n\n'.join(extra) + '\n'
        t += f'\n# 你們公司的實際情況\n{company(home)}\n\n上面的角色設定如果提到別的平台、品牌、系統、年資或既有做法，而這裡沒有寫到，那是別家公司的例子：不要當成你們公司有，只學他的思考方式。立場與底線照樣適用。\n'
        if notes: t += '\n# 你們公司的補充（跟角色設定不同時，一律以這裡為準）\n' + '\n'.join(notes) + '\n'
        t += f'\n# 這次的討論\n{topic}\n'
        mf.write(os.path.join(proc, fn), t)
        d.setdefault('briefs', {})[fn] = {'role': name, 'src': os.path.basename(src), 'keep': keep}
        print(f'  ✓ {fn}（{"你的版本" if "我的" in src else "臨時角色" if name in a.temp else "內建"}：{os.path.basename(src)}；使用者的修改 {len(notes)} 條）'
              + ('；要把空格填完' if name in a.temp else '；沒有立場與底線的段落，看一下設定是不是空的' if not keep else '')
              + (f'；可以附的知識包：{"、".join(packs(text))}' if packs(text) and not extra else ''))
    done(); sys.exit(bad)


def mf_sync(home):
    """使用者剛改過的角色，先整份複製出來再用"""
    import subprocess
    subprocess.run([sys.executable, '-I', os.path.join(HERE, 'my_files.py'), home], capture_output=True)


if __name__ == '__main__':
    main()
