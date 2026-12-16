#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
32-丝绸与瓷器 / 生产能力比产品更难封锁 配图
中国瓷砖：国内产量↓、出口↓、海外产能↑（2016 vs 2025）
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

OUT = os.path.dirname(os.path.abspath(__file__))

for p in ["/System/Library/Fonts/STHeiti Medium.ttc",
          "/System/Library/Fonts/Supplemental/Songti.ttc"]:
    if os.path.exists(p):
        try:
            font_manager.fontManager.addfont(p)
        except Exception:
            pass
plt.rcParams["font.sans-serif"] = ["Heiti SC", "Songti SC", "PingFang SC"]
plt.rcParams["axes.unicode_minus"] = False

C_DOWN = "#C0392B"   # 下跌 红
C_UP = "#1F7A5C"     # 上升 绿
C_DARK = "#2C3E50"
C_GREY = "#8A97A5"


def fig():
    fig, ax = plt.subplots(figsize=(12.4, 7.0), dpi=200)
    fig.subplots_adjust(left=0.075, right=0.965, top=0.79, bottom=0.14)

    years = [2016, 2025]

    # 三条线：(label, 2016值, 2025值, 颜色, 标记, 单位说明)
    series = [
        ("国内产量", 103.0, 48.6, C_DOWN, "o", "-"),
        ("出口量", 10.3, 5.67, C_GREY, "s", "--"),
        ("海外产能（设计）", 0.01, 16.0, C_UP, "^", "-"),
    ]

    label_override = {"海外产能（设计）": ("≈0", "16.0")}

    for label, y1, y2, color, mk, ls in series:
        ax.plot(years, [y1, y2], marker=mk, ms=10, lw=3.0, color=color,
                ls=ls, label=label, zorder=5 if color == C_UP else 3)
        t1, t2 = label_override.get(label, (f"{y1:.1f}", f"{y2:.1f}"))
        ax.annotate(t1, (years[0], y1), textcoords="offset points",
                    xytext=(-12, 12), fontsize=10.5, color=color, ha="center")
        ax.annotate(t2, (years[1], y2), textcoords="offset points",
                    xytext=(16, 2), fontsize=11.5, color=color, weight="bold")

    ax.set_xlim(2014.9, 2026.9)
    ax.set_ylim(-3, 138)
    ax.set_xticks(years)
    ax.set_xticklabels(["2016", "2025"], fontsize=14)
    ax.set_ylabel("亿平方米", fontsize=11, color="#555")
    ax.grid(axis="y", ls=":", color="#D5DBE1", lw=0.9)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    leg = ax.legend(frameon=False, fontsize=11.5, loc="upper center",
                    bbox_to_anchor=(0.52, 1.02), ncol=3)

    # 关键标注
    ax.text(2025.15, 70,
            "九年间，这三条线交换了位置：\n"
            "国内少造 54 亿㎡，海外多出 16 亿㎡ 产能（实产约 12 亿㎡）\n"
            "——产能没有消失，它搬了家",
            fontsize=11.8, color=C_DARK, va="top", linespacing=1.75)

    ax.text(2014.95, 135,
            "中国瓷砖：产品被挡住，能力却出去了",
            fontsize=17, color=C_DARK, weight="bold", va="top")
    ax.text(2014.95, 124,
            "美国 2020 年双反（关税最高 718%）后，中国对美出口归零；"
            "对非洲出口从超 2 亿㎡/年降到 0.37 亿㎡。\n"
            "但同期中国企业在海外建成 136 条线、16 亿㎡ 产能，实际产量约 12 亿㎡。",
            fontsize=11, color="#5A6672", va="top", linespacing=1.6)

    fig.text(0.075, 0.035,
             "数据：ACIMAC/MECS《World Production and Consumption of Ceramic Tiles》第 14 版(2026-09)；"
             "中国建筑卫生陶瓷协会；Ceramic World Web(2026-06)。出口量 2016 年值按 CAGR −6.4% 反推。",
             fontsize=8.4, color="#95A0AC", ha="left")

    p = os.path.join(OUT, "03-产能搬家.png")
    fig.savefig(p, facecolor="white")
    plt.close(fig)
    print("saved", p)


if __name__ == "__main__":
    fig()
