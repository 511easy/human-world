#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
55-历代帝陵:江苏 22 项"全国十大考古新发现"的地理分布

输出:
    assets/01-江苏墓葬考古-分布图.png

图要说明的一件事:
    江苏 22 项全部落在"徐州—盱眙—扬州—南京—苏州"这条郡国治所连线上;
    连线以东(南通)为 0,但原因不是"不许挖",而是这条线根本没经过它。

口径:
    · 名单:我苏网《百年考古,江苏曾有哪些重大发现?》全表 22 项,
            另据大河报/文化产业评论统计:河南 50、陕西 28、江苏 22(全国第三)
    · 时代与类型:同上,年份取"入选年度"
    · 坐标:按遗址所在乡镇取近似值,标注在图上供定位用,不作测绘依据
    · 海岸线、长江、湖泊、南通市域:全部手绘示意

用法:
    source .venv/bin/activate
    python 55-历代帝陵/assets/plot-江苏22项分布.py
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Ellipse, FancyBboxPatch
import pathlib

plt.rcParams["font.sans-serif"] = [
    "PingFang SC", "Hiragino Sans GB", "Songti SC",
    "Arial Unicode MS", "Heiti SC",
]
plt.rcParams["axes.unicode_minus"] = False

OUT = pathlib.Path(__file__).resolve().parent
OUT.mkdir(exist_ok=True)

# ============================================================ 配色
C_PRE, C_ZHOU, C_WY = "#5E7A64", "#B0812C", "#A2542C"
C_HAN, C_LIU, C_SUI = "#A93326", "#35659A", "#6A4A78"
C_SEA, C_LAND = "#EBF1F5", "#FDFDFB"
C_RIV, C_INK, C_MUT, C_WARN = "#7FA5C2", "#1E2227", "#6A7076", "#A8342A"

ERA_NAME = {
    C_PRE: "史前", C_ZHOU: "商周", C_WY: "春秋战国",
    C_HAN: "秦汉", C_LIU: "六朝", C_SUI: "隋唐及以后",
}

# ============================================================ 22 项
# (编号, 名称, 经度, 纬度, 色, 类型[m墓/s遗址], 入选年, 号偏移x, 号偏移y, 号对齐)
SITES = [
    (1,  "汤山",          119.06, 32.04, C_PRE, "s", 1994,  0.12,  0.00, "left"),
    (2,  "顺山集",        118.30, 33.45, C_PRE, "s", 2012,  0.12,  0.00, "left"),
    (3,  "龙虬庄",        119.48, 32.82, C_PRE, "s", 1993,  0.12,  0.00, "left"),
    (4,  "三星村",        119.35, 31.78, C_PRE, "s", 1998, -0.12,  0.00, "right"),
    (5,  "东山村",        120.42, 32.00, C_PRE, "s", 2009,  0.12,  0.00, "left"),
    (6,  "赵陵山",        120.98, 31.32, C_PRE, "s", 1992,  0.12,  0.00, "left"),
    (7,  "高城墩",        120.05, 31.95, C_PRE, "s", 1999, -0.12,  0.00, "right"),
    (8,  "蒋庄",          120.10, 32.80, C_PRE, "s", 2015,  0.12,  0.00, "left"),
    (9,  "藤花落",        119.35, 34.68, C_PRE, "s", 2000,  0.12,  0.00, "left"),
    (10, "句容金坛土墩墓群", 119.20, 31.88, C_ZHOU, "m", 2005, -0.14,  0.00, "right"),
    (11, "阖闾城",        120.13, 31.53, C_WY, "s", 2008, -0.12,  0.00, "right"),
    (12, "木渎古城",      120.50, 31.25, C_WY, "s", 2010, -0.12,  0.00, "right"),
    (13, "鸿山越墓",      120.52, 31.47, C_WY, "m", 2004,  0.12,  0.00, "left"),
    (14, "狮子山楚王陵",  117.30, 34.21, C_HAN, "m", 1995,  0.13,  0.00, "left"),
    (15, "大云山江都王陵", 118.72, 32.93, C_HAN, "m", 2011,  0.13,  0.02, "left"),
    (16, "土山二号墓",    117.15, 34.25, C_HAN, "m", 2020, -0.13, -0.16, "right"),
    (17, "仙鹤观·象山",   118.90, 32.14, C_LIU, "m", 1998,  0.13,  0.00, "left"),
    (18, "钟山坛类",      118.88, 32.02, C_LIU, "s", 2000, -0.13,  0.00, "right"),
    (19, "隋炀帝墓",      119.31, 32.44, C_SUI, "m", 2013, -0.13,  0.00, "right"),
    (20, "扬州唐城",      119.45, 32.47, C_SUI, "s", 1993,  0.13,  0.00, "left"),
    (21, "黄泗浦",        120.58, 31.88, C_SUI, "s", 2018,  0.12,  0.00, "left"),
    (22, "大报恩寺",      118.74, 31.96, C_SUI, "s", 2010, -0.13,  0.00, "right"),
]

# 国都/郡治(只有这四个是权力中心):(名称, 经度, 纬度, 身份, dx, dy, 对齐)
CAPS = [
    ("徐州", 117.19, 34.30, "楚国 · 彭城", -0.17,  0.26, "right"),
    ("扬州", 119.42, 32.32, "广陵 · 江都国都", 0.16, -0.27, "left"),
    ("南京", 118.79, 32.13, "六朝 · 建康", -0.18, -0.26, "right"),
    ("苏州", 120.62, 31.28, "吴国 · 姑苏", 0.13, -0.19, "left"),
]
# 主走廊(邗沟—江南河):徐州 → 扬州 → 苏州
CHAIN = [(117.19, 34.30), (119.42, 32.32), (120.62, 31.28)]
# 支线(溯江而上):扬州 → 建康
SPUR = [(119.42, 32.32), (118.79, 32.13)]

# ============================================================ 地理示意
COAST = [(119.14, 34.86), (119.74, 34.40), (120.10, 34.04), (120.36, 33.68),
         (120.62, 33.30), (120.97, 32.94), (121.22, 32.60), (121.54, 32.24),
         (121.88, 31.94), (121.96, 31.80)]

YANGTZE = [(116.30, 31.84), (117.15, 31.92), (118.05, 31.88), (118.70, 32.06),
           (119.15, 32.20), (119.44, 32.16), (119.90, 32.14), (120.26, 31.98),
           (120.56, 31.92), (120.90, 31.82), (121.30, 31.76), (121.86, 31.64),
           (122.30, 31.56)]

NTONG = [(120.16, 32.56), (120.96, 32.60), (121.36, 32.16), (121.60, 31.84),
         (121.20, 31.72), (120.68, 31.88), (120.24, 32.12)]

LAKES = [(120.16, 31.18, 0.25, 0.19, "太湖"),
         (118.64, 33.32, 0.19, 0.14, "洪泽湖")]


def build():
    fig = plt.figure(figsize=(16.6, 9.4), facecolor="white")
    ax = fig.add_axes([0.028, 0.052, 0.545, 0.850])
    ax.set_facecolor(C_LAND)
    ax.set_xlim(116.25, 122.35)
    ax.set_ylim(30.50, 35.18)
    ax.set_aspect(1.17)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#D5D8DB")

    # 黄海
    ax.add_patch(Polygon(COAST + [(122.35, 31.56), (122.35, 35.18)],
                         closed=True, facecolor=C_SEA, edgecolor="none", zorder=0))
    ax.text(121.75, 34.45, "黄   海", fontsize=10.5, color="#9CB5C6",
            ha="center", va="center", zorder=1, style="italic")

    # 湖
    for lx, ly, rx, ry, nm in LAKES:
        ax.add_patch(Ellipse((lx, ly), rx * 2, ry * 2, facecolor=C_SEA,
                             edgecolor=C_RIV, lw=0.7, zorder=1))
        ax.text(lx, ly, nm, fontsize=7.2, color="#7195AC",
                ha="center", va="center", zorder=2)

    # 长江
    xs, ys = [p[0] for p in YANGTZE], [p[1] for p in YANGTZE]
    ax.plot(xs, ys, color=C_RIV, lw=6.5, solid_capstyle="round", zorder=1, alpha=0.8)
    ax.plot(xs, ys, color="white", lw=2.8, solid_capstyle="round", zorder=1)
    ax.text(117.45, 32.02, "长  江", fontsize=9.2, color="#48799B",
            ha="center", zorder=2, style="italic")

    # 海岸线
    ax.plot([p[0] for p in COAST], [p[1] for p in COAST],
            color="#9CB6C7", lw=1.2, zorder=2)

    # 南通空白
    ax.add_patch(Polygon(NTONG, closed=True, facecolor="#F5E3DF",
                         edgecolor=C_WARN, lw=1.5, ls=(0, (5, 3)),
                         alpha=0.6, hatch="////", zorder=2))
    ax.text(120.98, 32.30, "南通\n0 项", fontsize=13, color=C_WARN,
            ha="center", va="center", zorder=7, weight="bold", linespacing=1.35,
            bbox=dict(boxstyle="round,pad=0.30", fc="white", ec=C_WARN,
                      lw=1.0, alpha=0.96))
    ax.text(120.98, 32.09, "示意范围,非精确市界", fontsize=6.4,
            color="#9C6C64", ha="center", va="center", zorder=7)

    # 走廊:主走廊(邗沟—江南河)+ 溯江支线
    ax.plot([p[0] for p in CHAIN], [p[1] for p in CHAIN], color="#23272E",
            lw=2.0, ls=(0, (7, 4)), alpha=0.5, zorder=3, solid_capstyle="round")
    ax.plot([p[0] for p in SPUR], [p[1] for p in SPUR], color="#23272E",
            lw=1.5, ls=(0, (3, 3)), alpha=0.42, zorder=3, solid_capstyle="round")

    # 22 个点 + 编号
    for n, nm, lo, la, col, tp, yr, dx, dy, ha in SITES:
        ax.scatter([lo], [la], s=(78 if tp == "m" else 52), marker=("o" if tp == "m" else "s"),
                   c=col, edgecolors="white", linewidths=1.25, zorder=5)
        ax.text(lo + dx, la + dy, str(n), fontsize=7.2, color=col,
                ha=ha, va="center", zorder=6, weight="bold")

    # 国都/郡治
    for nm, lo, la, what, dx, dy, ha in CAPS:
        ax.scatter([lo], [la], s=175, marker="D", facecolors="white",
                   edgecolors=C_INK, linewidths=1.7, zorder=8)
        ax.scatter([lo], [la], s=18, marker="D", c=C_INK, zorder=9)
        ax.text(lo + dx, la + dy, nm, fontsize=12.4, color=C_INK,
                ha=ha, va="center", weight="bold", zorder=9)
        ax.text(lo + dx, la + dy - 0.155, what, fontsize=7.3, color=C_MUT,
                ha=ha, va="center", zorder=9)

    # 属县标注(大云山所在,非国都)
    ax.annotate("大云山:属县东阳,\n不在国都广陵",
                xy=(118.72, 32.93), xytext=(117.55, 32.44),
                fontsize=7.2, color="#8A5A2B", ha="left", va="center",
                linespacing=1.5, zorder=7,
                arrowprops=dict(arrowstyle="-", color="#8A5A2B", lw=0.9,
                                ls=(0, (2, 2)),
                                connectionstyle="arc3,rad=-0.18"))

    # 经纬标注
    for lo in range(117, 123):
        ax.text(lo, 30.60, f"{lo}°E", fontsize=6.4, color="#ADB2B8",
                ha="center", va="bottom", zorder=2)
    for la in range(31, 36):
        ax.text(116.32, la, f"{la}°N", fontsize=6.4, color="#ADB2B8",
                ha="left", va="center", zorder=2)

    # 空白带注记
    ax.annotate("", xy=(120.55, 32.66), xytext=(121.52, 33.50),
                arrowprops=dict(arrowstyle="-|>", color=C_WARN, lw=1.5,
                                connectionstyle="arc3,rad=0.20"), zorder=6)
    ax.text(121.58, 33.55, "连线以东:\n南通全境 0 项\n盐城、泰州只有\n跨市界的蒋庄(8)",
            fontsize=7.6, color=C_WARN, ha="left", va="bottom",
            linespacing=1.55, zorder=6)

    # 标题
    fig.text(0.028, 0.968,
             "江苏 22 项「全国十大考古新发现」,20 项落在一条走廊 50 公里内",
             fontsize=18.6, color=C_INK, weight="bold", ha="left", va="top")
    fig.text(0.028, 0.923,
             "◆ 国都 / 郡治(徐州·扬州·南京·苏州)    ■ 遗址/城址 15 项    "
             "● 墓葬/墓地 7 项    数字与右栏编号对应",
             fontsize=8.8, color=C_MUT, ha="left", va="top")

    panel(fig)
    fig.text(0.028, 0.016,
             "名单据《百年考古,江苏曾有哪些重大发现?》全表 22 项;"
             "总数据大河报/文化产业评论统计(河南 50、陕西 28、江苏 22,全国第三)。"
             "坐标为乡镇级近似值;海岸线、长江、湖泊、市界均为示意,不作测绘依据。",
             fontsize=6.6, color="#9EA3A9", ha="left", va="bottom")

    p = OUT / "01-江苏墓葬考古-分布图.png"
    fig.savefig(p, dpi=190, facecolor="white")
    plt.close(fig)

    # 转成 RGB(去掉 alpha 通道),兼容性更好、体积更小
    try:
        from PIL import Image
        im = Image.open(p)
        if im.mode != "RGB":
            im.convert("RGB").save(p, optimize=True)
    except Exception as e:
        print("  (RGB 转换跳过:", e, ")")

    print("saved:", p)


def panel(fig):
    ax = fig.add_axes([0.598, 0.052, 0.382, 0.850])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    y = 1.0

    def head(t, yy, c=C_INK):
        ax.text(0.0, yy, t, fontsize=10.6, color=c, weight="bold",
                ha="left", va="top")
        ax.plot([0.0, 1.0], [yy - 0.028, yy - 0.028], color="#D9DCDF", lw=0.85)
        return yy - 0.058

    # ---------- 22 项清单(两栏)
    y = head("22 项清单(按时代)", y)
    colx = [0.0, 0.515]
    rowstep = 0.0389
    for i, (n, nm, lo, la, col, tp, yr, *_ ) in enumerate(SITES):
        cx = colx[0] if i < 11 else colx[1]
        ry = y - (i % 11) * rowstep
        ax.scatter([cx + 0.012], [ry - 0.009], s=26, marker=("o" if tp == "m" else "s"),
                   c=col, edgecolors="white", linewidths=0.9, clip_on=False)
        ax.text(cx + 0.040, ry, f"{n:>2}", fontsize=7.6, color=col,
                ha="left", va="top", weight="bold")
        ax.text(cx + 0.088, ry, nm, fontsize=7.9, color="#22262B",
                ha="left", va="top")
        ax.text(cx + 0.470, ry, str(yr), fontsize=7.4, color="#8A9096",
                ha="right", va="top")
    y = 0.500

    # ---------- 结构
    y = head("结构", y)
    for lab, n, c in [("墓葬 / 墓地", 7, C_HAN), ("遗址 / 城址", 15, "#4C5763")]:
        ax.text(0.012, y, lab, fontsize=8.6, color="#2B3036", ha="left", va="top")
        ax.text(0.985, y, f"{n} 项", fontsize=8.6, color=c, ha="right",
                va="top", weight="bold")
        y -= 0.036
    ax.text(0.012, y - 0.006, "本册只关心第一行 —— 7 项。", fontsize=7.9,
            color=C_WARN, ha="left", va="top", style="italic")
    ax.text(0.012, 0.318,
            "20 / 22 项距这条走廊 ≤ 50 km(中位数 14 km);最远藤花落 175 km。",
            fontsize=7.5, color="#5A6068", ha="left", va="top")

    # ---------- 结论框(固定锚点)
    ctop = 0.302
    box = FancyBboxPatch((0.0, 0.120), 1.0, 0.176,
                         boxstyle="round,pad=0.014", facecolor="#F7F8F9",
                         edgecolor="#D3D7DB", lw=0.9,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.025, ctop - 0.028, "这条连线是什么", fontsize=8.9, color=C_INK,
            ha="left", va="top", weight="bold", zorder=2)
    ax.text(0.025, ctop - 0.066,
            "它不是地理线,是权力线:有封国、有国都的\n"
            "地方才产生王;有王,才有王陵、金缕玉衣、\n"
            "黄肠题凑,才有能被《三国志》对上的金印。\n"
            "盱眙是反例 —— 大云山在属县东阳,不在国都\n"
            "广陵:王陵可埋属县,属县却不是权力中心。",
            fontsize=7.65, color="#33383E", ha="left", va="top",
            linespacing=1.60, zorder=2)

    # ---------- 南通框(固定锚点)
    box = FancyBboxPatch((0.0, 0.002), 1.0, 0.108,
                         boxstyle="round,pad=0.014", facecolor="#FBEFEC",
                         edgecolor=C_WARN, lw=1.0,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.025, 0.092, "南通为什么是 0", fontsize=8.9, color=C_WARN,
            ha="left", va="top", weight="bold", zorder=2)
    ax.text(0.025, 0.062,
            "不是「不许挖」:汉代此地大半是海,\n"
            "最高建制只到「静海都镇遏使」。",
            fontsize=7.9, color="#7B423A", ha="left", va="top",
            linespacing=1.66, zorder=2)


if __name__ == "__main__":
    build()
