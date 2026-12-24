#!/usr/bin/env python3
"""prototype 設計自動檢查（只讀檔，不修改）。

用法：python3 -I check_design.py <prototype.html>
只查文字比對抓得到的硬性規則；其餘照 references/design-check.md 人工逐項看。
原型控制列（class 以 proto- 開頭）與 :root 的變數宣告不檢查。
有「必須修正」時結束碼為 1。
"""
import re
import sys

if len(sys.argv) != 2:
    sys.exit(__doc__)
src = open(sys.argv[1], encoding="utf-8").read()
errors, warns = [], []

css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", src, re.S))
js = "\n".join(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", src, re.S))
css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
html = re.sub(r"<style.*?</style>|<script.*?</script>|<!--.*?-->", "", src, flags=re.S)
COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\([^)]*\)|\bhsla?\([^)]*\)")
NEUTRAL = ("#fff", "#ffffff", "#000", "#000000")
levels = {}

# 只看最內層規則（@media 等外層會被略過）
for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
    sel = " ".join(sel.split())
    if sel.startswith("@") or ":root" in sel or "proto-" in sel:
        continue
    for c in COLOR.findall(body):
        (warns if c.startswith("rgba") or c.lower() in NEUTRAL else errors).append(
            f"色碼寫死：{sel} 用了 {c}，改用 :root 的變數")
    if re.search(r"font-size:\s*[\d.]+px", body):
        warns.append(f"字級寫死：{sel}，改用字級變數")
    for z in re.findall(r"z-index:\s*(\d+)", body):
        low = sel.lower()
        kind = ("載入" if re.search(r"loading|spinner", low) else "通知" if "toast" in low
                else "彈窗" if re.search(r"popup|modal|dialog|overlay", low)
                else "下拉" if re.search(r"dropdown|menu|options", low) else None)
        if kind:
            levels.setdefault(kind, []).append(int(z))

ORDER = ["彈窗", "下拉", "通知", "載入"]
seen = [k for k in ORDER if k in levels]
for low, high in zip(seen, seen[1:]):
    if max(levels[low]) >= min(levels[high]):
        warns.append(f"層級順序：{high}（{min(levels[high])}）應該高於{low}（{max(levels[low])}）")

page = re.sub(r'<[^>]*class="[^"]*proto-[^>]*>', "", html)
for m in re.findall(r'style="([^"]*)"', page + js):
    for c in COLOR.findall(m):
        errors.append(f"色碼寫死（行內樣式）：{c}")

text = html + js
for w in ("系統錯誤", "發生例外", "操作失敗", "請聯絡管理員"):
    if w in text:
        errors.append(f"看不懂的錯誤文字：「{w}」，改寫成發生什麼事＋可以怎麼做")
if re.search(r">\s*(確定|OK)\s*</button>", text):
    warns.append("按鈕文字「確定／OK」不夠明確，用「確認」或具體動詞")
if re.search(r"(?<![\w.])(?:window\.)?(?:alert|confirm)\(", js):
    errors.append("用了瀏覽器原生 alert／confirm，改用畫面內的通知或彈窗")
if re.search(r"<\w+[^>]*\shidden[\s>=]", html) and not re.search(r"\[hidden\]\s*\{[^}]*display:\s*none\s*!important", css):
    errors.append("缺少 [hidden]{display:none!important}，彈窗可能全部同時顯示")
for u in re.findall(r'<(?:script|link|img)[^>]*(?:src|href)="(https?://[^"]+)"', src):
    errors.append(f"用了外部資源：{u}，發布後可能載不到，改成內嵌")

for title, items in (("必須修正", errors), ("請人工確認", warns)):
    items = list(dict.fromkeys(items))
    print(f"{title}：{len(items)} 項")
    for i in items:
        print("  -", i)
sys.exit(1 if errors else 0)
