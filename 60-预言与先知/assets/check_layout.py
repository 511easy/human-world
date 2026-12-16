#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
60-预言与先知/assets/check_layout.py

不画图,只把 make_predictions_charts.py 的三张图各跑一遍,取每个文本的渲染包围盒,检查:
  · 页面溢出(超出纸张)
  · 文本相互重叠(同页内,重叠面积超过阈值)

与 47/assets/check_layout.py 同一路数。
"""

import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import make_predictions_charts as mc  # noqa: E402

# 只检查版式,不重复写文件
mc.save = lambda fig, name, dpi=200: None


def collect(fig, ax):
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    out = []
    for t in ax.texts:
        bb = t.get_window_extent(renderer=r)
        (x0, y0) = inv.transform((bb.x0, bb.y0))
        (x1, y1) = inv.transform((bb.x1, bb.y1))
        out.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), t.get_text()[:22]))
    return out


def overlap(a, b, tol=0.0015):
    ax0, ay0, ax1, ay1, _ = a
    bx0, by0, bx1, by1, _ = b
    ox = min(ax1, bx1) - max(ax0, bx0)
    oy = min(ay1, by1) - max(ay0, by0)
    return ox > tol and oy > tol


def check(name, build):
    fig, ax = build()
    rects = collect(fig, ax)
    bad = 0
    for r in rects:
        if r[0] < -0.002 or r[1] < -0.002 or r[2] > 1.002 or r[3] > 1.002:
            print(f"[{name}] PAGE-OVERFLOW: {r[4]!r} -> x[{r[0]:.3f},{r[2]:.3f}] y[{r[1]:.3f},{r[3]:.3f}]")
            bad += 1
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            if overlap(rects[i], rects[j]):
                print(f"[{name}] OVERLAP: {rects[i][4]!r} <-> {rects[j][4]!r}")
                bad += 1
    print(f"[{name}] texts={len(rects)} problems={bad}")
    plt.close(fig)
    return bad


if __name__ == "__main__":
    total = 0
    total += check("p1", mc.page1)
    total += check("p2", mc.page2)
    total += check("timeline", mc.timeline)
    print("TOTAL PROBLEMS:", total)
