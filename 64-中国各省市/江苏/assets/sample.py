#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DEM 采样与去刺。

Terrarium z10 在江苏这种「大片水面 + 大片圩田」的地方有明显的单点异常:
鱼塘、大棚、堤上建筑会被 SRTM 记成 30–70 m 的孤立尖峰。
盐城真高 8.5 m,栅格却冒出 67 m —— 这不是地形,是数据刺。

所以本册所有统计量都先过一道「去刺」:
    · 把一个采样点与周围 8 个邻居的中位数比
    · 若高出 15 m 以上,且是孤立点(邻居都没有这么高),就替换成邻居中位数
    · 迭代 3 轮
这样只杀掉「孤立尖峰」,不动真正的山 —— 山的邻居也高,不会被误杀。
"""
import json
import pathlib

import numpy as np
from matplotlib.path import Path as MPath

GEO = pathlib.Path(__file__).resolve().parent.parent / "geojson"


def load(fn):
    return json.loads((GEO / fn).read_text(encoding="utf-8"))


def poly_paths(geom):
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    out = []
    for poly in polys:
        rings = poly if t == "MultiPolygon" else [poly]
        for ring in rings:
            pts = [(c[0], c[1]) for c in ring]
            if len(pts) >= 3:
                out.append(MPath(pts))
    return out


def grid(geom, step):
    paths = poly_paths(geom)
    allp = np.vstack([p.vertices for p in paths])
    lo0, la0 = allp.min(axis=0)
    lo1, la1 = allp.max(axis=0)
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
        # 中心高出邻居中位数 > thresh,同时邻居里也没人这么高
        bad = np.isfinite(E) & (E - med > thresh) & (mx - med < thresh)
        if not bad.any():
            break
        E[bad] = med[bad]
    return E
