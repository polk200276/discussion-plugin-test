# PRD Artifact 版型（僅 🔵 Size M/L 使用）

Size M/L 的 PRD 不輸出純 markdown，而是呼叫 **Artifact 工具**產出下面這個 HTML 版型：深色系文件頁面、頂部 breadcrumb + 標題 + metadata、下方 4 個 tab（PRD 需求文件 / 規格文件 / WBS + AC / QC 驗收測試）。目前 prd-writer 只負責產出「PRD 需求文件」這個 tab 的內容，其餘 3 個 tab 先放「尚未產出」佔位狀態，方便之後在**同一份 artifact**裡補齊。

## 使用方式

1. 依 `prd-templates.md` 的 Size M/L「依功能分章」規則收集好素材（和 `PRD_v2` 共用同一套 PRD 寫法）。
2. 把下方 HTML 骨架複製出來，將 `{{...}}` 佔位符換成實際內容：
   - `{{TITLE}}` / `{{SUBTITLE}}`：需求名稱與一句話說明
   - `{{SYSTEM}}` / `{{TEAM}}` / `{{SIZE}}` / `{{TIMELINE}}`：metadata 四欄
   - `{{SECTION_PURPOSE}}`、`{{SECTION_STORY}}`、`{{SECTION_OVERVIEW}}`、`{{SECTION_OUT}}`、`{{FEATURE_LIST}}`、`{{FEATURE_BLOCKS}}`、`{{SECTION_AC}}`：對應 `prd-templates.md` 的章節（見下方章節對照）。**這次需求沒涉及的章節，整個 `<section class="doc-section">` 區塊直接刪掉，不要留著寫「無」或「不適用」當佔位**（見 SKILL.md「核心原則」的「只寫需求涉及的內容」）。
3. 呼叫 `Artifact` 工具發布，`favicon` 建議用 `📋`。**第一次**發布不要帶 `url`；**之後在同一次需求的後續調整**（使用者要求改內容、或補齊規格文件／WBS+AC／QC 驗收測試 tab）都要帶上同一個 `url` 參數 republish，不要另建新 artifact。
4. 補齊「規格文件」「WBS + AC」「QC 驗收測試」內容時，只替換對應 `data-panel` 區塊裡的內容，把 `empty-state` 區塊換成實際內容，其餘 tab 不動；換成實際內容時比照 PRD tab 的結構，在該 panel 最上方也加一組「全部展開／全部收合」（`<div class="section-toggle-all">`，markup 跟 PRD tab 那組一樣，不用額外寫 JS，已經是共用邏輯），每個 `.doc-section` 底下的內容若需要再分小節，依下方「章節收合與小標題層級」的規則處理。

## 章節收合與小標題層級（所有 tab 共用，不用額外設定）

- 每個 `.doc-section` 的 `.section-num` 標題列本身可以點擊收合／展開（只留標題列），預設全部展開；每個 panel 最上方的「全部展開／全部收合」只影響同一個 panel 裡的章節，不會互相影響其他 tab。這是版型內建的 CSS／JS 行為，寫內容時不用做任何事就會生效。
- `.section-body` 裡的內容如果需要再分小節：同一層、彼此並列的小標題用 `<h3>`；從屬於某個 `<h3>` 底下的子項目（例如一個分類底下逐一列出的項目）要降一層用 `<h4>`，不要把「分類標籤」跟「它底下的項目」都寫成同一層的 `<h3>`——視覺上兩個同層級標題疊在一起會像兩個並排、互不相干的小節，看不出從屬關係。`h3`／`h4` 的字級、顏色、裝飾是依序遞減設計的（`h3` 中等＋左側色條、`h4` 最小灰字），寫之前先判斷兩個小標題是並列還是從屬，不要圖方便全部用同一層。

## 章節對照（依功能分章）

| 章節 | 對應 `prd-templates.md` | 佔位符 |
|---|---|---|
| 目的 | 目的（含預期效益小節） | `{{SECTION_PURPOSE}}` |
| User Story | User Story | `{{SECTION_STORY}}` |
| 功能說明 | 功能說明（整體流程、其他入口差異表、功能總覽） | `{{SECTION_OVERVIEW}}` |
| 不在本次範圍 | 不在本次範圍 | `{{SECTION_OUT}}` |
| 功能需求 | 功能需求（每個功能：現況與改動、流程圖、規格） | `{{FEATURE_LIST}}`、`{{FEATURE_BLOCKS}}` |
| 允收準則（選用） | 允收準則 | `{{SECTION_AC}}` |

「功能需求」裡每個功能寫成一組 `<h3>功能名稱</h3>`，底下 `<h4>現況與改動</h4>`、`<h4>流程圖</h4>`、`<h4>規格</h4>`；沒有 prototype，所以不寫「規格與 prototype 互動」。使用角色、痛點與案例、期望做法、使用者流程、業務規則限制分別寫進目的、User Story、功能說明、各功能的規格，不單獨成章。

## HTML 骨架

```html
<style>
  .prd-doc {
    --bg: #f5f6f8;
    --bg-card: #ffffff;
    --text: #1a2027;
    --text-dim: #5b6570;
    --text-faint: #8b95a1;
    --border: #e2e6ea;
    --accent: #0f9d68;
    --accent-soft: #d9f2e6;
    max-width: 880px;
    margin: 0 auto;
    padding: 48px 24px 80px;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, "Segoe UI", "PingFang TC", "Noto Sans TC", sans-serif;
    line-height: 1.7;
  }
  @media (prefers-color-scheme: dark) {
    .prd-doc {
      --bg: #10151d;
      --bg-card: #161d27;
      --text: #eef1f4;
      --text-dim: #9aa4af;
      --text-faint: #626c77;
      --border: #232c36;
      --accent: #34d399;
      --accent-soft: #143a2c;
    }
  }
  :root[data-theme="dark"] .prd-doc {
    --bg: #10151d; --bg-card: #161d27; --text: #eef1f4; --text-dim: #9aa4af;
    --text-faint: #626c77; --border: #232c36; --accent: #34d399; --accent-soft: #143a2c;
  }
  :root[data-theme="light"] .prd-doc {
    --bg: #f5f6f8; --bg-card: #ffffff; --text: #1a2027; --text-dim: #5b6570;
    --text-faint: #8b95a1; --border: #e2e6ea; --accent: #0f9d68; --accent-soft: #d9f2e6;
  }
  .prd-doc .breadcrumb { display:flex; align-items:center; gap:8px; font-size:13px; color:var(--text-faint); margin-bottom:20px; flex-wrap:wrap; }
  .prd-doc .breadcrumb .dot { color:var(--accent); }
  .prd-doc .breadcrumb .crumb.active { color:var(--text-dim); }
  .prd-doc .doc-title { font-size:30px; font-weight:600; margin:0 0 12px; letter-spacing:.01em; }
  .prd-doc .doc-subtitle { font-size:15px; color:var(--text-dim); margin:0 0 24px; max-width:70ch; }
  .prd-doc .divider { height:1px; background:var(--border); margin:24px 0; }
  .prd-doc .meta-grid { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; }
  .prd-doc .meta-label { font-size:12px; color:var(--text-faint); margin-bottom:6px; }
  .prd-doc .meta-value { font-size:15px; color:var(--text); display:flex; align-items:center; gap:6px; }
  .prd-doc .size-dot { width:8px; height:8px; border-radius:50%; background:#4a90e2; display:inline-block; }
  .prd-doc .tabs { display:flex; gap:4px; border:1px solid var(--border); border-radius:10px; padding:4px; margin-bottom:32px; overflow-x:auto; }
  .prd-doc .tab { flex:1; white-space:nowrap; background:transparent; border:none; padding:10px 14px; font-size:14px; color:var(--text-faint); cursor:pointer; border-radius:8px; font-family:inherit; border-bottom:2px solid transparent; }
  .prd-doc .tab.active { color:var(--accent); border-bottom:2px solid var(--accent); font-weight:600; }
  .prd-doc .panel.hidden { display:none; }
  .prd-doc .doc-section { margin-bottom:32px; }
  /* 章節標題可點擊收合／展開，只留標題列；箭頭用 border trick 畫實心三角形，字型符號在某些字體下太小太細 */
  .prd-doc .section-num { font-size:12px; letter-spacing:.08em; color:var(--text-faint); text-transform:uppercase; margin-bottom:10px; cursor:pointer; user-select:none; display:flex; align-items:center; gap:8px; }
  .prd-doc .section-num::before { content:""; display:inline-block; flex:0 0 auto; width:0; height:0; border-style:solid; border-width:6px 4px 0 4px; border-color:var(--text-faint) transparent transparent transparent; transition:transform .15s,border-color .15s; }
  .prd-doc .section-num:hover::before { border-top-color:var(--accent); }
  .prd-doc .doc-section.collapsed .section-num { margin-bottom:0; }
  .prd-doc .doc-section.collapsed .section-num::before { transform:rotate(-90deg); }
  .prd-doc .doc-section.collapsed .section-body { display:none; }
  .prd-doc .section-toggle-all { display:flex; align-items:center; gap:8px; margin:-12px 0 20px; font-size:12px; }
  .prd-doc .section-toggle-all button { border:none; background:none; color:var(--accent); cursor:pointer; font-size:12px; padding:0; font-family:inherit; }
  .prd-doc .section-toggle-all button:hover { text-decoration:underline; }
  .prd-doc .section-toggle-all .sep { color:var(--border); }
  .prd-doc .section-body { font-size:15px; color:var(--text); }
  .prd-doc .section-body table { width:100%; border-collapse:collapse; margin-top:8px; font-size:14px; }
  .prd-doc .section-body th, .prd-doc .section-body td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--border); }
  /* 章節內容需要再分小節時：並列的小標題用 h3（左側色條），從屬於某個 h3 底下的子項目用 h4（灰字、字級最小）；
     用 >h3/>h4 限定成 section-body 的直接子層級，才不會跟 .role-flow h4（情境名稱，另一種用途）衝到 */
  .prd-doc .section-body>h3 { font-size:15px; font-weight:700; color:var(--text); border-left:3px solid var(--accent); padding-left:10px; margin:18px 0 6px; }
  .prd-doc .section-body>h4 { font-size:13px; font-weight:700; color:var(--text-faint); letter-spacing:.02em; margin:12px 0 4px; }
  .prd-doc .role-flow { background:var(--bg-card); border:1px solid var(--border); border-radius:10px; padding:16px 18px; margin-top:12px; }
  .prd-doc .role-flow h4 { margin:0 0 8px; font-size:14px; color:var(--accent); }
  .prd-doc .role-flow ol { margin:0; padding-left:20px; }
  .prd-doc .empty-state { text-align:center; padding:80px 20px; color:var(--text-faint); }
  .prd-doc .empty-state .icon { font-size:28px; display:block; margin-bottom:12px; }
  @media (max-width:600px) {
    .prd-doc .meta-grid { grid-template-columns:repeat(2,1fr); }
  }
</style>

<div class="prd-doc">
  <div class="breadcrumb">
    <span class="dot">◆</span>
    <span class="crumb active">產品需求文件・PRD</span>
    <span>+</span>
    <span class="crumb">規格文件</span>
    <span>+</span>
    <span class="crumb">QC 驗收</span>
  </div>

  <h1 class="doc-title">{{TITLE}}</h1>
  <p class="doc-subtitle">{{SUBTITLE}}</p>

  <div class="divider"></div>

  <div class="meta-grid">
    <div>
      <div class="meta-label">系統</div>
      <div class="meta-value">{{SYSTEM}}</div>
    </div>
    <div>
      <div class="meta-label">負責團隊</div>
      <div class="meta-value">{{TEAM}}</div>
    </div>
    <div>
      <div class="meta-label">量級</div>
      <div class="meta-value"><span class="size-dot"></span>{{SIZE}}</div>
    </div>
    <div>
      <div class="meta-label">時程</div>
      <div class="meta-value">{{TIMELINE}}</div>
    </div>
  </div>

  <div class="divider"></div>

  <div class="tabs" role="tablist">
    <button class="tab active" data-tab="prd">PRD 需求文件</button>
    <button class="tab" data-tab="spec">規格文件</button>
    <button class="tab" data-tab="wbs">WBS + AC</button>
    <button class="tab" data-tab="qc">QC 驗收測試</button>
  </div>

  <div class="panel" data-panel="prd">
    <div class="section-toggle-all"><button type="button" data-allsec="expand">全部展開</button><span class="sep">｜</span><button type="button" data-allsec="collapse">全部收合</button></div>
    <section class="doc-section">
      <div class="section-num">目的</div>
      <div class="section-body">{{SECTION_PURPOSE}}</div>
    </section>
    <section class="doc-section">
      <div class="section-num">User Story</div>
      <div class="section-body">{{SECTION_STORY}}</div>
    </section>
    <section class="doc-section">
      <div class="section-num">功能說明</div>
      <div class="section-body">{{SECTION_OVERVIEW}}</div>
    </section>
    <section class="doc-section">
      <div class="section-num">不在本次範圍</div>
      <div class="section-body">{{SECTION_OUT}}</div>
    </section>
    <section class="doc-section">
      <div class="section-num">功能需求</div>
      <div class="section-body">
        {{FEATURE_LIST}}
        <!-- 每個功能一組，範例：
        <h3>{{FEATURE_NAME}}</h3>
        <h4>現況與改動</h4>{{FEATURE_CHANGE_TABLE}}
        <h4>流程圖</h4>{{FEATURE_FLOW}}
        <h4>規格</h4>{{FEATURE_SPEC}}
        -->
        {{FEATURE_BLOCKS}}
      </div>
    </section>
    <section class="doc-section">
      <div class="section-num">允收準則</div>
      <div class="section-body">{{SECTION_AC}}</div>
    </section>
  </div>

  <div class="panel hidden" data-panel="spec">
    <div class="empty-state">
      <span class="icon">📄</span>
      尚未產出<br>此文件將在規格確認階段補齊，目前僅有 PRD 需求文件。
    </div>
  </div>

  <div class="panel hidden" data-panel="wbs">
    <div class="empty-state">
      <span class="icon">🗂️</span>
      尚未產出<br>WBS 與允收準則拆解將在排程階段補齊。
    </div>
  </div>

  <div class="panel hidden" data-panel="qc">
    <div class="empty-state">
      <span class="icon">✅</span>
      尚未產出<br>QC 驗收測試案例將在開發完成後補齊。
    </div>
  </div>
</div>

<script>
(function () {
  var root = document.currentScript.previousElementSibling;
  var tabs = root.querySelectorAll('.tab');
  var panels = root.querySelectorAll('.panel');
  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      tabs.forEach(function (t) { t.classList.remove('active'); });
      panels.forEach(function (p) { p.classList.add('hidden'); });
      tab.classList.add('active');
      var target = root.querySelector('.panel[data-panel="' + tab.dataset.tab + '"]');
      if (target) target.classList.remove('hidden');
    });
  });
  /* 章節收合：預設全部展開，點 .section-num 可單獨收合／展開，每個分頁各自的「全部展開／全部收合」只影響同一個 panel */
  root.querySelectorAll('.section-num').forEach(function (num) {
    num.addEventListener('click', function () { num.closest('.doc-section').classList.toggle('collapsed'); });
  });
  root.querySelectorAll('[data-allsec]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var collapse = btn.dataset.allsec === 'collapse';
      var panel = btn.closest('.panel');
      (panel || root).querySelectorAll('.doc-section').forEach(function (s) { s.classList.toggle('collapsed', collapse); });
    });
  });
})();
</script>
```

## 之後補齊其他 tab 時

- 使用者提供規格文件／WBS+AC／QC 驗收測試內容時，找到對應 `data-panel` 的 `.empty-state`，換成實際內容（表格、清單皆可，維持與 PRD tab 一致的 `.doc-section` / `.section-num` 排版）。
- 一律用 `Artifact` 工具的 `url` 參數 republish 回同一份文件，不要另建新 artifact，避免使用者手上的連結失效。
