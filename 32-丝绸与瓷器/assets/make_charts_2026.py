#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
32-丝绸与瓷器 / 2026 年版图 配图
生成两张 PNG：
  assets/01-丝绸产销版图.png   生丝生产 vs 消费（2025，吨）
  assets/02-瓷器的量与价.png    瓷砖产销国别 + 出口单价阶梯
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(OUT, exist_ok=True)

# ---------- 中文字体 ----------
for p in ["/System/Library/Fonts/STHeiti Medium.ttc",
          "/System/Library/Fonts/Supplemental/Songti.ttc"]:
    if os.path.exists(p):
        try:
            font_manager.fontManager.addfont(p)
        except Exception:
            pass
plt.rcParams["font.sans-serif"] = ["Heiti SC", "Songti SC", "PingFang SC", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False

C_CN = "#C0392B"     # 中国 红
C_IN = "#E1A33B"     # 印度 橙
C_OTHER = "#9AA5B1"  # 其他 灰
C_DARK = "#2C3E50"
C_UP = "#1F7A5C"     # 上游/原料 绿
C_DOWN = "#8E44AD"   # 下游/成品 紫


# =========================================================
# 图 1：丝绸——生产与消费（2025）
# =========================================================
def fig_silk():
    fig = plt.figure(figsize=(13.6, 7.4), dpi=200)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.15], wspace=0.26,
                          left=0.065, right=0.975, top=0.80, bottom=0.13)

    # ---- 左：生产 ----
    ax1 = fig.add_subplot(gs[0, 0])
    prod = [("中国", 50000, C_CN), ("印度", 38913, C_IN),
            ("乌兹别克", 3100, C_OTHER), ("越南", 1000, C_OTHER),
            ("朝鲜", 370, C_OTHER)]
    names = [x[0] for x in prod][::-1]
    vals = [x[1] for x in prod][::-1]
    cols = [x[2] for x in prod][::-1]
    bars = ax1.barh(names, vals, color=cols, height=0.62)
    for b, v, n in zip(bars, vals, names):
        pct = v / 93988 * 100
        ax1.text(v + 900, b.get_y() + b.get_height() / 2,
                 f"{v:,} 吨  {pct:.1f}%", va="center", fontsize=11, color=C_DARK)
    ax1.set_xlim(0, 68000)
    ax1.set_title("生产：全球 93,988 吨", fontsize=14, color=C_DARK, pad=12, weight="bold")
    ax1.set_xlabel("生丝产量（吨）", fontsize=10.5, color="#555")
    ax1.text(0.98, 0.06, "中国 + 印度 = 94.6%", transform=ax1.transAxes,
             ha="right", fontsize=11.5, color=C_CN, weight="bold")
    ax1.grid(axis="x", ls=":", color="#CCC", lw=0.8)
    ax1.set_axisbelow(True)

    # ---- 右：消费 ----
    ax2 = fig.add_subplot(gs[0, 1])
    cons = [("中国大陆", 45400, 14.1, C_CN), ("印度", 43300, 14.5, C_IN),
            ("亚洲其余", 4500, 19.5, C_OTHER), ("欧洲", 3500, 7.4, C_OTHER),
            ("美洲", 200, 10.5, C_OTHER), ("非洲", 100, 15.0, C_OTHER)]
    names2 = [x[0] for x in cons][::-1]
    vals2 = [x[1] for x in cons][::-1]
    cols2 = [x[3] for x in cons][::-1]
    pop = [x[2] for x in cons][::-1]
    bars2 = ax2.barh(names2, vals2, color=cols2, height=0.62)
    for b, v, p in zip(bars2, vals2, pop):
        per = v * 1e6 / (p * 1e8)  # 克/人/年（p 的单位是「亿人」）
        ax2.text(v + 850, b.get_y() + b.get_height() / 2,
                 f"{v:,} 吨   {per:.1f} 克/人", va="center", fontsize=10.5, color=C_DARK)
    ax2.set_xlim(0, 63000)
    ax2.set_title("消费：全球 97,000 吨（人均 12 克/年）", fontsize=14,
                  color=C_DARK, pad=12, weight="bold")
    ax2.set_xlabel("表观消费量（吨）", fontsize=10.5, color="#555")
    ax2.text(0.98, 0.06, "中国 + 印度 = 91.4%", transform=ax2.transAxes,
             ha="right", fontsize=11.5, color=C_IN, weight="bold")
    ax2.grid(axis="x", ls=":", color="#CCC", lw=0.8)
    ax2.set_axisbelow(True)

    fig.suptitle("丝绸 2025：一个「人均 12 克」的世界", fontsize=19,
                 color=C_DARK, x=0.065, ha="left", y=0.945, weight="bold")
    fig.text(0.065, 0.875,
             "全球生丝摊到 81 亿人头上，每人每年不到 12 克 —— 十年买不了一件真丝衬衫；"
             "而这 12 克有 9 成落在印度与中国。",
             fontsize=11.5, color="#5A6672", ha="left")
    fig.text(0.065, 0.028,
             "数据：Textile Exchange《2026 Materials Market Report》(2025)；"
             "消费量采用 Graphfolio/UN Comtrade 口径；人均为作者按 UN 2024 人口数据换算",
             fontsize=8.6, color="#95A0AC", ha="left")

    p = os.path.join(OUT, "01-丝绸产销版图.png")
    fig.savefig(p, facecolor="white")
    plt.close(fig)
    print("saved", p)


# =========================================================
# 图 2：瓷器——产量、消费、单价阶梯
# =========================================================
def fig_ceramic():
    fig = plt.figure(figsize=(13.6, 8.2), dpi=200)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.0], wspace=0.28,
                          left=0.065, right=0.975, top=0.80, bottom=0.10)

    # ---- 左：瓷砖产量与消费（2025）----
    ax1 = fig.add_subplot(gs[0, 0])
    cs = ["中国", "印度", "非洲", "巴西", "西班牙", "意大利"]
    prod = [48.6, 24.0, 13.2, 8.1, 4.23, 3.91]
    cons = [43.0, 17.5, 15.4, 7.3, 1.52, 1.17]
    x = range(len(cs))
    w = 0.38
    b1 = ax1.bar([i - w / 2 for i in x], prod, w, label="产量", color=C_DARK)
    b2 = ax1.bar([i + w / 2 for i in x], cons, w, label="消费", color="#B8C4CE")
    for bars in (b1, b2):
        for b in bars:
            h = b.get_height()
            ax1.text(b.get_x() + b.get_width() / 2, h + 0.6, f"{h:.1f}",
                     ha="center", fontsize=9.5, color=C_DARK)
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(cs, fontsize=11)
    ax1.set_ylabel("亿平方米", fontsize=10.5, color="#555")
    ax1.set_ylim(0, 56)
    ax1.set_title("陶瓷砖：全球产 144 亿㎡ / 消 143 亿㎡", fontsize=13.5,
                  color=C_DARK, pad=12, weight="bold")
    ax1.legend(frameon=False, fontsize=10.5, loc="upper right")
    ax1.grid(axis="y", ls=":", color="#CCC", lw=0.8)
    ax1.set_axisbelow(True)
    ax1.text(0.02, 0.72, "中国产量\n五年腰斩\n103 → 48.6 亿㎡", transform=ax1.transAxes,
             fontsize=9.6, color=C_CN, va="top")
    ax1.annotate("", xy=(0, 49.4), xytext=(0, 43.4),
                 arrowprops=dict(arrowstyle="->", color=C_CN, lw=1.2))

    # ---- 右：出口单价阶梯 ----
    ax2 = fig.add_subplot(gs[0, 1])
    ct = [("印度", 3.55, 5.65), ("中国", 5.00, 5.67),
          ("西班牙", 10.30, 3.38), ("意大利", 16.50, 3.02)]
    labels = [c[0] for c in ct]
    prices = [c[1] for c in ct]
    vols = [c[2] for c in ct]
    cols = [C_IN, C_CN, "#5D8AA8", C_UP]
    ypos = list(range(len(ct)))[::-1]
    bars = ax2.barh(ypos, prices, color=cols, height=0.55)
    for b, p_, v in zip(bars, prices, vols):
        ax2.text(p_ + 0.28, b.get_y() + b.get_height() / 2,
                 f"€{p_:.2f}/㎡", va="center", fontsize=12, weight="bold", color=C_DARK)
    ax2.set_yticks(ypos)
    ax2.set_yticklabels([f"{l}\n出口 {v:.2f} 亿㎡" for l, v in zip(labels, vols)], fontsize=10.5)
    ax2.set_xlim(0, 21)
    ax2.set_xlabel("瓷砖出口平均单价（欧元/平方米）", fontsize=10.5, color="#555")
    ax2.set_title("同一个平方米，四种卖法", fontsize=13.5, color=C_DARK,
                  pad=12, weight="bold")
    ax2.grid(axis="x", ls=":", color="#CCC", lw=0.8)
    ax2.set_axisbelow(True)
    ax2.text(0.99, 0.30,
             "中国出口量是意大利的 1.88 倍\n出口额只有它的 57%\n\n"
             "意大利+西班牙用 23% 的量\n拿走 46% 的出口额",
             transform=ax2.transAxes, ha="right", fontsize=10.4, color=C_CN,
             linespacing=1.7)

    fig.suptitle("瓷器 2025：所有人的极大量，少数人的高单价", fontsize=19,
                 color=C_DARK, x=0.065, ha="left", y=0.945, weight="bold")
    fig.text(0.065, 0.875,
             "陶瓷砖人均 1.77 ㎡ —— 这是所有人的日常消耗品；"
             "但同样一平方米，印度卖 €3.55、意大利卖 €16.5，差的是说法不是土和窑。",
             fontsize=11.5, color="#5A6672", ha="left")
    fig.text(0.065, 0.028,
             "数据：ACIMAC/MECS《World Production and Consumption of Ceramic Tiles》第 14 版（2026-09）；"
             "中国产量经中国建筑卫生陶瓷协会《2025 年全国建筑陶瓷、卫生洁具行业运行报告》校正",
             fontsize=8.6, color="#95A0AC", ha="left")

    p = os.path.join(OUT, "02-瓷器的量与价.png")
    fig.savefig(p, facecolor="white")
    plt.close(fig)
    print("saved", p)


if __name__ == "__main__":
    fig_silk()
    fig_ceramic()
