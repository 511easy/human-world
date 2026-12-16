#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
47/assets/make_charts.py 的版式自检。

不画图,只把三张图各跑一遍,取每个文本的渲染包围盒,检查:
  · 页面溢出(超出纸张)
  · 文本相互重叠(同页内,重叠面积超过阈值)
  · 越出所属格子(只对 01 海报:文字宽度/高度超过彩色格)

用法:
    source .venv/bin/activate
    export MPLCONFIGDIR=/tmp/mplcache
    python 47-觉醒与国家的任务/assets/check_layout.py
"""

import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import make_charts as mc  # noqa: E402


def rects_intersect(a, b, tol=0.004):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return not (ax1 <= bx0 + tol or bx1 <= ax0 + tol or
                ay1 <= by0 + tol or by1 <= ay0 + tol)


def collect(ax, fig):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    out = []
    for t in ax.texts:
        s = t.get_text()
        if not s.strip():
            continue
        bb = t.get_window_extent(renderer=renderer)
        (x0, y0), (x1, y1) = inv.transform([[bb.x0, bb.y0], [bb.x1, bb.y1]])
        out.append((s.replace("\n", "⏎")[:36], (x0, y0, x1, y1)))
    return out


def check_page(w_in, h_in, tag, check_cells=False):
    fig = mc.poster(w_in, h_in)
    ax = fig.axes[0]
    texts = collect(ax, fig)
    problems = []

    for s, r in texts:
        if r[0] < -0.01 or r[1] < -0.01 or r[2] > w_in + 0.01 or r[3] > h_in + 0.01:
            problems.append(f"[页面溢出] {s!r} rect={tuple(round(v, 2) for v in r)}")

        if not check_cells:
            continue
        cx_c, cy_c = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        for ctag, cell in mc.CELLS:
            if not (cell[0] <= cx_c <= cell[2] and cell[1] <= cy_c <= cell[3]):
                continue
            tol = 0.055
            overs = [("左", cell[0] - r[0]), ("右", r[2] - cell[2]),
                     ("下", cell[1] - r[1]), ("上", r[3] - cell[3])]
            side, worst = max(overs, key=lambda p: p[1])
            if worst > tol:
                problems.append(f"[越出格子] {ctag} {side} 溢出 {worst:.2f}in :: {s!r}")
            break

    problems += overlap_problems(texts)
    report(tag, texts, problems)
    plt.close(fig)
    return problems


def check_fig(fig, tag):
    ax = fig.axes[0]
    texts = collect(ax, fig)
    problems = overlap_problems(texts)
    w_in, h_in = fig.get_size_inches()
    for s, r in texts:
        if r[0] < -0.01 or r[1] < -0.01 or r[2] > w_in + 0.01 or r[3] > h_in + 0.01:
            problems.append(f"[页面溢出] {s!r}")
    report(tag, texts, problems)
    plt.close(fig)
    return problems


def overlap_problems(texts, min_ox=0.02, min_oy=0.02):
    problems = []
    n = len(texts)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = texts[i][1], texts[j][1]
            if not rects_intersect(a, b):
                continue
            ox = min(a[2], b[2]) - max(a[0], b[0])
            oy = min(a[3], b[3]) - max(a[1], b[1])
            if ox > min_ox and oy > min_oy:
                problems.append(f"[文字重叠] {texts[i][0]!r} × {texts[j][0]!r} "
                                f"{ox:.2f}×{oy:.2f} in")
    return problems


def report(tag, texts, problems):
    print(f"--- {tag}: 文本 {len(texts)} 个 ---")
    if problems:
        for p in problems:
            print("  ", p)
    else:
        print("   无溢出、无重叠")


if __name__ == "__main__":
    total = []
    total += check_page(11.69, 16.54, "01 海报 A3 竖版", check_cells=True)
    total += check_page(8.27, 11.69, "01 海报 A4 竖版", check_cells=True)
    total += check_fig(mc.chart_redflags(save_it=False), "02 十个红灯")
    total += check_fig(mc.chart_diagnosis(save_it=False), "03 三步诊断")
    total += check_fig(mc.chart_levels(save_it=False), "04 三级门槛")
    total += check_fig(mc.chart_tasks(save_it=False), "05 国家的四种任务")
    total += check_fig(mc.chart_timeline(save_it=False), "06 八国觉醒跨度")
    print()
    print(f"合计问题 {len(total)} 项")
