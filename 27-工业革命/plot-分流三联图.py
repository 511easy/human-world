#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
中英"分流"三联图(1680–1820):财政岁入 · 日工资 · 国债负担

输出:media/中英分流三联图-1680-1820.png

数据来源与口径见 27-工业革命/10-量化附录.md:
  - 岁入  英国:O'Brien, The Political Economy of British Taxation 1660-1815,
          Econ. Hist. Rev. 41(1), 1988, Table 2(五年均值,净入库)。
          中国:Peer Vries, Public Finance in China and Britain in the Long
          Eighteenth Century, LSE Economic History WP 167(按朝代的官方岁入均值)。
  - 工资  Broadberry & Gupta, Table 1;Allen et al., Wages, Prices, and Living
          Standards in China, Japan, and Europe(50 年分期均值 -> 阶梯)。
  - 国债  Barro (1987);Vries, LSE WP 167;OBR, 300 Years of UK Public Finance Data。

换算:1 两 = 37 g 银;1 英镑 = 111 g 银。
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

CN, UK, MUT = "#C4553B", "#2E5C8A", "#6B6B6B"
GRID, TXT = "#E3E5E8", "#2B2B2B"

TAEL_G, GBP_G = 37.0, 111.0

def tael_to_yi(t):   # 万两      -> 亿克银
    return t * 1e4 * TAEL_G / 1e8

def gbp_to_yi(m):    # 百万英镑  -> 亿克银
    return m * 1e6 * GBP_G / 1e8

# ---------------------------------------------------------------- 数据
uk_years = [1685, 1690, 1695, 1700, 1705, 1710, 1715, 1720, 1725, 1730, 1735,
            1740, 1745, 1750, 1755, 1760, 1765, 1770, 1775, 1780, 1785, 1790,
            1795, 1800, 1805, 1810, 1815]
uk_mgbp = [1.39, 2.05, 3.99, 4.40, 5.22, 5.13, 5.51, 5.81, 5.70, 6.04, 5.50,
           5.62, 6.33, 7.33, 7.01, 8.51, 9.80, 9.70, 10.08, 11.75, 13.74, 16.09,
           17.73, 28.47, 44.60, 58.25, 62.67]
uk_rev = [gbp_to_yi(v) for v in uk_mgbp]

# 中国官方岁入:万两。每段 (起, 止, 低, 高)
cn_steps = [
    (1680, 1722, 3500, 3500),   # 康熙朝均值
    (1722, 1735, 4000, 4000),   # 雍正朝均值
    (1735, 1795, 4300, 4800),   # 乾隆朝
    (1795, 1820, 4300, 4400),   # 1790s—道光前基本持平
]

bins = [(1680, 1700), (1700, 1750), (1750, 1800), (1800, 1820)]
london = [9.7, 10.5, 11.5, 17.7]
s_eng  = [5.6, 7.0, 8.3, 14.6]
bj_lo, bj_hi = 1.0, 3.3

debt_x = [1692, 1700, 1784, 1792, 1815]
debt_y = [5, 22, 215, 122, 222]

XLIM = (1680, 1820)

def cn_mid(x):
    for a, b, lo, hi in cn_steps:
        if a <= x < b:
            return (lo + hi) / 2
    return (cn_steps[-1][2] + cn_steps[-1][3]) / 2

# 交叉点:英国曲线与"中国区间中值"的交点
x_cross, y_cross = None, None
for i in range(len(uk_years) - 1):
    x0, x1 = uk_years[i], uk_years[i + 1]
    y0, y1 = uk_rev[i], uk_rev[i + 1]
    c0, c1 = tael_to_yi(cn_mid(x0)), tael_to_yi(cn_mid(x1))
    d0, d1 = y0 - c0, y1 - c1
    if d0 < 0 <= d1:
        t = -d0 / (d1 - d0)
        x_cross = x0 + t * (x1 - x0)
        y_cross = y0 + t * (y1 - y0)
        break

# ---------------------------------------------------------------- 画布
fig, axes = plt.subplots(3, 1, figsize=(11.6, 10.8), sharex=True,
                         gridspec_kw=dict(height_ratios=[1.05, 1.0, 0.9], hspace=0.17))
fig.patch.set_facecolor("white")

def style(ax, ylabel, title):
    ax.set_xlim(*XLIM)
    ax.set_facecolor("white")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#BFC4C9")
        ax.spines[s].set_linewidth(0.9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUT, labelsize=10, length=3.5, width=0.8)
    ax.set_ylabel(ylabel, fontsize=11, color=TXT, labelpad=9)
    ax.set_title(title, fontsize=12.5, color=TXT, loc="left", pad=10)

# ---------------------------------------------------------------- ① 岁入
ax = axes[0]

prev = None
for a, b, lo, hi in cn_steps:
    xa, xb = max(a, XLIM[0]), min(b, XLIM[1])
    if xa >= xb:
        continue
    ym = tael_to_yi((lo + hi) / 2)
    ax.plot([xa, xb], [ym, ym], color=CN, lw=2.3, solid_capstyle="butt", zorder=5)
    if hi > lo:
        ax.fill_between([xa, xb], [tael_to_yi(lo)] * 2, [tael_to_yi(hi)] * 2,
                        color=CN, alpha=0.18, lw=0, zorder=3)
    if prev is not None and abs(prev - ym) > 0.4:
        ax.plot([xa, xa], [prev, ym], color=CN, lw=2.3, zorder=5)
    prev = ym

ax.plot(uk_years, uk_rev, color=UK, lw=2.3, zorder=6)
ax.plot([uk_years[-1]], [uk_rev[-1]], "o", ms=6, color=UK, zorder=7)

ax.axvline(x_cross, color=MUT, lw=1.0, ls=(0, (4, 3)), zorder=2)
ax.plot([x_cross], [y_cross], "o", ms=7.5, mfc="white", mec=MUT, mew=1.5, zorder=8)
ax.annotate(f"约 {x_cross:.0f} 年\n英国税收总额首次超过中国",
            xy=(x_cross, y_cross), xytext=(1722, 40),
            fontsize=10, color=TXT, ha="left", va="bottom", linespacing=1.5,
            arrowprops=dict(arrowstyle="-", color=MUT, lw=0.9,
                            shrinkA=2, shrinkB=7,
                            connectionstyle="angle,angleA=0,angleB=68,rad=4"))

ax.annotate("英国:1685 年 139 万镑 → 1815 年 6,267 万镑\n"
            "名义 45 倍 / 实际 15–18 倍",
            xy=(1804, gbp_to_yi(44.6)), xytext=(1698, 66),
            fontsize=10, color=UK, ha="left", va="top", linespacing=1.5,
            arrowprops=dict(arrowstyle="-", color=UK, lw=0.9, alpha=0.75,
                            shrinkA=3, shrinkB=4,
                            connectionstyle="angle,angleA=0,angleB=-60,rad=6"))

ax.annotate("中国:约 3,500 → 4,800 万两\n(康熙到乾隆,百余年几乎不变)",
            xy=(1770, tael_to_yi(4550)), xytext=(1798, 5.2),
            fontsize=10, color=CN, ha="right", va="bottom", linespacing=1.5,
            arrowprops=dict(arrowstyle="-", color=CN, lw=0.9, alpha=0.75,
                            shrinkA=3, shrinkB=5,
                            connectionstyle="angle,angleA=0,angleB=90,rad=4"))

ax.annotate("英国 ÷ 中国:0.12(1685)→ 0.78(1780)→ 4.3(1815)",
            xy=(1800, gbp_to_yi(28.47)), xytext=(1774, 44),
            fontsize=9.6, color=TXT, ha="left", va="bottom",
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="none", alpha=0.85))

style(ax, "岁入(亿克白银)", "① 国家的汲取能力")
ax.set_ylim(0, 88)
ax.yaxis.set_major_locator(MultipleLocator(20))

# 两段加速比:1685–1760 缓慢,1760–1815 急剧
for x0, x1, ratio, phase in [(1685, 1760, "×6.1", "缓慢拉开"),
                             (1760, 1815, "×7.4", "急剧反转")]:
    ax.annotate("", xy=(x0, 80), xytext=(x1, 80),
                arrowprops=dict(arrowstyle="<->", color=MUT, lw=1.0, alpha=0.7))
    ax.annotate(ratio, xy=((x0 + x1) / 2, 80), xytext=(0, -13),
                textcoords="offset points", fontsize=9.3, color=MUT,
                ha="center", va="top")
    ax.annotate(phase, xy=((x0 + x1) / 2, 80), xytext=(0, 5),
                textcoords="offset points", fontsize=9, color=MUT,
                ha="center", va="bottom")

# ---------------------------------------------------------------- ② 工资
ax = axes[1]

def steps(vals):
    xs, ys = [], []
    for (a, b), v in zip(bins, vals):
        xs += [a, b]
        ys += [v, v]
    return xs, ys

xs, ys = steps(london)
ax.plot(xs, ys, color=UK, lw=2.3, zorder=6)
xs, ys = steps(s_eng)
ax.plot(xs, ys, color=UK, lw=1.4, ls=(0, (5, 3)), alpha=0.5, zorder=5)

ax.fill_between([XLIM[0], XLIM[1]], bj_lo, bj_hi, color=CN, alpha=0.18, lw=0, zorder=3)
ax.plot([XLIM[0], XLIM[1]], [(bj_lo + bj_hi) / 2] * 2, color=CN, lw=2.3, zorder=6)

ax.annotate("伦敦(高工资 → 值得用机器替代人)",
            xy=(1801, 17.9), xytext=(1697, 12.4),
            fontsize=10, color=UK, ha="left", va="bottom",
            arrowprops=dict(arrowstyle="-", color=UK, lw=0.9, alpha=0.7,
                            shrinkA=3, shrinkB=3))
ax.annotate("英格兰南部", xy=(1712, 7.15), fontsize=9.5, color=UK,
            alpha=0.85, ha="left", va="bottom")
ax.annotate("北京 / 广州:约 1–3 克,两百年无上升趋势",
            xy=(1752, 4.35), fontsize=10, color=CN, ha="left", va="bottom")

ax.annotate("伦敦 ÷ 北京:约 3 倍(1700)→ 约 5.5 倍(1800)",
            xy=(1684, 19.4), fontsize=9.6, color=TXT, ha="left", va="bottom",
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="none", alpha=0.9))

style(ax, "日工资(克白银/日)", "② 劳动的价格(50 年分期均值,故呈阶梯)")
ax.set_ylim(0, 21.5)
ax.yaxis.set_major_locator(MultipleLocator(5))

# ---------------------------------------------------------------- ③ 国债
ax = axes[2]

ax.plot([XLIM[0], XLIM[1]], [0, 0], color=CN, lw=2.3, zorder=6)
ax.annotate("中国:无国债市场\n(无主权债、无二级市场、无风险利率)",
            xy=(1712, 0), xytext=(1688, 235),
            fontsize=10, color=CN, ha="left", va="top", linespacing=1.5,
            arrowprops=dict(arrowstyle="-", color=CN, lw=0.9, alpha=0.75,
                            shrinkA=3, shrinkB=5,
                            connectionstyle="angle,angleA=0,angleB=80,rad=6"))

ax.plot(debt_x, debt_y, color=UK, lw=2.3, zorder=6)
ax.plot(debt_x, debt_y, "o", ms=5.5, color=UK, mfc="white", mew=1.6, zorder=7)
ax.vlines([1815], 180, 226, color=UK, lw=5.5, alpha=0.2, zorder=4)

for x, y, s, dx, dy, ha in [
    (1692, 5, "5%", 4, 9, "left"),
    (1700, 22, "22%", 4, 9, "left"),
    (1784, 215, "215%", 4, 9, "left"),
    (1792, 122, "122%", 4, 9, "left"),
    (1815, 222, "222%", -5, 9, "right"),
]:
    ax.annotate(s, xy=(x, y), xytext=(dx, dy), textcoords="offset points",
                fontsize=9.8, color=UK, ha=ha, va="bottom")
ax.annotate("1815 年区间 180–226%\n1821 年峰值 268%",
            xy=(1812, 205), fontsize=9.3, color=MUT, ha="right", va="top",
            linespacing=1.5)

style(ax, "国债 / 国民收入(%)", "③ 能不能向未来借钱")
ax.set_ylim(-8, 295)
ax.yaxis.set_major_locator(MultipleLocator(100))
ax.set_xlabel("年份", fontsize=11, color=TXT, labelpad=9)
ax.xaxis.set_major_locator(MultipleLocator(20))
ax.xaxis.set_minor_locator(MultipleLocator(10))

# ---------------------------------------------------------------- 图题与脚注
fig.suptitle("“分流”在时间轴上加速:中英财政 · 工资 · 国债(1680–1820)",
             fontsize=15.5, color="#111111", x=0.058, y=0.972, ha="left")

fig.text(0.058, 0.013,
         "来源:O'Brien 1988(英国税收,五年均值净入库);Peer Vries, LSE WP 167(中国官方岁入);"
         "Broadberry & Gupta、Allen et al.(工资);Barro 1987、OBR(国债)。\n"
         "换算:1 两 = 37 g 银,1 英镑 = 111 g 银。阴影为史料区间"
         "(中国岁入 4,300–4,800 万两;京广工资 1–3.3 克;1815 年英国国债 180–226%)。"
         "中国岁入为官方账面数,不含火耗、陋规等未入国库的部分。",
         fontsize=8.5, color=MUT, ha="left", va="bottom", linespacing=1.65)

fig.subplots_adjust(left=0.088, right=0.978, top=0.925, bottom=0.108)

out = pathlib.Path(__file__).resolve().parent.parent / "media" / "中英分流三联图-1680-1820.png"
out.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out, dpi=200, facecolor="white")
print("saved:", out, "| cross:", round(x_cross, 1), round(y_cross, 2))
