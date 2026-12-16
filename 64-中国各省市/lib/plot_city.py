#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用:每个市州一张单市地形图 + 一条穿过市域的剖面。

输出 images/city-<简称>.png

用法:
    python 64-中国各省市/lib/plot_city.py 64-中国各省市/浙江
"""
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, PathPatch, Rectangle

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plotkit as K  # noqa: E402


def load_prof(prov_dir, cfg):
    """由 extremes.json 生成剖面(低点 → 高点),两端延长,并夹在市域 bbox 内。"""
    p = prov_dir / "extremes.json"
    ext = json.loads(p.read_text("utf-8")) if p.exists() else {}
    geo = prov_dir / "geojson"
    provj = json.loads((geo / f"{cfg.ADCODE}_full.json").read_text("utf-8"))
    out = {}
    for f in provj["features"]:
        nm = f["properties"]["name"]
        e = ext.get(nm)
        lo0, la0, lo1, la1 = K.bbox_of(f["geometry"])
        if not e or not e.get("lo") or not e.get("hi"):
            out[nm] = ((lo0 + (lo1 - lo0) * 0.2, la0 + (la1 - la0) * 0.2),
                       (lo0 + (lo1 - lo0) * 0.8, la0 + (la1 - la0) * 0.8))
            continue
        x0, y0 = e["lo"][0], e["lo"][1]
        x1, y1 = e["hi"][0], e["hi"][1]
        dx, dy = x1 - x0, y1 - y0
        ax0, ay0 = x0 - dx * 0.40, y0 - dy * 0.40
        ax1, ay1 = x1 + dx * 0.20, y1 + dy * 0.20
        ax0 = min(max(ax0, lo0), lo1)
        ax1 = min(max(ax1, lo0), lo1)
        ay0 = min(max(ay0, la0), la1)
        ay1 = min(max(ay1, la0), la1)
        out[nm] = ((ax0, ay0), (ax1, ay1))
    return out


def prof_line(dem, a, b, n=500):
    t, LO, LA, cum, el = K.sample_line(dem, [a, b], n=n)
    k = 9
    el = np.convolve(el, np.ones(k) / k, mode="same")
    return t, el, cum[-1]


def main(prov_dir):
    prov_dir = pathlib.Path(prov_dir).resolve()
    cfg = K.load_cfg(prov_dir)
    data = K.load_data(prov_dir)
    stats = json.loads((prov_dir / "stats.json").read_text("utf-8"))
    GEO = prov_dir / "geojson"
    imgs = prov_dir / "images"
    imgs.mkdir(exist_ok=True)

    bounds = sorted(set(cfg.BANDS) | set(cfg.BANDS_LOW))
    cmap, norm, cols = K.make_cmap(bounds)
    bm = K.Basemap(cfg, prov_dir)
    dem = bm.dem

    provj = json.loads((GEO / f"{cfg.ADCODE}_full.json").read_text("utf-8"))
    cities = {f["properties"]["name"]: f for f in provj["features"]}
    PROF = load_prof(prov_dir, cfg)

    byname = {c[1]: c for c in data.CITY}
    ORDER = [c[1] for c in sorted(data.CITY, key=lambda c: -c[5])]

    for nm in ORDER:
        c = byname[nm]
        short, pop, gdp, area = c[2], c[5], c[6], c[4]
        highest = getattr(data, "HIGHEST", {}).get(nm)
        hname, hval = highest if highest else ("待复核", None)
        st = stats[nm]
        f = cities[nm]
        lo0, la0, lo1, la1 = K.bbox_of(f["geometry"])
        span_lon, span_lat = (lo1 - lo0) * 0.87, (la1 - la0) * 1.28
        if span_lon > span_lat:
            ext = (span_lon - span_lat) / 1.28 / 2
            la0, la1 = la0 - ext, la1 + ext
        else:
            ext = (span_lat - span_lon) / 0.87 / 2
            lo0, lo1 = lo0 - ext, lo1 + ext
        sp = 0.045

        fig = plt.figure(figsize=(12.0, 14.4), facecolor="white")
        ax = fig.add_axes([0.030, 0.352, 0.700, 0.548])
        ax.set_xlim(lo0 - sp, lo1 + sp)
        ax.set_ylim(la0 - sp, la1 + sp)
        ax.set_aspect(1.28)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#C7CCD1")

        bm.draw(ax, cmap, norm, alpha_shade=0.28)
        bm.clip_to(ax, f["geometry"])
        ax.add_patch(PathPatch(K.poly_path(f["geometry"]), facecolor="none",
                               edgecolor="#23282F", lw=1.9, zorder=5))

        code = f["properties"]["adcode"]
        pj = GEO / f"{code}_full.json"
        cj = json.loads(pj.read_text("utf-8"))["features"] if pj.exists() else []
        for sf in cj:
            ax.add_patch(PathPatch(K.poly_path(sf["geometry"]), facecolor="none",
                                   edgecolor="white", lw=1.0, alpha=0.92, zorder=4))
        for sf in cj:
            sn = sf["properties"]["name"]
            cx, cy = sf["properties"]["center"]
            isx = sn.endswith("县") or sn.endswith("市") or sn.endswith("旗")
            ax.text(cx, cy, sn.replace("县", "").replace("市", ""),
                    fontsize=9.6 if isx else 7.6,
                    color="#23282F" if isx else "#777D83",
                    weight="bold" if isx else "normal",
                    ha="center", va="center", zorder=8, linespacing=1.35,
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none",
                              alpha=0.74 if isx else 0.46))

        a, b = PROF[nm]
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#8C2F39", lw=1.9,
                ls=(0, (8, 4)), zorder=9)
        for pt, lab in ((a, "A"), (b, "A′")):
            ax.scatter([pt[0]], [pt[1]], s=44, marker="o", facecolors="white",
                       edgecolors="#8C2F39", linewidths=1.8, zorder=10)
            ax.text(pt[0], pt[1] + 0.028, lab, fontsize=9.0, color="#8C2F39",
                    ha="center", va="bottom", weight="bold", zorder=10)

        # 剖面小图
        pax = fig.add_axes([0.030, 0.088, 0.700, 0.212])
        t, el, L = prof_line(dem, a, b)
        ground = np.clip(el, 0, None)
        water = el <= 0.4
        ymax = max(float(ground.max()) * 1.22, 12.0)
        pax.set_facecolor("white")
        pax.fill_between(t, 0, ground, color="#6E8F52", alpha=0.24, lw=0, zorder=2)
        pax.plot(t, ground, color="#6E8F52", lw=1.7, zorder=4)
        pax.fill_between(t, -ymax * 0.05, 0, where=water, color="#7FA8C4",
                         alpha=0.42, lw=0, zorder=3)
        pax.set_xlim(0, L)
        pax.set_ylim(-ymax * 0.05, ymax)
        pax.tick_params(colors=K.MUT, labelsize=7.6, length=2.6, width=0.7)
        for s in ("top", "right"):
            pax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            pax.spines[s].set_color("#C3C8CC")
        pax.grid(axis="y", color=K.GRID, lw=0.6)
        pax.set_axisbelow(True)
        pax.set_ylabel("海拔 m", fontsize=8.2, color=K.INK, labelpad=6)
        pax.set_xlabel(f"剖面 A—A′ 全长 {L:.0f} km", fontsize=8.2, color=K.MUT, labelpad=4)
        pax.set_title(f"这条线上地面从 {ground[0]:.0f} m 到 {ground.max():.0f} m"
                      "(栅格削顶,非实测峰高)",
                      fontsize=9.2, color=K.INK, loc="left", pad=6)
        pax.text(0.995, 0.90,
                 f"中位 {np.median(ground):.0f} m · 水面 {water.mean() * 100:.0f}%",
                 transform=pax.transAxes, fontsize=7.6, color=K.MUT,
                 ha="right", va="top")

        dens = pop * 1e4 / area
        fig.text(0.030, 0.968,
                 f"{nm.replace('市', '').replace('自治州', '')}:"
                 f"均海拔 {st['mean']:.0f} m · 密度 {dens:,.0f} 人/km²",
                 fontsize=19.5, color=K.INK, weight="bold", ha="left", va="top")
        bits = [f"{pop:.2f} 万人", f"{area:,} km²"]
        if gdp:
            bits.insert(1, f"{gdp:,.2f} 亿元")
        if hval:
            bits.append(f"最高 {hname} {hval:g} m")
        fig.text(0.030, 0.930, " · ".join(bits), fontsize=9.8, color=K.MUT,
                 ha="left", va="top")

        side(fig, st, pop, gdp, area, bounds, cols)

        fig.text(0.030, 0.026,
                 f"高程:Terrarium/Mapzen z{cfg.DEM_Z}(约 150 m 分辨率);县界:DataV.GeoAtlas。"
                 "色阶与全省图一致,故浅色不代表「没有起伏」。"
                 "剖面为直线采样、9 点滑动平均;**栅格会削平山顶,剖面峰高普遍低于实测山峰,不作最高点使用。**",
                 fontsize=6.8, color="#9AA0A6", ha="left", va="bottom")

        p = imgs / f"city-{short}.png"
        fig.savefig(p, dpi=155, facecolor="white")
        plt.close(fig)
        print("saved", p.name)


def side(fig, st, pop, gdp, area, bounds, cols):
    ax = fig.add_axes([0.745, 0.088, 0.238, 0.812])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    y = 1.0

    def head(t, yy, fs=9.2):
        ax.text(0.0, yy, t, fontsize=fs, color=K.INK, weight="bold",
                ha="left", va="top")
        ax.plot([0.0, 1.0], [yy - 0.012, yy - 0.012], color="#D6D9DC", lw=0.85)
        return yy - 0.034

    y = head("高程分带(占市域面积)", y)
    pairs = list(zip(bounds[:-1], bounds[1:]))
    for i, (a, b) in enumerate(pairs):
        key = f"{a}-{b}"
        pct = st["band"].get(key, 0)
        if pct < 0.4:
            continue
        ax.add_patch(Rectangle((0.0, y - 0.012), max(pct / 100, 0.002), 0.0095,
                               facecolor=cols[min(i, len(cols) - 1)],
                               edgecolor="none", alpha=0.92))
        ax.text(0.0, y + 0.001, f"{a}–{b} m" if b < 9999 else f"> {a} m",
                fontsize=6.6, color="#4C5257", ha="left", va="bottom")
        ax.text(1.0, y + 0.001, f"{pct:.1f}%", fontsize=6.8, color="#4C5257",
                ha="right", va="bottom")
        y -= 0.027
    y -= 0.008

    y = head("关键数", y)
    lowcap = max(50, bounds[1])
    lowland = sum(st["band"].get(f"{a}-{b}", 0) for a, b in pairs if b <= lowcap)
    gdp_per = (gdp * 1e8 / (pop * 1e4) / 1e4) if (gdp and pop) else 0
    for a, b in [("市域均海拔", f"{st['mean']:.1f} m"),
                 ("陆地均海拔(剔水面)", f"{st.get('land_mean', st['mean']):.1f} m"),
                 ("水面占比", f"{st['water']:.1f}%"),
                 ("中位海拔", f"{st['p50']:.1f} m"),
                 ("95% 分位", f"{st['p95']:.1f} m"),
                 (f"<{lowcap} m 占比", f"{lowland:.1f}%"),
                 ("人口密度", f"{pop * 1e4 / area:,.0f} 人/km²"),
                 ("人均 GDP", f"{gdp_per:.2f} 万元" if gdp_per else "—")]:
        ax.text(0.0, y, a, fontsize=7.5, color=K.MUT, ha="left", va="top")
        ax.text(1.0, y, b, fontsize=8.0, color=K.INK, ha="right", va="top",
                weight="bold")
        y -= 0.029
    y -= 0.008

    y = head("县级:按均海拔降序(全表见正文)", y)
    rows = sorted(st["sub"], key=lambda x: -x["mean"])
    for x in rows[:6]:
        ax.text(0.0, y, x["name"], fontsize=7.0, color="#3A4046", ha="left", va="top")
        ax.text(1.0, y, f"{x['mean']:.0f} m", fontsize=7.0, color="#4C5257",
                ha="right", va="top")
        y -= 0.024
    if len(rows) > 6:
        ax.text(0.0, y, f"…… 共 {len(rows)} 个县级单元", fontsize=6.6,
                color="#8A9096", ha="left", va="top")

    box = FancyBboxPatch((0.0, 0.0), 1.0, 0.118,
                         boxstyle="round,pad=0.012", facecolor="#F6F8F9",
                         edgecolor="#CFD4D8", lw=0.9,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.030, 0.101, "怎么读这张图", fontsize=8.2, color=K.INK, weight="bold",
            ha="left", va="top", zorder=2)
    ax.text(0.030, 0.076,
            "浅色 ≠ 平,深色 ≠ 高。\n"
            "色阶与省域图同一条,所以能横向比;\n"
            "但各市图的比例尺不同,\n"
            "要比大小看左下角面积。",
            fontsize=6.8, color="#33383E", ha="left", va="top",
            linespacing=1.55, zorder=2)


if __name__ == "__main__":
    main(sys.argv[1])
