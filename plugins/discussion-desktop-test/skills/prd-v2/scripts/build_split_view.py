#!/usr/bin/env python3
"""PRD_v2：把「單檔 HTML prototype」與一或兩份「prd.json」合成左右分欄的互動網頁。
不需要畫面時 --prototype 可以省略，輸出只有右欄文件（無左欄、無拖曳分隔線、無反向定位）。

用法：
  python3 -I build_split_view.py --prototype proto.html --prd prd.json --out out.html [--no-fix-vh]
  python3 -I build_split_view.py --prototype proto.html --prd prd.json --spec spec.json --out out.html
  python3 -I build_split_view.py --prd prd.json --out out.html   # 沒有 prototype，只出文件

左欄：prototype 原樣嵌入（不改它的內容，只把 100vh/100dvh 換成 100% 讓它能塞進左欄）。省略 --prototype 時沒有左欄。
右欄：由 --prd（必要時再加 --spec）產生的文件，格式見 ../references/prd-json-spec.md。
  只給 --prd 時，右欄就是單一份 PRD（維持原本行為）。
  同時給 --prd 與 --spec 時，右欄最上方會多一列「PRD／規格」分頁按鈕，兩份文件共用同一個左欄
  prototype 與同一份 anchors 索引——規格文件要連到畫面位置，直接在它的 html 內容裡手動加
  `<button type="button" class="locbtn" data-a="ITEM_ID:0">在畫面查看</button>`，
  引用 --prd 裡已經定義好的 item id 即可，不需要另外重複定義 anchors。
  --spec 本身也是同一套 prd.json 格式（meta + sections），兩者的 section/item/group id
  不可重複使用（重複時以先出現的為準）。

左右欄各有一組獨立的縮放（zoom）控制，跟左右寬度的拖曳分隔線是兩回事、同時並存：
拖曳分隔線調整「左右各分到多少畫面寬度」，縮放控制調整「那塊寬度裡的內容要顯示多大」。
左欄（prototype）縮放範圍 50%-150%，可以縮小看全貌；右欄（PRD/規格文字）縮放範圍
100%-130%，不能縮小於 100%，避免文字小到看不清楚。
"""
import argparse, html, json, os, re, sys

esc = html.escape
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')


def read(p):
    with open(p, encoding='utf8') as f:
        return f.read()


def chip(tag, colors):
    return '<span class="chip c-%s">%s</span>' % (colors.get(tag, 'gray'), esc(tag))


def build_pane(doc, has_prototype=True):
    """把一份 prd.json 格式的文件（PRD 或規格皆可）轉成一個分頁的內容，
    回傳 (panel_html, items)；items 供呼叫端合併進共用的 anchors 索引。
    has_prototype=False 時（沒有 --prototype）只影響「怎麼看這份文件」的預設說明文字，
    不提「左邊畫面」；items 本身有沒有 anchors 不受這個參數影響，沒有 anchors 的項目
    本來就不會出現「在左邊畫面查看」按鈕。"""
    meta = doc.get('meta', {})
    colors = {'新增': 'green', '僅調整': 'amber', '不變': 'gray', '待確認': 'red'}
    colors.update(meta.get('tagColors', {}))
    items = [it for s in doc['sections'] for g in s.get('groups', []) for it in g['items']]
    has_list = any('groups' in s for s in doc['sections'])
    tags = meta.get('filterTags')
    if not tags:
        tags = []
        for it in items:
            for t in it.get('tags', []):
                if t not in tags:
                    tags.append(t)
    tcount = {t: sum(1 for it in items if t in it.get('tags', [])) for t in tags}

    def entry(it):
        anchors = it.get('anchors', [])
        no = it.get('no', it['id'])
        # anchor 設 "inline": True 時，按鈕不列在底部，由欄位內容（html）自己放 data-a 按鈕
        btns = ''.join('<button type="button" class="locbtn" data-a="%s:%d">%s</button>' % (esc(it['id'], True), i, esc(a.get('name', '在畫面查看'))) for i, a in enumerate(anchors) if not a.get('inline'))
        # 欄位第三個值為 "html" 時，內容是 HTML（例如欄位規格表），不跳脫，並佔滿整列
        dl = ''.join(('<dt class="full">%s</dt><dd class="html">%s</dd>' % (esc(f[0]), f[1])) if len(f) > 2 and f[2] == 'html' else ('<dt>%s</dt><dd%s>%s</dd>' % (esc(f[0]), ' class="%s"' % esc(f[2]) if len(f) > 2 else '', esc(f[1]))) for f in it.get('fields', []))
        chips = ''.join(chip(t, colors) for t in it.get('tags', []))
        locs = '<div class="locs"><span>在左邊畫面查看</span>%s</div>' % btns if btns else ''
        return ('<article class="prd-entry" id="e-%s" data-id="%s" data-tags="%s"><header class="e-head"><span class="seq">#%s</span><h4>%s</h4>%s<span class="when">%s</span></header><dl>%s</dl>%s</article>') % (
            esc(it['id'], True), esc(it['id'], True), esc('|'.join(it.get('tags', [])), True), esc(str(no)), esc(it['title']), chips, esc(it.get('meta', '')), dl, locs)

    def group(g):
        its = g['items']
        first = next((it for it in its if it.get('anchors')), None)
        ga = ' data-ganchor="%s:0"' % esc(first['id'], True) if first else ''
        if tags:
            cnt = ' · '.join('%s %d' % (t, sum(1 for it in its if t in it.get('tags', []))) for t in tags if any(t in it.get('tags', []) for it in its))
        else:
            cnt = '%d 項' % len(its)
        return '<section class="prd-group" id="g-%s"%s><div class="g-head"><h3>%s</h3><span class="g-count">%s</span></div>%s</section>' % (
            esc(g['id'], True), ga, esc(g['title']), esc(cnt), ''.join(entry(it) for it in its))

    secs = ''
    for s in doc['sections']:
        sid = esc(s['id'], True)
        if s.get('type') == 'group-summary':
            ref = s.get('of')
            groups = [g for x in doc['sections'] if x['id'] == ref for g in x['groups']]
            # 來源清單不是「逐欄位比對現況 vs 調整後」時不會有 tags（見 SKILL.md 第 1 節），
            # 這裡改列「項目數」而不是空欄位，分組統計表才不會變成只剩「區塊」一欄。
            if tags:
                head = ''.join('<th>%s</th>' % esc(t) for t in tags)
                rows = ''.join('<tr data-goto="g-%s"><td>%s</td>%s</tr>' % (esc(g['id'], True), esc(g['title']), ''.join('<td>%d</td>' % sum(1 for it in g['items'] if t in it.get('tags', [])) for t in tags)) for g in groups)
            else:
                head = '<th>項目數</th>'
                rows = ''.join('<tr data-goto="g-%s"><td>%s</td><td>%d</td></tr>' % (esc(g['id'], True), esc(g['title']), len(g['items'])) for g in groups)
            secs += '<section class="prd-sec" id="%s"><h2 role="button" tabindex="0" aria-expanded="true">%s</h2><p>%s</p><table class="tbl clickable"><thead><tr><th>區塊</th>%s</tr></thead><tbody>%s</tbody></table></section>' % (sid, esc(s['title']), esc(s.get('note', '依畫面位置分組，點一列可跳到該組。')), head, rows)
        elif 'groups' in s:
            note = '<p class="note">%s</p>' % esc(s['note']) if s.get('note') else ''
            secs += '<section class="prd-sec" id="%s"><h2 role="button" tabindex="0" aria-expanded="true">%s</h2>%s%s<p class="empty" hidden>沒有符合條件的項目。</p></section>' % (sid, esc(s['title']), note, ''.join(group(g) for g in s['groups']))
        elif 'pending' in s:
            li = ''
            for p in s['pending']:
                b = '<button type="button" class="locbtn" data-a="%s">在畫面查看</button>' % esc(p['anchor'], True) if p.get('anchor') else ''
                li += '<li><b>%s</b><span>%s</span>%s</li>' % (esc(p['title']), esc(p['text']), b)
            note = '<p class="note">%s</p>' % esc(s['note']) if s.get('note') else ''
            secs += '<section class="prd-sec" id="%s"><h2 role="button" tabindex="0" aria-expanded="true">%s</h2>%s<ul class="pending">%s</ul>%s</section>' % (sid, esc(s['title']), note, li, s.get('html', ''))
        else:
            secs += '<section class="prd-sec" id="%s"><h2 role="button" tabindex="0" aria-expanded="true">%s</h2>%s</section>' % (sid, esc(s['title']), s.get('html', ''))

    legend = meta.get('legend')
    if legend is None:
        legend = ''.join(chip(t, colors) for t in tags) if tags else ''
    if has_list:
        default_howto = ('點「清單」裡的任何一筆，左邊畫面會切到對應位置並標出該處；反過來，直接點左邊畫面，右邊會跳到它的說明。螢幕較小、想專心看文件時，按上方「◧ 隱藏 prototype」可以先把左邊的 prototype 收起來，要看時再按一次打開；反過來想專心看畫面，按左邊「◨ 隱藏 PRD」把文件收起來。'
                          if has_prototype else '點「清單」裡的任何一筆可以看欄位細節。')
    else:
        default_howto = ''
    howto = meta.get('howto', default_howto)
    howto_box = '<div class="howto"><b>怎麼看這份文件</b><p>%s</p><p class="legend">%s</p></div>' % (howto, legend) if (howto or legend) else ''

    tools = ''
    if has_list:
        search_html = '<input class="prd-search" type="search" placeholder="搜尋" aria-label="搜尋">'
        if tags:
            # 只有來源清單本身就是「逐欄位比對現況 vs 調整後」時才會有 tags（見 SKILL.md 第 1 節）；
            # 沒有 tags 就不出現「全部／新增／僅調整」這排篩選按鈕，只留搜尋框。
            filters = '<button type="button" class="on" data-f="all">全部 %d</button>' % len(items) + ''.join('<button type="button" data-f="%s">%s %d</button>' % (esc(t, True), esc(t), tcount[t]) for t in tags)
            tools = '<div class="prd-tools"><div class="filters">%s</div>%s</div>' % (filters, search_html)
        else:
            tools = '<div class="prd-tools">%s</div>' % search_html

    # 大標題（.prd-sec > h2）本身就能收合／展開（見 engine.js）；章節數 > 1 時才值得給一組
    # 「全部展開／全部收合」捷徑，只有一節時點那節自己的標題就夠了。
    sec_toggle = ('<div class="sec-toggle-all"><button type="button" data-allsec="expand">全部展開</button>'
                  '<span class="sep">｜</span><button type="button" data-allsec="collapse">全部收合</button></div>') if len(doc['sections']) > 1 else ''

    panel = ('<div class="prd-top"><div class="prd-title"><span class="kicker">%s</span><h1>%s</h1></div>'
             '%s%s<nav class="toc"></nav></div>'
             '<div class="prd-body">%s%s<div class="foot-space"></div></div>') % (
        esc(meta.get('kicker', 'PRD')), esc(meta.get('title', 'PRD')), sec_toggle, tools, howto_box, secs)
    items_out = [{'id': it['id'], 'anchors': it.get('anchors', [])} for it in items]
    return panel, items_out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prototype', help='單檔 HTML prototype；需求不需要畫面時可省略，輸出就只有右欄文件（見 SKILL.md 第 0 節的判斷規則，不要自己決定省略）')
    ap.add_argument('--prd', required=True)
    ap.add_argument('--spec', help='第二份 prd.json 格式的文件（例如規格），併入同一份輸出成「規格」分頁，和 PRD 共用左欄與 anchors')
    ap.add_argument('--tab-labels', default='PRD,規格', help='分頁按鈕文字，逗號分隔，依序對應 --prd, --spec（預設 "PRD,規格"）')
    ap.add_argument('--out', required=True)
    ap.add_argument('--no-fix-vh', action='store_true', help='不要把 100vh/100vw/100dvh 換成 100%%')
    a = ap.parse_args()

    has_prototype = bool(a.prototype)
    proto = read(a.prototype) if has_prototype else ''
    prd = json.loads(read(a.prd))
    if has_prototype and not a.no_fix_vh:
        proto = re.sub(r'100d?v[hw]', '100%', proto)

    docs = [('prd', prd)]
    if a.spec:
        docs.append(('spec', json.loads(read(a.spec))))
    labels = a.tab_labels.split(',')

    seen_ids, all_items, panels_html = set(), [], ''
    for i, (key, doc) in enumerate(docs):
        panel_html, items = build_pane(doc, has_prototype)
        for it in items:
            if it['id'] not in seen_ids:
                all_items.append(it)
                seen_ids.add(it['id'])
        panels_html += '<div class="doc-tab-panel" data-tab="%s"%s>%s</div>' % (esc(key, True), '' if i == 0 else ' hidden', panel_html)

    tabs_html = '<div class="doc-tabs">' + ''.join(
        '<button type="button" class="%s" data-tab="%s">%s</button>' % ('on' if i == 0 else '', esc(key, True), esc(labels[i] if i < len(labels) else key))
        for i, (key, _) in enumerate(docs)
    ) + '</div>' if len(docs) > 1 else '<div class="doc-tabs"></div>'

    rzoom_ctl = ('<div class="zoomctl" data-zoom="prd" aria-label="調整文件縮放">'
                 '<button type="button" class="zbtn" data-z="-" aria-label="縮小文件">－</button>'
                 '<button type="button" class="zval" data-z="reset" title="點擊重設為 100%">100%</button>'
                 '<button type="button" class="zbtn" data-z="+" aria-label="放大文件">＋</button></div>')

    # 「隱藏 prototype／顯示 prototype」開關放在右欄頂部最左邊：左欄收起來之後按鈕還在。純文件模式（沒有 --prototype）不輸出。
    proto_toggle = ('<button type="button" class="proto-toggle" id="btn-proto-toggle" aria-controls="pane-left" aria-expanded="true" '
                    'title="收起左邊的 prototype 畫面，讓文件用整個視窗寬度">◧ 隱藏 prototype</button>') if has_prototype else ''

    # 「左右連動」開關（預設開）：關閉後點右邊不帶動左邊、點左邊也不帶動右邊。純文件模式不輸出。
    link_toggle = ('<button type="button" class="proto-toggle" id="btn-link-toggle" aria-pressed="true" '
                   'title="點右邊文件，左邊畫面會跟著跳；點左邊畫面，右邊也會跟著跳。按一下關閉">⇄ 左右連動：開</button>') if has_prototype else ''

    right = ('<div class="rpane-bar">' + proto_toggle + link_toggle + tabs_html + rzoom_ctl + '</div>'
             + panels_html + '<div class="prd-hint" id="prd-hint" hidden></div>')

    css = read(os.path.join(ASSETS, 'engine.css'))
    js = read(os.path.join(ASSETS, 'engine.js'))

    main_meta = prd.get('meta', {})
    page_title = main_meta.get('pageTitle') or main_meta.get('title', 'PRD')

    if has_prototype:
        # 有些 prototype（例如 Claude Artifact 匯出檔）把 <title> 放在 <body> 開頭而不是 <head> 裡，
        # 所以在切 pre/inner/post 之前，先在整份原始內容裡找並換掉第一個 <title>，不管它在哪；
        # 完全沒有 <title> 的話，記下來之後補插進 <head>。
        had_title = bool(re.search(r'<title>.*?</title>', proto, re.S | re.I))
        if had_title:
            proto = re.sub(r'<title>.*?</title>', '<title>%s</title>' % esc(page_title), proto, count=1, flags=re.S | re.I)

        m1 = re.search(r'<body[^>]*>', proto, re.I)
        m2 = proto.lower().rfind('</body>')
        if m1 and m2 > m1.end():
            pre, inner, post = proto[:m1.end()], proto[m1.end():m2], proto[m2:]
        else:  # 沒有 body：整份當作片段
            pre, inner, post = '<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>%s</title></head><body>' % esc(page_title), proto, '</body></html>'
            had_title = True
        if not had_title:
            pre = re.sub(r'(<head[^>]*>)', r'\1<title>%s</title>' % esc(page_title), pre, count=1, flags=re.I) if re.search(r'<head[^>]*>', pre, re.I) else pre
        pzoom_ctl = ('<div class="zoomctl" data-zoom="proto" aria-label="調整畫面縮放">'
                     '<button type="button" class="zbtn" data-z="-" aria-label="縮小畫面">－</button>'
                     '<button type="button" class="zval" data-z="reset" title="點擊重設為 100%">100%</button>'
                     '<button type="button" class="zbtn" data-z="+" aria-label="放大畫面">＋</button></div>')
        # 「隱藏 PRD／顯示 PRD」開關放在左欄頂部最右邊（還原畫面旁）：右欄收起來之後按鈕還在，和右欄的「隱藏 prototype」對稱。
        left_pane = ('<div id="pane-left"><div class="pane-head"><span class="lbl">畫面（Prototype）</span><span id="loc-text"></span>' + pzoom_ctl + '<button type="button" id="btn-reset">↺ 還原畫面</button><button type="button" id="btn-prd-toggle" aria-controls="pane-right" aria-expanded="true" title="收起右邊的 PRD 文件，讓畫面用整個視窗寬度">◨ 隱藏 PRD</button></div>'
                     '<div id="proto-pane"><div id="proto-zoom">' + inner + '</div></div></div>'
                     '<div id="splitter" role="separator" aria-orientation="vertical" aria-label="調整左右寬度"></div>')
        app_split_class = ''
    else:
        # 沒有 prototype：不嵌左欄、不加分隔線，右欄文件獨立成頁。
        pre = '<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>%s</title></head><body>' % esc(page_title)
        post = '</body></html>'
        left_pane = ''
        app_split_class = ' class="doc-only"'

    body = ('\n<div id="app-split"' + app_split_class + '>' + left_pane
            + '<div id="pane-right">' + right + '</div></div>\n'
            '<style id="prd-css">' + css + '</style>\n'
            '<script id="prd-data" type="application/json">' + json.dumps({'cfg': {k: main_meta[k] for k in ('labelSelector', 'containerSelector', 'ignore', 'popup', 'start', 'ctlBar') if k in main_meta}, 'items': all_items}, ensure_ascii=False).replace('</', '<\\/') + '</script>\n'
            '<script id="prd-js">' + js + '</script>\n')
    with open(a.out, 'w', encoding='utf8') as f:
        f.write(pre + body + post)
    n = len(all_items)
    na = sum(len(i['anchors']) for i in all_items)
    extra = '，%d 個分頁' % len(docs) if len(docs) > 1 else ''
    print('OK: %s（%d 個項目、%d 個定位點%s）' % (a.out, n, na, extra))


if __name__ == '__main__':
    sys.exit(main())
