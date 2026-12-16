#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
28-文明维度:十二维可视化对照图
生成三张图:
  ① 12 维雷达图(中国 1750 / 英国 1780 / 当代高收入经济体)
  ② 差距哑铃图(按"英国 - 中国"的差值排序,标出制度层断层)
  ③ 热力图(3 × 12,数值 + 分层色带)

用法:
    source .venv/bin/activate
    python 28-文明维度/assets/make_charts.py
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

# ---------------------------------------------------------------- 字体
plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Heiti SC", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 100

OUT = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- 数据
# 打分口径:0–3 分,对象为"该社会的中位数人口",不是精英,不是总量。
# 详细理由见 09-案例演示.md 与 10-一页速查.md
DIMS = [
    "1 生存健康", "2 物质生活", "3 安全秩序",
    "4 知识", "5 技术", "6 组织",
    "7 制度质量", "8 纠错", "9 财政",
    "10 自由", "11 分配流动", "12 韧性",
]
LAYERS = ["基础层", "基础层", "基础层",
          "能力层", "能力层", "能力层",
          "制度层", "制度层", "制度层", "制度层",
          "结果层", "结果层"]

LAYER_COLOR = {
    "基础层": "#8fa9c4",
    "能力层": "#e0b064",
    "制度层": "#c0605e",
    "结果层": "#6f9e78",
}

SERIES = {
    "中国 1750": [1.5, 1.4, 2.0, 1.2, 2.2, 2.0, 1.2, 1.0, 0.9, 1.0, 1.4, 1.2],
    "英国 1780": [1.6, 2.0, 1.8, 1.8, 1.9, 1.5, 2.2, 2.2, 2.4, 1.7, 1.2, 1.3],
    "当代高收入": [3.0, 3.0, 2.8, 3.0, 3.0, 3.0, 2.9, 2.6, 2.7, 2.8, 2.4, 2.3],
}

STYLE = {
    "中国 1750": dict(color="#b03a2e", marker="o", ls="-", lw=2.0),
    "英国 1780": dict(color="#2c5f8a", marker="s", ls="-", lw=2.0),
    "当代高收入": dict(color="#4a8c6f", marker="^", ls="--", lw=1.8),
}

# 外部关系(穿透维度,不画进 12 轴雷达,单独在哑铃图下注)
EXTERNAL = {"中国 1750": 0.8, "英国 1780": 2.6, "当代高收入": 2.5}


# ---------------------------------------------------------------- 工具
def save(fig, name):
    path = os.path.join(OUT, name)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved:", path)


# ---------------------------------------------------------------- ① 雷达图
def radar():
    n = len(DIMS)
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
    angles += angles[:1]

    fig = plt.figure(figsize=(11.5, 11.5))
    ax = fig.add_subplot(111, polar=True)
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)

    # 网格
    ax.set_ylim(0, 3)
    ax.set_yticks([0.5, 1, 1.5, 2, 2.5, 3])
    ax.set_yticklabels(["0.5", "1", "1.5", "2", "2.5", "3"], fontsize=8, color="#999")
    ax.set_rlabel_position(0)
    ax.grid(color="#dddddd", lw=0.8)
    ax.spines["polar"].set_color("#dddddd")

    # 轴线按层着色
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels([])

    for i, a in enumerate(angles[:-1]):
        c = LAYER_COLOR[LAYERS[i]]
        ax.plot([a, a], [0, 3], color=c, lw=1.1, alpha=0.35, zorder=1)

    # 标签(带层色)。i=0 在正上方,顺时针排列,所以用 sin(2πi/n) 判断左右。
    for i, a in enumerate(angles[:-1]):
        phi = 2 * np.pi * i / n
        x_dir = np.sin(phi)
        if abs(x_dir) < 0.22:
            ha = "center"
        elif x_dir > 0:
            ha = "left"
        else:
            ha = "right"
        ax.text(a, 3.30, DIMS[i], ha=ha, va="center", fontsize=11,
                color=LAYER_COLOR[LAYERS[i]], fontweight="bold")

    # 数据
    for name, vals in SERIES.items():
        v = vals + vals[:1]
        st = STYLE[name]
        ax.plot(angles, v, label=name, zorder=3, **st)
        ax.fill(angles, v, color=st["color"], alpha=0.10, zorder=2)

    # 标注制度层的"断层"(在环外右侧加一条细引线,指向 7–10 维)
    inst_idx = [i for i, l in enumerate(LAYERS) if l == "制度层"]
    a0, a1 = angles[inst_idx[0]], angles[inst_idx[-1]]
    ax.plot([a0, a0], [0, 3], color=LAYER_COLOR["制度层"], lw=3.2, alpha=0.55, zorder=1)
    ax.plot([a1, a1], [0, 3], color=LAYER_COLOR["制度层"], lw=3.2, alpha=0.55, zorder=1)

    ax.set_title("十二维对照:中国 1750 · 英国 1780 · 当代高收入经济体",
                 fontsize=17, fontweight="bold", pad=46)
    fig.text(0.5, 0.945,
             "打分对象为该社会「中位数人口」,0–3 分;轴的颜色代表所属层。"
             "此图为结构示意,不是精确测量。",
             ha="center", fontsize=10, color="#666")

    # 图例:系列 + 层
    handles = [Line2D([0], [0], color=STYLE[k]["color"], marker=STYLE[k]["marker"],
                      lw=2, label=k) for k in SERIES]
    layer_handles = [Patch(facecolor=c, alpha=0.75, label=l) for l, c in LAYER_COLOR.items()]
    leg1 = ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(-0.16, 1.10),
                     frameon=False, fontsize=11)
    ax.add_artist(leg1)
    ax.legend(handles=layer_handles, loc="upper right", bbox_to_anchor=(1.16, 1.10),
              frameon=False, fontsize=10, title="所属层", title_fontsize=10)

    # 图注
    fig.text(0.5, 0.035,
             "读法:不是比「谁的面积大」,而是找 —— 中国 1750 在 5/6 维(技术存量、组织)上并不输,"
             "却在 7/8/9/10 维(制度质量、纠错、财政、自由)上系统性低于英国;\n"
             "而当代高收入经济体也不是满分 —— 它的短板恰好落在 11/12 维(分配、韧性与可持续)。",
             ha="center", fontsize=10.5, color="#444", linespacing=1.7)

    save(fig, "12维雷达图-中国1750-英国1780-当代.png")


# ---------------------------------------------------------------- ② 哑铃图
def dumbbell():
    cn = np.array(SERIES["中国 1750"])
    uk = np.array(SERIES["英国 1780"])
    gap = uk - cn
    order = np.argsort(gap)  # 从小到大(中国领先的在上/下由 y 轴决定)

    fig, ax = plt.subplots(figsize=(11.5, 8.6))
    ys = np.arange(len(order))

    for y, idx in zip(ys, order):
        c = LAYER_COLOR[LAYERS[idx]]
        ax.plot([cn[idx], uk[idx]], [y, y], color=c, lw=4, alpha=0.45,
                solid_capstyle="round", zorder=2)
        ax.scatter(cn[idx], y, s=110, color="#b03a2e", zorder=4,
                   edgecolor="white", linewidth=1.4)
        ax.scatter(uk[idx], y, s=110, color="#2c5f8a", zorder=4,
                   marker="s", edgecolor="white", linewidth=1.4)

        g = gap[idx]
        txt = f"{g:+.1f}" if abs(g) >= 0.05 else "±0"
        # 标注位置:差值太大时放到右侧
        x = max(cn[idx], uk[idx]) + 0.10
        ax.text(min(x, 3.35), y, txt, va="center", fontsize=10,
                color=("#2c5f8a" if g > 0 else ("#b03a2e" if g < 0 else "#888")),
                fontweight="bold")

    ax.set_yticks(ys)
    ax.set_yticklabels([DIMS[i] for i in order], fontsize=11.5)
    for tick, idx in zip(ax.get_yticklabels(), order):
        tick.set_color(LAYER_COLOR[LAYERS[idx]])

    ax.set_xlim(0, 3.75)
    ax.set_ylim(-0.9, len(order) - 0.1)
    ax.set_xticks([0, 1, 2, 3])
    ax.set_xlabel("0–3 分(中位数人口)", fontsize=11)
    ax.grid(axis="x", color="#e8e8e8", lw=0.9)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)

    # 制度层区间高亮
    inst = [y for y, i in zip(ys, order) if LAYERS[i] == "制度层"]
    if inst:
        ax.axhspan(min(inst) - 0.45, max(inst) + 0.45, color="#c0605e", alpha=0.06, zorder=0)
        ax.text(3.72, (min(inst) + max(inst)) / 2, "制度层\n断层",
                ha="right", va="center", fontsize=12, color="#c0605e",
                fontweight="bold", linespacing=1.4)

    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#b03a2e",
               markersize=11, label="中国 1750"),
        Line2D([0], [0], marker="s", color="none", markerfacecolor="#2c5f8a",
               markersize=11, label="英国 1780"),
    ]
    ax.legend(handles=handles, loc="lower right", frameon=False, fontsize=11)

    ax.set_title("按差距排序:中国缺的不是能力,是制度",
                 fontsize=17, fontweight="bold", pad=18)
    fig.text(0.5, 0.945,
             "数值 = 英国 1780 减去 中国 1750。正数(蓝)= 英国领先,负数(红)= 中国领先。",
             ha="center", fontsize=10.5, color="#666")

    fig.text(0.5, 0.015,
             "关键读法:中国在「5 技术(存量)」「6 组织」「11 分配流动」上不输甚至领先,"
             "而差距最大的四项全部集中在制度层(7 制度质量、8 纠错、9 财政、10 自由);"
             "外部关系(竞争压力)另记:中国 0.8 / 英国 2.6 —— 这一项不画在图上,但同样致命。",
             ha="center", fontsize=10, color="#444", linespacing=1.7)

    save(fig, "12维差距哑铃图-中英.png")


# ---------------------------------------------------------------- ③ 热力图
def heatmap():
    rows = list(SERIES.keys())
    data = np.array([SERIES[r] for r in rows])

    fig, ax = plt.subplots(figsize=(13.5, 4.6))
    im = ax.imshow(data, cmap="RdYlGn", vmin=0, vmax=3, aspect="auto")

    ax.set_xticks(np.arange(len(DIMS)))
    ax.set_xticklabels([d.split(" ", 1)[1] for d in DIMS], rotation=38, ha="right", fontsize=11)
    for tick, layer in zip(ax.get_xticklabels(), LAYERS):
        tick.set_color(LAYER_COLOR[layer])

    ax.set_yticks(np.arange(len(rows)))
    ax.set_yticklabels(rows, fontsize=12.5)

    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            ax.text(j, i, f"{v:.1f}", ha="center", va="center",
                    fontsize=11.5, color=("#222" if 0.9 < v < 2.4 else "white"),
                    fontweight="bold")

    # 层分隔线
    bounds = []
    for k in range(1, len(LAYERS)):
        if LAYERS[k] != LAYERS[k - 1]:
            bounds.append(k - 0.5)
    for b in bounds:
        ax.axvline(b, color="white", lw=2.5)

    # 层名
    layer_spans = {}
    for k, l in enumerate(LAYERS):
        layer_spans.setdefault(l, []).append(k)
    for l, ks in layer_spans.items():
        ax.text(np.mean(ks), -0.75, l, ha="center", va="center",
                fontsize=11, color=LAYER_COLOR[l], fontweight="bold")

    cax = fig.colorbar(im, ax=ax, fraction=0.022, pad=0.015)
    cax.set_ticks([0, 1, 2, 3])
    cax.set_label("0 = 缺失 / 极差,3 = 覆盖广且经受过冲击检验", fontsize=10)

    ax.set_title("十二维打分速览(中位数人口口径)", fontsize=16, fontweight="bold", pad=34)
    fig.text(0.5, 0.955,
             "同一行内横向比较才有意义;不要纵向加总 —— 十二维是乘法关系,任一维为 0 都会乘掉其余。",
             ha="center", fontsize=10, color="#666")

    save(fig, "12维打分热力图.png")


if __name__ == "__main__":
    radar()
    dumbbell()
    heatmap()
