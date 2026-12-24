/* PRD_v2 split-view engine：不依賴任何特定 prototype。
   資料來自 <script id="prd-data" type="application/json">：{cfg, items:[{id, anchors:[{name,path,steps,target}]}]}
   右欄可以是一個分頁（單純 PRD）或多個分頁（例如 PRD／規格共用同一份左欄 prototype 與 anchors，
   分頁間用 .doc-tab-panel[data-tab] 切換；所有 anchors 共用同一份索引，不分分頁。
   左右欄另外各自有獨立的縮放控制（.zoomctl，見下方「縮放」區塊），跟拖曳分隔線是兩回事、並存不衝突。 */
(function () {
  var DATA = JSON.parse(document.getElementById('prd-data').textContent);
  var CFG = DATA.cfg || {};
  var LABEL_SEL = CFG.labelSelector || 'label, .field-label';
  var CONT_SEL = CFG.containerSelector || '.form-field, .form-group, .field, fieldset, tr';
  var IGNORE_SEL = CFG.ignore || '.tooltip-container, .tooltip, .help-icon';
  var pane = document.getElementById('proto-pane');

  /* 使用者直接點擊左欄 prototype（不是透過右欄定位）觸發彈窗時，
     左欄可能已經捲動到別處；fixed 彈窗轉成 absolute 後會跟著捲走，
     導致彈窗跑到看不到的地方。偵測彈窗變成可見就把左欄捲回頂端，
     goTo() 自己的 scrollInto 之後還會再精準捲一次，不會互相打架。
     沒有 --prototype（純文件模式）時 pane 是 null，這整塊跟下面的反向定位都要跳過。 */
  if (pane) (function () {
    var POPUP_SEL = CFG.popup || '.popup-container, [role="dialog"], [class*="modal"]';
    function visible(el) { var cs = getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden'; }
    new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) {
        var el = muts[i].target;
        if (el.nodeType === 1 && el.matches && el.matches(POPUP_SEL) && visible(el)) { pane.scrollTop = 0; return; }
      }
    }).observe(pane, { attributes: true, attributeFilter: ['style', 'class', 'hidden'], subtree: true });
  })();

  function norm(s) { return (s || '').replace(/\s+/g, ''); }
  function labelText(l) {
    var c = l.cloneNode(true);
    c.querySelectorAll(IGNORE_SEL).forEach(function (x) { x.remove(); });
    return norm(c.textContent);
  }
  function rootOf(within) { if (!pane) return null; return within ? (pane.querySelector(within) || null) : pane; }

  /* ---- 找目標元素：CSS selector，或「標籤文字」 ---- */
  function resolveTarget(t) {
    if (!t) return null;
    if (typeof t === 'string') return pane ? pane.querySelector(t) : null;
    var root = rootOf(t.within); if (!root) return null;
    if (t.selector) return root.querySelector(t.selector);
    var want = norm(t.label), ls = root.querySelectorAll(LABEL_SEL);
    for (var i = 0; i < ls.length; i++) {
      if (labelText(ls[i]) === want) return ls[i].closest(t.container || CONT_SEL) || ls[i];
    }
    return null;
  }

  /* ---- 步驟：讓畫面進入該狀態（換頁、切頁籤、切條件） ---- */
  function choose(step) {
    var root = rootOf(step.within); if (!root) return;
    var holder = resolveTarget({ label: step.label, within: step.within, container: step.container }); if (!holder) return;
    var want = norm(step.option), i, inp;
    var radios = holder.querySelectorAll('input[type=radio]');
    for (i = 0; i < radios.length; i++) {
      var rl = radios[i].closest('label') || radios[i].parentNode;
      if (norm(rl.textContent).indexOf(want) === 0) { if (!radios[i].checked) radios[i].click(); return; }
    }
    var cbs = holder.querySelectorAll('input[type=checkbox]');
    for (i = 0; i < cbs.length; i++) {
      var cl = cbs[i].closest('label') || cbs[i].parentNode;
      if (norm(cl.textContent) === want) { if (!cbs[i].checked) cbs[i].click(); return; }
    }
    var opts = holder.querySelectorAll('option, [role=option], .option-item');
    for (i = 0; i < opts.length; i++) {
      if (norm(opts[i].textContent).indexOf(want) === 0) {
        if (opts[i].tagName === 'OPTION') { opts[i].parentNode.value = opts[i].value; opts[i].parentNode.dispatchEvent(new Event('change', { bubbles: true })); }
        else opts[i].click();
        return;
      }
    }
  }
  function runSteps(steps) {
    (steps || []).forEach(function (s) {
      try {
        if (s.js) (new Function(s.js))();
        else if (s.click) { var el = pane.querySelector(s.click); if (el) el.click(); }
        else if (s.choose) choose(s.choose);
      } catch (err) { if (window.console) console.warn('PRD_v2 step failed', s, err); }
    });
  }

  /* ---- 捲動與標記（左欄，跟分頁無關，全域共用一份） ---- */
  function scroller(el) {
    var p = el.parentElement;
    while (p && p !== pane.parentNode) {
      var cs = getComputedStyle(p);
      if (/(auto|scroll)/.test(cs.overflowY) && p.scrollHeight > p.clientHeight + 1) return p;
      p = p.parentElement;
    }
    return pane;
  }
  function scrollInto(el) {
    var c = scroller(el), cr = c.getBoundingClientRect(), er = el.getBoundingClientRect();
    c.scrollTo({ top: c.scrollTop + (er.top - cr.top) - cr.height / 3, behavior: 'smooth' });
  }
  var curEl = null;
  function mark(el, tag) {
    if (curEl) { curEl.classList.remove('prd-cur'); curEl.removeAttribute('data-prd'); }
    curEl = el; if (!el) return;
    void el.offsetWidth;
    el.classList.add('prd-cur'); el.setAttribute('data-prd', tag || '');
  }
  function goTo(anchor, tag) {
    runSteps(anchor.steps);
    var el = resolveTarget(anchor.target);
    var locText = document.getElementById('loc-text');
    if (locText) locText.textContent = anchor.path || anchor.name || '';
    setTimeout(function () { if (el) { scrollInto(el); mark(el, tag); } else mark(null); }, 60);
    return !!el;
  }

  /* ---- 左右連動開關：開啟（預設）時點右邊文件會帶動左邊畫面跳到對應位置，點左邊畫面也會讓右邊跳到說明；
     關閉後兩邊各看各的，點到哪裡都不互相帶動（右邊的展開收合、篩選、搜尋照常）。
     例外：右邊「在左邊畫面查看」按鈕是使用者明確要求看畫面，關閉連動時仍會跳一次，不會變成點了沒反應。
     按鈕（#btn-link-toggle）在右欄頂部，沒有 --prototype（純文件模式）時不存在。選擇記在 localStorage。 ---- */
  var linked = true, linkBtn = document.getElementById('btn-link-toggle'), LINK_KEY = 'prdv2-link-off';
  function setLinked(on, silent) {
    linked = on;
    if (!linkBtn) return;
    linkBtn.textContent = on ? '⇄ 左右連動：開' : '⇄ 左右連動：關';
    linkBtn.classList.toggle('off', !on);
    linkBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
    linkBtn.title = on ? '點右邊文件，左邊畫面會跟著跳；點左邊畫面，右邊也會跟著跳。按一下關閉' : '目前左右不互相帶動。按一下重新開啟連動';
    if (!silent) { try { localStorage.setItem(LINK_KEY, on ? '0' : '1'); } catch (err) {} }
  }
  if (linkBtn) {
    linkBtn.addEventListener('click', function () { setLinked(!linked); });
    setLinked(true, true);
    try { if (localStorage.getItem(LINK_KEY) === '1') setLinked(false, true); } catch (err) {}
  }

  /* ---- 隱藏／顯示左欄 prototype：筆電等小螢幕並排會擠到文件閱讀，讓使用者自己選。
     按鈕（#btn-proto-toggle）在右欄頂部，左欄收起後仍然看得到；沒有 --prototype（純文件模式）時按鈕不存在，整段不作用。
     收起期間點文件項目照樣會讓 prototype 走到對應狀態（只是看不到），重新打開時補捲到目前標記的位置；
     點「在左邊畫面查看」按鈕是明確要看畫面，會自動把左欄打開。選擇記在 localStorage（讀寫失敗就當沒記）。 ---- */
  var protoToggle = document.getElementById('btn-proto-toggle');
  var PROTO_KEY = 'prdv2-proto-hidden';
  function setProtoHidden(hidden, silent) {
    if (!pane || !protoToggle) return;
    var root = document.getElementById('app-split');
    if (root.classList.contains('proto-hidden') === hidden) return;
    if (hidden && root.classList.contains('prd-hidden') && typeof setPrdHidden === 'function') setPrdHidden(false, silent);
    root.classList.toggle('proto-hidden', hidden);
    protoToggle.textContent = hidden ? '◧ 顯示 prototype' : '◧ 隱藏 prototype';
    protoToggle.setAttribute('aria-expanded', hidden ? 'false' : 'true');
    protoToggle.title = hidden ? '打開左邊的 prototype 畫面' : '收起左邊的 prototype 畫面，讓文件用整個視窗寬度';
    if (!silent) { try { localStorage.setItem(PROTO_KEY, hidden ? '1' : '0'); } catch (err) {} }
    if (!hidden && curEl) setTimeout(function () { if (curEl) scrollInto(curEl); }, 60);
  }
  if (protoToggle) {
    protoToggle.addEventListener('click', function () { setProtoHidden(!document.getElementById('app-split').classList.contains('proto-hidden')); });
    try { if (localStorage.getItem(PROTO_KEY) === '1') setProtoHidden(true, true); } catch (err) {}
  }

  /* ---- 隱藏／顯示右欄 PRD：想專心操作 prototype 時，讓畫面用整個視窗寬度。
     按鈕（#btn-prd-toggle）在左欄頂部「還原畫面」旁，右欄收起後仍然看得到；和「隱藏 prototype」互斥，不會兩欄同時收起。
     點文件項目的效果（切畫面）照常，收起期間點左邊畫面不會跳文件（看不到）；重新打開時右欄維持原本的捲動位置。
     選擇記在 localStorage（讀寫失敗就當沒記）。 ---- */
  var prdToggle = document.getElementById('btn-prd-toggle');
  var PRD_KEY = 'prdv2-prd-hidden';
  function setPrdHidden(hidden, silent) {
    if (!prdToggle) return;
    var root = document.getElementById('app-split');
    if (root.classList.contains('prd-hidden') === hidden) return;
    if (hidden && root.classList.contains('proto-hidden')) setProtoHidden(false, silent);
    root.classList.toggle('prd-hidden', hidden);
    prdToggle.textContent = hidden ? '◨ 顯示 PRD' : '◨ 隱藏 PRD';
    prdToggle.setAttribute('aria-expanded', hidden ? 'false' : 'true');
    prdToggle.title = hidden ? '打開右邊的 PRD 文件' : '收起右邊的 PRD 文件，讓畫面用整個視窗寬度';
    if (!silent) { try { localStorage.setItem(PRD_KEY, hidden ? '1' : '0'); } catch (err) {} }
  }
  if (prdToggle) {
    prdToggle.addEventListener('click', function () { setPrdHidden(!document.getElementById('app-split').classList.contains('prd-hidden')); });
    try { if (localStorage.getItem(PRD_KEY) === '1' && !document.getElementById('app-split').classList.contains('proto-hidden')) setPrdHidden(true, true); } catch (err) {}
  }

  /* ---- 隱藏／顯示「原型控制列」：prototype 最上方那條黃色情境切換列（見 prototype-writer Step 1.5）常佔掉不少高度，
     小螢幕上讓使用者整條收起來，要切情境時再叫出來。引擎本身不知道每支 prototype 的控制列叫什麼，
     所以用慣例找：class 為 proto-ctl／proto-ctl-bar，或標了 data-proto-ctl 屬性的元素（也可用 prd.json 的 meta.ctlBar 指定 CSS selector）。
     找不到就不加按鈕；按鈕出現在左欄頂部。prototype 自己若另有「收起控制列」（只收下半部）也並存，互不影響。
     收起／展開後發一次 resize，讓 prototype 重新量高度（例如彈窗高度要扣掉控制列）。 ---- */
  var ctlBar = pane && pane.querySelector(CFG.ctlBar || '.proto-ctl, .proto-ctl-bar, [data-proto-ctl]');
  if (ctlBar) {
    var CTL_KEY = 'prdv2-ctl-hidden', ctlBtn = document.createElement('button');
    ctlBtn.type = 'button'; ctlBtn.id = 'btn-ctl-toggle';
    var headEl = document.querySelector('#pane-left .pane-head'), zc = headEl && headEl.querySelector('.zoomctl');
    if (headEl) headEl.insertBefore(ctlBtn, zc || null);
    var setCtlHidden = function (hidden, silent) {
      ctlBar.classList.toggle('prd-ctl-hidden', hidden);
      ctlBtn.textContent = hidden ? '▾ 顯示控制列' : '▴ 隱藏控制列';
      ctlBtn.setAttribute('aria-expanded', hidden ? 'false' : 'true');
      ctlBtn.title = hidden ? '把 prototype 最上方的情境切換列叫出來' : '收起 prototype 最上方的情境切換列，讓畫面多一點空間';
      if (!silent) { try { localStorage.setItem(CTL_KEY, hidden ? '1' : '0'); } catch (err) {} }
      window.dispatchEvent(new Event('resize'));
    };
    ctlBtn.addEventListener('click', function () { setCtlHidden(!ctlBar.classList.contains('prd-ctl-hidden')); });
    setCtlHidden(false, true);
    try { if (localStorage.getItem(CTL_KEY) === '1') setCtlHidden(true, true); } catch (err) {}
  }

  /* ---- 大標題收合：每個 .prd-sec 可獨立收合／展開，只留標題列，避免版面一次全攤開太長。
     導覽類操作（目錄、分組統計表跳轉、點清單、反向定位）一律只負責展開，不會自動收合使用者已經展開的節。 ---- */
  function toggleSection(sec, forceCollapsed) {
    var collapsed = typeof forceCollapsed === 'boolean' ? forceCollapsed : !sec.classList.contains('collapsed');
    sec.classList.toggle('collapsed', collapsed);
    var h2 = sec.querySelector(':scope > h2'); if (h2) h2.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
  }
  function expandAncestor(el) {
    var sec = el && el.closest && el.closest('.prd-sec.collapsed');
    if (sec) toggleSection(sec, false);
  }

  /* ---- 索引：所有分頁共用同一份 anchors 索引，用 item id 查 ---- */
  var ITEMS = {}; (DATA.items || []).forEach(function (it) { ITEMS[it.id] = it; });
  function anchorOf(itemId, idx) { var it = ITEMS[itemId]; return it && it.anchors && it.anchors[idx || 0]; }
  function groupAnchor(g) { var ga = g.getAttribute('data-ganchor'); if (!ga) return null; var p = ga.split(':'); return anchorOf(p[0], +p[1]); }

  /* ---- 分頁（Tab）切換：沒有 .doc-tabs（只有一個分頁）時這段什麼都不做 ---- */
  var panelEls = [].slice.call(document.querySelectorAll('.doc-tab-panel'));
  var tabsBar = document.querySelector('.doc-tabs');
  var PANEL = {}; // tabKey -> {el, body, setActive, scrollRight, syncToc}
  function showTab(key) {
    panelEls.forEach(function (p) { p.hidden = p.getAttribute('data-tab') !== key; });
    if (tabsBar) [].slice.call(tabsBar.querySelectorAll('button')).forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-tab') === key); });
    var info = PANEL[key]; if (info && info.syncToc) info.syncToc();
  }
  if (tabsBar) {
    [].slice.call(tabsBar.querySelectorAll('button')).forEach(function (b) {
      b.addEventListener('click', function () { showTab(b.getAttribute('data-tab')); });
    });
  }

  /* ---- 每個分頁各自的互動：篩選／搜尋／目錄／點清單跳左欄 ---- */
  function initPanel(panel) {
    var key = panel.getAttribute('data-tab');
    var body = panel.querySelector('.prd-body');
    var entries = [].slice.call(panel.querySelectorAll('.prd-entry'));
    var activeEntry = null;
    function setActive(en) { if (activeEntry) activeEntry.classList.remove('active'); activeEntry = en; if (en) en.classList.add('active'); }
    function scrollRight(el) { if (!body) return; var br = body.getBoundingClientRect(), er = el.getBoundingClientRect(); body.scrollTo({ top: body.scrollTop + (er.top - br.top) - 64, behavior: 'smooth' }); }

    panel.addEventListener('click', function (e) {
      var secH2 = e.target.closest('.prd-sec > h2');
      if (secH2 && panel.contains(secH2)) { toggleSection(secH2.parentElement); return; }
      var allBtn = e.target.closest('[data-allsec]');
      if (allBtn) {
        var act = allBtn.getAttribute('data-allsec');
        [].slice.call(panel.querySelectorAll('.prd-sec')).forEach(function (s) { toggleSection(s, act === 'collapse'); });
        return;
      }
      var row = e.target.closest('tr[data-goto]');
      if (row) { var g = panel.querySelector('#' + CSS.escape(row.getAttribute('data-goto'))); if (g) { expandAncestor(g); scrollRight(g); var a = groupAnchor(g); if (a && linked) goTo(a); } return; }
      var btn = e.target.closest('.locbtn[data-a]'), head = e.target.closest('.e-head, .g-head');
      var en = e.target.closest('.prd-entry');
      if (btn) { setProtoHidden(false); expandAncestor(en || btn); var p = btn.getAttribute('data-a').split(':'); var an = anchorOf(p[0], p[1] === undefined ? 0 : +p[1]); if (an) { setActive(en); goTo(an, en ? en.querySelector('.seq').textContent : ''); } return; }
      if (head && head.classList.contains('g-head')) { expandAncestor(head.parentNode); var ga = groupAnchor(head.parentNode); if (ga && linked) goTo(ga); return; }
      if (head && en) { expandAncestor(en); var a0 = anchorOf(en.getAttribute('data-id'), 0); setActive(en); if (a0 && linked) goTo(a0, en.querySelector('.seq').textContent); }
    });
    panel.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
      var secH2 = e.target.closest && e.target.closest('.prd-sec > h2');
      if (!secH2 || !panel.contains(secH2)) return;
      e.preventDefault(); toggleSection(secH2.parentElement);
    });

    var fl = panel.querySelector('.filters');
    var curF = 'all';
    function applyFilter() {
      var se = panel.querySelector('.prd-search');
      var q = ((se && se.value) || '').trim().toLowerCase(), shown = 0;
      entries.forEach(function (en) {
        var ok = (curF === 'all' || (en.getAttribute('data-tags') || '').split('|').indexOf(curF) >= 0) && (!q || en.textContent.toLowerCase().indexOf(q) >= 0);
        en.hidden = !ok; if (ok) shown++;
      });
      panel.querySelectorAll('.prd-group').forEach(function (g) { g.hidden = !g.querySelector('.prd-entry:not([hidden])'); });
      panel.querySelectorAll('.empty').forEach(function (em) { em.hidden = shown > 0; });
    }
    if (fl) fl.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; curF = b.getAttribute('data-f'); fl.querySelectorAll('button').forEach(function (x) { x.classList.toggle('on', x === b); }); applyFilter(); });
    var se = panel.querySelector('.prd-search'); if (se) se.addEventListener('input', applyFilter);

    var toc = panel.querySelector('.toc');
    var syncToc = null;
    if (toc) {
      [].slice.call(panel.querySelectorAll('.prd-sec')).forEach(function (s) {
        var h2 = s.querySelector('h2'); if (!h2) return;
        var a = document.createElement('a'); a.textContent = h2.textContent; a.setAttribute('data-t', s.id);
        a.onclick = function () { expandAncestor(s); scrollRight(s); }; toc.appendChild(a);
      });
      syncToc = function () {
        if (!body) return;
        var secs = [].slice.call(panel.querySelectorAll('.prd-sec')); if (!secs.length) return;
        var cur = secs[0], br = body.getBoundingClientRect();
        secs.forEach(function (s) { if (s.getBoundingClientRect().top - br.top < 120) cur = s; });
        toc.querySelectorAll('a').forEach(function (a) { a.classList.toggle('on', a.getAttribute('data-t') === cur.id); });
        var on = toc.querySelector('a.on'); if (on) on.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      };
      if (body) body.addEventListener('scroll', function () { clearTimeout(body._t); body._t = setTimeout(syncToc, 60); });
      syncToc();
    }

    PANEL[key] = { el: panel, body: body, setActive: setActive, scrollRight: scrollRight, syncToc: syncToc };
  }
  panelEls.forEach(initPanel);

  /* 一開始只顯示第一個分頁（其餘分頁在 HTML 就已經是 hidden，這裡只確保按鈕狀態同步） */
  if (tabsBar && panelEls.length) showTab(panelEls[0].getAttribute('data-tab'));

  /* ---- 反向：點左邊畫面，右邊跳到說明（只處理真實點擊，程式觸發的 click 不算）
     找到的項目可能屬於目前沒顯示的分頁，這時先切過去再定位。 ---- */
  var hintT = null;
  function hint(msg) { var h = document.getElementById('prd-hint'); h.textContent = msg; h.hidden = false; clearTimeout(hintT); hintT = setTimeout(function () { h.hidden = true; }, 2600); }
  if (pane) pane.addEventListener('click', function (e) {
    if (!e.isTrusted || !linked) return;
    var hit = null;
    (DATA.items || []).forEach(function (it) {
      (it.anchors || []).forEach(function (a, i) {
        if (hit) return;
        var el = resolveTarget(a.target);
        if (el && el.offsetParent !== null && el.contains(e.target)) hit = { it: it, a: a, i: i, el: el };
      });
    });
    if (!hit) return;
    var en = document.getElementById('e-' + hit.it.id);
    document.getElementById('loc-text').textContent = hit.a.path || hit.a.name || '';
    mark(hit.el, en ? en.querySelector('.seq').textContent : '');
    if (en) {
      var ownerPanel = en.closest('.doc-tab-panel');
      var key = ownerPanel && ownerPanel.getAttribute('data-tab');
      var info = key && PANEL[key];
      if (info && ownerPanel.hidden) showTab(key);
      en.hidden = false; var g = en.closest('.prd-group'); if (g) g.hidden = false;
      expandAncestor(en);
      if (info) { info.setActive(en); info.scrollRight(en); }
    }
  }, true);

  /* ---- 縮放：左右欄各自獨立，跟上面拖曳分隔線（調整左右各分到多少寬度）是兩回事、並存不衝突。
     左欄（prototype）範圍較寬，可以縮小看全貌；右欄（文件）不可縮小於 100%，避免文字看不清。 ---- */
  var ZOOM_RANGE = { proto: [0.5, 1.5], prd: [1, 1.3] };
  var ZOOM_STEP = 0.1;
  var ZOOM = { proto: 1, prd: 1 };
  var appSplit = document.getElementById('app-split');
  function clampZoom(v, kind) { var r = ZOOM_RANGE[kind]; return Math.min(r[1], Math.max(r[0], v)); }
  function applyZoom(kind) {
    appSplit.style.setProperty('--' + (kind === 'proto' ? 'pzoom' : 'rzoom'), ZOOM[kind]);
    var r = ZOOM_RANGE[kind];
    [].slice.call(document.querySelectorAll('.zoomctl[data-zoom="' + kind + '"]')).forEach(function (z) {
      z.querySelector('.zval').textContent = Math.round(ZOOM[kind] * 100) + '%';
      z.querySelector('[data-z="-"]').disabled = ZOOM[kind] <= r[0] + 1e-9;
      z.querySelector('[data-z="+"]').disabled = ZOOM[kind] >= r[1] - 1e-9;
    });
  }
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('.zoomctl [data-z]'); if (!btn) return;
    var kind = btn.closest('.zoomctl').getAttribute('data-zoom'), op = btn.getAttribute('data-z');
    ZOOM[kind] = op === 'reset' ? 1 : clampZoom(+(ZOOM[kind] + (op === '+' ? ZOOM_STEP : -ZOOM_STEP)).toFixed(2), kind);
    applyZoom(kind);
  });
  applyZoom('proto'); applyZoom('prd');

  /* 沒有 --prototype（純文件模式）時沒有左欄，btn-reset／splitter 都不存在，整段跳過 */
  var btnReset = document.getElementById('btn-reset');
  if (btnReset) btnReset.onclick = function () { location.reload(); };
  var sp = document.getElementById('splitter'), pl = document.getElementById('pane-left'), dragging = false;
  if (sp) {
    sp.addEventListener('pointerdown', function (e) { dragging = true; sp.classList.add('drag'); sp.setPointerCapture(e.pointerId); });
    sp.addEventListener('pointermove', function (e) { if (!dragging) return; var w = document.getElementById('app-split').getBoundingClientRect(); var x = Math.max(420, Math.min(w.width - 360, e.clientX - w.left)); pl.style.setProperty('--lw', x + 'px'); });
    sp.addEventListener('pointerup', function () { dragging = false; sp.classList.remove('drag'); });
  }

  /* ---- 自我檢查：逐一走訪所有定位點，回報找不到或看不見的 ---- */
  window.__prdVerify = async function () {
    setProtoHidden(false, true); /* 左欄收起時元素量不到，檢查前先打開 */
    var bad = [], total = 0;
    for (var i = 0; i < (DATA.items || []).length; i++) {
      var it = DATA.items[i];
      for (var j = 0; j < (it.anchors || []).length; j++) {
        total++;
        goTo(it.anchors[j], '');
        await new Promise(function (r) { setTimeout(r, 90); });
        var c = document.querySelector('.prd-cur');
        var vis = !!(c && c.offsetParent !== null && c.getBoundingClientRect().height > 0);
        if (!vis) bad.push(it.id + ' / ' + (it.anchors[j].name || j));
      }
    }
    return { total: total, notFoundOrHidden: bad };
  };
  window.__prdGoTo = function (itemId, idx) { var a = anchorOf(itemId, idx || 0); return a ? goTo(a, '') : false; };

  /* 起始位置 */
  if (CFG.start) { var st = anchorOf(CFG.start, 0); if (st) goTo(st, ''); }
})();
