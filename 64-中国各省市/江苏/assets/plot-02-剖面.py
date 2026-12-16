#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""江苏:三条地面剖面(纵轴放大到 0–78 米)

输出 images/02-江苏三条剖面.png

为什么把纵轴压到 78 米:
    如果按 0–700 米画,三条剖面全部贴在图底,什么也看不出来 ——
    而「什么也看不出来」恰恰是江苏的真相。所以这里做两件事:
    ① 纵轴放大到 0–78 m,让 1 米、3 米、5 米、20 米的差别显形;
    ② 超出 78 m 的山,用箭头标出框外高度,不隐藏它们。

口径:
    · 高程:Terrarium/Mapzen z10,沿线 5 m 采样
    · 湖面/海面为负高程,图中按水面处理(填蓝)
    · 剖面线是人为选定的城市连线,会横穿湖面

用法:
    source .venv/bin/activate
    python 64-中国各省市/江苏/assets/plot-02-剖面.py
"""
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, Rectangle

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dem import DEM  # noqa: E402

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Songti SC",
                                   "Arial Unicode MS", "Heiti SC"]
plt.rcParams["axes.unicode_minus"] = False

IMG = HERE.parent / "images" / "02-江苏三条剖面.png"

INK, MUT, GRID = "#1B1F24", "#6C7278", "#E2E5E8"
LAND = "#6E8F52"
WATER = "#7FA8C4"
TOPO = "#8C6A45"

LINES = [
    {
        "title": "A 西—东 · 350 km:宁镇丘陵 → 仪扬丘陵 → 里下河 → 沿江 → 黄海",
        "pts": [(118.30, 32.30), (118.85, 32.07), (119.42, 32.32),
                (119.90, 32.52), (120.60, 32.35), (121.30, 32.22), (121.78, 32.16)],
        "marks": [("南京\n江宁", 118.85, 32.07), ("扬州", 119.42, 32.32),
                  ("泰州", 119.90, 32.52), ("南通", 120.85, 32.32)],
        "segs": [(8, 62, "宁镇、仪扬丘陵\n局部 50–370 m"),
                 (105, 290, "里下河—沿江圩田带\n地面稳定在 2–8 m"),
                 (308, 348, "黄海\n岸外即滩涂")],
    },
    {
        "title": "B 北—南 · 439 km:赣榆低山 → 沂沭平原 → 里下河 → 沿江 → 宜溧山地",
        "pts": [(119.12, 35.15), (119.28, 34.65), (119.18, 34.15), (119.30, 33.62),
                (119.42, 33.20), (119.45, 32.75), (119.60, 32.05), (119.68, 31.70),
                (119.75, 31.25)],
        "marks": [("赣榆", 119.12, 35.15), ("云台山", 119.28, 34.65),
                  ("沭阳", 119.22, 33.99), ("淮安", 119.30, 33.40),
                  ("扬州", 119.42, 32.72), ("宜兴", 119.75, 31.32)],
        "segs": [(4, 26, "沂沭低山\n最高 624 m"),
                 (130, 330, "里下河浅洼平原\n1.5–3 m,汛期靠泵站"),
                 (415, 436, "宜溧山地\n最高 611 m")],
    },
    {
        "title": "C 西北—东南 · 549 km:徐淮黄泛 → 洪泽湖 → 里下河 → 长江 → 太湖",
        "pts": [(116.55, 34.70), (117.20, 34.26), (117.85, 33.95), (118.35, 33.62),
                (118.70, 33.10), (118.95, 32.85), (119.30, 32.40), (119.45, 32.15),
                (119.75, 31.90), (120.05, 31.35), (120.45, 31.15)],
        "marks": [("丰县", 116.55, 34.70), ("徐州", 117.20, 34.26),
                  ("宿迁", 118.30, 33.95), ("淮安", 118.85, 33.30),
                  ("扬州", 119.42, 32.40), ("镇江", 119.45, 32.15),
                  ("苏州", 120.45, 31.25)],
        "segs": [(10, 150, "徐淮黄泛平原\n25–42 m,全省最高的一片平地"),
                 (300, 345, "洪泽湖\n湖底 10–11 m\n东侧平原 1.5–6 m"),
                 (500, 545, "太湖\n湖底 1–2 m\n岸边城市 3–5 m")],
    },
]

YMIN, YMAX = -14, 78


def sample(pts, n=1000):
    lon = np.array([p[0] for p in pts])
    lat = np.array([p[1] for p in pts])
    dx = np.diff(lon) * 111.32 * np.cos(np.radians((lat[1:] + lat[:-1]) / 2))
    dy = np.diff(lat) * 110.57
    seg = np.hypot(dx, dy)
    cum = np.concatenate([[0], np.cumsum(seg)])
    tt = np.linspace(0, cum[-1], n)
    return tt, np.interp(tt, cum, lon), np.interp(tt, cum, lat), cum


def main():
    dem = DEM(10, "/tmp/jsdem")
    dem.z_hi = None

    fig = plt.figure(figsize=(16.4, 11.8), facecolor="white")
    gs = fig.add_gridspec(3, 1, left=0.056, right=0.768, top=0.862, bottom=0.086,
                          hspace=0.70)

    for k, L in enumerate(LINES):
        ax = fig.add_subplot(gs[k])
        tt, LO, LA, cum = sample(L["pts"])
        el = np.array([dem.at(lo, la)[0] for lo, la in zip(LO, LA)])
        el = np.nan_to_num(el, nan=0.0)
        water = el <= 0.4
        ground = np.clip(el, 0, None)
        shown = np.clip(ground, 0, YMAX - 1.6)

        ax.set_facecolor("white")
        ax.fill_between(tt, 0, shown, color=LAND, alpha=0.24, zorder=2, lw=0)
        ax.plot(tt, shown, color=LAND, lw=1.7, zorder=4, solid_capstyle="round")
        ax.fill_between(tt, YMIN, 0, where=water, color=WATER, alpha=0.45,
                        zorder=3, lw=0)
        ax.axhline(0, color="#9FB4C2", lw=0.9, zorder=3)
        ax.axhline(5, color="#C77B3C", lw=1.0, ls=(0, (5, 3)), zorder=5)
        ax.axhline(20, color="#A98E5C", lw=0.9, ls=(0, (2, 3)), zorder=5)

        ax.set_xlim(0, cum[-1])
        ax.set_ylim(YMIN, YMAX)
        ax.set_yticks([0, 5, 20, 50])
        ax.tick_params(colors=MUT, labelsize=8.6, length=3, width=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color("#C3C8CC")
        ax.grid(axis="y", color=GRID, lw=0.7)
        ax.grid(axis="x", color=GRID, lw=0.7, alpha=0.55)
        ax.set_axisbelow(True)
        ax.set_ylabel("海拔 m\n纵轴至 78 m", fontsize=8.6, color=INK,
                      labelpad=8, linespacing=1.5)
        ax.set_title(L["title"], fontsize=12.2, color=INK, loc="left", pad=9)

        xt, xl = [], []
        for nm, lo, la in L["marks"]:
            d = np.hypot((LO - lo) * 111.0 * np.cos(np.radians(la)), (LA - la) * 110.6)
            t = float(tt[int(np.argmin(d))])
            xt.append(t)
            xl.append(nm)
            ax.axvline(t, color="#C4C9CE", lw=0.8, ls=(0, (1, 2)), zorder=1)
        ax.set_xticks(xt)
        ax.set_xticklabels(xl, fontsize=8.5, color=INK, linespacing=1.4)
        ax.set_xlabel("沿线距离 km", fontsize=8.8, color=MUT, labelpad=5)

        for a, b, txt in L["segs"]:
            i0 = int(min(a / cum[-1], 1) * (len(tt) - 1))
            i1 = int(min(b / cum[-1], 1) * (len(tt) - 1)) + 1
            base = float(np.percentile(shown[i0:i1], 85))
            yy = min(max(base + 26, 34), YMAX - 18)
            ax.annotate(txt, xy=((a + b) / 2, yy), fontsize=8.0, color="#4E3426",
                        ha="center", va="center", linespacing=1.55, zorder=8,
                        bbox=dict(boxstyle="round,pad=0.28", fc="white",
                                  ec="#D6BFAF", lw=0.7, alpha=0.95))

        gmax = ground.max()
        ipk = int(np.argmax(ground))
        if gmax > YMAX - 1.8:
            for i in np.where(ground > YMAX - 3)[0][::max(1, len(np.where(ground > YMAX - 3)[0]) // 7)]:
                ax.annotate("", xy=(tt[i], YMAX - 2.5), xytext=(tt[i], YMAX - 14),
                            arrowprops=dict(arrowstyle="-|>", color=TOPO, lw=1.2),
                            zorder=7)
            ax.annotate(f"↑ {gmax:.0f} m", xy=(tt[ipk], YMAX - 2.5), xytext=(6, 0),
                        textcoords="offset points", fontsize=8.6, color=TOPO,
                        ha="left", va="center", weight="bold", zorder=9)
        else:
            ax.annotate(f"{gmax:.0f} m", xy=(tt[ipk], gmax), xytext=(0, 8),
                        textcoords="offset points", fontsize=8.6, color=TOPO,
                        ha="center", weight="bold", zorder=9)

        land = ground[~water]
        ax.text(0.995, 0.960, f"陆地最高 {land.max():.0f} m  ·  "
                              f"中点 {np.median(land):.1f} m  ·  "
                              f"水面 {water.mean() * 100:.0f}%  ·  "
                              f"<20 m 占 {np.mean(land < 20) * 100:.0f}%",
                transform=ax.transAxes, fontsize=8.4, color=MUT, ha="right",
                va="top", zorder=9,
                bbox=dict(boxstyle="round,pad=0.24", fc="white", ec="none", alpha=0.82))

        ax.text(cum[-1] * 0.004, 5.9, "5 m", fontsize=7.3, color="#B36A2C", va="bottom")
        ax.text(cum[-1] * 0.004, 21.2, "20 m", fontsize=7.3, color="#8A7340", va="bottom")

    fig.text(0.056, 0.973,
             "三条剖面:纵轴只画到 78 米,而江苏 79% 的陆地在这条线以下",
             fontsize=22.5, color=INK, weight="bold", ha="left", va="top")
    fig.text(0.056, 0.934,
             "纵轴放大到 1:78 之后,江苏的形状才出来:一条贴着 0 m 的细线,上面零星插着几座 300–600 m 的山。"
             "真正的分界线是 5 米和 20 米,不是 500 米。",
             fontsize=10.0, color=MUT, ha="left", va="top")

    side(fig)
    fig.text(0.056, 0.016,
             "高程:Terrarium/Mapzen z10(约 150 m/px),沿线 5 m 采样;湖面与海面为负高程,图中按水面处理,不计入陆地统计。"
             "橙虚线 5 m = 圩区上限,褐虚线 20 m = 平原腹地;超出 78 m 的峰用箭头标在框外,未做截断。"
             "剖面线为人为选定的城市连线,横穿湖面处不作测距用。",
             fontsize=7.2, color="#9AA0A6", ha="left", va="bottom")

    fig.savefig(IMG, dpi=190, facecolor="white")
    plt.close(fig)
    print("saved", IMG)


def side(fig):
    ax = fig.add_axes([0.792, 0.086, 0.196, 0.786])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    y = 1.0

    def head(t, yy):
        ax.text(0.0, yy, t, fontsize=10.0, color=INK, weight="bold",
                ha="left", va="top", linespacing=1.5)
        ax.plot([0.0, 1.0], [yy - 0.026, yy - 0.026], color="#D6D9DC", lw=0.9)
        return yy - 0.054

    y = head("省域最大高差\n(同一把尺子)", y)
    bars = [("四川", 7320.9, "#A9542C"), ("天津", 1052.0, "#9A9FA4"),
            ("江苏", 622.9, "#5E7A64"), ("上海", 103.7, "#B9BEC3")]
    for i, (nm, v, c) in enumerate(bars):
        h = max((v / 7350) * 0.180, 0.003)
        x = 0.02 + i * 0.250
        ax.add_patch(Rectangle((x, y - h), 0.150, h, facecolor=c,
                               edgecolor="none", alpha=0.86))
        ax.text(x + 0.075, y - h - 0.006, f"{v:,.0f}", fontsize=6.8, color=c,
                ha="center", va="top", weight="bold")
        ax.text(x + 0.075, y + 0.005, nm, fontsize=7.5, color="#3A4046",
                ha="center", va="bottom")
    y -= 0.244
    ax.text(0.0, y, "四川是江苏的 11.8 倍。\n"
                    "两省剖面画在同一把尺子上,\n"
                    "江苏那条就是一条直线。",
            fontsize=7.6, color="#5A3A26", ha="left", va="top", linespacing=1.6)
    y -= 0.082

    y = head("按海拔切四带\n(占全省面积)", y)
    for a, b, pct, txt in [
        ("0–5 m", "圩区", "49.8%",
         "射阳 建湖 兴化 昆山 太仓\n海堤、江堤、圩堤 + 泵站"),
        ("5–20 m", "平原腹地", "29.6%",
         "淮安 扬州 南通 盐城西部\n多数县城在这一带"),
        ("20–50 m", "高平地", "17.4%",
         "徐州 丰县 沛县 铜山\n黄泛冲积抬起来的一整片"),
        ("50–624 m", "丘陵", "3.3%",
         "云台 宜溧 宁镇 盱眙 徐州残丘\n全省只有这些地方算「山」"),
    ]:
        ax.text(0.0, y, a, fontsize=9.0, color=INK, weight="bold", ha="left", va="top")
        ax.text(0.235, y, b, fontsize=7.9, color="#8A6A44", ha="left", va="top")
        ax.text(1.0, y, pct, fontsize=8.5, color="#5E7A64", ha="right", va="top",
                weight="bold")
        ax.text(0.0, y - 0.024, txt, fontsize=7.1, color=MUT, ha="left", va="top",
                linespacing=1.5)
        y -= 0.070
    y -= 0.002

    y = head("《江苏省志·地理志》\n六大地貌区", y)
    for nm, has in [("沂沭低山丘陵平原", 1), ("徐淮黄泛平原", 0),
                    ("江淮湖洼平原", 0), ("苏北滨海平原", 0),
                    ("长江三角洲", 0), ("宁镇扬低山丘陵岗地", 1)]:
        ax.text(0.010, y, "· " + nm, fontsize=7.6,
                color="#4E3426" if has else "#3A4046", ha="left", va="top")
        if has:
            ax.text(0.985, y, "有山", fontsize=6.8, color="#8A6A44", ha="right",
                    va="top")
        y -= 0.0275
    y -= 0.008
    ax.text(0.0, y, "六个区里只有两个有山,\n其余四个都是水冲出来的。",
            fontsize=7.4, color="#5A3A26", ha="left", va="top", linespacing=1.55)

    box = FancyBboxPatch((0.0, 0.0), 1.0, 0.158,
                         boxstyle="round,pad=0.014", facecolor="#F6F8F9",
                         edgecolor="#CFD4D8", lw=0.9,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.026, 0.139, "在江苏,「海拔」是个错问题", fontsize=8.7,
            color=INK, weight="bold", ha="left", va="top", zorder=2)
    ax.text(0.026, 0.107,
            "该问的是「堤外水位比堤内地面高多少」。\n"
            "洪泽湖湖底 10–11 m,东侧平原 1.5–6 m,\n"
            "所以叫「悬湖」:湖在屋顶上。\n"
            "太湖湖底 1–2 m,岸边城市 3–5 m,\n"
            "所以要防的不是海,是内涝。",
            fontsize=7.3, color="#33383E", ha="left", va="top",
            linespacing=1.58, zorder=2)

    _ = y


if __name__ == "__main__":
    main()
