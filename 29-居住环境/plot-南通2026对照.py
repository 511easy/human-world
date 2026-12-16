#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
"2026 南通 vs 历朝历代"三联图

输出:29-居住环境/assets/01-南通2026-粮食工资与住房.png
      29-居住环境/assets/02-南通2026-生存指标.png

三块内容:
  ① 一天的劳动能买回多少公斤米(粮食工资)   —— 唯一能跨两千年对齐的尺子
  ② 买 1 平方米要工作多少天(工作日/㎡)      —— 住的口径,Raff-Wachter-颜色 的方法
  ③ 五岁前死亡概率(对数轴)                  —— 生存层最硬的指标

数据来源见同目录 南通2026-压力与幸福感历代对照.md 的"材料来源"一节。
所有区间都按史料带画成竖条,不取单点 —— 古代物价是区间,不是点。
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter
import pathlib

plt.rcParams["font.sans-serif"] = [
    "Hiragino Sans GB", "STHeiti", "Songti SC", "PingFang SC",
    "Heiti SC", "Arial Unicode MS",
]
plt.rcParams["axes.unicode_minus"] = False

# 配色:沿用 27-工业革命 那套(中国暖红 / 现代冷蓝 / 中性灰)
CN, NOW, MUT = "#C4553B", "#2E5C8A", "#6B6B6B"
GRID, TXT = "#E3E5E8", "#2B2B2B"

OUT = pathlib.Path(__file__).resolve().parent / "assets"

# ================================================================ 数据
# ① 粮食工资:一天劳动能买多少公斤米。区间 = 史料分歧 + 丰歉差异
grain = [
    # 标签,      低,   高,   证据强度   ("估"/"弱" → 虚线＋标〔估〕)
    ("汉\n(前1C·居延)",   1.5,  3.5, "中"),
    ("宋\n(11C·汴京)",    9.0, 22.0, "中"),
    ("明\n(16C·江南)",    4.0,  7.5, "估"),
    ("清\n(18C·江南)",    0.8,  3.5, "强"),
    ("民国\n(1926·北平)", 3.0,  6.0, "估"),
    ("2026\n南通·城镇",  34.0, 38.0, "强"),
]

# ② 买 1 ㎡ 要工作多少天
per_m2 = [
    # 标签,            低,    高,     证据强度
    ("清中期\n北京",      4.5,  11.0, "强"),
    ("北京\n2002",       73.0,  73.0, "强"),
    ("北京\n2011",      120.0, 120.0, "强"),
    ("南通2026\n二手",   50.0,  54.0, "中"),
    ("南通2026\n新房",   75.0,  79.0, "中"),
]

# ③ 五岁前死亡概率(‰,对数轴)
survive = [
    ("古代中国\n(估算)",  330.0, 380.0, "弱"),
    ("民国\n(估算)",      180.0, 240.0, "弱"),
    ("南通\n2020",          3.38,  3.38, "强"),
]

# ================================================================
def style(ax, title, ylabel=None):
    ax.set_facecolor("white")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#BFC4C9")
        ax.spines[s].set_linewidth(0.9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUT, labelsize=9.5, length=3.5, width=0.8)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=10.5, color=TXT, labelpad=9)
    ax.set_title(title, fontsize=12, color=TXT, loc="left", pad=10)


def band_panel(ax, data, color_last=NOW, unit_fmt="{:.0f}", logy=False):
    """区间竖条 + 中值点。最后一项用现代色;弱证据画虚线并在标注后加〔估〕。"""
    n = len(data)
    xs = list(range(n))
    for i, (lab, lo, hi, ev) in enumerate(data):
        c = color_last if i == n - 1 else CN
        est = ev in ("弱", "估")
        if hi > lo:
            ax.plot([i, i], [lo, hi], color=c, lw=5.0, solid_capstyle="round",
                    alpha=0.30, zorder=4,
                    ls=(0, (1.6, 1.4)) if est else "-")
        mid = (lo + hi) / 2
        ax.plot([i], [mid], "o", ms=7, color=c, zorder=6,
                mfc="white" if hi > lo else c, mew=1.7)
        txt = f"{lo:.0f}–{hi:.0f}" if hi > lo else f"{hi:.0f}"
        if est:
            txt += "〔估〕"
        ax.annotate(txt, xy=(i, hi), xytext=(0, 9), textcoords="offset points",
                    fontsize=8.8, color=c if i == n - 1 else TXT,
                    ha="center", va="bottom",
                    fontweight="bold" if i == n - 1 else "normal")
    ax.set_xticks(xs)
    ax.set_xticklabels([d[0] for d in data], fontsize=9.2, color=TXT, linespacing=1.45)
    ax.set_xlim(-0.6, n - 0.4)
    if logy:
        ax.set_yscale("log")


# ================================================================ 图 1:三块并排
fig, axes = plt.subplots(1, 3, figsize=(15.4, 6.4),
                         gridspec_kw=dict(width_ratios=[1.15, 1.0, 1.0], wspace=0.30))
fig.patch.set_facecolor("white")

# ---- ① 粮食工资
ax = axes[0]
band_panel(ax, grain)
style(ax, "① 一天的劳动,能买回多少公斤米", "公斤米 / 日")
ax.set_ylim(0, 52)
ax.annotate("粮食工资是唯一能跨两千年对齐的尺子:\n"
            "它不依赖现代统计,只要工资记录和粮价记录。",
            xy=(0.02, 0.985), xycoords="axes fraction", fontsize=9.4, color=MUT,
            va="top", ha="left", linespacing=1.6)
ax.annotate("宋高于清,是反直觉的一行:\n清代人口 4 亿,人均耕地只剩 1.7 亩,\n"
            "粮价长期上行而工价不动。",
            xy=(1, 20.0), xytext=(1.55, 43.0), fontsize=8.9, color=CN,
            ha="left", va="top", linespacing=1.6,
            arrowprops=dict(arrowstyle="-", color=CN, lw=0.9, alpha=0.6,
                            shrinkA=2, shrinkB=6,
                            connectionstyle="angle,angleA=0,angleB=75,rad=5"))
ax.annotate("34–38 公斤", xy=(5, 38), xytext=(0, 15), textcoords="offset points",
            fontsize=9.6, color=NOW, ha="center", va="bottom", fontweight="bold")
ax.annotate("只比宋高 2–4 倍,\n不是几十倍", xy=(5, 34), xytext=(-10, -26),
            textcoords="offset points", fontsize=8.6, color=NOW,
            ha="right", va="top", linespacing=1.5)

# ---- ② 工作日 / ㎡
ax = axes[1]
band_panel(ax, per_m2)
style(ax, "② 买 1 ㎡ 要工作多少天", "工作日 / ㎡")
ax.set_ylim(0, 140)
ax.annotate("口径来自 Raff–Wachter–颜色(2013):\n498 份北京房契,换算成\"工作日/㎡\",\n"
            "比换算成银两可靠得多。",
            xy=(0.03, 0.965), xycoords="axes fraction", fontsize=9.4, color=MUT,
            va="top", ha="left", linespacing=1.6)
ax.annotate("南通 52 日,\n是北京 2011 年的 43%",
            xy=(3, 54), xytext=(1.45, 100), fontsize=9.2, color=NOW,
            ha="left", va="top", linespacing=1.6,
            arrowprops=dict(arrowstyle="-", color=NOW, lw=0.9, alpha=0.7,
                            shrinkA=2, shrinkB=7,
                            connectionstyle="angle,angleA=0,angleB=-70,rad=5"))

# ---- ③ 五岁前死亡概率
ax = axes[2]
band_panel(ax, survive, logy=True)
style(ax, "③ 五岁前死亡的概率(对数轴)", "‰")
ax.set_ylim(1, 1400)
ax.set_yticks([1, 3, 10, 30, 100, 300, 1000])
ax.yaxis.set_major_formatter(FuncFormatter(
    lambda v, p: {1: "0.1%", 3: "0.3%", 10: "1%", 30: "3%",
                  100: "10%", 300: "30%", 1000: "100%"}.
    get(int(v), f"{v:.0f}‰")))
ax.annotate("这是全部指标里差距最大的一项:\n"
            "约 100 倍。",
            xy=(0.03, 0.40), xycoords="axes fraction", fontsize=9.6, color=TXT,
            va="top", ha="left", linespacing=1.6,
            bbox=dict(boxstyle="round,pad=0.45", fc="#FBEEE9", ec=CN, lw=0.8, alpha=0.95))
ax.annotate("3.38‰", xy=(2, 3.38), xytext=(-6, -20), textcoords="offset points",
            fontsize=9.4, color=NOW, ha="right", va="top", fontweight="bold")

fig.suptitle("两千年里,普通人手里的东西变了多少:粮食工资 · 住房 · 活下去",
             fontsize=15, color="#111111", x=0.045, y=0.975, ha="left")

fig.text(0.045, 0.028,
         "来源:汉(居延汉简)、宋(程民生《宋代物价研究》)、清(清代前期江南劳动力市场研究)、"
         "民国(陶孟和 1926 北平调查);房契(吴丽平 1,200 余件;Raff-Wachter-颜色 2013);"
         "南通(2025 年统计公报、2026 年 12 月挂牌价、卫健委\"十四五\"规划)。\n"
         "竖条为史料区间,圆点为区间中值;深蓝为 2026 年南通。空心圆 = 有区间(史料分歧或丰歉差异),实心圆 = 单一数值。\n"
         "粮食工资只反映主食购买力,不含住房、医疗、教育 —— 它测\"能不能吃饱\",不测\"过得好不好\"。"
         "5 岁前死亡的古代端由模型生命表反推,不是实测,故只给区间、不给单点。",
         fontsize=8.4, color=MUT, ha="left", va="bottom", linespacing=1.7)

fig.subplots_adjust(left=0.055, right=0.982, top=0.885, bottom=0.155)
OUT.mkdir(parents=True, exist_ok=True)
p1 = OUT / "01-南通2026-粮食工资与住房.png"
fig.savefig(p1, dpi=200, facecolor="white")
print("saved:", p1)


# ================================================================ 图 2:五层压力雷达式的"倍数条"
fig2, ax = plt.subplots(figsize=(12.4, 5.8))
fig2.patch.set_facecolor("white")

layers = [
    # 名称,                      现代/古代的倍数(>1 = 现代更重, <1 = 古代更重), 说明
    ("① 生存压力\n(5 岁前死亡风险)", 0.010, "330‰ → 3.38‰(南通 2020)"),
    ("② 税负压力\n(交出去的占收成/收入)", 0.30, "古代 1/3–1/2 → 南通 10–15%"),
    ("③ 住房压力\n(买 1 ㎡ 需工作日)", 6.50, "清中期 4.5–11 日 → 南通 52 日(质量不可比)"),
    ("④ 时间压力\n(一年劳动多少小时)", 1.55, "年劳动 150–200 天(有农闲)→ 周均 48.6 小时(无农闲)"),
    ("⑤ 竞争压力\n(参与竞争的人占多少)", 4.50, "识字 10–20% → 高考录取 90%+,竞争扩散到全民"),
]
names = [l[0] for l in layers]
vals = [l[1] for l in layers]
notes = [l[2] for l in layers]
colors = [CN if v > 1 else NOW for v in vals]

y = list(range(len(layers)))[::-1]
ax.barh(y, [v - 0.002 for v in vals], left=0.002, height=0.50,
        color=colors, alpha=0.85, zorder=4)
ax.axvline(1.0, color=TXT, lw=1.5, ls=(0, (4, 3)), zorder=6)

ax.set_yticks(y)
ax.set_yticklabels(names, fontsize=10.0, color=TXT, linespacing=1.5)
ax.set_xscale("log")
ax.set_xlim(0.002, 700)
ax.set_xticks([0.003, 0.01, 0.03, 0.1, 0.3, 1, 3, 10])
ax.set_xticklabels(["1/300", "1/100", "1/30", "1/10", "1/3", "持平", "3×", "10×"],
                   fontsize=9.6, color=MUT)
ax.set_xlabel("现代 ÷ 古代(对数轴;虚线 = 持平,左侧 = 现代更轻,右侧 = 现代更重)",
              fontsize=10.5, color=TXT, labelpad=10)
ax.set_ylim(-0.62, len(layers) - 0.38)

for yy, v, c, note in zip(y, vals, colors, notes):
    lab = f"1/{1/v:.0f}" if v < 1 else f"{v:.1f}×"
    if v >= 1:
        ax.annotate(lab, xy=(v, yy), xytext=(7, 0), textcoords="offset points",
                    fontsize=10.0, color=c, ha="left", va="center", fontweight="bold")
    else:
        ax.annotate(lab, xy=(v, yy), xytext=(-7, 0), textcoords="offset points",
                    fontsize=10.0, color=c, ha="right", va="center", fontweight="bold")
    ax.annotate(note, xy=(13, yy), fontsize=9.2,
                color="#8A3A26" if v > 1 else "#2E5C8A",
                ha="left", va="center", zorder=8)

ax.annotate("绝对负担\n(会不会死、活不活得下去)",
            xy=(0.012, 4.02), fontsize=9.4, color=CN, ha="center", va="bottom",
            linespacing=1.5, alpha=0.95)
ax.annotate("相对负担\n(赶不赶得上)",
            xy=(2.2, 1.02), fontsize=9.4, color=CN, ha="center", va="bottom",
            linespacing=1.5, alpha=0.95)

style(ax, "")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#BFC4C9")
ax.grid(axis="x", color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
ax.tick_params(colors=MUT, length=3.5, width=0.8)

ax.set_title("五层压力:哪些变轻了,哪些变重了(2026 南通 ÷ 历朝历代)",
             fontsize=13, color=TXT, loc="left", pad=14)
fig2.text(0.038, 0.028,
          "读法:蓝条 = 现代更轻,红条 = 现代更重。前两层(生存/税负)是\"绝对负担\",现代轻一个数量级;\n"
          "中间一层(住房)口径变了——清代 4.5–11 日/㎡ 买的是没有水、电、暖、独立厨卫的土房,不能直接相减;\n"
          "后两层(时间/竞争)是\"相对负担\",现代更重。同一个\"压力\"两个字,指的从来不是同一件事。\n"
          "注意不对称:现代端的数字是逐例登记的统计,古代生存端是模型生命表反推的估算——\n"
          "\"1/100\"应读作量级,不是精确比值;但把古代婴儿死亡率上下调一倍,结论不翻转。",
          fontsize=8.7, color=MUT, ha="left", va="bottom", linespacing=1.75)

fig2.subplots_adjust(left=0.175, right=0.975, top=0.875, bottom=0.245)
p2 = OUT / "02-南通2026-五层压力.png"
fig2.savefig(p2, dpi=200, facecolor="white")
print("saved:", p2)
