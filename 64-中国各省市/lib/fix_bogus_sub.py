#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修复:不设区的市 / 省直辖县级单位 造成的「自指」与伪子项。

处理两类:
  ① stats.json 的 sub 里出现与父级同名的条目(石河子市 → 石河子市)—— 删除
  ② data.py 的 COUNTY 里出现「XX 市辖区」「XX省省直辖县级行政区划」—— 删除

这两类来自两个独立原因:
  · 我曾用 <adcode>.json(城市自身轮廓)去补 <adcode>_full.json 的 403,
    于是城市轮廓被当成了「它的下级」;
  · 数据源本身对不设区市/省直辖县级会给出汇总伪行。

本脚本只做减法,不重算统计。
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def is_bogus(name, parent):
    if not name:
        return True
    if name == parent:               # 自指
        return True
    if " " in name:
        return True
    if "市辖区" in name:
        return True
    if "省直辖" in name:
        return True
    return False


def fix_stats(prov, dry=False):
    f = ROOT / prov / "stats.json"
    if not f.exists():
        return 0
    s = json.loads(f.read_text("utf-8"))
    n = 0
    for nm, v in s.items():
        subs = v.get("sub", [])
        keep = [x for x in subs if not is_bogus(x.get("name"), nm)]
        if len(keep) != len(subs):
            n += len(subs) - len(keep)
            v["sub"] = keep
    if n and not dry:
        f.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return n


def fix_data(prov, dry=False):
    f = ROOT / prov / "data.py"
    if not f.exists():
        return 0
    src = f.read_text("utf-8")

    m = re.search(r"^COUNTY = \{(.*?)^\}$", src, re.S | re.M)
    if not m:
        return 0
    block = m.group(1)

    total = 0

    def clean_entry(mm):
        nonlocal total
        city = mm.group(1)
        body = mm.group(2)
        pairs = re.findall(r'"([^"]+)":\s*(\d+),', body)
        kept = [(k, v) for k, v in pairs if not is_bogus(k, city)]
        total += len(pairs) - len(kept)
        if not kept:
            return f'    "{city}": {{}},'
        lines = []
        for i in range(0, len(kept), 3):
            lines.append("        " + " ".join(f'"{k}": {v},' for k, v in kept[i:i + 3]))
        return f'    "{city}": {{\n' + "\n".join(lines) + "\n    },"

    newblock = re.sub(r'    "([^"]+)": \{\n(.*?)\n    \},',
                      lambda mm: clean_entry(mm), block, flags=re.S)
    if total and not dry:
        f.write_text(src[:m.start(1)] + newblock + "\n" + src[m.end(1) + 1:],
                     encoding="utf-8")
    return total


if __name__ == "__main__":
    dry = "--dry" in sys.argv
    provs = [a for a in sys.argv[1:] if not a.startswith("--")] or \
        ["新疆", "湖北", "河南", "甘肃", "广东", "海南"]
    for p in provs:
        a = fix_stats(p, dry)
        b = fix_data(p, dry)
        print(f"{p}: stats 删除 {a} 条自指 / data 删除 {b} 条伪子项"
              + ("  (dry-run)" if dry else ""))
