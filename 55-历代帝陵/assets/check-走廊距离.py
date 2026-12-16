#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用球面(大圆)距离校验各点距"封国都邑走廊"的真实公里数"""
import matplotlib
matplotlib.use("Agg")
import importlib.util
import pathlib
import sys
import math

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("m", HERE / "plot-江苏22项分布.py")
m = importlib.util.module_from_spec(spec)
sys.modules["m"] = m
spec.loader.exec_module(m)

import matplotlib.pyplot as plt
plt.Figure.savefig = lambda *a, **k: None

R = 6371.0


def ll_to_xy(lo, la, lo0, la0):
    """以 (lo0,la0) 为原点的局部等距投影(公里)"""
    x = math.radians(lo - lo0) * R * math.cos(math.radians(la0))
    y = math.radians(la - la0) * R
    return x, y


SEGS = []
for i in range(len(m.CHAIN) - 1):
    SEGS.append((m.CHAIN[i], m.CHAIN[i + 1]))
SEGS.append((m.SPUR[0], m.SPUR[1]))


def dist_km(lo, la):
    best = 1e9
    for (a, b) in SEGS:
        lo0, la0 = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        px, py = ll_to_xy(lo, la, lo0, la0)
        ax_, ay_ = ll_to_xy(a[0], a[1], lo0, la0)
        bx, by = ll_to_xy(b[0], b[1], lo0, la0)
        dx, dy = bx - ax_, by - ay_
        denom = dx * dx + dy * dy
        t = 0 if denom == 0 else max(0, min(1, ((px - ax_) * dx + (py - ay_) * dy) / denom))
        d = math.hypot(px - (ax_ + t * dx), py - (ay_ + t * dy))
        best = min(best, d)
    return best


rows = sorted((round(dist_km(lo, la)), n, nm)
              for n, nm, lo, la, *_ in m.SITES)

print("距走廊(km)  编号  名称")
for d, n, nm in rows:
    print(f"  {d:>4}      {n:>2}   {nm}")

ks = [r[0] for r in rows]
print("\n阈值统计:")
for th in (20, 30, 40, 50, 60, 80, 100):
    print(f"  <= {th:>3} km : {sum(1 for k in ks if k <= th):>2}/22")

print(f"\n中位数 = {sorted(ks)[len(ks)//2]} km;最大值 = {max(ks)} km ({rows[-1][2]})")
