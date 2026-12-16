#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用:三条地面剖面。

纵轴自适应:按该省实际地形给上下限,并在标注里写明放大倍数。
江苏那种「压到 78 m」的做法不通用 —— 浙江/安徽/山东的起伏是 1000–1900 m 级,
硬压会看不出东西,硬拉满又会把平原段压成一条线。

用法:
    python 64-中国各省市/lib/plot_profile.py 64-中国各省市/浙江
"""
import json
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

LAND, WATER, TOPO = "#6E8F52", "#7FA8C4", "#8C6A45"


def main(prov_dir):
    prov_dir = pathlib.Path(prov_dir).resolve()
    cfg = K.load_cfg(prov_dir)
    data = K.load_data(prov_dir)

    sys.path.insert(0, str(HERE))
    from dem import DEM
    dem = DEM(cfg.DEM_Z, cfg.DEM_DIR)
    dem.z_hi = None

    lines = []
    for tag, title, pts, marks in cfg.PROFILES:
        tt, LO, LA, cum, el = K.sample_line(dem, pts, n=1000)
        lines.append(dict(tag=tag, title=title, pts=pts, marks=marks,
                          tt=tt, cum=cum, el=el))

    # 纵轴:所有剖面合计的 p99 决定上限,并留 8% 余量
    allo = np.concatenate([np.clip(l["el"], 0, None) for l in lines])
    ymax = float(np.percentile(allo, 99.3)) * 1.10
    ymin = -ymax * 0.06

    fig = plt.figure(figsize=(16.4, 11.2), facecolor="white")
    gs = fig.add_gridspec(len(lines), 1, left=0.056, right=0.766,
                          top=0.855, bottom=0.085,
                          hspace=0.62 if len(lines) == 3 else 0.55)

    for k, L in enumerate(lines):
        ax = fig.add_subplot(gs[k])
        ground = np.clip(L["el"], 0, None)
        water = L["el"] <= 0.4
        shown = np.clip(ground, 0, ymax - (ymax - ymin) * 0.03)

        ax.set_facecolor("white")
        ax.fill_between(L["tt"], 0, shown, color=LAND, alpha=0.24, zorder=2, lw=0)
        ax.plot(L["tt"], shown, color=LAND, lw=1.7, zorder=4, solid_capstyle="round")
        ax.fill_between(L["tt"], ymin, 0, where=water, color=WATER, alpha=0.45,
                        zorder=3, lw=0)
        ax.axhline(0, color="#9FB4C2", lw=0.9, zorder=3)

        ax.set_xlim(0, L["cum"][-1])
        ax.set_ylim(ymin, ymax)
        ticks = [0, 200, 500, 1000, 1500, 2000] if ymax > 900 else \
                [0, 5, 20, 50, 100, 200]
        ax.set_yticks([t for t in ticks if t <= ymax])
        ax.tick_params(colors=K.MUT, labelsize=8.6, length=3, width=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color("#C3C8CC")
        ax.grid(axis="y", color=K.GRID, lw=0.7)
        ax.grid(axis="x", color=K.GRID, lw=0.7, alpha=0.5)
        ax.set_axisbelow(True)
        ax.set_ylabel(f"海拔 m", fontsize=8.6, color=K.INK, labelpad=8)
        ax.set_title(L["title"], fontsize=12.0, color=K.INK, loc="left", pad=9)

        # 折线累计长度,用于把 (lon,lat) 反查到沿线距离
        px = np.array([p[0] for p in L["pts"]])
        py = np.array([p[1] for p in L["pts"]])
        seg = np.hypot(np.diff(px) * 111.32 * np.cos(np.radians(py[:-1])),
                       np.diff(py) * 110.57)
        cum = np.concatenate([[0], np.cumsum(seg)])

        xt, xl = [], []
        for nm, lo, la in L["marks"]:
            best = (1e9, 0.0)
            for i in range(len(px) - 1):
                s = np.linspace(0, 1, 120)
                x = px[i] + (px[i + 1] - px[i]) * s
                y = py[i] + (py[i + 1] - py[i]) * s
                dd = np.hypot((x - lo) * 111.32 * np.cos(np.radians(la)),
                              (y - la) * 110.57)
                j = int(np.argmin(dd))
                if dd[j] < best[0]:
                    best = (float(dd[j]), float(cum[i] + seg[i] * s[j]))
            xt.append(best[1])
            xl.append(nm)
            ax.axvline(best[1], color="#C4C9CE", lw=0.8, ls=(0, (1, 2)), zorder=1)
        ax.set_xticks(xt)
        ax.set_xticklabels(xl, fontsize=8.4, color=K.INK, linespacing=1.4)
        ax.set_xlabel("沿线距离 km", fontsize=8.8, color=K.MUT, labelpad=5)

        # 区段注记
        segs = cfg.PROFILE_SEGS.get(L["tag"], [])
        for a, b, txt in segs:
            i0 = int(min(a / L["cum"][-1], 1) * (len(L["tt"]) - 1))
            i1 = int(min(b / L["cum"][-1], 1) * (len(L["tt"]) - 1)) + 1
            base = float(np.percentile(shown[i0:i1], 85)) if i1 > i0 else 0
            yy = min(max(base + (ymax - ymin) * 0.14, (ymax - ymin) * 0.16),
                     ymax - (ymax - ymin) * 0.22)
            ax.annotate(txt, xy=((a + b) / 2, yy), fontsize=7.9, color="#4E3426",
                        ha="center", va="center", linespacing=1.5, zorder=8,
                        bbox=dict(boxstyle="round,pad=0.28", fc="white",
                                  ec="#D6BFAF", lw=0.7, alpha=0.95))

        gmax = float(ground.max())
        ipk = int(np.argmax(ground))
        if gmax > ymax - (ymax - ymin) * 0.04:
            for i in np.where(ground > ymax - (ymax - ymin) * 0.06)[0][
                    ::max(1, len(np.where(ground > ymax - (ymax - ymin) * 0.06)[0]) // 7)]:
                ax.annotate("", xy=(L["tt"][i], ymax - (ymax - ymin) * 0.03),
                            xytext=(L["tt"][i], ymax - (ymax - ymin) * 0.16),
                            arrowprops=dict(arrowstyle="-|>", color=TOPO, lw=1.2),
                            zorder=7)
            ax.annotate(f"↑ {gmax:.0f} m", xy=(L["tt"][ipk], ymax - (ymax - ymin) * 0.03),
                        xytext=(6, 0), textcoords="offset points", fontsize=8.5,
                        color=TOPO, ha="left", va="center", weight="bold", zorder=9)
        else:
            ax.annotate(f"{gmax:.0f} m", xy=(L["tt"][ipk], gmax), xytext=(0, 8),
                        textcoords="offset points", fontsize=8.5, color=TOPO,
                        ha="center", weight="bold", zorder=9)

        land = ground[~water]
        ax.text(0.995, 0.965,
                f"沿线最高 {land.max():.0f} m · 中位 {np.median(land):.0f} m · "
                f"水面 {water.mean() * 100:.0f}% · >1000 m 占 {(land > 1000).mean() * 100:.0f}%",
                transform=ax.transAxes, fontsize=8.3, color=K.MUT, ha="right",
                va="top", zorder=9,
                bbox=dict(boxstyle="round,pad=0.24", fc="white", ec="none", alpha=0.82))

    fig.text(0.056, 0.972, f"{cfg.NAME}:三条剖面", fontsize=22, color=K.INK,
             weight="bold", ha="left", va="top")
    fig.text(0.056, 0.932, cfg.PROFILE_LEAD if hasattr(cfg, "PROFILE_LEAD")
             else "三条线各走一遍,看这个省的「高低」到底落在哪一段。",
             fontsize=10.0, color=K.MUT, ha="left", va="top")

    side(fig, cfg, data, lines, ymax, ymin)

    fig.text(0.056, 0.014,
             f"高程:Terrarium/Mapzen z{cfg.DEM_Z},沿线 5 m 采样;湖面与海面为负高程,"
             "图中按水面处理,不计入陆地统计。剖面线为人为选定的城市连线,不作测距用。",
             fontsize=6.9, color="#9AA0A6", ha="left", va="bottom")

    out = prov_dir / "images" / f"02-{cfg.NAME}三条剖面.png"
    fig.savefig(out, dpi=185, facecolor="white")
    plt.close(fig)
    print("saved", out)


def side(fig, cfg, data, lines, ymax, ymin):
    ax = fig.add_axes([0.790, 0.085, 0.198, 0.780])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    y = 1.0

    def head(t, yy, fs=9.6):
        ax.text(0.0, yy, t, fontsize=fs, color=K.INK, weight="bold",
                ha="left", va="top", linespacing=1.45)
        ax.plot([0.0, 1.0], [yy - 0.014, yy - 0.014], color="#D6D9DC", lw=0.85)
        return yy - 0.036

    stats = json.loads((pathlib.Path(cfg.__file__).parent / "stats.json").read_text("utf-8"))
    areas = {c[1]: c[4] for c in data.CITY}
    tot = sum(areas.values())

    # 高程分带占比(省域加权)
    y = head("按海拔切带\n(占省域面积)", y)
    bounds = sorted(set(cfg.BANDS) | set(cfg.BANDS_LOW))
    acc = {}
    for nm, s in stats.items():
        w = areas.get(nm, 0)
        for k, v in s["band"].items():
            acc[k] = acc.get(k, 0) + v * w
    for k in acc:
        acc[k] /= tot
    for a, b in zip(bounds[:-1], bounds[1:]):
        key = f"{a}-{b}"
        pct = acc.get(key, 0)
        if pct < 0.4:
            continue
        ax.text(0.0, y, f"{a}–{b} m" if b < 9999 else f"> {a} m", fontsize=8.0,
                color=K.INK, ha="left", va="top")
        ax.text(1.0, y, f"{pct:.1f}%", fontsize=8.2, color="#5E7A64",
                ha="right", va="top", weight="bold")
        ax.add_patch(Rectangle((0.0, y - 0.026), max(pct / 100, 0.004), 0.006,
                               facecolor="#8A9E7A", edgecolor="none", alpha=0.75))
        y -= 0.030
    y -= 0.004

    # 每条剖面的关键数
    y = head("三条线的落点", y)
    for L in lines:
        g = np.clip(L["el"], 0, None)
        ax.text(0.0, y, f"{L['tag']}  {L['cum'][-1]:.0f} km", fontsize=7.8,
                color="#8C2F39", weight="bold", ha="left", va="top")
        ax.text(1.0, y, f"最高 {g.max():.0f} m", fontsize=7.4, color=K.MUT,
                ha="right", va="top")
        y -= 0.032

    # 对照:与江苏比
    y = head("同一把尺子:\n省域最大高差", y)
    bars = [("四川", 7320.9, "#A9542C"), ("浙江", 1927.0, "#5E7A64"),
            ("安徽", 1855.0, "#5E7A64"), ("山东", 1531.7, "#5E7A64"),
            ("江苏", 622.9, "#9A9FA4")]
    for nm, v, c in bars:
        h = max((v / 7400) * 0.072, 0.0025)
        ax.add_patch(Rectangle((0.0, y - h), 0.34, h * 0.72, facecolor=c,
                               edgecolor="none", alpha=0.85))
        ax.text(0.37, y - h * 0.36, f"{nm} {v:,.0f}", fontsize=6.8, color=c,
                ha="left", va="center")
        y -= 0.028
    y -= 0.010
    ax.text(0.0, y, "浙江/安徽/山东都在 1500–1900 m 一档 ——\n"
                    "比四川低一个数量级,比江苏高一个数量级。",
            fontsize=6.9, color="#5A3A26", ha="left", va="top", linespacing=1.5)

    box = FancyBboxPatch((0.0, 0.0), 1.0, 0.135,
                         boxstyle="round,pad=0.012", facecolor="#F6F8F9",
                         edgecolor="#CFD4D8", lw=0.9,
                         transform=ax.transAxes, clip_on=False, zorder=1)
    ax.add_patch(box)
    ax.text(0.030, 0.118, "怎么读这张图", fontsize=8.3, color=K.INK, weight="bold",
            ha="left", va="top", zorder=2)
    ax.text(0.030, 0.092,
            "纵轴按本省地形自适应,不是固定值。\n"
            "要看的是「平地有多长、山有多陡」:\n"
            "平原段贴着 0 走的地方越长,\n"
            "这个省的人口就越可能挤在那一头。",
            fontsize=6.9, color="#33383E", ha="left", va="top",
            linespacing=1.55, zorder=2)


if __name__ == "__main__":
    main(sys.argv[1])
