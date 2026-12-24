#!/usr/bin/env python3
"""PRD_v2 輔助：快速盤點一份單檔 prototype，方便寫 anchors（steps / target）。

用法：python3 -I inspect_prototype.py proto.html

輸出：
  1. 可能的「換頁／切頁籤」函式（從 onclick 與 function 宣告找）
  2. 有 id 的頁面／頁籤容器（id 含 page、tab、panel、section、view）
  3. 標籤文字清單（label / .field-label），依所在容器分組，方便挑 target.label 與 within
  4. 條件顯示線索（data-dep、hidden、display:none 的區塊）
"""
import re, sys, collections

h = open(sys.argv[1], encoding='utf8').read()

print('== 1. 可能的導覽函式（onclick 出現次數）')
c = collections.Counter(re.findall(r'onclick="\s*([A-Za-z_$][\w$]*)\(', h))
decl = set(re.findall(r'function\s+([A-Za-z_$][\w$]*)\s*\(', h))
for name, n in c.most_common(25):
    print('  %-24s x%-3d %s' % (name, n, '(有宣告)' if name in decl else ''))
nav = [d for d in decl if re.search(r'nav|tab|page|route|goto|switch|show|open', d, re.I)]
print('  宣告名稱像導覽的：', ', '.join(sorted(nav)) or '（沒有）')

print('\n== 2. 頁面／頁籤容器 id')
for m in re.finditer(r'<(\w+)[^>]*\bid="([^"]*(?:page|tab|panel|section|view|screen)[^"]*)"([^>]*)>', h, re.I):
    hidden = ' hidden' if re.search(r'\bhidden\b', m.group(0)) else ''
    print('  <%s id="%s">%s' % (m.group(1), m.group(2), hidden))

print('\n== 3. 標籤文字（label 與 .field-label）')
seen = collections.OrderedDict()
for m in re.finditer(r'<label[^>]*>(.*?)</label>', h, re.S):
    t = re.sub(r'<[^>]+>', '', m.group(1)).strip()
    if t and len(t) < 60:
        seen[t] = seen.get(t, 0) + 1
for t, n in seen.items():
    print('  %s%s' % (t, '  (出現 %d 次，需用 within 區分)' % n if n > 1 else ''))

print('\n== 4. 條件顯示線索')
deps = re.findall(r'data-dep="([^"]+)"', h)
print('  data-dep：', ', '.join(sorted(set(deps))) or '（沒有）')
print('  display:none 區塊數：', len(re.findall(r'display\s*:\s*none', h)), '；hidden 屬性數：', len(re.findall(r'<\w+[^>]*\shidden[\s>]', h)))
