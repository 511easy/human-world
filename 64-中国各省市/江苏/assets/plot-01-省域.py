#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""江苏:省域地形与 13 个设区市

输出 images/01-江苏地形与13市.png

图要说明的一件事:
    江苏不是一个"平原省",是一个"被水切成几块的平原省"。
    全省 86.9% 是平原、16.9% 是水面 —— 真正把它分成十三块的不是山,是水。

口径:
    · 高程:Terrarium/Mapzen z10(约 150 m/px),湖面/海面为负值,渲染时单独上色
    · 市界/县界:DataV.GeoAtlas(2025)
    · 人口:2024 年末,《江苏统计年鉴 2025》表 20-1
    · 剖面线的三条位置写在脚本里,与 02 剖面图严格对应

用法:
    source .venv/bin/activate
    python 64-中国各省市/江苏/assets/plot-01-省域.py
"""
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap, LightSource
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dem import DEM  # noqa: E402
from data import CITY  # noqa: E402

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Songti SC",
                                   "Arial Unicode MS", "Heiti SC"]
plt.rcParams["axes.unicode_minus"] = False

IMGS = HERE.parent / "images"
OUT = IMGS / "01-江苏地形与13市.png"

# ------------------------------------------------------------------ 配色
INK, MUT, GRID = "#1B1F24", "#6C7278", "#DDD"
WATER = "#D8E4EC"
SEA = "#E7EFF4"
BOUND = "#2B3038"
CBOUND = "#FFFFFF"

# 高程分级:江苏太平,0–5 m 里要切三刀
BOUNDS = [0, 1, 2, 3, 5, 8, 12, 20, 35, 60, 100, 160, 260, 400, 650]
COLORS = ["#F4F7EC", "#EDF3E1", "#E6EFD6", "#DDE9C8", "#CFE0B4",
          "#BDD49C", "#A8C584", "#92B36E", "#7C9F5C", "#68894F",
          "#8A7C55", "#A08A5E", "#B79B68", "#CBB07A"]
CMAP = ListedColormap(COLORS)
NORM = BoundaryNorm(BOUNDS, CMAP.N)

# 三大区域
REGION = {
    "苏南": ["南京市", "无锡市", "常州市", "苏州市", "镇江市"],
    "苏中": ["南通市", "扬州市", "泰州市"],
    "苏北": ["徐州市", "连云港市", "淮安市", "盐城市", "宿迁市"],
}

# 三条剖面线:(名, 起, 止) —— 与 02 图一一对应
PROFILES = [
    ("A", (118.30, 32.58), (121.70, 32.40), "A 西—东:江淮线(南京—扬州—泰州—南通—黄海)"),
    ("B", (119.05, 35.10), (119.75, 31.20), "B 北—南:沂沭丘陵 → 里下河 → 沿江(赣榆—淮安—扬州—宜兴)"),
    ("C", (116.50, 34.60), (121.20, 31.05), "C 西北—东南:徐淮黄泛 → 里下河 → 太湖(徐州—淮安—苏州)"),
]

# 关键地点
SPOTS = [
    ("云台山 玉女峰\n624.4 m · 全省最高", 119.28, 34.65, 0.00, 0.62, "center"),
    ("紫金山 448.9 m", 118.85, 32.07, -0.30, -0.30, "right"),
    ("黄塔顶 611.5 m\n全省第二高", 119.68, 31.20, 0.28, -0.42, "left"),
    ("锅底山 541 m", 119.40, 31.32, -0.30, 0.30, "right"),
    ("大洞山 361 m", 117.55, 34.42, 0.26, 0.20, "left"),
    ("废黄河堤 8.5 m\n盐城全境最高", 119.95, 34.05, 0.30, 0.30, "left"),
    ("兴化「锅底洼」\n均海拔 1.5 m · 全省最低", 119.85, 32.94, -0.16, -0.52, "right"),
]


def poly_path(geom):
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    verts, codes = [], []
    for poly in polys:
        rings = poly if t == "MultiPolygon" else [poly]
        for ring in rings:
            pts = [tuple(c) for c in ring]
            if len(pts) < 3:
                continue
            verts.extend(pts)
            codes.extend([MPath.MOVETO] + [MPath.LINETO] * (len(pts) - 2) + [MPath.CLOSEPOLY])
    return MPath(verts, codes)


def main():
    IMGS.mkdir(exist_ok=True)
    dem = DEM(10, "/tmp/jsdem")
    dem.z_hi = None
    arr, extent = dem.extent_grid()

    # 高程:水面单独处理
    z = np.clip(np.nan_to_num(arr, nan=0.0), 0, None)
    land = np.nan_to_num(arr, nan=0.0) > 0.35

    # 山体阴影(平地省份,垂直夸张要大)
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(z, vert_exag=26, dx=1, dy=1)

    fig = plt.figure(figsize=(17.0, 12.4), facecolor="white")
    ax = fig.add_axes([0.020, 0.055, 0.700, 0.845])
    ax.set_facecolor(SEA)
    ax.set_xlim(116.15, 122.42)
    ax.set_ylim(30.55, 35.35)
    ax.set_aspect(1.28)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#CBD0D5")

    # 底:高程
    ax.imshow(z, extent=extent, origin="lower", cmap=CMAP, norm=NORM,
              interpolation="bilinear", zorder=1, alpha=1.0)
    # 水面盖掉
    ax.imshow(np.where(np.nan_to_num(arr, nan=0.0) <= 0.35, 1, np.nan),
              extent=extent, origin="lower", cmap=ListedColormap([WATER]),
              interpolation="nearest", zorder=2, alpha=0.95)
    # 阴影
    ax.imshow(hs, extent=extent, origin="lower", cmap="gray",
              alpha=0.34, interpolation="bilinear", zorder=3)

    cities = json.loads((HERE.parent / "geojson" / "320000_full.json").read_text("utf-8"))

    # 县界
    for c in cities["features"]:
        code = c["properties"]["adcode"]
        p = HERE.parent / "geojson" / f"{code}_full.json"
        if not p.exists():
            continue
        cj = json.loads(p.read_text("utf-8"))
        for f in cj["features"]:
            ax.add_patch(PathPatch(poly_path(f["geometry"]), facecolor="none",
                                   edgecolor=CBOUND, lw=0.55, alpha=0.75, zorder=4))

    # 市界
    for c in cities["features"]:
        ax.add_patch(PathPatch(poly_path(c["geometry"]), facecolor="none",
                               edgecolor=BOUND, lw=1.35, alpha=0.92, zorder=5))

    # 剖面线
    for tag, a, b, _ in PROFILES:
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#8C2F39", lw=1.6,
                ls=(0, (9, 4)), zorder=6, solid_capstyle="butt")
        for pt, lab in ((a, tag), (b, tag + "′")):
            ax.scatter([pt[0]], [pt[1]], s=34, marker="o", facecolors="white",
                       edgecolors="#8C2F39", linewidths=1.6, zorder=7)
            ax.text(pt[0], pt[1] + 0.10, lab, fontsize=10.5, color="#8C2F39",
                    ha="center", va="bottom", weight="bold", zorder=7)

    # 城市标注
    POS = {  # 名称 → (dx, dy, ha, 字号)
        "南京市": (-0.10, -0.30, "right", 14.5),
        "无锡市": (0.02, -0.26, "center", 12.0),
        "徐州市": (-0.05, 0.24, "center", 13.5),
        "常州市": (0.16, -0.20, "left", 11.5),
        "苏州市": (0.20, -0.12, "left", 14.5),
        "南通市": (0.16, -0.22, "left", 12.5),
        "连云港市": (0.06, 0.26, "center", 12.0),
        "淮安市": (-0.06, 0.20, "center", 12.0),
        "盐城市": (0.10, 0.18, "left", 12.5),
        "扬州市": (-0.02, 0.24, "center", 12.0),
        "镇江市": (-0.06, -0.28, "right", 11.0),
        "泰州市": (0.10, -0.24, "left", 11.0),
        "宿迁市": (-0.02, 0.22, "center", 11.5),
    }
    for c in cities["features"]:
        nm = c["properties"]["name"]
        cx, cy = c["properties"]["center"]
        pop = next(x[5] for x in CITY if x[1] == nm)
        dx, dy, ha, fs = POS[nm]
        ax.text(cx + dx, cy + dy, nm, fontsize=fs, color=INK, ha=ha,
                va="center", weight="bold", zorder=9,
                path_effects=None)
        ax.text(cx + dx, cy + dy - 0.155, f"{pop:.0f} 万", fontsize=fs - 3.6,
                color="#4A5057", ha=ha, va="center", zorder=9)

    # 山脉、地名注记
    for txt, lo, la, dx, dy, ha in SPOTS:
        ax.text(lo + dx, la + dy, txt, fontsize=8.4, color="#5C3A2E", ha=ha,
                va="center", linespacing=1.5, zorder=8,
                bbox=dict(boxstyle="round,pad=0.24", fc="white", ec="#C9A99A",
                          lw=0.6, alpha=0.86))

    # 水系文字
    ax.text(119.75, 32.18, "长　江", fontsize=11, color="#4C7B99", style="italic",
            ha="center", zorder=9, weight="bold")
    ax.text(120.55, 31.16, "太 湖", fontsize=9.4, color="#4C7B99", style="italic",
            ha="center", zorder=9)
    ax.text(118.72, 33.28, "洪泽湖", fontsize=8.8, color="#4C7B99", style="italic",
            ha="center", zorder=9)
    ax.text(119.36, 32.72, "高邮湖", fontsize=8.4, color="#4C7B99", style="italic",
            ha="center", zorder=9)
    ax.text(118.35, 34.15, "骆马湖", fontsize=8.0, color="#4C7B99", style="italic",
            ha="center", zorder=9)
    ax.text(121.85, 33.60, "黄\n海", fontsize=13, color="#93AEC0", style="italic",
            ha="center", va="center", linespacing=1.5, zorder=8)
    ax.text(121.05, 31.95, "长江口", fontsize=7.6, color="#6E8CA1", style="italic",
            ha="center", zorder=8)

    # 三大区域分界注解
    ax.annotate("", xy=(119.20, 33.72), xytext=(121.30, 33.72),
                arrowprops=dict(arrowstyle="-|>", color="#7A5C3E", lw=0.0), zorder=1)
    ax.text(120.98, 34.94, "苏  北", fontsize=15, color="#8A6A44",
            ha="center", alpha=0.42, weight="bold", zorder=6)
    ax.text(119.72, 32.86, "苏  中", fontsize=15, color="#8A6A44",
            ha="center", alpha=0.42, weight="bold", zorder=6)
    ax.text(120.06, 31.62, "苏  南", fontsize=15, color="#8A6A44",
            ha="center", alpha=0.42, weight="bold", zorder=6)

    # 经纬网格标注
    for lo in range(117, 123):
        ax.text(lo, 30.62, f"{lo}°E", fontsize=6.6, color="#A8AEB4",
                ha="center", va="bottom", zorder=2)
    for la in range(31, 36):
        ax.text(116.22, la, f"{la}°N", fontsize=6.6, color="#A8AEB4",
                ha="left", va="center", zorder=2)

    # ---------------- 标题
    fig.text(0.020, 0.973,
             "江苏:86.9% 是平原,但它不是一个平原省",
             fontsize=25, color=INK, weight="bold", ha="left", va="top")
    fig.text(0.020, 0.930,
             "13 个设区市 · 2024 年末常住人口(万人)· 三条剖面线见下页;"
             "省域最高 624.4 m、最低约 1.5 m(兴化「锅底洼」),高差约 623 m —— 全国除直辖市外最小",
             fontsize=10.2, color=MUT, ha="left", va="top")

    panel(fig)

    fig.text(0.020, 0.016,
             "高程:Terrarium/Mapzen z10(约 150 m 分辨率),湖面与海面为负值,图中统一按水面着色;"
             "市级与县级界线:DataV.GeoAtlas(2025);人口:2024 年末《江苏统计年鉴 2025》表 20-1。"
             "本图为示意,不作测绘依据。",
             fontsize=7.4, color="#9AA0A6", ha="left", va="bottom")

    fig.savefig(OUT, dpi=190, facecolor="white")
    plt.close(fig)
    print("saved", OUT)


def panel(fig):
    ax = fig.add_axes([0.735, 0.055, 0.252, 0.845])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    y = 1.0

    def head(t, yy):
        ax.text(0.0, yy, t, fontsize=10.8, color=INK, weight="bold",
                ha="left", va="top")
        ax.plot([0.0, 1.0], [yy - 0.026, yy - 0.026], color="#D6D9DC", lw=0.9)
        return yy - 0.052

    # ---- 高程色标
    y = head("高程(米):这个省的全部起伏在 650 米里", y)
    n = len(COLORS)
    h = 0.0200
    for i, c in enumerate(COLORS):
        yy = y - i * h
        ax.add_patch(Rectangle((0.0, yy - h), 0.20, h, facecolor=c,
                               edgecolor="white", lw=0.5))
    labels = [0, 1, 2, 3, 5, 8, 12, 20, 35, 60, 100, 160, 260, 400, 650]
    for i in (0, 4, 7, 9, 11, 12, 13, 14):
        yy = y - i * h
        ax.text(0.235, yy - h / 2, f"{labels[i]}", fontsize=7.4, color="#4C5257",
                ha="left", va="center")
    ax.text(0.235, y - 3 * h, "  越往下越少:\n  0–5 m 约占全省一半", fontsize=7.6,
            color="#7A5C3E", ha="left", va="top", linespacing=1.5)
    y = y - n * h - 0.036

    # ---- 三大区域
    y = head("三大区域:不是地理,是财政", y)
    rows = [
        ("苏南 5 市", "南京 · 无锡 · 常州 · 苏州 · 镇江", "26% 面积 · 45% 人 · 57% GDP"),
        ("苏中 3 市", "南通 · 扬州 · 泰州", "21% 面积 · 20% 人 · 20% GDP"),
        ("苏北 5 市", "徐州 · 连云港 · 淮安 · 盐城 · 宿迁", "51% 面积 · 35% 人 · 23% GDP"),
    ]
    for nm, who, num in rows:
        ax.text(0.0, y, nm, fontsize=8.8, color="#8A6A44", weight="bold",
                ha="left", va="top")
        ax.text(0.30, y, num, fontsize=6.9, color="#3A4046", ha="left", va="top")
        ax.text(0.0, y - 0.030, who, fontsize=7.4, color=MUT, ha="left", va="top")
        y -= 0.062
    ax.text(0.0, y - 0.004,
            "面积 27% / 51%,人口 45% / 35%,GDP 50% / 24%。\n"
            "这三个数每一个都在往同一个方向偏。",
            fontsize=7.6, color="#5A3A26", ha="left", va="top", linespacing=1.6)
    y -= 0.072

    # ---- 三条剖面
    y = head("三条剖面(见 02 图)", y)
    for tag, a, b, txt in PROFILES:
        ax.text(0.0, y, txt, fontsize=7.5, color="#4A5057", ha="left", va="top",
                wrap=True, linespacing=1.5)
        y -= 0.048
    y -= 0.006

    # ---- 数字卡
    y = head("几个不能混用的数", y)
    facts = [
        ("平原 86.90%", "丘陵 11.54% · 山地 1.56%"),
        ("水域 16.9%", "全国唯一江、河、湖、海俱全"),
        ("0–2° 平坡地 93.89%", "35° 以上陡坡仅 0.03%"),
        ("78% 的陆地在洪水位以下", "一半以上陆地低于 5 m"),
        ("人口密度 796 人/km²", "全国各省区第一"),
    ]
    for a, b in facts:
        ax.text(0.0, y, a, fontsize=8.2, color=INK, ha="left", va="top")
        ax.text(0.0, y - 0.028, b, fontsize=7.2, color=MUT, ha="left", va="top")
        y -= 0.058

    # ---- 结论框
    box = FancyBboxPatch((0.0, 0.0), 1.0, 0.132,
                         boxstyle="round,pad=0.014", facecolor="#F6F8F9",
                         edgecolor="#CFD4D8", lw=0.9,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.028, 0.116, "一句话", fontsize=9.2, color=INK, weight="bold",
            ha="left", va="top", zorder=2)
    ax.text(0.028, 0.086,
            "四川的市界画在山脊上,江苏的市界画在河堤上。\n"
            "把江苏分成十三块的从来不是山 —— 是长江、淮河、\n"
            "运河、黄河故道,和一条 954 公里的海岸线。",
            fontsize=7.8, color="#33383E", ha="left", va="top",
            linespacing=1.62, zorder=2)

    _ = y


if __name__ == "__main__":
    main()
