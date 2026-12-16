#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
16-政治与税收/中央与地方财政.md 配图

生成两张图:
  ① 制度形态时间轴:中央用什么机构收钱 / 地方怎么切 / 集中度分级色带
  ② 两种切法结构图:唐「上供·送使·留州」三级  vs  明清「起运·存留」二级
     外加「公 / 私」这一维(太仓 vs 内库)

口径说明:
  · ① 的色带是**定性分级**(极高/高/中/低/极低),不是数字占比。
    中国古代没有"中央 vs 地方税收份额"的连续统计,任何精确曲线都是编的。
    分级依据见正文各节;整体证据强度 B–C。
  · ② 只画结构、不画比例。唐代三分的具体比例因州而异、因年而异,
    史料不足以给全国统一数;明清存留比例地区差异极大。

用法:
    source .venv/bin/activate
    export MPLCONFIGDIR=/tmp/mplcache
    python 16-政治与税收/assets/make_charts_central_local.py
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


def save(fig, name):
    path = os.path.join(OUT, name)
    fig.savefig(path, bbox_inches="tight", facecolor="white", dpi=160)
    plt.close(fig)
    print("saved:", path)


MUT = "#666666"
DARK = "#222222"


# ================================================================
# ① 制度形态时间轴
# ================================================================
# (标签, 年代, 中央掌财机构, 地方切法, 集中度)
PERIODS = [
    ("秦", "前221–前207", "治粟内史\n少府", "郡县坐支·上计", "极高"),
    ("汉", "前202–220", "大司农\n少府", "郡国上计·盐铁官营", "高"),
    ("魏晋南北朝", "220–589", "度支尚书\n(名存)", "州郡自擅·军府自筹", "极低"),
    ("隋唐前期", "581–755", "户部\n度支·金部·仓部", "租庸调·州县定额", "高"),
    ("唐后期五代", "755–960", "度支·盐铁\n转运使", "上供/送使/留州", "低"),
    ("宋", "960–1279", "三司\n盐铁·度支·户部", "转运使尽输京师", "极高"),
    ("元", "1271–1368", "中书省户部\n+ 行省", "行省上供·路府存留", "中高"),
    ("明", "1368–1644", "户部太仓\n内承运库", "起运/存留(约三成)", "高"),
    ("清前期", "1644–1840", "户部\n内务府", "起运/存留+耗羡归公+协饷", "高"),
    ("晚清", "1840–1911", "户部\n→ 度支部", "厘金·督抚自筹", "低"),
    ("民国", "1912–1949", "财政部", "1928 田赋归省\n1941 收归中央", "中低"),
    ("1949–1978", "—", "财政部\n统收统支", "地方无独立预算", "极高"),
    ("1978–1993", "—", "财政部\n财政包干", "地方包干·自求平衡", "低"),
    ("1994–", "—", "财政部\n税务总局", "分税制+转移支付", "极高"),
]

LEVEL_COLOR = {
    "极高": "#7b2418",
    "高":   "#c0392b",
    "中高": "#d68910",
    "中低": "#7fb3d5",
    "低":   "#5dade2",
    "极低": "#aab7b8",
}
LEVEL_ORDER = ["极低", "低", "中低", "中高", "高", "极高"]


def chart_timeline():
    n = len(PERIODS)
    fig, ax = plt.subplots(figsize=(17.0, 7.4))

    for i, (label, years, central, local, level) in enumerate(PERIODS):
        x = i
        # 色带
        ax.add_patch(FancyBboxPatch((x - 0.455, -0.62), 0.91, 1.24,
                                    boxstyle="round,pad=0,rounding_size=0.05",
                                    facecolor=LEVEL_COLOR[level],
                                    edgecolor="white", linewidth=1.8, zorder=3))
        # 期名
        ax.text(x, 0.74, label, ha="center", va="bottom",
                fontsize=11.5, fontweight="bold", color=DARK)
        ax.text(x, 0.58, years, ha="center", va="bottom",
                fontsize=7.6, color=MUT)
        # 中央机构(色带内)
        ax.text(x, 0.0, central, ha="center", va="center",
                fontsize=7.6, color="white", fontweight="bold",
                linespacing=1.5, zorder=5)
        # 地方切法
        ax.text(x, -0.76, local, ha="center", va="top",
                fontsize=7.7, color=DARK, linespacing=1.5)

    # 行标
    ax.text(-0.85, 0.0, "中央掌财机构", ha="right", va="center",
            fontsize=10.5, fontweight="bold", color=MUT)
    ax.text(-0.85, -0.76, "地方怎么切", ha="right", va="top",
            fontsize=10.5, fontweight="bold", color=MUT)
    ax.text(-0.85, 1.10, "集中度", ha="right", va="bottom",
            fontsize=10.5, fontweight="bold", color=MUT)

    # 转折线
    for x in (4.5, 10.5, 12.5):
        ax.axvline(x, color="#333", lw=1.0, ls=":", zorder=1)

    for x, txt in [(4.5, "780 两税法\n三分定额"), (10.5, "1853 厘金\n地方有了自己的税"),
                   (12.5, "1994 分税制\n中央 22%→55.7%")]:
        ax.text(x, 1.24, txt, ha="center", va="bottom", fontsize=8.4,
                color=DARK, linespacing=1.45, fontweight="bold")

    handles = [Patch(facecolor=LEVEL_COLOR[l], label=l) for l in LEVEL_ORDER]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.24),
              ncol=6, frameon=False, fontsize=10.5,
              title="中央对地方财政的控制程度(定性分级)",
              title_fontsize=10, handlelength=1.4, columnspacing=2.2)

    ax.set_xlim(-2.3, n - 0.45)
    ax.set_ylim(-1.72, 1.62)
    ax.axis("off")

    ax.set_title("两千年里,中央拿多少 — 一条反复震荡的曲线,不是一条上升线",
                 fontsize=17.5, fontweight="bold", loc="left", pad=44, x=-0.055)
    fig.text(0.008, 0.975,
             "分期为等宽排布,不代表实际时长。色带为「定性分级」,依据是「中央能否直接支配地方征起的税」,"
             "不是「中央占全国税收的百分比」——\n中国古代没有连续的份额统计,任何精确曲线都是编出来的。",
             fontsize=9.6, color="#666", linespacing=1.7, va="top")

    fig.text(0.008, -0.045,
             "读法:红得越深,中央越能直接支配地方征起的税;蓝得越深,地方越能自己截留。\n"
             "规律不是「越来越集权」,而是 集权—失控—再集权 的循环:"
             "秦汉建立 → 魏晋崩解 → 唐宋重建 → 明清收紧 → 晚清再崩 → 1994 重建。",
             fontsize=10.2, color="#444", linespacing=1.75, va="top")

    save(fig, "08-中央地方制度时间轴.png")


# ================================================================
# ② 两种切法结构图
# ================================================================
def box(ax, x, y, w, h, text, fc, tc="white", fs=10, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.03",
                                facecolor=fc, edgecolor="white", linewidth=2.0,
                                zorder=3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, color=tc,
            fontweight=("bold" if bold else "normal"),
            linespacing=1.45, zorder=4)


def arrow(ax, x1, y1, x2, y2, color="#666", lw=1.8, rad=0.0):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2),
                                 arrowstyle="-|>", mutation_scale=15,
                                 color=color, linewidth=lw,
                                 connectionstyle=f"arc3,rad={rad}", zorder=2))


def chart_structure():
    fig, axes = plt.subplots(2, 1, figsize=(14.2, 11.0),
                             gridspec_kw={"height_ratios": [1, 1]})

    # ---------------- 上:唐(三级) ----------------
    ax = axes[0]
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3.6)
    ax.axis("off")

    box(ax, 0.35, 1.34, 2.10, 0.96, "一州两税\n(钱·谷·绢)", "#34495e", fs=11.5)

    arrow(ax, 2.50, 2.04, 3.40, 2.62, "#a93226")
    arrow(ax, 2.50, 1.82, 3.40, 1.82, "#d68910")
    arrow(ax, 2.50, 1.60, 3.40, 1.02, "#1f618d")

    box(ax, 3.45, 2.30, 2.55, 0.66, "上供 → 中央(户部·度支)", "#a93226", fs=10.2)
    box(ax, 3.45, 1.50, 2.55, 0.66, "送使 → 道(节度/观察使)", "#d68910", fs=10.2)
    box(ax, 3.45, 0.70, 2.55, 0.66, "留州 → 本州(官俸·公费)", "#1f618d", fs=10.2)

    ax.text(6.35, 2.63, "中央财政收入", fontsize=10.0, color="#a93226",
            va="center", fontweight="bold")
    ax.text(6.35, 1.83, "藩镇的军费与行政 — 780 年后越拿越多,\n「上供」占比逐年下滑",
            fontsize=10.0, color="#b9770e", va="center", linespacing=1.6)
    ax.text(6.35, 1.03, "地方唯一合法的自有财源", fontsize=10.0,
            color="#1f618d", va="center", fontweight="bold")

    ax.text(0.35, 3.42, "唐:一州两税分成三块(780 年两税法后制度化)",
            fontsize=14.5, fontweight="bold", color=DARK, va="top")
    ax.text(0.35, 0.30, "这是中国历史上第一次以法令把税收做成「中央—道—州」三级分成。"
                        "比例因州而异、因年而异,史料不足以给全国统一数。",
            fontsize=10.0, color=MUT, va="top")
    ax.text(0.35, 0.08, "意义不在比例,而在「地方留多少」从此成了明账,可以谈、可以争"
                        " —— 代价是给了藩镇合法的截留依据。",
            fontsize=10.0, color=MUT, va="top")

    # ---------------- 下:明清(二级 + 公私) ----------------
    ax = axes[1]
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3.6)
    ax.axis("off")

    box(ax, 0.35, 1.46, 2.10, 0.96, "一县税粮\n(米·麦·银·绢)", "#34495e", fs=11.5)

    arrow(ax, 2.50, 2.10, 3.35, 2.44, "#a93226")
    arrow(ax, 2.50, 1.78, 3.35, 1.30, "#1f618d")

    box(ax, 3.40, 2.10, 2.60, 0.68, "起运\n京仓·边仓·他府州县", "#a93226", fs=9.8)
    box(ax, 3.40, 0.96, 2.60, 0.68, "存留\n官俸·祭祀·学校·驿站·赈济", "#1f618d", fs=9.2)

    # 起运再分:公 / 私
    arrow(ax, 6.05, 2.64, 6.85, 2.92, "#7b2418")
    arrow(ax, 6.05, 2.30, 6.85, 2.00, "#7b2418")
    box(ax, 6.90, 2.62, 2.60, 0.60, "户部太仓 → 国用", "#7b2418", fs=10.0)
    box(ax, 6.90, 1.76, 2.60, 0.60, "内承运库 → 皇室(金花银)", "#935116", fs=9.2)

    ax.text(6.90, 3.28, "「公 / 私」是与「中央 / 地方」垂直的另一条切分",
            fontsize=9.6, color="#7b2418", fontweight="bold", va="bottom")

    ax.text(0.35, 3.42, "明清:起运 / 存留(二级切块)+ 太仓 / 内库(公私切分)",
            fontsize=14.5, fontweight="bold", color=DARK, va="top")
    ax.text(0.35, 0.60, "地方从来没有「自己的税」:税目、税率由户部定,州县只是代收。"
                        "「存留」不是地方财政收入,是中央批给地方的办公经费。",
            fontsize=10.0, color=MUT, va="top")
    ax.text(0.35, 0.30, "存留通常在三成上下,地区差异极大(江南重赋区更低,边远贫瘠区更高)。"
                        "证据强度 B–C:基于方志的估算,不是全国统一数。",
            fontsize=10.0, color=MUT, va="top")
    ax.text(0.35, 0.08, "正统元年(1436)江南等省税粮 400 余万石折银约 100 万两解入内承运库,"
                        "称「金花银」——名义是田赋折银,实际成了皇室经费。",
            fontsize=10.0, color=MUT, va="top")

    fig.subplots_adjust(hspace=0.08)
    fig.suptitle("同一件事的两种切法:三级分成 vs 二级分成",
                 fontsize=18, fontweight="bold", y=0.985)
    fig.text(0.5, -0.012,
             "两图都不标百分比 —— 因为古代中国从未有过「中央占全国税收 X%」这种连续统计。"
             "能确知的只有「切成几块、每块归谁、谁有权改」。",
             ha="center", fontsize=10.2, color="#444")

    save(fig, "09-两种切法结构.png")


if __name__ == "__main__":
    chart_timeline()
    chart_structure()
