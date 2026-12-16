#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""江苏:13 市各自的单幅地形图(用于各市分册插图)

输出 images/city-<简称>.png

每幅图三样东西:
    ① 县界 + 县名(区只描边不标名,免得糊)
    ② 阴影地形(0–650 m 分级,与全省图同一套色)
    ③ 一条穿过市域的地面剖面(把该市「内部的高差」画出来)

用法:
    source .venv/bin/activate
    python 64-中国各省市/江苏/assets/plot-04-单市.py
"""
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap, LightSource
from matplotlib.patches import PathPatch, Rectangle, FancyBboxPatch
from matplotlib.path import Path as MPath

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dem import DEM  # noqa: E402
from data import CITY, HIGHEST  # noqa: E402

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Songti SC",
                                   "Arial Unicode MS", "Heiti SC"]
plt.rcParams["axes.unicode_minus"] = False

GEO = HERE.parent / "geojson"
IMGS = HERE.parent / "images"
INK, MUT, GRID = "#1B1F24", "#6C7278", "#E2E5E8"

BOUNDS = [0, 1, 2, 3, 5, 8, 12, 20, 35, 60, 100, 160, 260, 400, 650]
COLORS = ["#F4F7EC", "#EDF3E1", "#E6EFD6", "#DDE9C8", "#CFE0B4",
          "#BDD49C", "#A8C584", "#92B36E", "#7C9F5C", "#68894F",
          "#8A7C55", "#A08A5E", "#B79B68", "#CBB07A"]
CMAP = ListedColormap(COLORS)
NORM = BoundaryNorm(BOUNDS, CMAP.N)

ORDER = ["南京市", "无锡市", "徐州市", "常州市", "苏州市", "南通市", "连云港市",
         "淮安市", "盐城市", "扬州市", "镇江市", "泰州市", "宿迁市"]

# 各市一条剖面:(起, 止)。由 extremes.json 自动生成(低点 → 高点),
# 保证这条线真的穿过该市「最低」与「最高」两端;手写值只作兜底。
PROF_FALLBACK = {
    "南京市": ((118.62, 31.72), (118.88, 32.14)),      # 石臼湖 → 紫金山
    "无锡市": ((120.02, 31.33), (119.75, 31.22)),      # 太湖 → 宜兴山地
    "徐州市": ((116.42, 34.62), (117.62, 34.36)),      # 丰县 → 大洞山
    "常州市": ((119.90, 31.68), (119.48, 31.35)),      # 市区 → 锅底山
    "苏州市": ((120.96, 31.40), (120.55, 31.26)),      # 太仓沿江 → 穹窿山
    "南通市": ((121.45, 32.10), (120.78, 31.95)),      # 如东滩涂 → 军山
    "连云港市": ((119.35, 34.35), (119.29, 34.64)),    # 灌云滩涂 → 玉女峰
    "淮安市": ((119.10, 33.30), (118.62, 32.98)),      # 淮安区 → 盱眙裂山
    "盐城市": ((120.55, 33.75), (119.90, 33.05)),      # 射阳滩涂 → 废黄河堤
    "扬州市": ((119.42, 32.95), (119.05, 32.38)),      # 高邮湖 → 仪征大铜山
    "镇江市": ((119.62, 32.16), (119.24, 32.00)),      # 扬中沙洲 → 句容山地
    "泰州市": ((119.95, 32.85), (120.14, 32.16)),      # 兴化洼地 → 靖江孤山
    "宿迁市": ((118.42, 33.42), (118.32, 34.06)),      # 泗洪 → 三台山
}


def load_prof():
    """由 extremes.json 生成剖面:低点 → 高点,两端各延长 35%,并夹在 bbox 内。"""
    p = HERE / "extremes.json"
    if not p.exists():
        return PROF_FALLBACK
    e = json.loads(p.read_text("utf-8"))
    out = {}
    for nm, v in e.items():
        (x0, y0), (x1, y1) = (v["lo"][0], v["lo"][1]), (v["hi"][0], v["hi"][1])
        dx, dy = x1 - x0, y1 - y0
        out[nm] = ((x0 - dx * 0.42, y0 - dy * 0.42), (x1 + dx * 0.18, y1 + dy * 0.18))
    return out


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


def profile(dem, a, b, n=500):
    lon = np.linspace(a[0], b[0], n)
    lat = np.linspace(a[1], b[1], n)
    dx = (b[0] - a[0]) * 111.32 * np.cos(np.radians((a[1] + b[1]) / 2))
    dy = (b[1] - a[1]) * 110.57
    L = float(np.hypot(dx, dy))
    t = np.linspace(0, L, n)
    el = np.array([dem.at(lo, la)[0] for lo, la in zip(lon, lat)])
    el = np.nan_to_num(el, nan=0.0)
    # 9 点滑动平均
    k = 9
    el = np.convolve(el, np.ones(k) / k, mode="same")
    return t, el, L


def main():
    IMGS.mkdir(exist_ok=True)
    dem = DEM(10, "/tmp/jsdem")
    dem.z_hi = None
    arr, extent = dem.extent_grid()
    z = np.clip(np.nan_to_num(arr, nan=0.0), 0, None)
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(z, vert_exag=22, dx=1, dy=1)
    stats = json.loads((HERE / "stats.json").read_text("utf-8"))
    PROF = load_prof()
    cities = {f["properties"]["name"]: f for f in
              json.loads((GEO / "320000_full.json").read_text("utf-8"))["features"]}

    for nm in ORDER:
        short = next(x[2] for x in CITY if x[1] == nm)
        st = stats[nm]
        f = cities[nm]
        allp = np.vstack([p.vertices for p in [poly_path(f["geometry"])]])
        lo0, la0 = allp.min(axis=0)
        lo1, la1 = allp.max(axis=0)
        # 补足短边,避免长宽比畸变
        span_lon = (lo1 - lo0) * 0.87
        span_lat = (la1 - la0) * 1.28
        if span_lon > span_lat:
            ext = (span_lon - span_lat) / 1.28 / 2
            la0, la1 = la0 - ext, la1 + ext
        else:
            ext = (span_lat - span_lon) / 0.87 / 2
            lo0, lo1 = lo0 - ext, lo1 + ext
        sp = 0.045

        fig = plt.figure(figsize=(12.0, 14.4), facecolor="white")
        ax = fig.add_axes([0.030, 0.352, 0.700, 0.548])
        ax.set_facecolor("#E7EFF4")
        ax.set_xlim(lo0 - sp, lo1 + sp)
        ax.set_ylim(la0 - sp, la1 + sp)
        ax.set_aspect(1.28)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#C7CCD1")

        ax.imshow(z, extent=extent, origin="lower", cmap=CMAP, norm=NORM,
                  interpolation="bilinear", zorder=1)
        ax.imshow(np.where(np.nan_to_num(arr, nan=0.0) <= 0.35, 1, np.nan),
                  extent=extent, origin="lower",
                  cmap=ListedColormap(["#DCE7EE"]), interpolation="nearest",
                  zorder=2, alpha=0.95)
        ax.imshow(hs, extent=extent, origin="lower", cmap="gray", alpha=0.28,
                  interpolation="bilinear", zorder=3)

        code = f["properties"]["adcode"]
        cj = json.loads((GEO / f"{code}_full.json").read_text("utf-8")) \
            if (GEO / f"{code}_full.json").exists() else {"features": []}
        for sf in cj["features"]:
            ax.add_patch(PathPatch(poly_path(sf["geometry"]), facecolor="none",
                                   edgecolor="white", lw=1.0, alpha=0.92, zorder=4))
        ax.add_patch(PathPatch(poly_path(f["geometry"]), facecolor="none",
                               edgecolor="#23282F", lw=1.9, zorder=5))

        for sf in cj["features"]:
            sn = sf["properties"]["name"]
            cx, cy = sf["properties"]["center"]
            isxian = sn.endswith("县") or sn.endswith("市")
            ax.text(cx, cy, sn.replace("县", "").replace("市", ""),
                    fontsize=10.0 if isxian else 7.8,
                    color="#23282F" if isxian else "#777D83",
                    weight="bold" if isxian else "normal",
                    ha="center", va="center", zorder=8, linespacing=1.35,
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none",
                              alpha=0.74 if isxian else 0.46))

        a, b = PROF[nm]
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#8C2F39", lw=1.9,
                ls=(0, (8, 4)), zorder=9)
        for pt, lab in ((a, "A"), (b, "A′")):
            ax.scatter([pt[0]], [pt[1]], s=44, marker="o", facecolors="white",
                       edgecolors="#8C2F39", linewidths=1.8, zorder=10)
            ax.text(pt[0], pt[1] + 0.028, lab, fontsize=9.0, color="#8C2F39",
                    ha="center", va="bottom", weight="bold", zorder=10)

        # ---------------- 剖面小图
        pax = fig.add_axes([0.030, 0.088, 0.700, 0.212])
        t, el, L = profile(dem, a, b)
        ground = np.clip(el, 0, None)
        water = el <= 0.4
        ymax = max(ground.max() * 1.22, 12)
        pax.set_facecolor("white")
        pax.fill_between(t, 0, ground, color="#6E8F52", alpha=0.24, lw=0, zorder=2)
        pax.plot(t, ground, color="#6E8F52", lw=1.7, zorder=4)
        pax.fill_between(t, -ymax * 0.05, 0, where=water, color="#7FA8C4",
                         alpha=0.42, lw=0, zorder=3)
        pax.axhline(5, color="#C77B3C", lw=0.9, ls=(0, (5, 3)), zorder=5)
        pax.set_xlim(0, L)
        pax.set_ylim(-ymax * 0.05, ymax)
        pax.tick_params(colors=MUT, labelsize=7.6, length=2.6, width=0.7)
        for s in ("top", "right"):
            pax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            pax.spines[s].set_color("#C3C8CC")
        pax.grid(axis="y", color=GRID, lw=0.6)
        pax.set_axisbelow(True)
        pax.set_ylabel("海拔 m", fontsize=8.2, color=INK, labelpad=6)
        pax.set_xlabel(f"剖面 A—A′ 全长 {L:.0f} km", fontsize=8.2, color=MUT,
                       labelpad=4)
        pax.set_title(f"这一条线上,地面从 {ground[0]:.0f} m 到 {ground.max():.0f} m(栅格削顶,非实测峰高)",
                      fontsize=9.3, color=INK, loc="left", pad=6)
        pax.text(0.995, 0.90, f"中位 {np.median(ground):.1f} m · "
                              f"<5 m 占 {np.mean(ground < 5) * 100:.0f}%",
                 transform=pax.transAxes, fontsize=7.6, color=MUT, ha="right",
                 va="top")

        # ---------------- 标题
        low = st["band"]["0-2"] + st["band"]["2-5"]
        hname, hval = HIGHEST[nm]
        pop = next(x[5] for x in CITY if x[1] == nm)
        gdp = next(x[6] for x in CITY if x[1] == nm)
        area = next(x[4] for x in CITY if x[1] == nm)

        fig.text(0.030, 0.968,
                 f"{nm.replace('市', '')}:均海拔 {st['mean']:.0f} m · "
                 f"{low:.0f}% 的面积在 5 m 以下",
                 fontsize=20.5, color=INK, weight="bold", ha="left", va="top")
        fig.text(0.030, 0.928,
                 f"{pop:.2f} 万人 · {gdp:,.2f} 亿元 · {area:,} km² · "
                 f"最高 {hname} {hval:g} m",
                 fontsize=10.0, color=MUT, ha="left", va="top")

        side(fig, st, low, pop, gdp, area)

        fig.text(0.030, 0.026,
                 "高程:Terrarium/Mapzen z10(约 150 m 分辨率);县界:DataV.GeoAtlas(2025)。"
                 "色阶与全省图一致(0–650 m),故浅色不代表「没有起伏」,只代表「低于 5 m」。"
                 "剖面为直线采样、9 点滑动平均;**栅格会削平山顶,剖面峰高普遍低于实测山峰,不作最高点使用。**本图不作测绘依据。",
                 fontsize=7.0, color="#9AA0A6", ha="left", va="bottom")

        p = IMGS / f"city-{short}.png"
        fig.savefig(p, dpi=160, facecolor="white")
        plt.close(fig)
        print("saved", p.name)


def side(fig, st, low, pop, gdp, area):
    ax = fig.add_axes([0.745, 0.088, 0.238, 0.812])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    y = 1.0

    def head(t, yy):
        ax.text(0.0, yy, t, fontsize=9.4, color=INK, weight="bold",
                ha="left", va="top")
        ax.plot([0.0, 1.0], [yy - 0.024, yy - 0.024], color="#D6D9DC", lw=0.9)
        return yy - 0.048

    y = head("高程分带(占市域面积)", y)
    for b, pct, c in [("0–2 m", st["band"]["0-2"], "#CFE0B4"),
                      ("2–5 m", st["band"]["2-5"], "#BDD49C"),
                      ("5–10 m", st["band"]["5-10"], "#A8C584"),
                      ("10–20 m", st["band"]["10-20"], "#92B36E"),
                      ("20–50 m", st["band"]["20-50"], "#7C9F5C"),
                      ("50–100 m", st["band"]["50-100"], "#8A7C55"),
                      ("100–200 m", st["band"]["100-200"], "#A08A5E"),
                      (">200 m", st["band"]["200-500"] + st["band"]["500-9999"],
                       "#B79B68")]:
        ax.add_patch(Rectangle((0.0, y - 0.016), max(pct / 100, 0.002), 0.0135,
                               facecolor=c, edgecolor="none", alpha=0.92))
        ax.text(0.0, y + 0.002, b, fontsize=7.0, color="#4C5257", ha="left",
                va="bottom")
        ax.text(1.0, y + 0.002, f"{pct:.1f}%", fontsize=7.0, color="#4C5257",
                ha="right", va="bottom")
        y -= 0.030
    y -= 0.010

    y = head("关键数", y)
    for a, b in [("市域均海拔", f"{st['mean']:.1f} m"),
                 ("陆地均海拔(剔水面)", f"{st['land_mean']:.1f} m"),
                 ("水面占比", f"{st['water']:.1f}%"),
                 ("中位海拔", f"{st['p50']:.1f} m"),
                 ("95% 分位", f"{st['p95']:.1f} m"),
                 ("5 m 以下", f"{low:.1f}%"),
                 ("人口密度", f"{pop * 1e4 / area:,.0f} 人/km²"),
                 ("人均 GDP", f"{gdp * 1e8 / (pop * 1e4) / 1e4:.2f} 万元")]:
        ax.text(0.0, y, a, fontsize=7.9, color=MUT, ha="left", va="top")
        ax.text(1.0, y, b, fontsize=8.4, color=INK, ha="right", va="top",
                weight="bold")
        y -= 0.030
    y -= 0.008

    y = head("县级:按均海拔降序(全表见正文)", y)
    rows = sorted(st["sub"], key=lambda x: -x["mean"])
    for x in rows[:5]:
        ax.text(0.0, y, x["name"], fontsize=7.5, color="#3A4046", ha="left", va="top")
        ax.text(0.72, y, f"{x['mean']:.0f} m", fontsize=7.5, color="#4C5257",
                ha="right", va="top")
        ax.text(1.0, y, f"{x['band']['0-2'] + x['band']['2-5']:.0f}%",
                fontsize=7.0, color="#B36A2C", ha="right", va="top")
        y -= 0.026
    if len(rows) > 7:
        ax.text(0.0, y, f"…… 共 {len(rows)} 个县级单元", fontsize=6.9,
                color="#8A9096", ha="left", va="top")
        y -= 0.028
    ax.text(1.0, y + 0.002, "右列 = <5 m 占比", fontsize=6.6, color="#8A9096",
            ha="right", va="top")

    box = FancyBboxPatch((0.0, 0.0), 1.0, 0.128,
                         boxstyle="round,pad=0.014", facecolor="#F6F8F9",
                         edgecolor="#CFD4D8", lw=0.9,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.026, 0.110, "怎么读这张图", fontsize=8.4, color=INK, weight="bold",
            ha="left", va="top", zorder=2)
    ax.text(0.026, 0.082,
            "浅色 ≠ 平,深色 ≠ 高。\n"
            "同一套色阶里 0–5 m 占了四档,\n"
            "因为江苏的差别就藏在这 5 米里:\n"
            "同样是「平地」,2 m 和 4 m 是两回事。",
            fontsize=7.1, color="#33383E", ha="left", va="top",
            linespacing=1.58, zorder=2)


if __name__ == "__main__":
    main()
