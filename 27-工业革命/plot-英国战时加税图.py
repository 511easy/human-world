#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
英国税收曲线 + 每场战争的加税幅度柱状图

输出:media/英国战时加税图-1685-1815.png

口径与出处见 27-工业革命/10-量化附录.md 第二、四节:
  O'Brien, The Political Economy of British Taxation 1660-1815,
  Econ. Hist. Rev. 41(1), 1988, Table 2 —— 中央税收净入库、五年均值(1815 为三年均值),
  分「当期价格(名义)」与「按同表批发物价指数折算(实际,1660-1820,1665≈1.00)」两列。

指标定义:
  窗口净增幅 = 战前最后一个五年均值点 → 战后第一个五年均值点。
  它同时含「战时加税」与「战后税基不回退(棘轮)」两部分,因而正是「位移效应」的净度量。

战后回落的旁证(口径不同,仅作注记):
  ukpublicrevenue.co.uk 中央政府总收入:1815 77.90 → 1820 58.10 百万英镑(降 25.4%);
  1816 年 Pitt 的战时所得税被废除,每年减少约 1870 万英镑(Hansard, 1819-06-07)。
"""
import math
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

UK, UK2, TXT = "#2E5C8A", "#7FA3C4", "#2B2B2B"
MUT, WARM, GRID, CN = "#6B6B6B", "#A8846A", "#E4E6E9", "#C4553B"

yrs = [1685, 1690, 1695, 1700, 1705, 1710, 1715, 1720, 1725, 1730, 1735,
       1740, 1745, 1750, 1755, 1760, 1765, 1770, 1775, 1780, 1785, 1790,
       1795, 1800, 1805, 1810, 1815]
nom = [1.39, 2.05, 3.99, 4.40, 5.22, 5.13, 5.51, 5.81, 5.70, 6.04, 5.50,
       5.62, 6.33, 7.33, 7.01, 8.51, 9.80, 9.70, 10.08, 11.75, 13.74, 16.09,
       17.73, 28.47, 44.60, 58.25, 62.67]
real = [1.49, 3.05, 3.53, 4.23, 5.61, 4.71, 5.46, 5.93, 5.53, 6.29, 5.79,
        5.50, 6.66, 7.12, 6.49, 8.34, 8.44, 8.15, 7.94, 9.79, 10.49, 11.74,
        10.81, 14.02, 21.86, 23.97, 28.23]
D, R = dict(zip(yrs, nom)), dict(zip(yrs, real))

# (标签, 起, 止, 战前节点, 战后节点)
wars = [
    ("九年战争\n1689–1697", 1689, 1697, 1685, 1700),
    ("西班牙王位继承\n1702–1713", 1702, 1713, 1700, 1715),
    ("奥地利王位继承\n1740–1748", 1740, 1748, 1735, 1750),
    ("七年战争\n1756–1763", 1756, 1763, 1755, 1765),
    ("美国独立战争\n1775–1783", 1775, 1783, 1770, 1785),
    ("法国革命战争\n→ 拿破仑 1793–1815", 1793, 1815, 1790, 1815),
]

rows = []
for name, a, b, pre, post in wars:
    rows.append(dict(name=name, a=a, b=b, pre=pre, post=post,
                     pv=D[pre], qv=D[post],
                     gn=D[post] / D[pre] - 1, gr=R[post] / R[pre] - 1,
                     yr=D[post] / D[pre] ** 1))

# 战争窗口 vs 和平间隙(名义,取对数以便加总)
# 窗口 = 战前节点 → 战后节点;和平间隙 = 上一个窗口终点 → 下一个窗口起点
win_years = sum(r["post"] - r["pre"] for r in rows)          # 窗口跨越的年数
war_years = sum(w[2] - w[1] for w in wars)                   # 实际交战年数
log_tot = math.log(D[1815] / D[1685])
log_win = sum(math.log(r["qv"] / r["pv"]) for r in rows)
gap_years = (1815 - 1685) - win_years
log_gap = log_tot - log_win
g_war = math.exp(log_win / win_years) - 1
g_gap = math.exp(log_gap / gap_years) - 1
share_war = log_win / log_tot

# ---------------------------------------------------------------- 画布
fig = plt.figure(figsize=(12.8, 10.4))
fig.patch.set_facecolor("white")
gs = fig.add_gridspec(2, 1, height_ratios=[1.6, 1.0], hspace=0.34,
                      left=0.082, right=0.978, top=0.902, bottom=0.115)
ax = fig.add_subplot(gs[0])
axb = fig.add_subplot(gs[1])

XLIM = (1685, 1815)

# ================================================================ ① 曲线
ax.set_xlim(*XLIM)
ax.set_facecolor("white")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#BFC4C9")
    ax.spines[s].set_linewidth(0.9)

for w in wars:
    ax.axvspan(w[1], w[2], color=WARM, alpha=0.16, lw=0, zorder=1)

ax.plot(yrs, nom, color=UK, lw=2.7, zorder=6, label="当期价格(名义)")
ax.plot(yrs, real, color=UK2, lw=1.9, ls=(0, (6, 3)), zorder=5,
        label="折算为 1685 年物价(实际)")

# 每个窗口的净增幅:用弧形箭头连起「战前」与「战后」两个五年均值点
offsets = {0: (0, 12), 1: (0, 12), 2: (0, 12), 3: (0, 12), 4: (0, 12), 5: (-10, 8)}
for i, r in enumerate(rows):
    ax.annotate("", xy=(r["post"], r["qv"]), xytext=(r["pre"], r["pv"]),
                arrowprops=dict(arrowstyle="-|>", color=CN, lw=1.25,
                                alpha=0.72, shrinkA=3, shrinkB=5,
                                connectionstyle="arc3,rad=-0.2"), zorder=8)
    ax.plot([r["pre"], r["post"]], [r["pv"], r["qv"]], "o", ms=4.6,
            color=CN, zorder=9)
    mx, my = (r["pre"] + r["post"]) / 2, (r["pv"] + r["qv"]) / 2
    dx, dy = offsets[i]
    ax.annotate(f"+{r['gn']*100:.0f}%", xy=(mx, my), xytext=(dx, dy),
                textcoords="offset points", fontsize=10.6, color=CN,
                ha="center", va="bottom", zorder=10,
                bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.82))

ax.annotate("62.67\n(1815)", xy=(1815, 62.67), xytext=(-8, 2),
            textcoords="offset points", fontsize=9.6, color=UK,
            ha="right", va="bottom", linespacing=1.4)
ax.annotate("1.39\n(1685)", xy=(1685, 1.39), xytext=(9, -2),
            textcoords="offset points", fontsize=9.6, color=UK,
            ha="left", va="bottom", linespacing=1.4)

ax.annotate("红色箭头 = 该战争的窗口净增幅\n(战前五年均值 → 战后五年均值)",
            xy=(0.352, 0.735), xycoords="axes fraction", fontsize=9.4,
            color=CN, ha="left", va="top", linespacing=1.6)

box = (f"{win_years} 年在打仗(占 130 年的 {win_years/(1815-1685)*100:.0f}%)\n"
       f"战争年份年均增速 {g_war*100:.1f}% · 和平年份 {g_peace*100:.1f}%\n"
       f"战争窗口解释了全部名义增长的 {share_war*100:.0f}%")
ax.annotate(box, xy=(0.014, 0.50), xycoords="axes fraction", fontsize=9.6,
            color=TXT, ha="left", va="top", linespacing=1.75,
            bbox=dict(boxstyle="round,pad=0.5", fc="#F7F8FA", ec="#DDE1E6", lw=0.8))

ax.grid(axis="y", color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
ax.tick_params(colors=MUT, labelsize=10, length=3.5, width=0.8)
ax.set_ylim(0, 78)
ax.yaxis.set_major_locator(MultipleLocator(10))
ax.xaxis.set_major_locator(MultipleLocator(20))
ax.set_ylabel("中央税收(百万英镑)", fontsize=11, color=TXT, labelpad=10)
ax.set_title("英国税收曲线:每一次永久性抬升都发生在战争窗口内,和平年代几乎水平",
             fontsize=12.4, color=TXT, loc="left", pad=10)
ax.legend(loc="upper left", frameon=False, fontsize=9.5, labelcolor=TXT,
          handlelength=2.4, bbox_to_anchor=(0.012, 0.995))

# ================================================================ ② 柱状
labels = [r["name"] for r in rows]
gns = [r["gn"] * 100 for r in rows]
grs = [r["gr"] * 100 for r in rows]

xpos = list(range(len(rows)))
w = 0.33
b1 = axb.bar([x - w / 2 - 0.012 for x in xpos], gns, width=w, color=UK,
             zorder=4, label="当期价格(名义)")
b2 = axb.bar([x + w / 2 + 0.012 for x in xpos], grs, width=w, color=UK2,
             zorder=4, label="折算为 1685 年物价(实际)")

for rect, v in list(zip(b1, gns)) + list(zip(b2, grs)):
    axb.annotate(f"{v:.0f}%", xy=(rect.get_x() + rect.get_width() / 2, v),
                 xytext=(0, 4), textcoords="offset points", fontsize=9.6,
                 color=TXT, ha="center", va="bottom")

for s in ("top", "right"):
    axb.spines[s].set_visible(False)
for s in ("left", "bottom"):
    axb.spines[s].set_color("#BFC4C9")
    axb.spines[s].set_linewidth(0.9)
axb.set_facecolor("white")
axb.grid(axis="y", color=GRID, linewidth=0.8)
axb.set_axisbelow(True)
axb.tick_params(colors=MUT, labelsize=9.6, length=0)
axb.set_xticks(xpos)
axb.set_xticklabels(labels, fontsize=9.3, color=TXT, linespacing=1.55)
axb.set_ylim(0, 345)
axb.yaxis.set_major_locator(MultipleLocator(100))
axb.set_ylabel("窗口净增幅(%)", fontsize=11, color=TXT, labelpad=10)
axb.set_title("单场战争的净增幅:拿破仑战争 ≈ 美国独立战争的 7 倍(名义),占全部增长的 36%",
              fontsize=12.4, color=TXT, loc="left", pad=10)
axb.legend(loc="upper left", frameon=False, fontsize=9.4, labelcolor=TXT,
           handlelength=1.6, ncol=2)

axb.annotate("战后确有回落:1816 年废除战时所得税,\n"
             "总收入 1815 年 7,790 万 → 1820 年 5,810 万英镑(降 25%),\n"
             "但仍是 1790 年的 3.6 倍——「棘轮」只吐回一小部分",
             xy=(0.985, 0.62), xycoords="axes fraction", fontsize=9.2,
             color=MUT, ha="right", va="top", linespacing=1.65,
             bbox=dict(boxstyle="round,pad=0.45", fc="#F7F8FA", ec="#DDE1E6", lw=0.8))

# ---------------------------------------------------------------- 图题与注
fig.suptitle("加税幅度:战争是英国财政国家唯一的「增长引擎」",
             fontsize=15.5, color="#111111", x=0.046, y=0.966, ha="left")

fig.text(0.046, 0.013,
         "数据:O'Brien 1988, Table 2(中央税收净入库,五年均值,1815 年为三年均值;物价指数同表)。"
         "「窗口净增幅」= 战前最后一个五年均值点 → 战后第一个五年均值点,故已包含战时加税与战后棘轮两部分。\n"
         "注:1815 是序列终点,拿破仑战争的「战后」无法用同表观测,右下回落数据取自另一序列"
         "(ukpublicrevenue.co.uk 中央政府总收入,含毛额),口径不同,仅作方向性旁证。",
         fontsize=8.5, color=MUT, ha="left", va="bottom", linespacing=1.7)

out = pathlib.Path(__file__).resolve().parent.parent / "media" / "英国战时加税图-1685-1815.png"
out.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out, dpi=200, facecolor="white")

print("saved:", out)
for r in rows:
    print(f"{r['name'].replace(chr(10),' '):34s} {r['pre']}->{r['post']}  "
          f"名义+{r['gn']*100:6.1f}%  实际+{r['gr']*100:6.1f}%")
print(f"战争年数 {win_years}/130 = {win_years/130*100:.0f}%")
print(f"战争期年均 {g_war*100:.2f}%  和平期年均 {g_peace*100:.2f}%")
print(f"战争窗口解释名义增长 {share_war*100:.1f}%  (和平期贡献 {100-share_war*100:.1f}%)")
print(f"拿破仑/美国独立 = {(D[1815]/D[1790])/(D[1785]/D[1770]):.1f}x")
print(f"拿破仑/七年     = {(D[1815]/D[1790])/(D[1765]/D[1755]):.1f}x")
