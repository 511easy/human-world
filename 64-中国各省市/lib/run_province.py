#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一省一键:建 config/data → 下瓦片 → 算统计 → 出图 → 生成文字 → 渲染 Markdown。

用法:
    python lib/run_province.py <adcode> <省名> <slug> [--skip-fetch]

可重复执行:已存在的瓦片不重下,已存在的 config/data 会用 --keep 保留。
"""
import argparse
import importlib.util
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable


def run(script, *args):
    cmd = [PY, str(HERE / script)] + [str(a) for a in args]
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    tag = script.split(".")[0]
    if r.returncode != 0:
        print(f"  !! {tag} 失败")
        print((r.stdout or "")[-1500:])
        print((r.stderr or "")[-2500:])
        return False
    tail = [x for x in (r.stdout or "").strip().split("\n") if x.strip()][-3:]
    for t in tail:
        print(f"  {tag}: {t}")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("adcode")
    ap.add_argument("name")
    ap.add_argument("slug")
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--keep", action="store_true", help="保留已有 config.py / data.py")
    a = ap.parse_args()

    prov = ROOT / a.name
    print(f"== {a.name} ({a.adcode}) ==")

    # 1) config + data
    if a.keep and (prov / "data.py").exists():
        print("  autoprov: 保留已有 config/data")
    else:
        if not run("autoprov.py", a.adcode, a.name, a.slug):
            return 1

    # 2) 瓦片
    if a.skip_fetch:
        print("  fetch: 跳过")
    else:
        if not run("fetch_dem.py", prov / "config.py"):
            return 1

    # 3) 统计
    if not run("compute_stats.py", prov):
        return 1

    # 4) 图
    for s in ("plot_province.py", "plot_profile.py", "plot_grid.py", "plot_city.py"):
        if not run(s, prov):
            return 1

    # 5) 文字(若不存在;存在则保留人工改写)
    if (prov / "text.py").exists() and a.keep:
        print("  autotext: 保留已有 text.py")
    else:
        if not run("autotext.py", a.name):
            return 1

    # 6) 渲染
    if not run("gen_pages.py", prov):
        return 1

    nd = len(list(prov.glob("*.md")))
    ni = len(list((prov / "images").glob("*.png")))
    print(f"  完成:{nd} 篇 md / {ni} 张图")
    return 0


if __name__ == "__main__":
    sys.exit(main())
