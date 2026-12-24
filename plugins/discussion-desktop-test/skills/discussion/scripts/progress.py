#!/usr/bin/env python3
"""在背景記進度與時間。時間由程式取，不由 AI 填；只有 show 會印出目前做到哪。

  progress.py <議題資料夾> init --level fast|small|full   開始（升級流程時再跑一次，舊紀錄會留著）
  progress.py <議題資料夾> start <步驟>                    開始一步
  progress.py <議題資料夾> say "<正在問誰>"                同一步裡的小進度，例：第 2 輪，正在問：資深客服（第 1 位，共 3 位）
  progress.py <議題資料夾> done <步驟>                     結束一步
  progress.py <議題資料夾> ask "<問了什麼>"                停下來等使用者（等待時間不算進花費時間）
  progress.py <議題資料夾> answered                        使用者回答了
  progress.py <議題資料夾> show                            目前做到哪、花了多久（中斷後接續時先跑這個）
紀錄放在 <議題資料夾>/過程/進度.json 與 進度.md。結束碼：0＝成功；1＝前面有事沒做完，還不能開始這一步；2＝用法不對
"""
import glob, importlib.util, json, os, re, subprocess, sys, time

sys.dont_write_bytecode = True

TAIL = [('三題', '整理解決方案與要你決定的事')]
FAST = [('現況', '查現況'), ('受理', '判斷值不值得做'), ('第一關', '跟你確認範圍、角色、做法'), ('第一輪', '問每個角色')] + TAIL
FULL = [('現況', '查現況'), ('受理', '判斷值不值得做'), ('盲看', '請第三者先寫最小做法'), ('第一關', '跟你確認範圍、角色、做法'),
        ('討論', '角色討論'), ('收尾', '列出影響與配套'), ('寫文件', '寫文件'), ('審閱', '請角色看文件'),
        ('稽核', '第三者逐條檢查'), ('檢查', '跑檢查腳本')] + TAIL + [('簽核', '請你做最後決定')]
LEVELS = {'fast': FAST, 'small': FULL, 'full': FULL}


def bad(msg):
    print(msg); sys.exit(2)


def stamp(t):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(t))


def zone(t):
    """雲端工作區的時鐘多半是 UTC，要寫清楚，不然會跟使用者的時間對不上"""
    m = time.localtime(t).tm_gmtoff // 60
    return f"UTC{'+' if m >= 0 else '-'}{abs(m) // 60}" + (f':{abs(m) % 60:02d}' if m % 60 else '')


def place(folder):
    """進度放在 過程/；給的就是 過程/ 或舊版放在最上層的，照舊"""
    if os.path.basename(os.path.abspath(folder)) == '過程' or os.path.exists(os.path.join(folder, '進度.json')): return folder
    return os.path.join(folder, '過程')


# 這幾步做完就把檔案存回使用者的資料夾：雲端工作區中途斷掉，沒存回去的會全部不見
SAVE_AFTER = {'第一關', '第一輪', '討論', '寫文件', '稽核', '三題', '簽核'}
# 做這幾步一定要花時間；開始和完成幾乎同時記，就是事後補的
REAL_WORK = {'現況', '盲看', '討論', '第一輪', '收尾', '寫文件', '審閱', '稽核'}
NAME = {'init': '開始', 'start': '開始這一步', 'say': '進行中', 'done': '完成這一步', 'ask': '等使用者回答', 'answered': '使用者回答了',
        'check': '檢查腳本'}


def save(folder, d, now):
    ev = d['events']
    json.dump(d, open(os.path.join(folder, '進度.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rows = ['# 進度（程式記的，不要手改）', '', f'時間是這台電腦或雲端工作區的時鐘（{zone(now)}），跟你的時間不同時看「開始後」。', '',
            '| 時間 | 開始後 | 動作 | 內容 |', '|---|---|---|---|']
    begun = {}
    for e in ev:
        note = ''
        if e['do'] == 'start': begun[e['what']] = e['t']
        if e['do'] == 'done' and e['what'] in REAL_WORK and e['t'] - begun.get(e['what'], 0) < 3: note = '（補記，這一步的時間不準）'
        rows.append(f"| {stamp(e['t'])} | {(e['t'] - ev[0]['t']) / 60:.0f} 分 | {NAME[e['do']]} | {e['what'].replace('|', '／')}{note} |")
    s, w = spent(ev, now)
    rows += ['', f'到目前花了 {s/60:.0f} 分鐘，另外等使用者 {w/60:.0f} 分鐘。']
    open(os.path.join(folder, '進度.md'), 'w', encoding='utf-8').write('\n'.join(rows) + '\n')


def spent(ev, until):
    """從第一筆到現在，扣掉等使用者的時間（秒）。"""
    if not ev: return 0, 0
    wait, since = 0, None
    for e in ev:
        if e['do'] == 'ask' and since is None: since = e['t']
        elif e['do'] != 'ask' and since is not None: wait += e['t'] - since; since = None
    if since is not None: wait += until - since
    return until - ev[0]['t'] - wait, wait


def show_files(folder):
    """開場與請角色發言前，自動找到使用者的設定，印出每個角色該讀哪一份。AI 會查錯資料夾，或找到設定後忘了重查"""
    here = os.path.abspath(folder)
    spots = [here]
    for _ in range(4): spots.append(os.path.dirname(spots[-1]))
    home = os.path.expanduser('~')
    for s in dict.fromkeys(spots + [os.getcwd()]):
        if s in ('/', home): continue
        if any(os.path.exists(os.path.join(s, x)) for x in ('我的設定.md', '我的團隊.md')):
            r = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'my_files.py'), s], capture_output=True, text=True)
            print(f'使用者的設定在 {s}。開 agent 時照下面讀：\n' + (r.stdout or r.stderr).strip()); return
    print('附近找不到 我的設定.md、我的團隊.md。使用者有設定過的話，先找到再對那個資料夾跑 my_files.py，不要直接用內建')


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def ready(folder, d, step):
    """開始這一步之前要先做完的事；舊版開的議題（沒有 ver）不擋"""
    if not d.get('ver'): return []
    if step in ('受理', '第一輪', '討論') and not d.get('host'):
        return ['還沒讀主持人的設定—先跑 brief.py <議題資料夾> --host，照印出來的主持']
    return load('brief').check(folder, d) if step in ('第一輪', '討論') else []


ROUNDS = {'small': 4, 'full': 6}  # 圍桌最多幾輪；再談下去多半是在加東西


def remind(folder, d, step, what):
    """每一輪都把範圍再印一次：談得越久，越容易忘記一開始要解決什麼"""
    if not d.get('ver'): return
    n = int((re.search(r'第\s*(\d+)\s*輪', what) or [0, 0])[1])
    if step not in ('討論', '收尾', '寫文件') and not n: return
    text, _ = load('brief').scope(folder)
    print(f'這次的範圍（只談、只寫這些；其他的記進 範圍外清單.md）：\n{text}')
    most = ROUNDS.get(d['level'], 9)
    if n > most: print(f'已經第 {n} 輪，這種規模最多 {most} 輪：不要再開新題目。還沒有結論的，投票，或寫成「AI 討論的方案（待真人決策）」，然後收尾')


def main():
    if len(sys.argv) < 3 or not os.path.isdir(sys.argv[1]): bad(__doc__)
    folder, do, rest = place(sys.argv[1]), sys.argv[2], sys.argv[3:]
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, '進度.json')
    d = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {'level': None, 'events': []}
    ev, now = d['events'], time.time()
    if do == 'init':
        lv = rest[1] if len(rest) == 2 and rest[0] == '--level' else ''
        if lv not in LEVELS: bad('init 要帶 --level fast、small 或 full')
        if not ev:
            try: d['ver'] = load('my_files').version()
            except (OSError, ValueError, KeyError): d['ver'] = '?'
        d['level'] = lv; ev.append({'t': now, 'do': 'init', 'what': lv})
    elif not d['level']:
        bad('還沒 init')
    steps = LEVELS[d['level']]; keys = [k for k, _ in steps]
    if do in ('start', 'done'):
        if not rest or rest[0] not in keys: bad('步驟只能是：' + '、'.join(keys))
        if do == 'done' and not any(e['do'] == 'start' and e['what'] == rest[0] for e in ev): bad(f'「{rest[0]}」還沒 start')
        todo = ready(folder, d, rest[0]) if do == 'start' else []
        if todo:
            print(f'還不能開始「{rest[0]}」，先做完這些再 start 一次：\n' + '\n'.join('  ✗ ' + x for x in todo)); sys.exit(1)
        ev.append({'t': now, 'do': do, 'what': rest[0]})
        if do == 'done' and rest[0] == '第一關' and d.get('ver'):
            d['scope'] = load('brief').scope(folder)[0]
            if not d['scope']: print('受理卡沒有「這次的範圍」，先寫好再完成這一步'); sys.exit(1)
    elif do in ('say', 'ask'):
        if not rest: bad(f'{do} 後面要寫內容')
        ev.append({'t': now, 'do': do, 'what': rest[0]})
    elif do == 'answered':
        ev.append({'t': now, 'do': do, 'what': ''})
    elif do not in ('init', 'show'):
        bad(__doc__)
    if do != 'show':
        save(folder, d, now)
        print('已記錄（背景用，不用告訴使用者）')
        if do == 'init' or (do == 'start' and rest[0] in ('第一輪', '討論')): show_files(folder)
        if do in ('start', 'say'): remind(folder, d, rest[0] if do == 'start' else '', rest[0])
        if do == 'init':
            print('受理判斷之前，先跑 brief.py <議題資料夾> --host 讀主持人的設定')
            if glob.glob(os.path.join(os.path.dirname(os.path.abspath(folder)), '過程_*')):
                print('這個議題以前討論過（過程_…）。角色名單、候選做法、成敗關鍵都要重新挑，不能直接沿用上次的；上次「之後再決定」的事，這次要有具體建議。'
                      '使用者沒有說要延續這一個，就不要用這個資料夾，另開新的議題資料夾，舊的不動')
        if do == 'done' and rest[0] in SAVE_AFTER:
            print('議題資料夾如果不在使用者連結的資料夾裡（雲端工作區的暫存位置），現在就把整個資料夾存過去，不要等到最後；已經在裡面就不用')
        return
    started = [e['what'] for e in ev if e['do'] == 'start' and e['what'] in keys]
    s, _ = spent(ev, now)
    if ev and now - ev[-1]['t'] > 1800:
        print(f"這個議題上次動到是 {stamp(ev[-1]['t'])}。使用者明說「繼續」「接著上次」，或指名這個資料夾，才接著做；他只是把需求講了一次，就是新的討論："
              '在場就問他要另開還是接續，不在場就另開新的議題資料夾，這裡的檔案都不要改')
    if not started:
        print(f'共 {len(steps)} 步：' + ' → '.join(n for _, n in steps)); return
    i = keys.index(started[-1])
    line = f'【第 {i+1} 步／共 {len(steps)} 步】{steps[i][1]}'
    last = ev[-1]
    if last['do'] == 'say': line += f"：{last['what']}"
    if last['do'] == 'ask': line += f"：等你回答「{last['what']}」"
    if last['do'] == 'done': line += '：完成'
    nxt = steps[i+1][1] if i + 1 < len(steps) else '結束'
    print(f'{line}｜下一步：{nxt}｜已花 {s/60:.0f} 分鐘')


if __name__ == '__main__':
    main()
