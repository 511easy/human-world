#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""边界读取、栅格化、DEM 采样与去刺 —— 与省无关。

与江苏版的唯一区别:`GEO` 不再写死,改为 set_geo_dir() 或每次传参。
这样同一份代码可以被 33 个省册共用。

Terrarium z10 在「大片水面 + 大片圩田/农田」的地方有明显单点异常:
鱼塘、大棚、堤上建筑会被 SRTM 记成 30–70 m 的孤立尖峰。
所以所有统计量都先过一道「去刺」:
    · 把一个采样点与周围 8 个邻居的中位数比
    · 若高出 15 m 以上,且是孤立点(邻居都没有这么高),就替换成邻居中位数
    · 迭代 4 轮
这样只杀掉「孤立尖峰」,不动真正的山 —— 山的邻居也高,不会被误杀。
"""
import json
import pathlib

import numpy as np
from matplotlib.path import Path as MPath

_GEO = None


def set_geo_dir(p):
    """设置默认边界目录。各省 data 脚本开头调一次即可。"""
    global _GEO
    _GEO = pathlib.Path(p)


def geo_dir(p=None):
    if p is not None:
        return pathlib.Path(p)
    if _GEO is None:
        raise RuntimeError("未设置边界目录:先调用 set_geo_dir(省目录/geojson)")
    return _GEO


def load(fn, geo=None):
    d = geo_dir(geo)
    return json.loads((d / fn).read_text(encoding="utf-8"))


def poly_paths(geom):
    """返回可用的 Path 列表。

    注意 Polygon 与 MultiPolygon 的嵌套层级不同:
       Polygon      coordinates = [ring, ...]           → 外层包一层后仍是「环的列表」
       MultiPolygon coordinates = [[ring, ...], ...]    → 每个元素是「环的列表」
    所以两种情况都统一成 polys = [环的列表, ...],再逐环处理。
    """
    t = geom["type"]
    if t == "MultiPolygon":
        polys = geom["coordinates"]
    else:
        polys = [geom["coordinates"]]
    out = []
    for rings in polys:
        for ring in rings:
            pts = [(c[0], c[1]) for c in ring]
            if len(pts) >= 3:
                out.append(MPath(pts))
    return out


def outer_rings(geom):
    """只要外环(MultiPolygon 每个面取第一个环),用于画边界。"""
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    out = []
    for rings in polys:
        if rings:
            pts = [(c[0], c[1]) for c in rings[0]]
            if len(pts) >= 3:
                out.append(np.array(pts, dtype=float))
    return out


def grid(geom, step):
    """把几何栅格化为 (lons, lats, mask)。退化几何(环点数<3)一律跳过。"""
    paths = poly_paths(geom)
    if not paths:
        # 退化几何:给一个空 mask,调用方需能处理
        return np.array([0.0]), np.array([0.0]), np.zeros((1, 1), dtype=bool)
    allp = np.vstack([p.vertices for p in paths])
    lo0, la0 = allp.min(axis=0)
    lo1, la1 = allp.max(axis=0)
    if not (np.isfinite([lo0, la0, lo1, la1]).all()):
        return np.array([0.0]), np.array([0.0]), np.zeros((1, 1), dtype=bool)
    lons = np.arange(lo0, lo1 + step / 2, step)
    lats = np.arange(la0, la1 + step / 2, step)
    LO, LA = np.meshgrid(lons, lats)
    flat = np.column_stack([LO.ravel(), LA.ravel()])
    inside = np.zeros(len(flat), dtype=bool)
    for p in paths:
        inside |= p.contains_points(flat)
    mask = inside.reshape(LO.shape)
    return lons, lats, mask


def elev_grid(dem, lons, lats):
    E = np.full((len(lats), len(lons)), np.nan, dtype=np.float64)
    for j, la in enumerate(lats):
        for i, lo in enumerate(lons):
            v, ok = dem.at(lo, la)
            if ok:
                E[j, i] = v
    return E


def despike(E, thresh=15.0, rounds=4):
    """杀掉孤立尖峰:比周围 8 邻居中位数高出 thresh 以上,且邻居本身都低。"""
    E = E.copy()
    ny, nx = E.shape
    for _ in range(rounds):
        P = np.pad(E, 1, mode="edge")
        neigh = []
        for dy in (0, 1, 2):
            for dx in (0, 1, 2):
                if dy == 1 and dx == 1:
                    continue          # 排除中心点自身
                neigh.append(P[dy:dy + ny, dx:dx + nx])
        neigh = np.stack(neigh)
        med = np.nanmedian(neigh, axis=0)
        mx = np.nanmax(neigh, axis=0)
        bad = np.isfinite(E) & (E - med > thresh) & (mx - med < thresh)
        if not bad.any():
            break
        E[bad] = med[bad]
    return E
