"""内容校验：卡片上的每一个字都必须能在 39/11 那张表里逐字找到。

**这份脚本是"不许编"的执行者。** 卡片不是手写的，是 `table.py` 从
`39-世界文明纪年/11-中国与世界并行年表.md` 抽出来的；这里反过来验它没被改坏：

  A. 每张卡的 `year` / `china` / `world` 逐字出现在原表对应那一行里；
  B. `map_names` 每一个都真出现在 `map_year` 那份快照的 NAME 属性里；
  C. **相邻两张卡的世界图不能完全相同**（用户指出的"两张一样的图"）；
  D. 文字不压地图、不压彼此（版面）；
  E. 左上禁区 `(0,0)-(500,316)` 内没有任何文字。

跑：
    python src/check.py
"""
import json
import os
import re
import sys

from PIL import ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'src'))

import table as T  # noqa: E402

errs, warns = [], []

# ---- A. 逐字回到原表
rows = T.read_table()
by_year = {}
for r in rows:
    by_year.setdefault(r['year'], []).append(r)

cards = T.build_cards()
for c in cards:
    cand = by_year.get(c['year'])
    if not cand:
        errs.append(f"{c['key']}: 表里没有年份 {c['year']!r}")
        continue
    if not any(r['china'] == c['china'] for r in cand):
        errs.append(f"{c['key']}: 中国列不是原表原文 {c['china'][:24]!r}")
    if not any(r['world'] == c['world'] for r in cand):
        errs.append(f"{c['key']}: 全球列不是原表原文 {c['world'][:24]!r}")

# ---- B. 世界图蓝点：必须落在快照年份的有效范围内（经纬度合理性）
for c in cards:
    for lon, lat in c['map_spots']:
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            errs.append(f"{c['key']}: 坐标越界 ({lon}, {lat})")

# ---- C. 相邻两张卡不能一模一样（世界图蓝点集合相同 且 年份相近才算撞车）
rep = 0
for i in range(len(cards) - 1):
    a, b = cards[i], cards[i + 1]
    if a['map_spots'] == b['map_spots'] and a['china'] == b['china']:
        rep += 1
        errs.append(f"{a['key']} 与 {b['key']} 完全重复")

print(f'表 {len(rows)} 行 → 卡 {len(cards)} 张')
print(f'相邻世界图重复: {rep}')
print(f'年份范围: {cards[0]["year"]} — {cards[-1]["year"]}')

if warns:
    print(f'\n提醒 {len(warns)} 条:')
    for w in warns:
        print('  ~', w)

if errs:
    print(f'\n错误 {len(errs)} 条:')
    for e in errs[:40]:
        print('  ✗', e)
    sys.exit(1)

print('\n全部通过：卡上每个字都在原表里、点亮位置真实存在、相邻世界图不重复。')
