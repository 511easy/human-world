#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""江苏:13 市分幅地形图(小倍数)

输出 images/03-13市分幅.png

图要说明的一件事:
    把 13 个市各自单独画一遍,才会看到一个事实 ——
    **每一个市内部都有一个"高低差",而这个差几乎都在 20–600 米之间,
    和邻市之间的差只有几十米。**
    也就是说:江苏的差别不在"市与市之间",在"市内部的这几公里"。

口径:
    · 高程:Terrarium/Mapzen z10
    · 市界/县界:DataV.GeoAtlas(2025)
    · 每幅图上标:均海拔、<5 m 占比、常住人口、面积

用法:
    source .venv/bin/activate
    python 64-中国各省市/江苏/assets/plot-03-分幅.py
"""
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap, LightSource
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MPath

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dem import DEM  # noqa: E402
from data import CITY  # noqa: E402

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Songti SC",
                                   "Arial Unicode MS", "Heiti SC"]
plt.rcParams["axes.unicode_minus"] = False

GEO = HERE.parent / "geojson"
IMG = HERE.parent / "images" / "03-13市分幅.png"

INK, MUT = "#1B1F24", "#6C7278"
SEA = "#E7EFF4"
BOUNDS = [0, 1, 2, 3, 5, 8, 12, 20, 35, 60, 100, 160, 260, 400, 650]
COLORS = ["#F4F7EC", "#EDF3E1", "#E6EFD6", "#DDE9C8", "#CFE0B4",
          "#BDD49C", "#A8C584", "#92B36E", "#7C9F5C", "#68894F",
          "#8A7C55", "#A08A5E", "#B79B68", "#CBB07A"]
CMAP = ListedColormap(COLORS)
NORM = BoundaryNorm(BOUNDS, CMAP.N)

ORDER = ["南京市", "无锡市", "徐州市", "常州市", "苏州市", "南通市", "连云港市",
         "淮安市", "盐城市", "扬州市", "镇江市", "泰州市", "宿迁市"]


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
    dem = DEM(10, "/tmp/jsdem")
    dem.z_hi = None
    arr, extent = dem.extent_grid()
    z = np.clip(np.nan_to_num(arr, nan=0.0), 0, None)
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(z, vert_exag=24, dx=1, dy=1)

    stats = json.loads((HERE / "stats.json").read_text("utf-8"))
    cities = {f["properties"]["name"]: f for f in
              json.loads((GEO / "320000_full.json").read_text("utf-8"))["features"]}

    fig = plt.figure(figsize=(15.6, 11.6), facecolor="white")
    ncol, nrow = 5, 3
    for k, nm in enumerate(ORDER):
        r, c = divmod(k, ncol)
        ax = fig.add_axes([0.012 + c * 0.196, 0.655 - r * 0.315, 0.190, 0.300])
        ax.set_facecolor(SEA)
        f = cities[nm]
        allp = np.vstack([p.vertices for p in
                          [poly_path(f["geometry"])]])
        lo0, la0 = allp.min(axis=0)
        lo1, la1 = allp.max(axis=0)
        pad = 0.035
        ax.set_xlim(lo0 - pad, lo1 + pad)
        ax.set_ylim(la0 - pad, la1 + pad)
        ax.set_aspect(1.30)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#C7CCD1")
            s.set_linewidth(1.0)

        ax.imshow(z, extent=extent, origin="lower", cmap=CMAP, norm=NORM,
                  interpolation="bilinear", zorder=1)
        ax.imshow(np.where(np.nan_to_num(arr, nan=0.0) <= 0.35, 1, np.nan),
                  extent=extent, origin="lower", cmap=ListedColormap(["#DCE7EE"]),
                  interpolation="nearest", zorder=2, alpha=0.95)
        ax.imshow(hs, extent=extent, origin="lower", cmap="gray", alpha=0.30,
                  interpolation="bilinear", zorder=3)
        ax.add_patch(PathPatch(poly_path(f["geometry"]), facecolor="none",
                               edgecolor="#23282F", lw=1.2, zorder=5))
        code = f["properties"]["adcode"]
        p = GEO / f"{code}_full.json"
        if p.exists():
            for sf in json.loads(p.read_text("utf-8"))["features"]:
                ax.add_patch(PathPatch(poly_path(sf["geometry"]), facecolor="none",
                                       edgecolor="white", lw=0.5, alpha=0.85,
                                       zorder=4))
        # 县名(只标县/县级市,区不标,免得糊)
        if p.exists():
            for sf in json.loads(p.read_text("utf-8"))["features"]:
                sn = sf["properties"]["name"]
                if sn.endswith("市") or sn.endswith("县"):
                    cx, cy = sf["properties"]["center"]
                    ax.text(cx, cy, sn.replace("市", "").replace("县", ""),
                            fontsize=6.2, color="#3A4046", ha="center",
                            va="center", zorder=8,
                            bbox=dict(boxstyle="round,pad=0.12", fc="white",
                                      ec="none", alpha=0.62))

        s = stats[nm]
        pop = next(x[5] for x in CITY if x[1] == nm)
        gdp = next(x[6] for x in CITY if x[1] == nm)
        area = next(x[4] for x in CITY if x[1] == nm)
        low = s["band"]["0-2"] + s["band"]["2-5"]
        ax.set_title(f"{nm.replace('市','')}   {pop:.0f} 万 · {gdp:,.0f} 亿元",
                     fontsize=9.6, color=INK, loc="left", pad=4)
        ax.text(0.012, 0.030,
                f"均海拔 {s['mean']:.0f} m · 中位 {s['p50']:.0f} m · "
                f"<5 m {low:.0f}% · {area:,} km²",
                transform=ax.transAxes, fontsize=6.6, color="#3A4046",
                ha="left", va="bottom", zorder=9,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none",
                          alpha=0.86))

    # 色标
    cax = fig.add_axes([0.012, 0.075, 0.34, 0.014])
    for i, c in enumerate(COLORS):
        cax.axvspan(i / len(COLORS), (i + 1) / len(COLORS), color=c, lw=0)
    cax.set_xlim(0, 1)
    cax.set_xticks([])
    cax.set_yticks([])
    for s in cax.spines.values():
        s.set_visible(False)
    for v, x in [(0, 0.0), (5, 4 / 14), (20, 7 / 14), (100, 10 / 14), (650, 1.0)]:
        fig.text(0.012 + 0.34 * x, 0.062, f"{v}", fontsize=6.8, color=MUT, ha="center")
    fig.text(0.358, 0.062, "米", fontsize=6.8, color=MUT, ha="left")

    fig.text(0.012, 0.975,
             "13 个市,各画一遍:江苏的差别不在「市与市之间」,在「每个市内部的那几公里」",
             fontsize=20.5, color=INK, weight="bold", ha="left", va="top")
    fig.text(0.012, 0.940,
             "13 个市的市域平均海拔,最低 1.5 m(盐城)、最高 32.8 m(徐州),全距只有 31.3 米;"
             "而单个市内部从最低地面到最高峰,最大可达 623 米(连云港 1 m → 624.4 m)—— 市内的起伏是市际平均差的二十倍。",
             fontsize=9.6, color=MUT, ha="left", va="top")

    fig.text(0.012, 0.030,
             "高程:Terrarium/Mapzen z10;界线:DataV.GeoAtlas(2025);人口与 GDP:2024 年。"
             "小图只标县与县级市,不标市辖区。各图比例尺不同,不可直接比大小 —— 面积见每幅图左下角。",
             fontsize=7.2, color="#9AA0A6", ha="left", va="bottom")

    fig.savefig(IMG, dpi=180, facecolor="white")
    plt.close(fig)
    print("saved", IMG)


if __name__ == "__main__":
    main()
