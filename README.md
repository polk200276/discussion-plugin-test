# 方案圓桌（測試版市集）

把需求交給你的團隊，討論出合適的解決方案。

還在測試，內容和名稱都可能改。這個 repo 公開只是為了方便安裝與自動更新；還沒有定授權，未經同意請不要複製、修改或轉發。

## 安裝一次，之後自動更新

**桌面版（Cowork）**
1. 先移除之前用上傳檔案裝的同名外掛。
2. 自訂（Customize）→ Plugins → 新增市集，貼上 `polk200276/discussion-plugin-test`。
3. 打開「自動同步」，按「同步」。
4. 安裝「方案圓桌」（代號 `discussion-desktop-test`）。

**Claude Code**
1. `/plugin marketplace add polk200276/discussion-plugin-test`
2. `/plugin install discussion-desktop-test@discussion-test`
3. `/plugin` → Marketplaces → `discussion-test` → 打開 auto-update。

## 發新版
1. 改 `plugins/discussion-desktop-test/` 的內容。
2. 改 `plugins/discussion-desktop-test/.claude-plugin/plugin.json` 的版號。**沒改版號，使用者收不到。**
3. `claude plugin validate .` 通過後推上 `main`。
