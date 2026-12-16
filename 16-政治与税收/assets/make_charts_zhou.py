#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
16-政治与税收/周代的税-助与彻.md 配图

生成一张两联图:
  ① 四条管道:租 / 赋 / 役 / 贡 —— 收什么、给谁、谁承担
  ② 三层领主结构:天子收不到诸侯国内农民的租

口径说明:
  · 只画结构与层级,不画比例。
    周代没有任何 "全国征收总额" 的统计,只有定额与礼制文本;
    任何 "天子占 X%" 的数字都是编的。
  · 「助 / 贡 / 彻」的对应关系仅见《孟子》,证据强度 C–D;
    「井田」是否整齐划一为九百亩一井,无实证(C)。
  · 图上的箭头表示「义务的流向」,不是「税额的分配比例」。

用法:
    source .venv/bin/activate
    export MPLCONFIGDIR=/tmp/mplcache
    python 16-政治与税收/assets/make_charts_zhou.py
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Patch

plt.rcParams["font.sans-serif"] = ["PingFang SC", "PingFang HK", "Heiti SC",
                                   "Heiti TC", "STHeiti", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False

OUT = os.path.dirname(os.path.abspath(__file__))

MUT = "#666666"
DARK = "#222222"


def save(fig, name):
    path = os.path.join(OUT, name)
    fig.savefig(path, bbox_inches="tight", facecolor="white", dpi=160)
    plt.close(fig)
    print("saved:", path)


def box(ax, x, y, w, h, text, fc, tc="white", fs=10, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.03",
                                facecolor=fc, edgecolor="white", linewidth=2.0,
                                zorder=3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, color=tc,
            fontweight=("bold" if bold else "normal"),
            linespacing=1.45, zorder=4)


def arrow(ax, x1, y1, x2, y2, color="#666", lw=1.8, rad=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2),
                                 arrowstyle="-|>", mutation_scale=15,
                                 color=color, linewidth=lw, linestyle=ls,
                                 connectionstyle=f"arc3,rad={rad}", zorder=2))


# ================================================================
# ① 四条管道
# ================================================================
PIPES = [
    ("租\n(助·彻)", "粮食", "领主 / 封君", "庶人(农夫)",
     "劳役或分成\n先耕公田", "#7b2418"),
    ("赋", "车马·兵甲\n牛·刍茭", "国家", "国人(城内居民)",
     "按「井—通—成」\n出兵车", "#d68910"),
    ("役", "人力:耕作·筑城\n修路·运输", "领主 + 国家", "庶人 + 国人",
     "不在税率里\n只算时间", "#1f618d"),
    ("贡", "土特产·龟贝\n器物·服御", "下级对上级", "诸侯→天子\n卿大夫→诸侯",
     "政治性义务\n不是按比例", "#4a7c59"),
]


def chart_pipes():
    fig, ax = plt.subplots(figsize=(15.6, 5.6))
    ax.set_xlim(0, 11.0)
    ax.set_ylim(0, 4.6)
    ax.axis("off")

    cols = ["项", "收什么", "给谁", "谁承担", "怎么计算"]
    xs = [0.20, 2.34, 4.48, 6.62, 8.76]
    w = 2.04

    # 表头
    for x, c in zip(xs, cols):
        ax.text(x + w / 2, 4.34, c, ha="center", va="center",
                fontsize=11.5, fontweight="bold", color=MUT)

    for i, (name, what, to, who, how, color) in enumerate(PIPES):
        y = 3.36 - i * 0.78
        box(ax, 0.20, y, 1.88, 0.62, name, color, fs=10.6)
        for x, txt in zip(xs[1:], [what, to, who, how]):
            ax.text(x + w / 2, y + 0.31, txt, ha="center", va="center",
                    fontsize=9.4, color=DARK, linespacing=1.5)

    ax.text(0.20, 0.28,
            "「税以足食,赋以足兵」(《汉书·刑法志》)—— 租与赋在周代是两条互相独立的管道,"
            "由两套不同的对象承担,后世才并成「赋税」一个词。",
            fontsize=10.2, color=MUT, va="top")

    ax.set_title("周代没有「税」,只有四件互不相同的义务",
                 fontsize=17, fontweight="bold", loc="left", pad=26, x=0.01)

    save(fig, "14-周代四条管道.png")


# ================================================================
# ② 三层领主结构
# ================================================================
def chart_layers():
    fig, ax = plt.subplots(figsize=(14.0, 8.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7.4)
    ax.axis("off")

    # 左:层级
    box(ax, 0.55, 5.90, 3.10, 0.92, "天子\n(王畿 方千里)", "#7b2418", fs=13)
    box(ax, 0.55, 4.40, 3.10, 0.86, "诸侯\n(各封国)", "#a93226", fs=13)
    box(ax, 0.55, 2.90, 3.10, 0.86, "卿大夫\n(采邑)", "#c0392b", fs=13)
    box(ax, 0.55, 1.34, 3.10, 0.92, "庶人 / 野人\n(耕作者)", "#566573", fs=13)

    # 领主之间的义务(向上):贡 + 出兵
    arrow(ax, 2.10, 5.36, 2.10, 5.90, "#4a7c59", lw=2.2)
    arrow(ax, 2.85, 5.36, 2.85, 5.90, "#d68910", lw=2.2, ls="--")
    ax.text(3.85, 5.62, "贡(土特产·器物)\n+ 从征出兵",
            fontsize=10.2, color="#4a7c59", va="center", linespacing=1.6,
            fontweight="bold")

    arrow(ax, 2.10, 3.86, 2.10, 4.40, "#4a7c59", lw=2.2)
    arrow(ax, 2.85, 3.86, 2.85, 4.40, "#d68910", lw=2.2, ls="--")
    ax.text(3.85, 4.12, "贡 + 出兵",
            fontsize=10.2, color="#4a7c59", va="center", fontweight="bold")

    # 庶人 → 卿大夫:租 + 役
    arrow(ax, 2.10, 2.26, 2.10, 2.90, "#7b2418", lw=2.6)
    arrow(ax, 2.85, 2.26, 2.85, 2.90, "#1f618d", lw=2.6, ls="--")
    ax.text(3.85, 2.58, "租(先耕公田)+ 役",
            fontsize=10.6, color="#7b2418", va="center", fontweight="bold")

    # 右侧说明:天子看不到的那条
    ax.text(5.30, 6.36, "关键:天子对诸侯国内的农民,一分租也收不到",
            fontsize=12.6, fontweight="bold", color="#7b2418", va="center")
    ax.text(5.30, 5.52,
            "西周不存在「全国统一税制」,只有一层层的领主在各自治下收租。\n"
            "这是封建税制,不是帝国税制 —— 要到秦汉「编户齐民」,\n"
            "国家才第一次直接面对每一个农户(前 221 年之后)。",
            fontsize=10.4, color=DARK, va="top", linespacing=1.9)

    # 右侧:为什么收不到 —— 距离
    ax.plot([5.30, 9.42], [3.30, 3.30], color="#bbb", lw=1.4, ls=":")
    ax.text(5.30, 3.06,
            "一条被制度切断的线:",
            fontsize=10.6, fontweight="bold", color=DARK, va="top")
    ax.text(5.30, 2.62,
            "天子的收入 = 王畿内的租役 + 诸侯的贡 + 诸侯的兵\n"
            "诸侯的收入 = 国内的租役 + 卿大夫的贡 + 卿大夫的兵\n"
            "卿大夫的收入 = 采邑内的租役\n"
            "庶人的支出   = 公田上的劳动 + 自己那份的剩余被抽走",
            fontsize=10.2, color=DARK, va="top", linespacing=2.0)

    ax.text(5.30, 0.94,
            "四句话合起来读:税在周代不是「国家向个人收」,\n"
            "而是「每层领主向自己治下的人收,再向上表示臣服」。",
            fontsize=10.6, color="#7b2418", va="top", linespacing=1.9,
            fontweight="bold")

    ax.text(0.55, 0.42,
            "图注:箭头表示「义务的流向」,不表示数量。周代没有任何全国征收总额的统计,"
            "只有定额与礼制文本,任何「天子占 X%」的数字都是编的。",
            fontsize=9.8, color=MUT, va="top")

    ax.set_title("周代的天子,收不到诸侯国内农民的租",
                 fontsize=17.5, fontweight="bold", loc="left", pad=22, x=0.01)

    save(fig, "15-周代领主层级.png")


if __name__ == "__main__":
    chart_pipes()
    chart_layers()
