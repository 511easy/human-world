#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用:N 个市州分幅地形图(小倍数)。

用法:
    python 64-中国各省市/lib/plot_grid.py 64-中国各省市/浙江
"""
import json
import math
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import PathPatch

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plotkit as K  # noqa: E402


def main(prov_dir):
    prov_dir = pathlib.Path(prov_dir).resolve()
    cfg = K.load_cfg(prov_dir)
    data = K.load_data(prov_dir)
    stats = json.loads((prov_dir / "stats.json").read_text("utf-8"))
    GEO = prov_dir / "geojson"

    POP = {c[1]: c[5] for c in data.CITY}
    GDP = {c[1]: c[6] for c in data.CITY}
    AREA = {c[1]: c[4] for c in data.CITY}

    bounds = sorted(set(cfg.BANDS) | set(cfg.BANDS_LOW))
    cmap, norm, cols = K.make_cmap(bounds)
    bm = K.Basemap(cfg, prov_dir)

    provj = json.loads((GEO / f"{cfg.ADCODE}_full.json").read_text("utf-8"))
    cities = {f["properties"]["name"]: f for f in provj["features"]}
    # 按人口降序排列,大市在前 —— 小倍数图要按「重要性」而不是代码排
    ORDER = [c[1] for c in sorted(data.CITY, key=lambda c: -c[5])]

    n = len(ORDER)
    ncol = 4 if n <= 16 else 5
    nrow = math.ceil(n / ncol)
    fig_w = 15.6
    fig_h = 3.30 * nrow + 1.6
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="white")

    top = 1.0 - 1.30 / fig_h          # 顶部留给标题
    bottom = 0.95 / fig_h             # 底部留给色标
    cell_h = (top - bottom) / nrow
    cell_w = 0.98 / ncol

    for k, nm in enumerate(ORDER):
        r, c = divmod(k, ncol)
        ax = fig.add_axes([0.012 + c * cell_w, top - (r + 1) * cell_h,
                           cell_w * 0.94, cell_h * 0.80])
        f = cities[nm]
        lo0, la0, lo1, la1 = K.bbox_of(f["geometry"])
        pad = 0.035
        ax.set_xlim(lo0 - pad, lo1 + pad)
        ax.set_ylim(la0 - pad, la1 + pad)
        ax.set_aspect(1.28)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#C7CCD1")
            s.set_linewidth(1.0)

        bm.draw(ax, cmap, norm, alpha_shade=0.30)
        bm.clip_to(ax, f["geometry"])
        ax.add_patch(PathPatch(K.poly_path(f["geometry"]), facecolor="none",
                               edgecolor="#23282F", lw=1.2, zorder=5))

        p = GEO / f"{f['properties']['adcode']}_full.json"
        if p.exists():
            sub = json.loads(p.read_text("utf-8"))["features"]
            for sf in sub:
                ax.add_patch(PathPatch(K.poly_path(sf["geometry"]), facecolor="none",
                                       edgecolor="white", lw=0.5, alpha=0.85, zorder=4))
            for sf in sub:
                sn = sf["properties"]["name"]
                if sn.endswith("市") or sn.endswith("县") or sn.endswith("旗"):
                    cx, cy = sf["properties"]["center"]
                    ax.text(cx, cy, sn.replace("市", "").replace("县", ""),
                            fontsize=6.0, color="#3A4046", ha="center",
                            va="center", zorder=8,
                            bbox=dict(boxstyle="round,pad=0.12", fc="white",
                                      ec="none", alpha=0.62))

        s = stats[nm]
        pop = POP[nm]
        gdp = GDP[nm]
        area = AREA[nm]
        title = f"{nm.replace('市', '').replace('自治州', '')}  {pop:.0f} 万"
        if gdp:
            title += f" · {gdp:,.0f} 亿元"
        ax.set_title(title,
                     fontsize=9.2, color=K.INK, loc="left", pad=4)
        ax.text(0.012, 0.030,
                f"均海拔 {s['mean']:.0f} m · 中位 {s['p50']:.0f} m · "
                f"{area:,} km² · {pop * 1e4 / area:,.0f} 人/km²",
                transform=ax.transAxes, fontsize=6.4, color="#3A4046",
                ha="left", va="bottom", zorder=9,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.86))

    # 色标
    cax = fig.add_axes([0.012, 0.060, 0.30, 0.011])
    for i, cc in enumerate(cols):
        cax.axvspan(i / len(cols), (i + 1) / len(cols), color=cc, lw=0)
    cax.set_xlim(0, 1)
    cax.set_xticks([])
    cax.set_yticks([])
    for s in cax.spines.values():
        s.set_visible(False)
    nn = len(cols)
    for i, b in enumerate(bounds):
        if i % max(1, nn // 6) == 0 or i == len(bounds) - 1:
            fig.text(0.012 + 0.30 * (i / nn), 0.047, f"{b}", fontsize=6.5,
                     color=K.MUT, ha="center")
    fig.text(0.318, 0.047, "米", fontsize=6.5, color=K.MUT, ha="left")

    pmax = max(POP.values())
    pmin = min(POP.values())
    fig.text(0.012, 0.982,
             f"{n} 个市州,各画一遍:按人口降序,大市在前",
             fontsize=19.5, color=K.INK, weight="bold", ha="left", va="top")
    fig.text(0.012, 0.952,
             f"人口最多的 {max(POP, key=POP.get)} {pmax:.0f} 万,最少的 "
             f"{min(POP, key=POP.get)} {pmin:.0f} 万,相差 {pmax / pmin:.0f} 倍。"
             "各图比例尺不同,不可直接比大小 —— 面积见每幅图左下角。",
             fontsize=9.2, color=K.MUT, ha="left", va="top")

    fig.text(0.012, 0.020,
             f"高程:Terrarium/Mapzen z{cfg.DEM_Z};界线:DataV.GeoAtlas;人口与 GDP:2024 年。"
             "小图只标县与县级市,不标市辖区。",
             fontsize=6.8, color="#9AA0A6", ha="left", va="bottom")

    out = prov_dir / "images" / f"03-{n}市分幅.png"
    fig.savefig(out, dpi=175, facecolor="white")
    plt.close(fig)
    print("saved", out)


if __name__ == "__main__":
    main(sys.argv[1])
