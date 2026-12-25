# 方案圓桌

**把需求交給你的團隊，討論出合適的解決方案。**

你丟一個需求，AI 扮演的客戶、客服、工程師等角色會各自表態、互相討論，最後給你一個解決方案，再整理成文件。這是 Claude 的外掛，可以在 Claude 桌面版（Cowork）和 Claude Code 使用。

> 目前是測試版，內容和名稱都可能改。

作者：[polk200276](https://github.com/polk200276)

[安裝](#安裝) ・ [開始第一個需求](#開始第一個需求) ・ [看結果](#看結果) ・ [調整你的團隊](#調整你的團隊) ・ [更新](#更新) ・ [回饋](#回饋)

## 什麼時候適合用

- 有一個需求，還沒想清楚要怎麼做
- 有兩三種做法，不知道選哪個、會影響到誰
- 想在找真人開會之前，先有一份可以討論的方案

角色都是 AI 模擬的，沒有問過真人，不能當成任何人或部門的同意。重要的決定，請再跟真人確認。

## 安裝

需要能使用 Cowork 或 Claude Code 的付費方案。免費帳號只能一般聊天，沒辦法把文件存進你的資料夾。

**Claude 桌面版（Cowork）**

1. 打開「自訂（Customize）」→ Plugins → 新增市集，貼上 `polk200276/discussion-plugin-test`。
2. 打開「自動同步」，按「同步」。
3. 安裝「方案圓桌」。

以前用上傳檔案的方式裝過的話，請先移除舊的再安裝。

**Claude Code**

依序輸入：

```
/plugin marketplace add polk200276/discussion-plugin-test
/plugin install discussion-desktop-test@discussion-test
```

## 開始第一個需求

1. 選一個資料夾給 Claude 使用，討論結果和你的設定都會存在這裡。之後用同一個資料夾，設定才會留著。
2. 輸入指令，後面接你的需求，用平常講話的方式寫就好：

   ```
   /discussion-desktop-test:discussion 客人常打電話來問訂單到哪了，想讓他們自己查得到
   ```

3. 第一次使用時，會問你要先設定團隊和公司背景，還是直接開始。兩種都可以，設定之後也能改。
4. 開始討論前，會請你確認這次的範圍、參加的角色和幾種可能的做法。討論只會在這個範圍內進行，其他想到的事會另外記下來。
5. 討論完，會請你決定剩下的幾件事，每一件都附建議。

**不想中途被問**，就在需求後面加一句「我不在，你們自己討論」。回來時只會問你最重要的 1～3 件事。

討論會使用你自己的 Claude 用量。題目越大，花的時間和用量越多，第一次建議先拿小一點的需求試。

貼需求之前，請先拿掉姓名和客戶資料。

## 看結果

每個需求會有自己的資料夾。先打開 **`先看這份.md`**，裡面有：

- 建議的解決方案
- 最可能讓這件事白做的關鍵，以及團隊建議怎麼處理
- 還要你決定的事

需要交給工程師的需求文件（PRD）也在同一層，開頭會寫是「草稿」還是「定稿」，草稿請先不要交出去。小題目可能不會另外寫 PRD。`過程` 資料夾裡是完整的討論紀錄，平常不用看。

## 調整你的團隊

內建的角色有客戶（小白、一般、資深）、客服、工程師、產品設計師、行銷、業務、財務、法遵／隱私和高階主管。每場討論由一位 PM 主持。

| 想做什麼 | 輸入 |
|---|---|
| 看、改、加或拿掉角色 | `/discussion-desktop-test:team` |
| 改團隊、公司背景或文件存放位置 | `/discussion-desktop-test:start` |

例如覺得客服不像你們的客服，輸入 `team` 那個指令後直接說：「我們的客服會先問這件事一個月有幾通電話。」

## 其他可以單獨用的功能

| 想做什麼 | 輸入 |
|---|---|
| 先跟提出需求的人問清楚，再開始討論（會在你的電腦開一個網頁給對方填，建議用 Claude Code） | `/discussion-desktop-test:interview` |
| 文件已經寫好，請各角色看過並給意見 | `/discussion-desktop-test:role-review` |
| 寫需求文件（PRD） | `/discussion-desktop-test:prd-writer` |
| 做出可以點的畫面原型 | `/discussion-desktop-test:prototype-writer` |
| 寫規格 | `/discussion-desktop-test:spec-writer` |
| 拆工作項目和驗收條件 | `/discussion-desktop-test:wbs-ac-writer` |
| 寫測試案例 | `/discussion-desktop-test:qc-testcase-writer` |
| 整理成工單 | `/discussion-desktop-test:ticket-writer` |

## 更新

- **桌面版**：打開「自動同步」後會自己檢查新版，但可能要等一段時間。想馬上更新，就到市集按「檢查更新」，再到外掛頁面按「更新」。
- **Claude Code**：輸入 `/plugin` → Marketplaces → `discussion-test` → 打開 auto-update。

每個版本改了什麼、要下載安裝檔或退回舊版，見 [Releases](https://github.com/polk200276/discussion-plugin-test/releases)。退回舊版：先移除目前的外掛，再上傳那一版的 `.plugin` 檔；用檔案安裝的不會自動更新。

**更新不會蓋掉你的設定。** 你改過的角色和公司背景存在你自己的資料夾，會以你的為準；沒改過的角色和討論流程會跟著新版走。想用原本的角色，說「這場用內建的客服」就好。

## 你的資料

外掛不會把你的需求、設定或討論結果傳給作者。內容會由 Claude 處理，並存在你選的資料夾，有三個例外：

- 需求訪談（`interview`）的聊天紀錄，會先存在你電腦的 `~/.requirement-intake/`。
- 畫面原型可能會發布成你 Claude 帳號裡的頁面。
- 你請它開工單時，會寫進你指定的工單系統。

作者只看得到 GitHub 提供的下載和瀏覽總數，看不到是誰。

## 回饋

遇到問題、覺得哪裡難用，或有想要的功能，都歡迎告訴我：

**[填寫回饋](https://github.com/polk200276/discussion-plugin-test/issues/new?template=feedback.yml)**（需要 GitHub 帳號）

回饋是公開的，請不要貼公司的需求內容、姓名或客戶資料。

## 授權

著作權 © 2026 [polk200276](https://github.com/polk200276)，保留所有權利。

- **可以**：免費使用（包含工作上使用）、為自己的團隊調整角色、自由使用產出的文件。
- **不可以**：改名當成自己的作品、拿掉作者、重新散布，或拿去販售。

完整內容見[使用條款](LICENSE.md)。

`eli5` 和 `ooda` 這兩個功能不是原創，是參考他人的公開工具與概念做的。詳見[來源說明](SOURCES.md)。

<details>
<summary>維護者：發新版</summary>

1. 改 `plugins/discussion-desktop-test/` 的內容。
2. 改 `plugin.json` 和外掛 README 標題的版號。**沒改版號，使用者收不到。**
3. 在 `CHANGELOG.md` 寫這版改了什麼。
4. 跑本機的發版程式：檢查、存檔並標記版本，確認後才推送。

已發布的版本標記不移動、不刪除。

</details>
