# 需求討論外掛（測試版市集）

只給自己測試用，還沒定授權，請不要轉傳。

## 安裝一次，之後自動更新

**桌面版（Cowork）**
1. 先移除之前用上傳檔案裝的同名外掛。
2. 自訂（Customize）→ Plugins → Add marketplace，貼上 `polk200276/discussion-plugin-test`。
3. 這是私人 repo，畫面會請你連接 GitHub，並讓 Claude 讀取這個 repo。只勾這一個就好。
4. 安裝 `discussion-desktop-test`，再打開這個市集的「Sync automatically」。

**Claude Code**
1. `/plugin marketplace add polk200276/discussion-plugin-test`
2. `/plugin install discussion-desktop-test@discussion-test`
3. `/plugin` → Marketplaces → `discussion-test` → 打開 auto-update。

## 發新版
1. 改 `plugins/discussion-desktop-test/` 的內容。
2. 改 `plugins/discussion-desktop-test/.claude-plugin/plugin.json` 的版號。**沒改版號，使用者收不到。**
3. `claude plugin validate .` 通過後推上 `main`。
