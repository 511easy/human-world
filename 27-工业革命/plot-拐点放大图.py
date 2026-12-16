#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
"拐点放大版":1740–1820,中英岁入与工资,并标出每一次战争与关键发明的年份。

输出:media/拐点放大图-1740-1820.png

口径与出处见 27-工业革命/10-量化附录.md:
  岁入 英国:O'Brien, The Political Economy of British Taxation 1660-1815,
        Econ. Hist. Rev. 41(1), 1988, Table 2(五年均值,净入库,£百万)。
        中国:《清实录》系 /《清史稿·食货志》官方岁入(万两)。
  工资 非熟练工人、克银/日:Broadberry & Gupta, Table 1(伦敦、英格兰南部);
        Allen et al.(北京/广州,1–3.3 克)。均为 50 年分期均值。
  战争与发明年份:通行史学纪年。

换算:1 两 = 37 g 银;1 英镑 = 111 g 银。

版式:顶部单列"事件带"(战争色块 + 发明刻度),下方为岁入与工资两面板,
     三者共享同一时间轴——这样事件标签永远不会压到数据曲线上。
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
import pathlib

plt.rcParams["font.sans-serif"] = [
    "Hiragino Sans GB", "STHeiti", "Songti SC", "PingFang SC",
    "Heiti SC", "Arial Unicode MS",
]
plt.rcParams["axes.unicode_minus"] = False

CN, UK, TXT = "#C4553B", "#2E5C8A", "#2B2B2B"
MUT, WARM, GRID = "#6B6B6B", "#A8846A", "#E4E6E9"

TAEL_G, GBP_G = 37.0, 111.0

def t2y(t):   # 万两      -> 亿克银
    return t * 1e4 * TAEL_G / 1e8

def g2y(m):   # 百万英镑  -> 亿克银
    return m * 1e6 * GBP_G / 1e8

# ---------------------------------------------------------------- 数据
yrs = [1740, 1745, 1750, 1755, 1760, 1765, 1770, 1775,
       1780, 1785, 1790, 1795, 1800, 1805, 1810, 1815]
mgbp = [5.62, 6.33, 7.33, 7.01, 8.51, 9.80, 9.70, 10.08,
        11.75, 13.74, 16.09, 17.73, 28.47, 44.60, 58.25, 62.67]
uk = [g2y(v) for v in mgbp]

cn_lo, cn_hi = 4254, 4847
cn_obs = [(1753, 4266), (1766, 4254)]

wars = [
    (1740, 1748, "奥地利王位\n继承战争"),
    (1756, 1763, "七年战争"),
    (1775, 1783, "美国\n独立战争"),
    (1793, 1815, "法国革命战争 → 拿破仑战争"),
]

# (年, 标签, 层级 0=上排 1=下排)
events = [
    (1742, "亨茨曼\n坩埚钢", 0),
    (1764, "珍妮\n纺纱机", 1),
    (1769, "水力纺纱机\n瓦特蒸汽机专利", 0),
    (1776, "瓦特机商用\n《国富论》", 1),
    (1785, "动力织机\n科特搅炼法", 0),
    (1793, "轧棉机\n(美国)", 1),
    (1814, "史蒂芬森\n机车", 0),
]

XLIM = (1740, 1820)

# ---------------------------------------------------------------- 画布
fig = plt.figure(figsize=(12.6, 10.2))
fig.patch.set_facecolor("white")
gs = fig.add_gridspec(3, 1, height_ratios=[0.46, 1.55, 1.0], hspace=0.10,
                      left=0.080, right=0.982, top=0.905, bottom=0.098)
ax_lane = fig.add_subplot(gs[0])
ax_rev = fig.add_subplot(gs[1], sharex=ax_lane)
ax_wage = fig.add_subplot(gs[2], sharex=ax_lane)

def base(ax):
    ax.set_xlim(*XLIM)
    ax.set_facecolor("white")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#BFC4C9")
        ax.spines[s].set_linewidth(0.9)

def war_bands(ax):
    for a, b, _ in wars:
        xa, xb = max(a, XLIM[0]), min(b, XLIM[1])
        if xa < xb:
            ax.axvspan(xa, xb, color=WARM, alpha=0.16, lw=0, zorder=1)

# ================================================================ 事件带
ax = ax_lane
ax.set_xlim(*XLIM)
ax.set_facecolor("white")
for s in ("top", "right", "left", "bottom"):
    ax.spines[s].set_visible(False)
ax.set_ylim(0, 1)
ax.set_yticks([])
ax.tick_params(axis="x", bottom=False, labelbottom=False)

war_bands(ax)
for a, b, name in wars:
    xa, xb = max(a, XLIM[0]), min(b, XLIM[1])
    ax.annotate(name, xy=((xa + xb) / 2, 0.03), fontsize=8.6, color="#8A6A50",
                ha="center", va="bottom", linespacing=1.4)

for year, name, lvl in events:
    y0, y1 = (0.60, 0.72) if lvl == 0 else (0.26, 0.38)
    ax.plot([year, year], [y0, y1], color=TXT, lw=1.5, alpha=0.85, zorder=5)
    ax.annotate(f"{year}\n{name}", xy=(year, y1 + 0.02), fontsize=8.4, color=TXT,
                ha="center", va="bottom", linespacing=1.35)

ax.annotate("发明与制度", xy=(XLIM[0] - 1.2, 0.80), fontsize=9, color=MUT,
            ha="right", va="center")
ax.annotate("战争", xy=(XLIM[0] - 1.2, 0.14), fontsize=9, color="#8A6A50",
            ha="right", va="center")

# ================================================================ ① 岁入
ax = ax_rev
base(ax)
war_bands(ax)

ax.fill_between([XLIM[0], XLIM[1]], t2y(cn_lo), t2y(cn_hi),
                color=CN, alpha=0.16, lw=0, zorder=3)
ax.plot([XLIM[0], XLIM[1]], [t2y((cn_lo + cn_hi) / 2)] * 2, color=CN, lw=2.4, zorder=6)
ax.plot([x for x, _ in cn_obs], [t2y(v) for _, v in cn_obs], "o", ms=5.5,
        color=CN, mfc="white", mew=1.6, zorder=7)

ax.plot(yrs, uk, color=UK, lw=2.6, zorder=7)
ax.plot(yrs, uk, "o", ms=4.2, color=UK, mfc="white", mew=1.4, zorder=8)

ax.annotate("战后峰值", xy=(1815, g2y(62.67)), xytext=(-8, -16),
            textcoords="offset points", fontsize=8.7, color=UK,
            ha="right", va="top")

ax.annotate("棘轮效应:战后有小幅回落,但从不回到战前水平\n(皮科克—怀斯曼「位移效应」)",
            xy=(1741, 23.5), fontsize=9.6, color=UK, ha="left", va="bottom",
            linespacing=1.5)

ax.annotate("中国:4,254–4,847 万两\n80 年几乎不动",
            xy=(1768, t2y(4550)), xytext=(1772, 3.5),
            fontsize=10, color=CN, ha="left", va="bottom", linespacing=1.5,
            arrowprops=dict(arrowstyle="-", color=CN, lw=0.9, alpha=0.75,
                            shrinkA=3, shrinkB=7,
                            connectionstyle="angle,angleA=0,angleB=90,rad=4"))

ax.annotate("英国:5.62 → 62.67 百万镑(×11.2)\n其中 1793–1815 一段 ×3.5",
            xy=(1741, 44), fontsize=9.8, color=TXT, ha="left", va="bottom",
            linespacing=1.5)

ax.annotate("英/中 岁入比:0.37(1740)→ 0.77(1780)→ 1.9(1800)→ 4.1(1815)",
            xy=(1742, 33.5), fontsize=9.4, color=TXT, ha="left", va="bottom")

ax.grid(axis="y", color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
ax.tick_params(colors=MUT, labelsize=10, length=3.5, width=0.8)
ax.tick_params(axis="x", labelbottom=False)
ax.set_ylim(0, 78)
ax.yaxis.set_major_locator(MultipleLocator(20))
ax.set_ylabel("岁入(亿克白银)", fontsize=11, color=TXT, labelpad=10)
ax.set_title("① 岁入:每一次跃升都紧跟一场战争;而技术发明的年份并不落在跳点上",
             fontsize=12.2, color=TXT, loc="left", pad=10)

# ================================================================ ② 工资
ax = ax_wage
base(ax)
war_bands(ax)

ax.fill_between([XLIM[0], XLIM[1]], 1.0, 3.3, color=CN, alpha=0.16, lw=0, zorder=3)
ax.plot([XLIM[0], XLIM[1]], [2.15, 2.15], color=CN, lw=2.4, zorder=6)

# 台阶边界取真实分期(1700–49 / 1750–99 / 1800–49),用重复 x 值画出真正的直角台阶
def step(xs, ys):
    X, Y = [], []
    for i in range(len(xs) - 1):
        X += [xs[i], xs[i + 1]]
        Y += [ys[i], ys[i]]
    X.append(xs[-1])
    Y.append(ys[-1])
    return X, Y

for v, lw, ls, alpha in [
    ([10.5, 11.5, 17.7, 17.7], 2.6, "-", 1.0),
    ([7.0, 8.3, 14.6, 14.6], 1.4, (0, (5, 3)), 0.5),
]:
    X, Y = step([1740, 1750, 1800, XLIM[1]], v)
    ax.plot(X, Y, color=UK, lw=lw, ls=ls, alpha=alpha,
            solid_capstyle="butt", zorder=7)
ax.plot([1800], [11.5], "o", ms=5, color=UK, mfc="white", mew=1.5, zorder=8)

ax.annotate("伦敦:10.5 → 11.5 → 17.7 克/日",
            xy=(1801, 17.7), xytext=(1804, 19.0), fontsize=9.5, color=UK,
            ha="left", va="bottom")
ax.annotate("英格兰南部:7.0 → 8.3 → 14.6", xy=(1752, 8.3), xytext=(1756, 9.3),
            fontsize=9.2, color=UK, alpha=0.85, ha="left", va="bottom")
ax.annotate("北京 / 广州:约 1–3.3 克,80 年不变",
            xy=(1770, 4.4), xytext=(1746, 5.3), fontsize=10, color=CN,
            ha="left", va="bottom")

ax.annotate("数据只到 50 年分期:1800 年那一跳的真实位置有 ±25 年误差,\n"
            "不能读成「珍妮机(1764)立刻抬高了工资」",
            xy=(1742, 0.9), fontsize=9.2, color=MUT, ha="left", va="bottom",
            linespacing=1.55)

ax.grid(axis="y", color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
ax.tick_params(colors=MUT, labelsize=10, length=3.5, width=0.8)
ax.set_ylim(0, 23)
ax.yaxis.set_major_locator(MultipleLocator(5))
ax.set_ylabel("日工资(克白银/日)", fontsize=11, color=TXT, labelpad=10)
ax.set_title("② 工资:非熟练工人,50 年分期均值——只能看到台阶,看不到年际波动",
             fontsize=12.2, color=TXT, loc="left", pad=10)
ax.set_xlabel("年份", fontsize=11, color=TXT, labelpad=9)
ax.xaxis.set_major_locator(MultipleLocator(10))
ax.xaxis.set_minor_locator(MultipleLocator(5))

# ---------------------------------------------------------------- 图题与注
fig.suptitle("拐点放大:1740–1820 —— 财政的节奏跟着战争走,而发明不落在跳点上",
             fontsize=15.5, color="#111111", x=0.048, y=0.968, ha="left")

fig.text(0.048, 0.013,
         "来源:O'Brien 1988(英国岁入,五年均值净入库);《清实录》系 /《清史稿·食货志》(中国官方岁入);"
         "Broadberry & Gupta、Allen et al.(非熟练工人工资)。换算:1 两 = 37 g 银,1 英镑 = 111 g 银。\n"
         "浅褐色块为战争时期。中国岁入为官方账面数,不含未入国库的火耗与陋规。"
         "工资为 50 年分期均值,台阶位置不代表精确的年度断裂。",
         fontsize=8.5, color=MUT, ha="left", va="bottom", linespacing=1.65)

out = pathlib.Path(__file__).resolve().parent.parent / "media" / "拐点放大图-1740-1820.png"
out.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out, dpi=200, facecolor="white")
print("saved:", out)
