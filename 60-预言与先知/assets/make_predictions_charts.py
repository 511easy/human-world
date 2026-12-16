#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
60-预言与先知/assets/make_predictions_charts.py

生成两件可打印物:

  01-预言验收表  A4,两页
        第 1 页:十条判断(每条留 4 个填写栏:时间窗 / 指标 / 失败条件 / 现状)
        第 2 页:2036 年复盘页(十条 × 判对/判错/无法判定 + 归因 + 方法论修正)
  02-出版线时间轴  A4 横版
        README 那 14 个案例,横轴 = 距出版日的年数(对数刻度),
        出版线画成一条竖线,所有"命中"点落在左侧。

口径:
  · 时间轴上的年份来自 60/README 速查大表与 01–06 各篇;
  · "距出版日"= 事件年 − 该文本出版/成碑年,负数 = 事件早于出版(回填区);
  · 这不是统计数据,是一张"位置图":它只回答"命中的在线的哪一边"。

用法:
    source .venv/bin/activate
    export MPLCONFIGDIR=/tmp/mplcache
    python 60-预言与先知/assets/make_predictions_charts.py
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Heiti SC",
                                   "Songti SC", "Heiti TC", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42

OUT = os.path.dirname(os.path.abspath(__file__))

DARK = "#1a1a1a"
MUT = "#6b6b6b"
LINE = "#d8d8d8"
RED = "#a33a2a"      # 左侧:回填区(命中都在这边)
BLUE = "#1f618d"     # 右侧:考场(失败都在这边)
GREEN = "#4a7c59"    # 少数右侧命中
GOLD = "#8e6c1f"

A4 = (8.27, 11.69)   # 英寸
A4L = (11.69, 8.27)


def save(fig, name, dpi=220):
    path = os.path.join(OUT, name)
    fig.savefig(path, facecolor="white", dpi=dpi)
    pdf = os.path.splitext(path)[0] + ".pdf"
    fig.savefig(pdf, facecolor="white")          # 矢量,可直接打印
    plt.close(fig)
    print("saved:", path, f"({os.path.getsize(path)//1024} KB)", "+", os.path.basename(pdf))


def page(w_in=A4[0], h_in=A4[1]):
    fig = plt.figure(figsize=(w_in, h_in))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


def txt(ax, x, y, s, size=8, color=DARK, weight="normal", ha="left", va="top", **kw):
    return ax.text(x, y, s, fontsize=size, color=color, fontweight=weight,
                   ha=ha, va=va, transform=ax.transAxes, **kw)


def rule(ax, y, x0=0.06, x1=0.94, color=LINE, lw=0.6):
    ax.plot([x0, x1], [y, y], color=color, lw=lw, transform=ax.transAxes,
            solid_capstyle="butt")


# ───────────────────────── 数据:14 个案例 ─────────────────────────
# (标签, 出版年, [(事件年, 符号, 说明), ...])
# 符号: hit=宣称应验 / fail=失败 / use=同刻使用(不构成时间预测)
CASES = [
    ("推背图(通行本)", 1915, [
        (690,  "hit",  "武则天·日月当空"),
        (755,  "hit",  "安史·杨花飞"),
        (1644, "hit",  "顺治·气顺则治"),
        (1851, "hit",  "太平天国·王杀王"),
        (1860, "hit",  "英法入京·足踏神京"),
        (1911, "hit",  "民国·南北不分"),
        (2026, "fail", "出版后 111 年:零条可判定"),
    ]),
    ("“亡秦者胡也”", -215, [
        (-207, "hit",  "秦亡于胡亥(+8,事后配名)"),
    ]),
    ("赤伏符(刘秀)", 25, [
        (25,   "use",  "称帝同刻:授权,不是预测"),
    ]),
    ("“桃李子,得天下”", 617, [
        (618,  "use",  "李渊起兵:造谣—清洗—反噬"),
    ]),
    ("石人一只眼", 1351, [
        (1351, "use",  "预埋物证,由民夫亲手挖出"),
    ]),
    ("《申命记》检验规则", -700, [
        (-700, "use",  "它就是尺子本身,不预测"),
    ]),
    ("约拿·尼尼微", -400, [
        (-400, "fail", "文本内:宣告 40 天,未发生"),
    ]),
    ("诺查丹玛斯 I.35", 1555, [
        (1559, "hit",  "亨利二世刺眼(+4,无专名)"),
    ]),
    ("诺查丹玛斯 X.72", 1555, [
        (1999, "fail", "1999.7 恐怖大王:失败"),
    ]),
    ("玛雅 2012", 669, [
        (2012, "fail", "13.0.0.0.0:什么也没发生"),
    ]),
    ("米勒 1844", 1843, [
        (1844, "fail", "大失望:未复临"),
    ]),
    ("马尔萨斯 1798", 1798, [
        (1900, "hit",  "机制对(前工业世界)"),
        (2024, "fail", "时点错(化肥/能源改写)"),
    ]),
    ("埃利希 1968", 1968, [
        (1990, "fail", "与西蒙十年对赌:输"),
    ]),
    ("Hansen 1981", 1981, [
        (2020, "hit",  "2020 复盘:曲线接近实测"),
    ]),
]


# ───────────────────────── 01 验收表(第 1 页)─────────────────────────
# 十条判断(取自 08 篇,压缩成"可填写"的形式)
ITEMS = [
    ("A1", "中国人口总量见顶下行", "2022→2045", "统计局总人口/出生数/65+占比"),
    ("A2", "全球人口 2080s 前后见顶", "2080→2100", "UN WPP 分年龄人口"),
    ("A3", "印度人口已超中国", "2023→", "UN WPP(已发生)"),
    ("A4", "光伏装机与学习率继续", "2026→2036", "IRENA 累计装机/单位成本"),
    ("B1", "AI 能力持续提升", "2026→2031", "公开基准 + 任务级生产率研究"),
    ("B2", "AI 带来大规模失业", "2026→2036", "各国失业率/入门岗位招聘数"),
    ("B3", "债务与利息支出上升", "2026→2036", "IMF Fiscal Monitor"),
    ("B4", "升温与极端事件", "2026→2040", "WMO/NOAA 年均温 + 归因研究"),
    ("B5", "地缘多方同时承压", "—(缺条件)", "★ 需先改写成条件句"),
    ("B6", "能源瓶颈转移到电网/储能", "2026→2032", "并网排队时长/变压器交期"),
]

FAILS = {
    "A1": "出生数连续多年回到 1,500 万以上并维持",
    "A2": "全球 TFR 2050 前回到 2.1 以上",
    "A3": "统计口径大幅修正",
    "A4": "装机翻倍而成本不再下降",
    "B1": "多基准连续 3–5 年停滞",
    "B2": "10 年内失业率无趋势性抬升",
    "B3": "债务/GDP 十年持续下降",
    "B4": "全球均温连续多年低于趋势",
    "B5": "无法设定(故本行不算预测)",
    "B6": "并网排队显著缩短且储能骤降",
}


def page1():
    fig, ax = page(*A4)

    txt(ax, 0.07, 0.955, "预言验收表", 20, DARK, "bold")
    txt(ax, 0.07, 0.922, "十条正在被押注的判断 · 写下来,十年后再看谁对", 9.5, MUT)

    txt(ax, 0.93, 0.955, "填表日 ______ / ______ / ______", 8, MUT, ha="right")
    txt(ax, 0.93, 0.930, "填表人 ______________", 8, MUT, ha="right")

    rule(ax, 0.905)

    # 说明
    txt(ax, 0.07, 0.888, "规则:① 每条必须写出「什么算错了」;② 命中率要留分母;③ 只有 A 组可以给时点,B 组只能给条件。",
        7.6, MUT)

    # 表头
    y = 0.858
    hdrs = [(0.07, "编号"), (0.115, "断言(A 惯性 / B 押注)"), (0.40, "时间窗"),
            (0.505, "判定指标(公开来源)"), (0.745, "失败条件(什么算错)"), (0.945, "现状")]
    for x, s in hdrs:
        txt(ax, x, y, s, 7.4, MUT, "bold")

    rule(ax, 0.848, 0.07, 0.95)

    row_h = 0.0725
    y0 = 0.838
    for i, (code, claim, window, metric) in enumerate(ITEMS):
        top = y0 - i * row_h
        bot = top - row_h
        if i % 2 == 0:
            ax.add_patch(Rectangle((0.065, bot + 0.004), 0.885, row_h - 0.008,
                                   facecolor="#fafafa", edgecolor="none",
                                   transform=ax.transAxes, zorder=0))
        txt(ax, 0.072, top - 0.012, code, 9, DARK, "bold")
        color = RED if code.startswith("A") else BLUE
        txt(ax, 0.112, top - 0.010, claim, 8.4, DARK)
        txt(ax, 0.112, top - 0.040, "□ 已核   □ 已被证伪   □ 无法判定", 6.2, MUT)
        txt(ax, 0.400, top - 0.010, window, 7.6, color)
        txt(ax, 0.505, top - 0.010, metric, 7.0, MUT)
        txt(ax, 0.745, top - 0.010, FAILS[code], 7.0, color)
        rule(ax, bot + 0.002, 0.07, 0.95, "#eeeeee")

    # 自评分
    y = 0.088
    rule(ax, y + 0.052)
    txt(ax, 0.07, y + 0.040, "本表自评(按 07 篇六项):① 事前 2　② 具体 1　③ 可证伪 2　④ 独立 2　⑤ 分母 0　⑥ 机制 1　=　8 / 12",
        8, DARK, "bold")
    txt(ax, 0.07, y + 0.018, "⑤ 为什么是 0:分母要等到 2036 年才知道 —— 这一项只能由未来的你补上。",
        7.4, MUT)
    txt(ax, 0.07, y - 0.004, "60-预言与先知 · 第 1 页 / 共 2 页", 6.6, MUT)

    save(fig, "01-预言验收表-A4-p1.png")
    return fig, ax


def page2():
    fig, ax = page(*A4)

    txt(ax, 0.07, 0.955, "2036 年复盘页", 20, DARK, "bold")
    txt(ax, 0.07, 0.922, "把十年前那张表拿出来,一条一条判。判错不可耻,删掉才可耻。", 9.5, MUT)
    txt(ax, 0.93, 0.955, "复盘日 ______ / ______ / ______", 8, MUT, ha="right")
    rule(ax, 0.905)

    y = 0.885
    hdrs = [(0.07, "编号"), (0.115, "回看:断言"), (0.44, "判对"), (0.495, "判错"),
            (0.55, "无法判定"), (0.635, "它错在哪(外部冲击 / 假设错 / 定义糊)")]
    for x, s in hdrs:
        txt(ax, x, y, s, 7.2, MUT, "bold")
    rule(ax, y - 0.010, 0.07, 0.95)

    row_h = 0.058
    y0 = 0.856
    for i, (code, claim, window, metric) in enumerate(ITEMS):
        top = y0 - i * row_h
        bot = top - row_h
        if i % 2 == 0:
            ax.add_patch(Rectangle((0.065, bot + 0.003), 0.885, row_h - 0.006,
                                   facecolor="#fafafa", edgecolor="none",
                                   transform=ax.transAxes, zorder=0))
        txt(ax, 0.072, top - 0.010, code, 8.6, DARK, "bold")
        txt(ax, 0.112, top - 0.009, claim, 7.8, DARK)
        for x in (0.448, 0.503, 0.558):
            ax.add_patch(Rectangle((x, top - 0.026), 0.011, 0.011,
                                   facecolor="white", edgecolor=MUT, lw=0.7,
                                   transform=ax.transAxes))
        rule(ax, bot + 0.002, 0.07, 0.95, "#eeeeee")

    # 汇总
    y = 0.235
    rule(ax, y + 0.050)
    txt(ax, 0.07, y + 0.036, "汇总", 10, DARK, "bold")
    txt(ax, 0.07, y + 0.014,
        "A 组(惯性)判对 ____ / 4　　　 B 组(押注)判对 ____ / 6　　　 无法判定 ____ 条",
        8.4, DARK)

    txt(ax, 0.07, y - 0.014,
        "方法论修正(必填):如果 A 组错了 2 条以上,那么「惯性类可算」这条前提就要改写。写下你的新表述:", 7.6, RED)
    for k in range(3):
        rule(ax, y - 0.040 - k * 0.028, 0.07, 0.93, "#cccccc")

    txt(ax, 0.07, 0.098, "三个必答的问题", 9, DARK, "bold")
    qs = [
        "① 我当年押的,是「机制」还是「叙事」?(叙事只能押注,不能算账)",
        "② 我有没有因为它,改过自己的行动?如果有,改得对吗?",
        "③ 我现在持有的新判断,退出成本有多高?(太高,它就不是判断,是身份)",
    ]
    for k, q in enumerate(qs):
        txt(ax, 0.07, 0.078 - k * 0.019, q, 7.6, MUT)

    txt(ax, 0.07, 0.022, "60-预言与先知 · 第 2 页 / 共 2 页", 6.6, MUT)

    save(fig, "02-预言验收表-2036复盘页.png")
    return fig, ax




# ───────────────────────── 02 出版线时间轴(A4 横版)─────────────────────────
import math

RANGE = 1500.0          # 横轴左右各到 ±1500 年(覆盖 -1225 ~ +1343)
TICKS = [3, 10, 30, 100, 300, 1000]


def f(d):
    """带符号对数位置:-1 … 0 … +1,对称。"""
    if d == 0:
        return 0.0
    s = 1 if d > 0 else -1
    return s * (math.log10(1 + abs(d)) / math.log10(1 + RANGE))


def timeline():
    fig = plt.figure(figsize=A4L)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    L, R = 0.235, 0.968
    x0 = (L + R) / 2

    def X(d):
        return x0 + f(d) * (R - L) / 2

    txt(ax, 0.040, 0.950, "出版线时间轴:六个「应验」全在左边", 19, DARK, "bold")
    txt(ax, 0.040, 0.917,
        "横轴 = 事件距该文本出版日的年数(对数压缩,左右各 ±1500 年)。"
        "左侧 = 事件早于出版 → 无法证明是预言;右侧 = 出版之后 → 真正的考场。",
        8.0, MUT)

    TOP, BOT = 0.862, 0.140

    ax.add_patch(Rectangle((L, BOT), x0 - L, TOP - BOT, facecolor="#f8ece9",
                           edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((x0, BOT), R - x0, TOP - BOT, facecolor="#eaf1f7",
                           edgecolor="none", zorder=0))

    txt(ax, (L + x0) / 2, 0.884, "回填区 · 事件早于出版", 9.2, RED, "bold", ha="center")
    txt(ax, (x0 + R) / 2, 0.884, "考场 · 允许判错", 9.2, BLUE, "bold", ha="center")

    # 刻度网格 + 标签
    for t in TICKS:
        for sgn in (-1, 1):
            xx = X(sgn * t)
            ax.plot([xx, xx], [BOT, TOP], color="#ffffff", lw=0.5, zorder=1)
            txt(ax, xx, 0.112, f"{sgn*t:+d}", 6.0, MUT, ha="center")
    ax.plot([x0, x0], [BOT, TOP], color=DARK, lw=2.2, zorder=6)
    txt(ax, x0, 0.112, "0", 6.4, DARK, "bold", ha="center")
    txt(ax, x0, 0.898, "出版日", 7.6, DARK, "bold", ha="center")

    n = len(CASES)
    rh = (TOP - BOT) / n
    for i, (label, pub, events) in enumerate(CASES):
        cy = TOP - (i + 0.5) * rh
        if i % 2 == 0:
            ax.add_patch(Rectangle((0.040, cy - rh / 2), 0.920, rh,
                                   facecolor="#ffffff", alpha=0.5,
                                   edgecolor="none", zorder=2))
        txt(ax, 0.044, cy + 0.006, label, 7.4, DARK, va="center")
        txt(ax, 0.044, cy - 0.014, f"出版 {pub}", 5.8, MUT, va="center")
        ax.plot([L, R], [cy, cy], color="#e2e2e2", lw=0.55, zorder=3)

        for (yr, kind, note) in events:
            xx = X(yr - pub)
            col = {"hit": RED, "fail": BLUE, "use": GOLD}[kind]
            mk = {"hit": "o", "fail": "X", "use": "s"}[kind]
            ax.plot([xx], [cy], marker=mk, ms=5.0 if kind != "fail" else 5.4,
                    color=col, zorder=7, markeredgecolor="white", markeredgewidth=0.6)

    # 图例
    ly = 0.070
    items = [("o", RED, "宣称应验(=命中)"), ("X", BLUE, "明确失败 / 无命中"),
             ("s", GOLD, "同刻使用:授权,不是预测")]
    lx = 0.240
    for mk, col, s in items:
        ax.plot([lx], [ly], marker=mk, ms=5.0, color=col, markeredgecolor="white",
                markeredgewidth=0.6, zorder=7)
        txt(ax, lx + 0.014, ly + 0.008, s, 7.0, MUT, va="center")
        lx += 0.150

    txt(ax, 0.968, 0.042,
        "读法:左边的点再多,也证明不了预言;右边那 7 个 ×,才是它真正交出的答卷。",
        7.8, DARK, "bold", ha="right")
    txt(ax, 0.040, 0.020, "60-预言与先知 · 出版日检验 · 数据见 README 速查大表", 6.2, MUT)

    save(fig, "03-出版线时间轴-A4.png")
    return fig, ax


# ───────────────────────── ASCII 版(等宽字体)─────────────────────────
import unicodedata

LBL = 28        # 左侧标签区(显示列)
PLOT = 72       # 绘图区列数


def dw(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s, w):
    """按显示宽度补/截到 w 列。"""
    s = s if dw(s) <= w else s[: max(1, w // 2)]
    return s + " " * max(0, w - dw(s))


def acol(d):
    return int(round((0.5 + f(d) / 2) * (PLOT - 1)))


ASCII_TICKS = [10, 100, 1000]

# 点太密时,补一行明细(只给"一条里很多点"的那几行)
ASCII_NOTE = {
    "推背图(通行本)": "690 755 1644 1851 1860 1911 —— 6 条「应验」全部早于 1915",
    "马尔萨斯 1798": "1900 机制应验(前工业世界) / 2024 时点被化肥与能源改写",
}


def ascii_timeline():
    c0 = acol(0)

    def line(ch=" "):
        return [ch] * PLOT

    # 顶部区域标题
    top = line()
    left = "← 回填区:事件早于出版"
    right = "考场:出版之后 →"
    st = max(0, c0 - 1 - dw(left))
    for k, ch in enumerate(left):
        if st + k < c0 - 1:
            top[st + k] = ch
    for k, ch in enumerate(right):
        if c0 + 2 + k < PLOT:
            top[c0 + 2 + k] = ch
    top[c0] = "┬"

    # 刻度
    tick = line()
    for t in ASCII_TICKS:
        for sgn in (-1, 1):
            lab = ("-" if sgn < 0 else "+") + (f"{t//1000}k" if t >= 1000 else str(t))
            c = acol(sgn * t)
            st = c - len(lab) // 2
            for k, ch in enumerate(lab):
                if 0 <= st + k < PLOT:
                    tick[st + k] = ch
    tick[c0] = "0"

    sep = line("─")
    sep[c0] = "┼"

    out = []
    out.append(" " * LBL + "".join(top).rstrip())
    out.append(" " * LBL + "".join(tick).rstrip())
    out.append(" " * LBL + "".join(sep))

    n_l = n_r = n_rh = 0
    for label, pub, events in CASES:
        rows = [line(), line()]        # 两行,冲突时上下错开
        for (yr, kind, note) in sorted(events, key=lambda e: e[0] - pub):
            d = yr - pub
            d = max(-RANGE, min(RANGE, d))
            c = acol(d)
            for r in (0, 1):
                if rows[r][c] in " │":
                    rows[r][c] = {"hit": "●", "fail": "×", "use": "◆"}[kind]
                    break
        for r in (0, 1):
            if rows[r][c0] == " ":
                rows[r][c0] = "│"

        tag = pad(label, LBL - 8) + pad(f"({pub})", 8)
        out.append(tag + "".join(rows[0]).rstrip())
        out.append(" " * LBL + "".join(rows[1]).rstrip())
        if label in ASCII_NOTE:
            out.append(" " * LBL + "  " + ASCII_NOTE[label])

        for (yr, kind, note) in events:
            if kind == "use":
                continue
            if yr - pub < 0:
                n_l += 1
            elif kind == "fail":
                n_r += 1
            else:
                n_rh += 1

    out.append(" " * LBL + "".join(sep).rstrip())
    out.append("")
    out.append(f"  回填区:{n_l} 个「应验」全部落在出版线左侧 —— 它们证明不了预言。")
    out.append(f"  考场:{n_rh} 个命中 + {n_r} 个 ×。")
    out.append("  右侧那 4 个命中,没有一个是「有日期 + 有专名」的具体政治事件:")
    out.append("    马尔萨斯 / Hansen = 机制级(不是事件);I.35 = 无专名无年份;胡也 = 事后配名(+8 年)。")
    out.append("  右侧那 7 个 ×,才是「写得够清楚、于是敢失败」的那一类。")
    out.append("  ● 宣称应验　× 明确失败 / 无命中　◆ 同刻使用(授权,不是预测)")
    return "\n".join(out)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    page1()
    page2()
    timeline()
    a = ascii_timeline()
    with open(os.path.join(OUT, "ascii-timeline.txt"), "w") as fh:
        fh.write(a + "\n")
    print(a)
