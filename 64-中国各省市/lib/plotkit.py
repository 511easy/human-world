#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用绘图工具:配色、路径、边界、DEM 底图。所有省共用。"""
import importlib.util
import json
import math
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap, LightSource
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MPath

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Songti SC",
                                   "Arial Unicode MS", "Heiti SC"]
plt.rcParams["axes.unicode_minus"] = False

INK, MUT, GRID = "#1B1F24", "#6C7278", "#E2E5E8"
WATER, SEA, BOUND, CBOUND = "#D8E4EC", "#E7EFF4", "#2B3038", "#FFFFFF"

# 统一高程色带(0 → 2000 m 为主,按需截断)。各省 plot 可传自己的 bounds。
GREEN = ["#F4F7EC", "#EDF3E1", "#E6EFD6", "#DDE9C8", "#CFE0B4",
         "#BDD49C", "#A8C584", "#92B36E", "#7C9F5C", "#68894F"]
BROWN = ["#8A7C55", "#A08A5E", "#B79B68", "#CBB07A", "#C0AE93", "#C9BBA6",
         "#D3C8B8", "#DED6CA"]


def load_cfg(prov_dir):
    spec = importlib.util.spec_from_file_location("cfg", pathlib.Path(prov_dir) / "config.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_data(prov_dir):
    spec = importlib.util.spec_from_file_location("data", pathlib.Path(prov_dir) / "data.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def make_cmap(bounds, n_green=None):
    """根据 bounds 生成色带:低处用 GREEN 的细档,高处转 BROWN。"""
    n = len(bounds) - 1
    if n_green is None:
        n_green = max(4, min(len(GREEN), n - 2))
    cols = (GREEN[:n_green] + BROWN)[:n]
    while len(cols) < n:
        cols.append(BROWN[-1])
    return ListedColormap(cols), BoundaryNorm(bounds, len(cols)), cols


def poly_path(geom):
    """构造 Path。

    Polygon      coordinates = [ring, ...]
    MultiPolygon coordinates = [[ring, ...], ...]
    两种情况都统一成 polys = [环的列表, ...]。
    """
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    verts, codes = [], []
    for rings in polys:
        for ring in rings:
            pts = [(c[0], c[1]) for c in ring]
            if len(pts) < 3:
                continue
            verts.extend(pts)
            codes.extend([MPath.MOVETO] + [MPath.LINETO] * (len(pts) - 2)
                         + [MPath.CLOSEPOLY])
    if not verts:
        return MPath([(0.0, 0.0)], [MPath.MOVETO])
    return MPath(verts, codes)


def bbox_of(geom):
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    xs, ys = [], []
    for rings in polys:
        for ring in rings:
            for c in ring:
                if isinstance(c[0], (int, float)):
                    xs.append(c[0])
                    ys.append(c[1])
    return min(xs), min(ys), max(xs), max(ys)


class Basemap:
    """一次加载 DEM 镶嵌图 + 阴影,供多张图共用。"""

    def __init__(self, cfg, prov_dir):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        from dem import DEM
        self.dem = DEM(cfg.DEM_Z, cfg.DEM_DIR)
        self.dem.z_hi = None
        self.arr, self.extent = self.dem.extent_grid()
        self.z = np.clip(np.nan_to_num(self.arr, nan=0.0), 0, None)
        self.water = np.nan_to_num(self.arr, nan=0.0) <= 0.35
        self.hs = LightSource(azdeg=315, altdeg=38).hillshade(
            self.z, vert_exag=float(getattr(cfg, "VERT_EXAG", 12)), dx=1, dy=1)

    def draw(self, ax, cmap, norm, alpha_shade=0.32, sea=SEA):
        ax.set_facecolor(sea)
        ax.imshow(self.z, extent=self.extent, origin="lower", cmap=cmap, norm=norm,
                  interpolation="bilinear", zorder=1)
        ax.imshow(np.where(self.water, 1, np.nan), extent=self.extent,
                  origin="lower", cmap=ListedColormap([WATER]),
                  interpolation="nearest", zorder=2, alpha=0.95)
        ax.imshow(self.hs, extent=self.extent, origin="lower", cmap="gray",
                  alpha=alpha_shade, interpolation="bilinear", zorder=3)

    def clip_to(self, ax, geom):
        """把底图裁到省界内,省外用海色。"""
        clip = PathPatch(poly_path(geom), transform=ax.transData,
                         facecolor="none", edgecolor="none")
        ax.add_patch(clip)
        for im in ax.images[:3]:
            im.set_clip_path(clip)
        return clip


def sample_line(dem, pts, n=1000):
    lon = np.array([p[0] for p in pts])
    lat = np.array([p[1] for p in pts])
    dx = np.diff(lon) * 111.32 * np.cos(np.radians((lat[1:] + lat[:-1]) / 2))
    dy = np.diff(lat) * 110.57
    seg = np.hypot(dx, dy)
    cum = np.concatenate([[0], np.cumsum(seg)])
    tt = np.linspace(0, cum[-1], n)
    LO = np.interp(tt, cum, lon)
    LA = np.interp(tt, cum, lat)
    el = np.array([dem.at(lo, la)[0] for lo, la in zip(LO, LA)])
    return tt, LO, LA, cum, np.nan_to_num(el, nan=0.0)


def place_labels(ax, items, sx, sy, px0, px1, py0, py1, fs_base=12.0,
                 pad=5.0, radii=(26, 34, 44, 56, 70, 88, 108, 132, 160, 200),
                 angles=(0, -30, 30, -55, 55, -80, 80, -105, 105, 180,
                         150, -150, 120, -120, 90, -90)):
    """贪心避让标注。items = [(x, y, text, fs, weight, is_anchor), ...]

    返回 (leader_lines, placed_boxes)。坐标系为数据坐标,size 用像素换算。
    """
    placed = list(items[0][6]) if items and len(items[0]) > 6 else []

    def box_of(cx, cy, dx_px, dy_px, text, fs):
        lines = text.split("\n")
        maxlen = max(len(t) for t in lines)
        w_px = maxlen * fs * 0.90 + 14
        h_px = len(lines) * fs * 1.42 + 10
        if dx_px >= 0:
            x0 = cx + dx_px * sx
            x1 = x0 + w_px * sx
        else:
            x1 = cx + dx_px * sx
            x0 = x1 - w_px * sx
        yc = cy + dy_px * sy
        y0 = yc - h_px * sy / 2
        y1 = yc + h_px * sy / 2
        return (x0, y0, x1, y1)

    def overlaps(b, p=pad):
        for q in placed:
            if not (b[2] + p < q[0] or b[0] - p > q[2] or
                    b[3] + p < q[1] or b[1] - p > q[3]):
                return True
        return False

    def inside(b):
        m = 4
        return (b[0] > px0 + m * sx and b[2] < px1 - m * sx and
                b[1] > py0 + m * sy and b[3] < py1 - m * sy)

    results, leaders = [], []
    for it in items:
        x, y, text, fs = it[0], it[1], it[2], it[3]
        weight = it[4] if len(it) > 4 else "normal"
        best = None
        for r in radii:
            for ang in angles:
                a = math.radians(ang)
                dx, dy = math.cos(a) * r, math.sin(a) * r
                b = box_of(x, y, dx, dy, text, fs)
                if not inside(b) or overlaps(b):
                    continue
                best = (dx, dy, b)
                break
            if best:
                break
        if best is None:
            best = (30, -30, box_of(x, y, 30, -30, text, fs))
        dx, dy, b = best
        placed.append(b)
        if abs(dx) + abs(dy) > 45:
            leaders.append(((x, y), (x + dx * 0.55 * sx, y + dy * 0.55 * sy)))
        results.append({"text": text, "x": x, "y": y, "dx": dx, "dy": dy,
                        "ha": "left" if dx > 0 else "right", "fs": fs,
                        "weight": weight})
    return results, leaders
