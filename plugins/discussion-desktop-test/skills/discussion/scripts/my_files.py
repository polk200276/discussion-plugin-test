#!/usr/bin/env python3
"""使用者改過的東西放在他自己的 我的資料/，以他的為準；內建的可以隨更新換新。複製與判斷都由程式做，不靠 AI 記得。

  my_files.py <設定資料夾>                整理：我的團隊.md 裡改過的內建角色，自動複製整份到 我的資料/；印出這次要讀哪一份
  my_files.py <設定資料夾> team             同上，另外印出內建更新與新角色（他看團隊時用；每件事只印一次）
  my_files.py <設定資料夾> copy <檔名>     要填或要改範本時先複製一份，例：ref_domain_knowledge.md
  my_files.py <設定資料夾> builtin <角色>   這一場要用內建的那位：印出內建在哪裡；他的版本不動
  my_files.py <設定資料夾> reset <角色或檔名>  改回內建：他的那份移到 我的資料/還原前/（不刪），之後用最新的內建
結束碼：0＝成功；1＝有找不到的；2＝用法不對
"""
import hashlib, json, os, re, shutil, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'references')
NOTE = '> 要填或要改時，寫在設定資料夾的'


def read(p):
    with open(p, encoding='utf-8') as f: return f.read()


def write(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f: f.write(t)


def version():
    return json.loads(read(os.path.join(ROOT, '..', '..', '.claude-plugin', 'plugin.json')))['version']


def sections():
    """personas.md 的每個角色：{標題: 內容}"""
    out = {}
    for b in re.split(r'^## ', read(os.path.join(REF, 'personas.md')), flags=re.M)[1:]:
        h, _, body = b.partition('\n')
        if '怎麼建自己的角色' not in h: out[h.strip()] = f'# 角色：{h.strip()}\n{body.rstrip()}\n'
    return out


def builtin(src, role):
    """內建的內容；沒有就回 None"""
    if src == 'personas.md':
        s = sections()
        hit = next((h for h in s if h == role), None) or next((h for h in s if h.startswith(role)), None) or next((h for h in s if role in h.split('（')[0]), None)
        return s.get(hit)
    p = os.path.join(REF, os.path.basename(src))
    return read(p) if os.path.isfile(p) else None


def sha(t): return hashlib.sha256(t.encode()).hexdigest()[:16]


def team(folder):
    """我的團隊.md：[(角色, 狀態, 內建設定, 改過幾條)]"""
    p = os.path.join(folder, '我的團隊.md')
    if not os.path.isfile(p): return []
    t, out = read(p), []
    notes = {b.partition('\n')[0].strip(): len(re.findall(r'^- \S', b, re.M)) for b in re.split(r'^## ', t, flags=re.M)[1:]}
    for l in t.splitlines():
        c = [x.strip() for x in l.strip().strip('|').split('|')]
        if not l.strip().startswith('|') or len(c) < 3 or c[0] == '角色' or not c[0].strip('-: '): continue
        out.append((c[0], c[1], c[2], notes.get(c[0], 0)))
    return out


def find(people, name):
    """使用者多半講簡稱（「客服」＝「資深客服」）：先找完全一樣的，再找唯一一個名稱互相包含的"""
    same = [p for p in people if p[0] == name]
    near = [p for p in people if name in p[0] or p[0] in name]
    return same[0] if same else near[0] if len(near) == 1 else None


def target(src, role):
    return f"persona_{re.sub(r'[^0-9A-Za-z一-鿿_-]+', '_', role)}.md" if src == 'personas.md' else os.path.basename(src)


def adopt(mine, rec, name, src, role):
    """整份複製到 我的資料/；已經有就不動。沒有內建可複製時回 False"""
    p = os.path.join(mine, name)
    if os.path.exists(p): return True
    t = builtin(src, role)
    if t is None: return False
    write(p, '\n'.join(l for l in t.splitlines() if not l.startswith(NOTE)) + '\n')
    rec['files'][name] = {'src': src, 'role': role, 'sha': sha(t), 'version': version(), 'date': time.strftime('%Y-%m-%d')}
    return True


def main():
    if len(sys.argv) < 2 or not os.path.isdir(sys.argv[1]): print(__doc__); sys.exit(2)
    folder, do, rest = os.path.abspath(sys.argv[1]), (sys.argv[2:3] or ['sync'])[0], sys.argv[3:]
    if do not in ('sync', 'team', 'copy', 'reset', 'builtin') or (do not in ('sync', 'team') and len(rest) != 1): print(__doc__); sys.exit(2)
    if folder.startswith(os.path.abspath(os.path.join(ROOT, '..', '..'))): print('設定資料夾不能是外掛自己的資料夾，更新時會不見'); sys.exit(2)
    if do == 'sync' and not any(os.path.exists(os.path.join(folder, x)) for x in ('我的設定.md', '我的團隊.md', '我的資料')):
        print(f'{folder} 裡沒有 我的設定.md，也沒有 我的團隊.md：這裡不是設定資料夾，不能當成「沒有改過」。先找到那兩個檔在哪裡，再用那個資料夾跑一次；真的都沒有，才是第一次使用')
        sys.exit(1)
    mine, rp = os.path.join(folder, '我的資料'), os.path.join(folder, '我的資料', '來源紀錄.json')
    rec = json.loads(read(rp)) if os.path.exists(rp) else {'files': {}, 'roles': []}
    people, bad = team(folder), 0

    if do == 'copy':
        name = os.path.basename(rest[0])
        if not adopt(mine, rec, name, name, ''): print(f'外掛裡沒有 {name}'); sys.exit(1)
        print('要填或要改的是這一份：' + os.path.join(mine, name))
    if do == 'reset':
        who = find(people, rest[0])
        name = target(who[2], who[0]) if who else os.path.basename(rest[0])
        p = os.path.join(mine, name)
        if os.path.exists(p):
            old = os.path.join(mine, '還原前', f"{time.strftime('%Y%m%d_%H%M%S')}_{name}")
            os.makedirs(os.path.dirname(old), exist_ok=True); shutil.move(p, old)
            print('他原本的那份留在：' + old)
        rec['files'].pop(name, None)
        if who and who[3]: print(f'我的團隊.md 還有 {who[3]} 條「{who[0]}」的修改，會疊在最新的內建上面；要完全改回內建，就把那幾條也拿掉（先列給他看）')

    if do == 'builtin':
        who = find(people, rest[0])
        role, src = (who[0], who[2]) if who else (rest[0], 'personas.md')
        if builtin(src, role) is None: print(f'內建沒有「{role}」（自己加的角色沒有內建版本）'); sys.exit(1)
        print(f'這一場「{role}」用內建：讀 {os.path.join(REF, src)}' + ('裡他的那一節（有寫完整設定檔的，再讀那一份）' if src == 'personas.md' else '')
              + '；我的團隊.md 裡他的修改這一場不要加進去。他的版本沒有動，下一場照舊用他的')
        return

    lines, gone, off = [], [], set()
    for role, state, src, n in people:
        if src.startswith('無') or src in ('', '—', '-'): continue
        own = os.path.join(folder, src) if '我的資料' in src else None
        if own:
            if os.path.exists(own): lines.append((role, own, os.path.basename(own)))
            else: gone.append(f'{role}：找不到 {src}'); bad = 1
            continue
        name = target(src, role)
        if n and not adopt(mine, rec, name, src, role): gone.append(f'{role}：這一版的內建沒有 {src} 了，照 我的團隊.md 寫的條目繼續用，不要刪掉這個角色')
        if state == '用內建': off.add(name); gone.append(f'{role}：他選了用內建，讀外掛的 {src}，我的團隊.md 裡他的修改不要加進去'); continue
        if os.path.exists(os.path.join(mine, name)): lines.append((role, os.path.join(mine, name), name))
    listed = {x[2] for x in lines}
    if os.path.isdir(mine):
        for f in sorted(os.listdir(mine)):
            if f.endswith('.md') and f not in listed and f not in off: lines.append((f[:-3], os.path.join(mine, f), f))

    print('讀角色與範本時，下面這些用使用者的版本，不要讀外掛裡同名的（他說這一場要用內建的除外）；沒列到的用內建。' if lines else '使用者沒有改過的檔案，全部用內建。')
    old = [f for f in sorted(os.listdir(folder)) if do == 'sync' and os.path.isdir(os.path.join(folder, f, '過程'))]
    news = []
    for role, p, name in lines:
        print(f'  - {role} → {p}')
        r = rec['files'].get(name)
        t = builtin(r['src'], r['role']) if r else None
        if do == 'team' and t is not None and sha(t) not in (r['sha'], r.get('told')):
            news.append(f"{role}（他的版本來自 {r['version']}）"); r['told'] = sha(t)
    now = list(sections())
    fresh = [x for x in now if x not in rec['roles']] if do == 'team' and rec['roles'] else []
    for g in gone: print('  ！ ' + g)
    if news: print('內建有更新、但他用自己的版本：' + '、'.join(news) + '。跟他說一次；要換成新的就用 reset')
    if fresh: print('這一版新增的內建角色：' + '、'.join(fresh) + '。跟他說一次')
    if old:
        print('這裡已經有的議題：' + '、'.join(old[-8:]) + '。這次的需求跟其中一個同題目、而使用者沒有說「繼續」「接著上次」時：他在場就問要另開還是接續；'
              '他說不在或不參與，就另開新的議題資料夾從頭討論，舊資料夾的檔案都不要改')
    if people or lines:
        if do == 'team' or not rec['roles']: rec['roles'] = sorted({*rec['roles'], *now})
        write(rp, json.dumps(rec, ensure_ascii=False, indent=1) + '\n')
    sys.exit(bad)


if __name__ == '__main__':
    main()
