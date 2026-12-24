# prd.json 格式規格

`scripts/build_split_view.py` 讀這個檔案產生右欄 PRD 與定位資料。範例見 `examples/sample.prd.json`（搭配的畫面是 `examples/sample-prototype.html`）。

這份格式同時也是 `--spec` 選填參數吃的格式（見下方「與規格文件（Spec）合併成分頁」）；一份 JSON 檔可以單獨當 PRD 用，也可以當規格文件用，差別只在內容怎麼寫，不是另一種 schema。

```jsonc
{
  "meta": {
    "title": "畫面右上角的文件標題",
    "kicker": "標題上方的小字，例如 PRD · 欄位調整",
    "pageTitle": "瀏覽器分頁／Artifact 名稱（2–4 個字的名詞，不要附說明）",
    "howto": "（選填，html）「怎麼看這份文件」的說明；省略則用預設句",
    "legend": "（選填，html）圖例；省略則依 tags 自動產生",
    "filterTags": ["新增", "僅調整", "不變"],   // 篩選按鈕與統計用；只有「逐欄位比對現況 vs. 調整後」這種文件才需要，且要明確列出（省略會自動取所有出現過的 tags，容易把個別註解用的罕見 tag 誤升格成篩選列——見 SKILL.md「要不要用新增／僅調整／不變」）
    "tagColors": {"新增": "green", "待確認": "red"}, // green/amber/gray/red/blue/purple，省略則依預設
    "labelSelector": "label.field-label",       // 「標籤文字定位」要掃的元素，預設 "label, .field-label"
    "containerSelector": ".form-field",         // 找到標籤後，往上取哪個容器當作整個欄位，預設 ".form-field, .form-group, .field, fieldset, tr"
    "ignore": ".tooltip",                       // 比對標籤文字時要先排除的子元素（例如「？」提示）
    "popup": ".my-dialog",                      // （選填）彈窗的 CSS selector；省略時找 .popup-container、[role="dialog"]、class 含 modal 的元素
    "start": "f1",                              // （選填）開啟時先定位到哪個項目
    "ctlBar": ".my-ctl"                         // （選填）原型控制列的 CSS selector；省略時找 .proto-ctl、.proto-ctl-bar、[data-proto-ctl]，找到才出現「隱藏控制列」按鈕
  },
  "sections": [ /* 依序出現在右欄，三種型態見下 */ ]
}
```

## sections 的型態

| 型態 | 寫法 | 用途 |
|---|---|---|
| 純文字章節 | `{"id","title","html"}` | 功能說明、角色、痛點、效益、允收準則等；`html` 是 `<p>`、`<ul>`、`<table class="tbl">` |
| 互動清單 | `{"id","title","note?","groups":[{"id","title","items":[…]}]}` | 逐項對應畫面位置的清單，是這個 skill 的核心 |
| 分組統計表 | `{"id","title","type":"group-summary","of":"<互動清單的 section id>"}` | 依組別列出各 tag 的數量；點一列可跳到該組 |
| 待確認 | `{"id","title","note?","pending":[{"title","text","anchor?":"itemId:索引"}]}` | 尚未拍板的項目，獨立成一節，不混進互動清單 |

可用的文字樣式 class：`note`（灰字）、`todo`（黃底，用來標【待補】）、`ul.check`（勾選框清單，給允收準則）、`table.tbl`。

**章節內的次標題層級**：每個 section 的 `title` 自動轉成 `<h2>`（大標題，可收合，不用自己寫）；`html` 裡要再分小節時，依序用 `<h3>`（次標題，例如依角色或情境分組）、`<h4>`（第三層，更細的子項，例如同一情境底下再拆的小段落）。三層字級/顏色/裝飾遞減（h2 最大最搶眼、h3 中等加左側色條、h4 最小灰字），疊在一起時一眼就看得出誰是誰的子項，不用自己調樣式。沒有這麼多層就不用硬湊，大多數章節只需要 h3 甚至完全不需要次標題。

## item（互動清單裡的一筆）

```jsonc
{
  "id": "f3",               // 唯一，也是 anchors 的參照 key
  "no": 3,                  // （選填）畫面上顯示的 #編號，預設用 id；建議沿用來源表的序號
  "title": "統一編號",
  "tags": ["僅調整"],        // 第一個 tag 之後的也會顯示；篩選用
  "meta": "建立訂單／發票類型＝公司 才顯示",   // 標題列右側的小字（時機、必填、條件）
  "fields": [                // 依序顯示的「名稱 / 內容」；第三個元素 "tip" 會套上灰底
    ["輸入方式", "自由文字"],
    ["調整說明", "…"],
    ["畫面提示文字", "…", "tip"]
  ],
  "anchors": [ /* 這一筆在 prototype 的位置，可 0 到多個 */ ]
}
```

**欄位內容放 HTML（逐欄規格表）**：`fields` 的第三個元素寫 `"html"` 時，內容當 HTML 直接放、不跳脫，名稱與內容各佔滿整列，適合放「欄位｜怎麼顯示｜說明／資料來源｜原型」這種表格。表格裡可以放 `<button type="button" class="locbtn" data-a="項目id:序號">看畫面</button>`，點了會跳到這一筆 `anchors` 的第幾個定位點（序號從 0 起算）。

```jsonc
"fields": [
  ["欄位規格", "<table><tr><th>欄位</th><th>原型</th></tr><tr><td>到期日</td><td><button type=\"button\" class=\"locbtn\" data-a=\"f3:0\">看畫面</button></td></tr></table>", "html"]
],
"anchors": [
  {"path": "列表 ▸ 到期日欄", "target": "[data-col=expire]", "inline": true}   // inline：按鈕已經放在表格裡，卡片底部不再列一次
]
```

## anchor（定位點）

```jsonc
{
  "name": "建立訂單（先切到公司發票）",             // 卡片下方按鈕上的字
  "path": "建立訂單 ▸ 發票資訊 ▸ 統一編號",  // 左欄上方「目前位置」顯示的字
  "steps": [ /* 先讓畫面進入這個狀態，依序執行 */ ],
  "target": /* 最後要捲到並標出的元素 */
}
```

### steps（可混用，依序執行）

| step | 說明 |
|---|---|
| `{"js": "navigate('detail')"}` | 在 prototype 的全域環境執行一段 JS；最常用，用來呼叫 prototype 自己的換頁、切頁籤函式 |
| `{"click": "css selector"}` | 點擊左欄內第一個符合的元素（例如側邊選單、Tab 按鈕） |
| `{"choose": {"label":"發票類型","option":"公司","within":"#page-form"}}` | 在某個欄位上選一個選項：單選、複選、下拉皆可；用來顯示「條件才出現」的欄位 |

step 失敗只會在 console 警告，不會中斷後面的步驟。

### target（二選一）

- CSS selector 字串：`"#perm-category-list"`、`".page-subtitle"`
- 標籤文字定位：`{"label":"客戶名稱","within":"#page-form"}`
  - 在 `within` 範圍內找文字完全相符（忽略空白、忽略 `ignore` 指定的子元素）的標籤，再往上取 `containerSelector` 當整個欄位。
  - 同一個標籤文字在不同頁出現時，用 `within` 限定頁面或頁籤。
  - 可用 `"selector"` 取代 `label`：`{"selector":".card:nth-child(2)","within":"#tab-x"}`。

## 反向定位

點左欄畫面時，引擎會逐一解析所有 anchors 的 target，只要點到的元素在某個 target 之內，右欄就跳到那一筆。所以 **target 要盡量指到「整個欄位」而不是裡面的小元素**，反向定位才準。程式觸發的 click（steps 裡的）不會觸發反向定位。

## 自我檢查

載入頁面後在瀏覽器執行 `await window.__prdVerify()`，回傳 `{total, notFoundOrHidden:[…]}`。`notFoundOrHidden` 必須是空陣列。

## 與規格文件（Spec）合併成分頁

`build_split_view.py --spec spec.json` 可以帶第二份這個格式的 JSON，輸出會在右欄最上方多一列「PRD／規格」分頁按鈕，兩個分頁共用同一份左欄 prototype 與同一套 `anchors` 索引（`window.__prdVerify()`／`window.__prdGoTo()` 也是兩份文件合在一起算）。

- 規格文件通常只用得到 `sections` 裡的純文字章節（`{"id","title","html"}`）跟「待確認」（`pending`），對應 `spec-writer` 的「總覽→全域規則→逐功能詳述→備註與待討論事項」；一般不需要 `groups`（互動清單）跟 tags／篩選列，那套是 PRD 在用的。
- 規格要連到畫面位置：**直接借用 `--prd` 那份已經定義好的 item id**，在 `html` 字串裡手寫 `<button type="button" class="locbtn" data-a="ITEM_ID:0">在畫面查看</button>` 即可，不用在 spec.json 裡重新定義 `anchors`。
- 兩份文件的 `sections[].id`／`groups[].id`／`items[].id` 必須全域唯一（跨 `--prd` 和 `--spec` 不可重複），重複時合併索引會以先出現的 `--prd` 為準。
- 分頁按鈕文字預設「PRD／規格」，用 `--tab-labels "PRD,規格文件"` 覆寫（逗號分隔，依序對應 `--prd`、`--spec`）。
- 只給 `--prd`、不給 `--spec` 時，輸出跟沒有這個功能之前完全一樣（不會多出分頁列）。
