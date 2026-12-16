#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
47-觉醒与国家的任务/12-普通人自己怎么用.md 配图

生成三张:
  01 十二格自查清单   A3 / A4 各一版,PNG + PDF(矢量) —— 可打印贴墙
  02 十个红灯         一张表,10 条"听到就该警觉"的话
  03 三步诊断         定位 → 找出口 → 算代价

口径说明:
  · 全部内容来自 47/11 §3(四条判据)与 47/12(三层清单、十个红灯、三步诊断)。
  · 这是〔推论〕工具,不是史实结论:它不给"应该怎样"的答案,
    只把一个系统在压力下的真实优先级暴露出来。
  · 本图不含任何统计数据,只含判据与自查项——所以不需要数据纪律说明。

用法:
    source .venv/bin/activate
    export MPLCONFIGDIR=/tmp/mplcache
    python 47-觉醒与国家的任务/assets/make_charts.py
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Heiti SC",
                                   "Songti SC", "Heiti TC", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42

OUT = os.path.dirname(os.path.abspath(__file__))

DARK = "#1a1a1a"
MUT = "#6b6b6b"
LINE = "#d8d8d8"

# 四判据的主色(与 16/assets 同一路数:每行一色,深色打底,浅色衬底)
C1 = "#7b2418"   # 砖红 · 砍谁
C2 = "#1f618d"   # 靛蓝 · 负责
C3 = "#4a7c59"   # 松绿 · 新人
C4 = "#8e6c1f"   # 赭黄 · 说出来

LIGHT = {C1: "#f6ece9", C2: "#eaf1f7", C3: "#edf4ef", C4: "#f8f2e4"}

# 供 check_layout.py 使用:记录每个内容格的矩形(lab 用于报错定位)
CELLS = []


def save(fig, name, dpi=200):
    path = os.path.join(OUT, name)
    fig.savefig(path, facecolor="white", dpi=dpi)
    plt.close(fig)
    print("saved:", path, f"({os.path.getsize(path)//1024} KB)")


def new_page(w_in, h_in):
    """整页画布,坐标单位 = 英寸,y 从下往上。"""
    fig = plt.figure(figsize=(w_in, h_in))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w_in)
    ax.set_ylim(0, h_in)
    ax.axis("off")
    return fig, ax


def rbox(ax, x, y, w, h, fc, ec="none", lw=0, r=0.06, z=2):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle=f"round,pad=0,rounding_size={r}",
                                facecolor=fc, edgecolor=ec,
                                linewidth=lw, zorder=z))


def checkbox(ax, x, y, s, color="#555", lw=1.3, z=5):
    """x,y = 左下角(英寸);s = 边长(英寸)。"""
    ax.add_patch(Rectangle((x, y), s, s, facecolor="white",
                           edgecolor=color, linewidth=lw, zorder=z))


def arrow(ax, x1, y1, x2, y2, color="#999", lw=1.6, rad=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2),
                                 arrowstyle="-|>", mutation_scale=13,
                                 color=color, linewidth=lw, linestyle=ls,
                                 connectionstyle=f"arc3,rad={rad}", zorder=3))


# ---- 文本宽度测量(用于自动适配字号) ----
_FIG = None
_AX = None
_WCACHE = {}


def _text_width_in(s, fs):
    """字符串在字号 fs(pt)下的渲染宽度,单位英寸。

    只测一次(基准 20pt),再按字号线性缩放 —— 字体度量是线性的,所以结果精确。
    """
    global _FIG, _AX
    if _FIG is None:
        _FIG = plt.figure(figsize=(6, 1), dpi=100)
        _AX = _FIG.add_axes([0, 0, 1, 1])
        _AX.axis("off")
    if s not in _WCACHE:
        t = _AX.text(0.0, 0.5, s, fontsize=20)
        _FIG.canvas.draw()
        r = _FIG.canvas.get_renderer()
        _WCACHE[s] = t.get_window_extent(renderer=r).width / _FIG.dpi
        t.remove()
    return _WCACHE[s] * fs / 20.0


def wrap_to_width(text, fs, max_w_in):
    """把中文长句按宽度折行;优先在标点后断。返回 list[str]。"""
    if _text_width_in(text, fs) <= max_w_in:
        return [text]
    PUNCT = "，。；、：）"
    out, cur = [], ""
    for ch in text:
        if _text_width_in(cur + ch, fs) <= max_w_in:
            cur += ch
            continue
        cut = max((cur.rfind(c) for c in PUNCT), default=-1)
        if 0 < cut < len(cur) - 1:
            out.append(cur[:cut + 1])
            cur = cur[cut + 1:] + ch
        else:
            out.append(cur)
            cur = ch
    if cur:
        out.append(cur)
    return out


# ================================================================
# 内容:12 格(4 判据 × 3 层)
# ================================================================
ROWS = [
    {
        "no": "一",
        "name": ["紧张时", "先砍谁"],
        "abstract": "资源变紧时，它先牺牲谁",
        "color": C1,
        "cells": [
            {"items": [["我知道缺钱时第一刀砍在哪一类，", "且砍的是「当期享受」不是「未来能力」"]]},
            {"items": [["我知道上一轮降本砍了哪一块，", "以及被砍的人有没有议价能力"]]},
            {"items": [["我知道教育／医疗／社保的占比，", "以及税是直接还是间接为主"]]},
        ],
    },
    {
        "no": "二",
        "name": ["受害者", "找得到", "负责的人"],
        "abstract": "出事时，能不能找到一个人",
        "color": C2,
        "cells": [
            {"items": [["我的归因能导出一个", "「我能做的动作」"]]},
            {"items": [["上一个失败项目，责任落在", "「做决定的人」身上"]]},
            {"items": [["存在一个「我能告、", "且告得起」的机构"]]},
        ],
    },
    {
        "no": "三",
        "name": ["新人", "能不能", "进来"],
        "abstract": "通道开着，还是已经收窄",
        "color": C3,
        "cells": [
            {"items": [["过去 3 年我从零学过", "一个东西，并失败过"]]},
            {"items": [["最近 3 年有纯外部的人", "做到中层以上，并真的被用"]]},
            {"items": [["我知道今天最拥挤的", "那条通道是哪一条"]]},
        ],
    },
    {
        "no": "四",
        "name": ["苦", "能不能", "说出来"],
        "abstract": "说出来会不会受罚",
        "color": C4,
        "cells": [
            {"items": [["我有一个「说完不会", "被评价」的人"]]},
            {"items": [["坏消息 1–2 层、", "当天能到决策者"]]},
            {"items": [["我知道这件事属于", "「能说但没用」还是「不能说」"]]},
        ],
    },
]

COLS = ["个人", "公司（组织）", "国家"]


def poster(w_in, h_in):
    """十二格清单海报。w_in,h_in 为纸张英寸尺寸(A3 / A4)。"""
    k = w_in / 11.69                     # 以 A3 为基准的缩放系数
    CELLS.clear()
    fig, ax = new_page(w_in, h_in)

    M = 0.52 * k                         # 页边距
    # ---- 标题区 ----
    y = h_in - M
    ax.text(M, y, "四判据 × 三层：十二格自查清单", fontsize=30 * k,
            fontweight="bold", color=DARK, va="top", ha="left")
    y -= 0.50 * k
    ax.text(M, y,
            "判据不是道德标准，是结构探针：它们不评价好坏，只暴露一个系统在压力下真实的优先级。",
            fontsize=10.5 * k, color=MUT, va="top", ha="left")
    y -= 0.46 * k
    ax.text(M, y, "核心问题：当资源变紧时，这个系统先牺牲谁？",
            fontsize=14.5 * k, fontweight="bold", color=DARK, va="top", ha="left")

    # ---- 底部计分带 ----
    band_h = 1.42 * k
    band_y = M
    rbox(ax, M, band_y, w_in - 2 * M, band_h, "#f4f4f4", r=0.08, z=1)

    # ---- 表格几何 ----
    tbl_top = y - 0.62 * k               # 核心问题下方
    tbl_bot = band_y + band_h + 0.34 * k
    colh_h = 0.46 * k

    lab_x = M
    lab_w = 2.42 * k
    cells_x0 = lab_x + lab_w + 0.18 * k
    cells_w = (w_in - M) - cells_x0
    gap = 0.13 * k
    cell_w = (cells_w - 2 * gap) / 3

    # 列标题
    hy = tbl_top - colh_h
    for i, c in enumerate(COLS):
        cx = cells_x0 + i * (cell_w + gap)
        ax.text(cx + cell_w / 2, hy + colh_h / 2, c,
                fontsize=13.5 * k, fontweight="bold", color=DARK,
                ha="center", va="center")

    # 行
    rows_top = hy - 0.12 * k
    rows_h = rows_top - tbl_bot
    rgap = 0.14 * k
    row_h = (rows_h - 3 * rgap) / 4

    for r, row in enumerate(ROWS):
        ry = rows_top - (r + 1) * row_h - r * rgap
        col = row["color"]

        # 行标签
        rbox(ax, lab_x, ry, lab_w, row_h, col, r=0.07, z=3)
        CELLS.append((f"{row['no']}-标签", (lab_x, ry, lab_x + lab_w, ry + row_h)))
        ax.text(lab_x + 0.26 * k, ry + row_h - 0.20 * k, "判据" + row["no"],
                fontsize=11 * k, color="white", alpha=0.85, va="top", ha="left")
        # 大字名称
        name_txt = "\n".join(row["name"])
        ax.text(lab_x + lab_w / 2, ry + row_h / 2 + 0.10 * k, name_txt,
                fontsize=16.5 * k, color="white", fontweight="bold",
                ha="center", va="center", linespacing=1.42, zorder=5)
        ax.text(lab_x + lab_w / 2, ry + 0.20 * k, row["abstract"],
                fontsize=8.6 * k, color="white", alpha=0.9,
                ha="center", va="bottom", zorder=5)

        # 三格
        for c, cell in enumerate(row["cells"]):
            cx = cells_x0 + c * (cell_w + gap)
            rbox(ax, cx, ry, cell_w, row_h, LIGHT[col], ec=col, lw=1.1, r=0.07, z=2)
            tag = f"{row['no']}-{COLS[c]}"
            CELLS.append((tag, (cx, ry, cx + cell_w, ry + row_h)))

            items = cell["items"]
            pad_l, pad_r = 0.20 * k, 0.16 * k
            avail_w = cell_w - pad_l - pad_r

            # ---- 自动适配:从基准字号往下试,取第一个"宽度与高度都装得下"的 ----
            base = 11.4 * k
            chosen = base
            chosen_lh = None
            for step in range(0, 13):
                fs = base - step * 0.45 * k
                lh = fs / 72 * 1.52
                cb = 0.135 * k
                indent = cb + 0.11 * k
                need_h = 0.0
                ok_w = True
                for it in items:
                    for j, line in enumerate(it):
                        w_in_txt = _text_width_in(line, fs)
                        if w_in_txt + (indent if j == 0 else indent) > avail_w:
                            ok_w = False
                    need_h += lh * len(it)
                    need_h += lh * 0.62
                need_h -= lh * 0.62
                if ok_w and need_h <= row_h - 0.52 * k:
                    chosen, chosen_lh = fs, lh
                    break
            else:
                chosen, chosen_lh = base - 12 * 0.45 * k, (base - 12 * 0.45 * k) / 72 * 1.52

            fs, lh = chosen, chosen_lh
            cb = 0.135 * k
            indent = cb + 0.11 * k

            ty = ry + row_h - 0.30 * k
            for it in items:
                checkbox(ax, cx + pad_l, ty - lh * 0.86 + (lh - cb) / 2, cb,
                         color=col, lw=1.2)
                for j, line in enumerate(it):
                    ax.text(cx + pad_l + indent, ty, line, fontsize=fs, color=DARK,
                            va="top", ha="left")
                    if j < len(it) - 1:
                        ty -= lh
                ty -= lh + lh * 0.62

    # ---- 计分带 ----
    bx = M + 0.28 * k
    by = band_y + band_h - 0.34 * k
    ax.text(bx, by, "怎么用：十二格，先打勾。", fontsize=11.5 * k,
            fontweight="bold", color=DARK, va="top", ha="left")

    scores = [
        ("≤ 6 格", "压力下会先牺牲你——无论它说什么", C1),
        ("7–9 格", "有短板，但可修", C4),
        ("≥ 10 格", "结构健康；剩下的问题不是结构，是运气", C3),
    ]
    sy = by - 0.44 * k
    seg_w = (w_in - 2 * M - 0.56 * k) / 3
    for i, (n, t, cc) in enumerate(scores):
        sx = bx + i * seg_w
        ax.text(sx, sy, n, fontsize=13 * k, fontweight="bold", color=cc,
                va="top", ha="left")
        ax.text(sx, sy - 0.30 * k, t, fontsize=9.6 * k, color=DARK,
                va="top", ha="left")

    # ---- 页脚 ----
    ax.text(M, M * 0.52,
            "出处：《47-觉醒与国家的任务》§11「规则还是人」四条判据 · §12「普通人自己怎么用」十二格清单"
            "　｜　〔推论〕这是自查工具，不是史实结论",
            fontsize=8.4 * k, color=MUT, va="top", ha="left")

    return fig


# ================================================================
# 02 十个红灯
# ================================================================
REDFLAGS = [
    ("1", "这是行业惯例", "二", "惯例 = 没有人负责", C1),
    ("2", "大家都这样", "四", "说出来的人会被孤立", C4),
    ("3", "要有大局观", "一", "让你接受「被砍的是你」", C1),
    ("4", "年轻人要多吃苦", "一 / 三", "用「吃苦」替代「通道」", C1),
    ("5", "我们是一家人", "二", "家人之间不讲责任", C1),
    ("6", "流程就是这样", "二", "流程取代了判断", C1),
    ("7", "上面会考虑的", "二", "权威与责任分离", C1),
    ("8", "你先干出成绩再说", "三", "通道存在，但门槛可移动", C3),
    ("9", "现在不是时候", "四", "永远不是时候", C4),
    ("10", "至少我们比以前好", "全部", "用纵向进步掩盖横向不公", "#333333"),
]


def chart_redflags(save_it=True):
    W, H = 15.6, 8.9
    fig, ax = new_page(W, H)
    M = 0.62

    ax.text(M, H - M, "十个红灯：听到就该警觉的十句话",
            fontsize=27, fontweight="bold", color=DARK, va="top", ha="left")
    ax.text(M, H - M - 0.52,
            "每一句都不是谎话——它们通常是真的。正因如此才危险：真话被用来结束讨论。",
            fontsize=11.5, color=MUT, va="top", ha="left")

    # 表头
    xs = [M + 0.05, M + 0.62, M + 4.35, M + 6.15]
    heads = ["#", "你听到的话", "对应判据", "它掩盖了什么"]
    ty = H - M - 1.16
    for x, h in zip(xs, heads):
        ax.text(x, ty, h, fontsize=11, color=MUT, fontweight="bold",
                va="center", ha="left")
    ax.plot([M, W - M], [ty - 0.20, ty - 0.20], color=LINE, lw=1.2)

    row_h = 0.545
    for i, (n, quote, crit, hides, cc) in enumerate(REDFLAGS):
        y = ty - 0.36 - i * row_h
        if i % 2 == 0:
            ax.add_patch(Rectangle((M - 0.08, y - row_h + 0.14), W - 2 * M + 0.16,
                                   row_h - 0.08, facecolor="#fafafa",
                                   edgecolor="none", zorder=0))
        # 序号
        ax.add_patch(Rectangle((xs[0], y - 0.10), 0.26, 0.26,
                               facecolor=cc, edgecolor="none", zorder=2))
        ax.text(xs[0] + 0.13, y + 0.03, n, fontsize=9.6, color="white",
                fontweight="bold", ha="center", va="center", zorder=3)
        # 引语
        ax.text(xs[1], y + 0.03, f"「{quote}」", fontsize=13.2, color=DARK,
                fontweight="bold", va="center", ha="left")
        # 判据
        ax.text(xs[2], y + 0.03, crit, fontsize=11.6, color=cc,
                fontweight="bold", va="center", ha="left")
        # 掩盖
        ax.text(xs[3], y + 0.03, hides, fontsize=11.6, color="#333333",
                va="center", ha="left")

    ax.text(M, 0.52,
            "用法：把这十句当成「判据被架空」的报警音——它们各自对应 §11 四条判据中的一条，"
            "「全部」那一句对应四条一起失效。",
            fontsize=9.6, color=MUT, va="top", ha="left")

    if save_it:
        save(fig, "02-十个红灯.png", dpi=170)
    return fig


# ================================================================
# 03 三步诊断
# ================================================================
def chart_diagnosis(save_it=True):
    W, H = 15.6, 9.4
    fig, ax = new_page(W, H)
    M = 0.62

    ax.text(M, H - M, "三步诊断：拿到一个具体处境时，先别问「这公不公平」",
            fontsize=24, fontweight="bold", color=DARK, va="top", ha="left")
    ax.text(M, H - M - 0.50,
            "用错了语言，就永远解决不了：用「均」的话提「权」的问题，只能得到补偿；"
            "用「权」的话提「均」的问题，可能得到童工合法。",
            fontsize=10.6, color=MUT, va="top", ha="left")

    colw = (W - 2 * M - 2 * 0.34) / 3
    gap = 0.34

    head_top = H - M - 1.30        # 顶条上沿
    head_h = 1.30                  # 顶条高度
    foot_top = 1.62                # 底部灰带的上沿
    tbl_top = head_top - head_h - 0.26   # 行表起始
    note_h = 0.94                  # 注释区高度(含分隔线上下留白)
    note_top = foot_top + note_h + 0.26

    STEPS = [
        {
            "n": "第一步",
            "t": "定位",
            "q": "这是「均」的问题\n还是「权」的问题？",
            "c": C1,
            "rows": [
                ("分得太少 / 差距太大", "均", "找分配者"),
                ("能不能拒绝 / 说 / 走", "权", "找裁判者"),
                ("规则一样，我还是活不下去", "均 + 权", "两边都要动"),
            ],
            "note": "这一步最关键：问题形态决定工具。\n用「要更多」去问「能不能拒绝」，只会拿到一次性的补偿。",
        },
        {
            "n": "第二步",
            "t": "找出口",
            "q": "有没有一条\n「可重复」的通道？",
            "c": C2,
            "rows": [
                ("能不能写下来？", "合同 / 法条 / 纪要", ""),
                ("能不能被第三方看？", "法院 / 审计 / 公众", ""),
                ("能不能重复使用？", "这次赢了下次能引用", ""),
            ],
            "note": "三个都「能」，才是制度；\n只有第一个「能」，那只是记录。",
        },
        {
            "n": "第三步",
            "t": "算代价",
            "q": "谁付、付多少、\n能不能承受？",
            "c": C3,
            "rows": [
                ("赢的概率", "不看「应不应该」", "看「可不可能」"),
                ("赢的收益", "一次性和解", "vs 制度改变"),
                ("输的代价", "工作 / 关系 / 自由", ""),
                ("时间成本", "3 个月？3 年？", "还是下一代"),
            ],
            "note": "这一步是唯一「不道德」的一步；\n但没有代价计算的行动，只是自我感动。",
        },
    ]

    # 行距:按最多的那一列(4 行)算,保证三列底边对齐
    max_rows = max(len(s["rows"]) for s in STEPS)
    row_pitch = (tbl_top - (note_top + 0.30)) / max_rows

    for i, s in enumerate(STEPS):
        x = M + i * (colw + gap)

        # 顶条
        rbox(ax, x, head_top - head_h, colw, head_h, s["c"], r=0.08, z=2)
        ax.text(x + 0.26, head_top - 0.24, s["n"], fontsize=10.2, color="white",
                alpha=0.85, va="top", ha="left")
        ax.text(x + 0.26, head_top - 0.60, s["t"], fontsize=23, color="white",
                fontweight="bold", va="center", ha="left")
        ax.text(x + 0.26, head_top - 1.04, s["q"], fontsize=9.8, color="white",
                alpha=0.95, va="center", ha="left", linespacing=1.5)

        # 行表(每行:主句 + 一行结论)
        for j, (a, b, c) in enumerate(s["rows"]):
            ry = tbl_top - j * row_pitch
            ax.text(x + 0.20, ry, a, fontsize=11.0, color=DARK, va="top", ha="left")
            ax.text(x + 0.20, ry - 0.30, f"→ {b}" + (f"　{c}" if c else ""),
                    fontsize=9.4, color=s["c"], va="top", ha="left",
                    fontweight="bold")
            if j < len(s["rows"]) - 1:
                ax.plot([x + 0.20, x + colw - 0.20],
                        [ry - 0.56, ry - 0.56], color="#ececec", lw=1.0)

        # 注释区
        ax.plot([x + 0.20, x + colw - 0.20], [note_top, note_top],
                color=LINE, lw=1.2)
        ax.text(x + 0.20, note_top - 0.16, s["note"], fontsize=9.5, color="#444",
                va="top", ha="left", linespacing=1.72)

        # 箭头
        if i < 2:
            arrow(ax, x + colw + 0.05, head_top - 0.65,
                  x + colw + gap - 0.05, head_top - 0.65, color="#bbb", lw=1.8)

    # 底部带
    rbox(ax, M, 0.46, W - 2 * M, 0.96, "#f4f4f4", r=0.06, z=1)
    ax.text(M + 0.30, 1.02,
            "三步走完，答案只有四种：能改（动手）· 改不动但能等（长期建设）· 走（退出）· 接受（并承认是接受，不是麻木）。",
            fontsize=11.0, color=DARK, va="center", ha="left", fontweight="bold")
    ax.text(M + 0.30, 0.72,
            "最坏的状态不是「退出」，是既不退出、也不建设、也不接受——那叫长期消耗。",
            fontsize=9.4, color=MUT, va="center", ha="left")

    if save_it:
        save(fig, "03-三步诊断.png", dpi=170)
    return fig


# ================================================================
# 04 三级门槛:什么才算"觉醒"
# ================================================================
LEVELS = [
    ("一级", "说出来", "有人公开表达「这不该如此」，且被记录下来",
     "无数无名的饥民、逃户、自尽者",
     "前 209 陈胜「王侯将相宁有种乎」", C1),
    ("二级", "归因于结构", "不是「我命苦」，是「这个安排不公」",
     "「前世造孽」「今年天旱」",
     "1381 保尔「亚当耕、夏娃织，那时谁是贵人」", C2),
    ("三级", "提出替代方案", "不只是「换个人」，是「换一套规则」",
     "「清官来就好了」「真命天子出世」",
     "1789《人权宣言》第 1 条", C3),
]


def chart_levels(save_it=True):
    W, H = 15.6, 7.9
    fig, ax = new_page(W, H)
    M = 0.62

    ax.text(M, H - M, "什么才算「觉醒」：三道门槛，必须全过",
            fontsize=26, fontweight="bold", color=DARK, va="top", ha="left")
    ax.text(M, H - M - 0.50,
            "「苦」不是「觉醒」。苦是常态；觉醒是「把苦归因于结构」的那一刻——从「我命不好」变成「这不公平」。",
            fontsize=11.0, color=MUT, va="top", ha="left")

    usable = W - 2 * M
    w_lvl, w_name, w_bad = 0.92, 3.30, 4.70
    w_good = usable - w_lvl - w_name - w_bad
    x0 = [M, M + w_lvl, M + w_lvl + w_name, M + w_lvl + w_name + w_bad]

    top = H - M - 1.34
    row_h, rgap = 1.42, 0.14

    heads = ["", "门槛（必须全过）", "过不了这一级的", "过得了的（有名有姓）"]
    for cx, h in zip(x0[1:], heads[1:]):
        ax.text(cx + 0.04, top + 0.20, h, fontsize=10.2, color=MUT,
                fontweight="bold", va="bottom", ha="left")
    ax.plot([M, W - M], [top + 0.13, top + 0.13], color=LINE, lw=1.2)

    for i, (lvl, name, desc, bad, good, cc) in enumerate(LEVELS):
        y = top - (i + 1) * row_h - i * rgap

        # 行底(浅色)
        rbox(ax, M, y, usable, row_h, LIGHT[cc], r=0.05, z=1)
        # 级别色块
        rbox(ax, M, y, w_lvl, row_h, cc, r=0.05, z=3)
        ax.text(M + w_lvl / 2, y + row_h / 2, lvl, fontsize=14.5,
                color="white", fontweight="bold", ha="center", va="center", zorder=4)

        # 门槛名 + 说明(说明自动折行)
        ax.text(x0[1] + 0.18, y + row_h - 0.34, name, fontsize=15.0,
                color=cc, fontweight="bold", va="center", ha="left")
        lines = wrap_to_width(desc, 9.6, w_name - 0.40)
        dy = y + row_h - 0.74
        for ln in lines:
            ax.text(x0[1] + 0.18, dy, ln, fontsize=9.6, color="#444",
                    va="center", ha="left")
            dy -= 0.26

        # 反例(灰,自动折行)
        bad_lines = wrap_to_width(bad, 9.6, w_bad - 0.34)
        dy = y + row_h - 0.44
        for ln in bad_lines:
            ax.text(x0[2] + 0.14, dy, ln, fontsize=9.6, color="#8f8f8f",
                    va="center", ha="left")
            dy -= 0.26

        # 例子(深色粗体,自动折行)
        good_lines = wrap_to_width(good, 10.0, w_good - 0.40)
        dy = y + row_h - 0.44
        for ln in good_lines:
            ax.text(x0[3] + 0.14, dy, ln, fontsize=10.0, color=DARK,
                    fontweight="bold", va="center", ha="left")
            dy -= 0.27

        if i < 2:
            arrow(ax, M + w_lvl / 2, y - 0.01, M + w_lvl / 2, y - rgap + 0.01,
                  color="#c9c9c9", lw=2.0)

    # 结论带
    by = 0.62
    rbox(ax, M, by, usable, 0.92, "#f4f4f4", r=0.06, z=1)
    ax.text(M + 0.28, by + 0.62,
            "一级的门槛极低，三级的门槛极高：历史上 99% 的苦难停在一级；能到三级的，八国加起来不到二十次。",
            fontsize=11.0, color=DARK, va="center", ha="left", fontweight="bold")
    ax.text(M + 0.28, by + 0.28,
            "而「国家为规则还是为人」这个问题，只有在三级才真正被提出来——一二级只是「要个好主子」。",
            fontsize=9.6, color=MUT, va="center", ha="left")

    if save_it:
        save(fig, "04-三级门槛.png", dpi=170)
    return fig


# ================================================================
# 05 国家的四种任务
# ================================================================
TASKS = [
    ("A", "守规则型", "执行既定规则，不偏不倚",
     "19 世纪英国（守夜人国家）\n美国宪政",
     "规则本身不公时，「守法」等于「维持不公」", "已经占有优势的人", C2),
    ("B", "养人口型", "人口多 = 国力强，让多数人活下去",
     "中国历代：重农、常平仓、编户齐民",
     "只保「活」，不保「好」；只算总量，不算个人", "王朝（赋税与兵源）", C1),
    ("C", "造新人型", "由国家定义「好公民」，改造社会",
     "普鲁士 1807–1914\n明治日本 · 苏联",
     "一旦方向错了，整代人跟着错（1933、1941）", "国家本身", "#8d2f2f"),
    ("D", "保风险型", "把个人的风险社会化：老、病、失业",
     "1883 俾斯麦 · 1942 贝弗里奇\n1948 英国 NHS",
     "需要高税与高信任；易被「养懒人」攻击", "普通人（最多数）", C3),
]


def chart_tasks(save_it=True):
    W, H = 15.6, 9.0
    fig, ax = new_page(W, H)
    M = 0.62

    ax.text(M, H - M, "国家的四种「任务」：常常同时存在，也常常互相打架",
            fontsize=24.0, fontweight="bold", color=DARK, va="top", ha="left")
    ax.text(M, H - M - 0.48,
            "嘴上说什么都不算：看财政紧张时先砍谁——那才是它真实的类型。",
            fontsize=10.8, color=MUT, va="top", ha="left")

    usable = W - 2 * M
    gap = 0.24
    cw = (usable - 3 * gap) / 4

    head_top = H - M - 1.22
    head_h = 1.06
    card_bot = 1.30
    card_top = head_top - head_h - 0.16
    card_h = card_top - card_bot

    for i, (code, name, task, ex, cost, who, cc) in enumerate(TASKS):
        x = M + i * (cw + gap)

        # 卡片底
        rbox(ax, x, card_bot, cw, card_h, "white", ec=cc, lw=1.6, r=0.07, z=2)
        # 顶条
        rbox(ax, x, head_top - head_h, cw, head_h, cc, r=0.07, z=3)
        ax.text(x + 0.20, head_top - 0.34, code, fontsize=16, color="white",
                alpha=0.6, fontweight="bold", va="center", ha="left", zorder=4)
        ax.text(x + 0.56, head_top - 0.34, name, fontsize=16, color="white",
                fontweight="bold", va="center", ha="left", zorder=4)
        tl = wrap_to_width(task, 9.2, cw - 0.40)
        ty = head_top - 0.68
        for ln in tl[:2]:
            ax.text(x + 0.20, ty, ln, fontsize=9.2, color="white",
                    alpha=0.96, va="center", ha="left", zorder=4)
            ty -= 0.24

        # 三个信息块
        ty = card_top - 0.30
        for label, body, col in [("典型代表", ex, "#333"),
                                 ("代价", cost, C1),
                                 ("谁受益", who, C3)]:
            ax.text(x + 0.20, ty, label, fontsize=9.0, color=MUT,
                    fontweight="bold", va="top", ha="left")
            dy = ty - 0.26
            for para in body.split("\n"):
                for ln in wrap_to_width(para, 9.6, cw - 0.40):
                    ax.text(x + 0.20, dy, ln, fontsize=9.6, color=col,
                            va="top", ha="left")
                    dy -= 0.27
            ty = dy - 0.22

        # 竖直分隔
        if i < 3:
            pass

    # 底部两条判断
    ax.text(M, 0.92,
            "判断之一：A 与 D 可以共存（英美战后），B 与 C 可以共存（明治日本），但 A 与 C 必然冲突。",
            fontsize=10.8, color=DARK, va="center", ha="left", fontweight="bold")
    ax.text(M, 0.56,
            "判断之二：「国家为规则还是为人」这个问句漏了第三种：国家为了「它自己」——C 型就是第三种，而它在 20 世纪造成的死亡最多。",
            fontsize=10.0, color=C1, va="center", ha="left")

    if save_it:
        save(fig, "05-国家的四种任务.png", dpi=170)
    return fig


# ================================================================
# 06 八国「第一次」与「最后一次」觉醒
# ================================================================
TIMELINE = [
    ("中国",  -209, "陈胜「王侯将相宁有种乎」", 2021, "「躺平」／2023「孔乙己的长衫」", 2230),
    ("英国",  1381, "保尔「亚当耕、夏娃织」",  2017, "格伦费尔塔大火（72 死）", 636),
    ("法国",  1358, "扎克雷起义",              2018, "黄背心「月末不够用」", 660),
    ("德国",  1525, "《十二条款》",            2003, "哈茨改革（反向）", 478),
    ("美国",  1776, "「人人生而平等」（同时保留奴隶制）", 2020, "BLM", 244),
    ("日本",  1428, "正长土一揆",              2015, "电通过劳死／低欲望", 587),
    ("韩国",  1894, "东学党「人乃天」",        2017, "烛光革命", 123),
    ("印度",  -250, "阿育王法敕",              2021, "农民抗议（三部农业法废除）", 2270),
]


def chart_timeline(save_it=True):
    W, H = 15.6, 9.5
    fig, ax = new_page(W, H)
    M = 0.62

    ax.text(M, H - M, "八国：第一次「有名有姓的觉醒」与「还在进行的那一次」",
            fontsize=23.5, fontweight="bold", color=DARK, va="top", ha="left")
    ax.text(M, H - M - 0.48,
            "横轴＝年份（前 300 — 2026）。条越长，说明这个社会「卡住」的时间越久——但卡住的原因不只有一种（见页脚）。",
            fontsize=10.6, color=MUT, va="top", ha="left")

    X0 = M + 1.22
    X1 = W - M - 1.28
    YR0, YR1 = -300, 2026

    def sx(yr):
        return X0 + (yr - YR0) / (YR1 - YR0) * (X1 - X0)

    top = H - M - 1.34
    row_h = 0.82

    # 年份刻度
    for yr in (-250, 1, 500, 1000, 1500, 1800, 2000):
        px = sx(yr)
        ax.plot([px, px], [top + 0.16, top - row_h * len(TIMELINE) + 0.10],
                color="#efefef", lw=1.0, zorder=0)
        ax.text(px, top + 0.24, ("前 250" if yr == -250 else str(yr)),
                fontsize=8.4, color="#a0a0a0", ha="center", va="bottom")

    def put_label(x, y, text, fs, color, prefer="left", weight="normal"):
        """在 x 处放标签;空间不够就翻到另一侧,避免出页。"""
        w = _text_width_in(text, fs)
        right_room = (W - M) - x
        left_room = x - M
        if prefer == "left" and w <= right_room - 0.05:
            ax.text(x, y, text, fontsize=fs, color=color, va="center",
                    ha="left", fontweight=weight, zorder=6)
        elif w <= left_room - 0.05:
            ax.text(x, y, text, fontsize=fs, color=color, va="center",
                    ha="right", fontweight=weight, zorder=6)
        elif prefer == "right" and w <= left_room - 0.05:
            ax.text(x, y, text, fontsize=fs, color=color, va="center",
                    ha="right", fontweight=weight, zorder=6)
        else:
            ax.text(x, y, text, fontsize=fs, color=color, va="center",
                    ha="left", fontweight=weight, zorder=6)

    for i, (name, y1, e1, y2, e2, span) in enumerate(TIMELINE):
        y = top - i * row_h - 0.34

        ax.text(M, y, name, fontsize=12.0, fontweight="bold",
                color=DARK, va="center", ha="left")

        xa, xb = sx(y1), sx(y2)
        cc = C1 if span > 1500 else (C4 if span > 600 else C3)
        ax.plot([xa, xb], [y, y], color=cc, lw=5.4, solid_capstyle="round",
                alpha=0.30, zorder=2)
        ax.plot([xa, xa], [y - 0.11, y + 0.11], color=cc, lw=2.2, zorder=3)
        ax.plot([xb, xb], [y - 0.11, y + 0.11], color=cc, lw=2.2, zorder=3)
        ax.scatter([xa, xb], [y, y], s=22, color=cc, zorder=4)

        # 起点说明在上方,终点说明在下方 —— 分行放,互不重叠
        put_label(xa, y + 0.27, e1, 8.4, cc, prefer="left", weight="bold")
        put_label(xb, y - 0.29, e2, 8.4, "#3a3a3a", prefer="left")

        ax.text(W - M, y, f"{span:,} 年", fontsize=9.4, color=cc,
                fontweight="bold", va="center", ha="right")

    # 结论
    ax.text(M, 0.96,
            "中国（2,230 年）与印度（2,270 年）远长于其余六国（123–660 年）——但原因相反：中国是「换人」太便宜，印度是「解释」太稳定。",
            fontsize=10.4, color=DARK, va="center", ha="left", fontweight="bold")
    ax.text(M, 0.58,
            "中国：秦制把国家机器写在文书里，接管成本极低，所以每次危机都选「换人」（47/01 §2.1）。　印度：业报把苦解释成「前世」，反抗被读成「违背职责」（47/09 §3.2）。",
            fontsize=9.4, color=MUT, va="center", ha="left")

    if save_it:
        save(fig, "06-八国觉醒跨度.png", dpi=170)
    return fig


# ================================================================

# ================================================================
if __name__ == "__main__":
    # 01 十二格海报:A3(贴墙) + A4(家用打印机),各出 PNG 与 PDF
    for tag, (w, h), dpi in [("A3", (11.69, 16.54), 200),
                             ("A4", (8.27, 11.69), 260)]:
        fig = poster(w, h)
        save(fig, f"01-十二格清单-{tag}.png", dpi=dpi)
        fig = poster(w, h)
        save(fig, f"01-十二格清单-{tag}.pdf", dpi=None)

    chart_redflags()
    chart_diagnosis()
    chart_levels()
    chart_tasks()
    chart_timeline()
