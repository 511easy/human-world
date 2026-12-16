#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用:省域地形图 + N 个市州人口 + 三条剖面线 + 侧栏。

用法:
    python 64-中国各省市/lib/plot_province.py 64-中国各省市/浙江

所有省特异信息来自 <省>/config.py:
    NAME / HEADLINE / SUBTITLE / VIEW / ASPECT / BANDS / BANDS_LOW
    PROFILES / SPOTS / WATERS / REGION / FACTS / CONCLUSION
"""
import json
import math
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, Rectangle

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plotkit as K  # noqa: E402


def main(prov_dir):
    prov_dir = pathlib.Path(prov_dir).resolve()
    cfg = K.load_cfg(prov_dir)
    data = K.load_data(prov_dir)
    POP = {c[1]: c[5] for c in data.CITY}
    SHORT = {c[1]: c[2] for c in data.CITY}

    imgs = prov_dir / "images"
    imgs.mkdir(exist_ok=True)

    bounds = sorted(set(cfg.BANDS) | set(cfg.BANDS_LOW))
    cmap, norm, cols = K.make_cmap(bounds)
    bm = K.Basemap(cfg, prov_dir)

    provj = json.loads((prov_dir / "geojson" / f"{cfg.ADCODE}_full.json").read_text("utf-8"))
    feats = provj["features"]

    DPI = 190
    fig_w = 11.6
    lon0, lon1, lat0, lat1 = cfg.VIEW
    aspect = getattr(cfg, "ASPECT", 1.22)
    spanx = (lon1 - lon0)
    spany = (lat1 - lat0) * aspect
    fig_h = fig_w * spany / spanx * 0.94

    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="white")
    fig.subplots_adjust(left=0.004, right=0.895, top=0.941, bottom=0.035)
    ax = fig.add_axes([0.004, 0.035, 0.891, 0.906])
    ax.set_facecolor(K.SEA)
    ax.set_xlim(lon0, lon1)
    ax.set_ylim(lat0, lat1)
    ax.set_aspect(aspect)
    ax.set_xticks([])
    ax.set_yticks([])

    bm.draw(ax, cmap, norm)
    bm.clip_to(ax, feats[0]["geometry"])

    # 县界
    for f in feats:
        p = prov_dir / "geojson" / f"{f['properties']['adcode']}_full.json"
        if not p.exists():
            continue
        for sf in json.loads(p.read_text("utf-8"))["features"]:
            ax.add_patch(K.PathPatch(K.poly_path(sf["geometry"]), facecolor="none",
                                     edgecolor=K.CBOUND, lw=0.5, alpha=0.72, zorder=4))
    # 市界
    for f in feats:
        ax.add_patch(K.PathPatch(K.poly_path(f["geometry"]), facecolor="none",
                                 edgecolor="#ffffff", lw=1.6, alpha=0.9, zorder=5))
        ax.add_patch(K.PathPatch(K.poly_path(f["geometry"]), facecolor="none",
                                 edgecolor=K.BOUND, lw=0.6, alpha=0.9, zorder=5.1))
    # 省界
    ax.add_patch(K.PathPatch(K.poly_path(feats[0]["geometry"]), facecolor="none",
                             edgecolor="#ffffff", lw=3.4, alpha=0.92, zorder=6))
    ax.add_patch(K.PathPatch(K.poly_path(feats[0]["geometry"]), facecolor="none",
                             edgecolor="#1f3c4d", lw=1.3, zorder=6.1))

    # 剖面线
    for tag, _title, pts, marks in cfg.PROFILES:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ax.plot(xs, ys, color="#8C2F39", lw=1.6, ls=(0, (9, 4)), zorder=7,
                solid_capstyle="butt")
        for pt, lab in ((pts[0], tag), (pts[-1], tag + "′")):
            ax.scatter([pt[0]], [pt[1]], s=34, marker="o", facecolors="white",
                       edgecolors="#8C2F39", linewidths=1.6, zorder=7.5)
            ax.text(pt[0], pt[1] + (lat1 - lat0) * 0.012, lab, fontsize=10.5,
                    color="#8C2F39", ha="center", va="bottom", weight="bold", zorder=7.5)

    # ---- 城市标注:像素→数据换算
    ax_w_px = fig_w * DPI * 0.891
    ax_h_px = fig_h * DPI * 0.906
    sx = spanx / ax_w_px
    sy = (lat1 - lat0) / ax_h_px

    placed = []

    def box(cx, cy, dx_px, dy_px, text, fs):
        lines = text.split("\n")
        w_px = max(len(t) for t in lines) * fs * 0.95 + 14
        h_px = len(lines) * fs * 1.4 + 10
        if dx_px >= 0:
            x0 = cx + dx_px * sx
            x1 = x0 + w_px * sx
            ha = "left"
        else:
            x1 = cx + dx_px * sx
            x0 = x1 - w_px * sx
            ha = "right"
        yc = cy + dy_px * sy
        return (x0, yc - h_px * sy / 2, x1, yc + h_px * sy / 2), ha

    def hit(b, p=0.0):
        for q in placed:
            if not (b[2] + p < q[0] or b[0] - p > q[2] or
                    b[3] + p < q[1] or b[1] - p > q[3]):
                return True
        return False

    # 先占位城市点
    pts = {}
    for f in feats:
        nm = f["properties"]["name"]
        c = f["properties"].get("centroid") or f["properties"]["center"]
        pts[nm] = (c[0], c[1])
        r = (4.0 + math.sqrt(POP[nm]) * 0.30) / 2 * 1.3
        placed.append((c[0] - r * sx, c[1] - r * sy, c[0] + r * sx, c[1] + r * sy))

    order = sorted(pts.items(), key=lambda kv: -POP[kv[0]])
    leaders = []
    for nm, (x, y) in order:
        pop = POP[nm]
        fs = 10.0 if pop > 800 else 9.0
        label = f"{SHORT[nm]} {pop:.0f}万"
        best = None
        for rad in (30, 40, 52, 66, 84, 104, 128, 156, 190):
            for ang in (0, -30, 30, -55, 55, -80, 80, -105, 105,
                        180, 150, -150, 120, -120, 90, -90, 60, -60):
                a = math.radians(ang)
                dx, dy = math.cos(a) * rad, math.sin(a) * rad
                b, ha = box(x, y, dx, dy, label, fs)
                if b[0] < lon0 or b[2] > lon1 or b[1] < lat0 or b[3] > lat1:
                    continue
                if hit(b, 5.5):
                    continue
                best = (dx, dy, b, ha)
                break
            if best:
                break
        if best is None:
            best = (*box(x, y, 34, -34, label, fs), )
            dx, dy = 34, -34
            b, ha = box(x, y, dx, dy, label, fs)
            best = (dx, dy, b, ha)
        dx, dy, b, ha = best
        placed.append(b)
        if abs(dx) + abs(dy) > 46:
            leaders.append(((x, y), (x + dx * 0.5 * sx, y + dy * 0.5 * sy)))
        ax.annotate(label, (x, y), textcoords="offset points",
                    xytext=(dx - 6 if dx > 0 else dx + 6, dy), fontsize=fs,
                    color=K.INK, zorder=9, ha=ha, va="center",
                    weight="bold" if pop > 800 else "normal",
                    bbox=dict(boxstyle="round,pad=0.24", fc="white",
                              ec="#8fa0ad", lw=0.55, alpha=0.9))
    for a, b in leaders:
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#5c6b78", lw=0.55, zorder=8.6,
                alpha=0.85)

    for nm, (x, y) in pts.items():
        ms = 4.0 + math.sqrt(POP[nm]) * 0.30
        ax.plot(x, y, "o", markersize=ms, markerfacecolor="#fff8ec",
                markeredgecolor="#8a3f1e", markeredgewidth=1.3, zorder=9)

    # 山脉 / 盆地注记(不与城市标签争,由 config 手工给偏移)
    for txt, lo, la, dx, dy, ha in cfg.SPOTS:
        ax.text(lo + dx, la + dy, txt, fontsize=8.2, color="#5C3A2E", ha=ha,
                va="center", linespacing=1.45, zorder=8,
                bbox=dict(boxstyle="round,pad=0.24", fc="white", ec="#C9A99A",
                          lw=0.6, alpha=0.9))
    for txt, lo, la, fs in cfg.WATERS:
        ax.text(lo, la, txt, fontsize=fs, color="#4C7B99", style="italic",
                ha="center", va="center", zorder=8, weight="bold")

    # 经纬
    for lo in range(int(lon0), int(lon1) + 1):
        if lo % 1 == 0:
            ax.text(lo, lat0 + (lat1 - lat0) * 0.006, f"{lo}°E", fontsize=6.2,
                    color="#A8AEB4", ha="center", va="bottom", zorder=2)
    for la in range(int(lat0), int(lat1) + 1):
        ax.text(lon1 - (lon1 - lon0) * 0.004, la, f"{la}°N", fontsize=6.2,
                color="#A8AEB4", ha="right", va="center", zorder=2)

    side(fig, cfg, data, bounds, cols, prov_dir)

    hl = cfg.HEADLINE
    if hl.startswith(cfg.NAME):
        hl = hl[len(cfg.NAME):].lstrip(":：")
    fig.text(0.004, 0.968, f"{cfg.NAME} · {hl}" if hl else cfg.NAME, fontsize=21,
             color=K.INK, weight="bold", ha="left", va="top")
    fig.text(0.004, 0.930, cfg.SUBTITLE, fontsize=9.4, color=K.MUT,
             ha="left", va="top")
    fig.text(0.004, 0.010,
             f"高程:Terrarium/Mapzen z{cfg.DEM_Z}(约 150 m 分辨率),湖面与海面为负值,"
             "图中统一按水面着色;市界与县界:DataV.GeoAtlas;人口:2024 年末。本图为示意,不作测绘依据。",
             fontsize=6.6, color="#9AA0A6", ha="left", va="bottom")

    out = imgs / f"01-{cfg.NAME}地形与{len(feats)}市.png"
    fig.savefig(out, dpi=DPI, facecolor="white")
    plt.close(fig)
    print("saved", out)


def side(fig, cfg, data, bounds, cols, prov_dir):
    stats = json.loads((prov_dir / "stats.json").read_text("utf-8"))
    POP = {c[1]: c[5] for c in data.CITY}
    AREA = {c[1]: c[4] for c in data.CITY}

    ax = fig.add_axes([0.902, 0.035, 0.093, 0.906])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    y = 0.995

    def head(t, yy, fs=8.6):
        ax.text(0.0, yy, t, fontsize=fs, color=K.INK, weight="bold",
                ha="left", va="top", linespacing=1.4)
        ax.plot([0.0, 1.0], [yy - 0.012, yy - 0.012], color="#D6D9DC", lw=0.8)
        return yy - 0.032

    # 高程色标(竖向)
    y = head(f"高程(米)", y)
    n = len(bounds) - 1
    h = 0.0165
    for i, c in enumerate(cols):
        ax.add_patch(Rectangle((0.0, y - (i + 1) * h), 0.34, h, facecolor=c,
                               edgecolor="white", lw=0.4))
    step = 1
    for i in range(0, n, step):
        ax.text(0.40, y - (i + 1) * h + h / 2, f"{bounds[i]}", fontsize=5.7,
                color="#4C5257", ha="left", va="center")
    ax.text(0.40, y - n * h + h / 2, f"{bounds[-1]}", fontsize=5.7,
            color="#4C5257", ha="left", va="center")
    y = y - n * h - 0.024

    # 区域
    y = head("区域划分", y)
    tot_a = sum(AREA.values())
    tot_p = sum(POP.values())
    for reg, names in cfg.REGION.items():
        a = sum(AREA[n] for n in names if n in AREA)
        p = sum(POP[n] for n in names if n in POP)
        ax.text(0.0, y, reg, fontsize=7.6, color="#8A6A44", weight="bold",
                ha="left", va="top")
        ax.text(1.0, y, f"{a / tot_a * 100:.0f}% / {p / tot_p * 100:.0f}%",
                fontsize=6.4, color="#3A4046", ha="right", va="top")
        ax.text(0.0, y - 0.019, " · ".join(n.replace("市", "") for n in names),
                fontsize=6.0, color=K.MUT, ha="left", va="top", linespacing=1.3)
        y -= 0.052
    ax.text(0.0, y, "右列 = 面积占比 / 人口占比", fontsize=5.8, color="#8A9096",
            ha="left", va="top")
    y -= 0.026

    # 关键数字
    y = head("几个不能混用的数", y)
    for a, b in cfg.FACTS:
        ax.text(0.0, y, a, fontsize=7.3, color=K.INK, ha="left", va="top",
                linespacing=1.25)
        ax.text(0.0, y - 0.0195, b, fontsize=6.0, color=K.MUT, ha="left",
                va="top", linespacing=1.3)
        y -= 0.050

    # 结论框
    box = FancyBboxPatch((0.0, 0.0), 1.0, 0.215,
                         boxstyle="round,pad=0.012", facecolor="#F6F8F9",
                         edgecolor="#CFD4D8", lw=0.9,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.045, 0.196, "一句话", fontsize=7.6, color=K.INK, weight="bold",
            ha="left", va="top", zorder=2)
    ax.text(0.045, 0.170, cfg.CONCLUSION, fontsize=5.85, color="#33383E",
            ha="left", va="top", linespacing=1.55, zorder=2)


if __name__ == "__main__":
    main(sys.argv[1])
