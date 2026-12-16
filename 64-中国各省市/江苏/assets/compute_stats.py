#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""计算江苏 13 市 / 95 县级单元的：面积、DEM 派生量、高程分带占比。

口径（与正文严格一致）：

  · 面积：由 DataV.GeoAtlas 市/县边界按球面积分计算。与《江苏统计年鉴》的
    第二次土地调查值可差 1–5%（市界口径不同、含滩涂与否），正文一律引用年鉴值，
    这里算出的值只用于交叉校核。

  · 高程：Terrarium/Mapzen z10，约 150 m/像素。湖面、海域为负值，
    统计前夹到 0 —— 本册「海拔」指地面高程,不是水深。

  · **去刺（despike）**：z10 在江苏这种「大片水面 + 大片圩田」的地方有两类固定误差:
      ① 孤峰削顶 —— 云台山 624.4 m 只测到 452 m，军山 118 m 只测到 16 m;
      ② 水面异响 —— 鱼塘、大棚、堤上建筑被记成 15–70 m 的孤立高点
         （扬州某点 452 m、盐城某点 67 m，实地都是平地）。
    ② 会污染均海拔与 5 m 分带，必须去掉;① 无法用任何方法补回。
    所以本文件做两件事：
      a) 去掉孤立尖峰（比 8 邻居中位数高 15 m 以上、且邻居都低）;
      b) **不输出「最高点」**，只输出分位数。正文的最高峰一律用官方/方志值。

  · 由此产生的一条使用禁令：**stats.json 里的任何数字都不能当「该市最高点」引用。**

输出：assets/stats.json、assets/extremes.json
"""
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dem import DEM  # noqa: E402
from sample import grid, elev_grid, despike, load  # noqa: E402

R = 6371008.8
BANDS = [(0, 2), (2, 5), (5, 10), (10, 20), (20, 50), (50, 100),
         (100, 200), (200, 500), (500, 9999)]


def ring_area(ring):
    if len(ring) < 3:
        return 0.0
    a = 0.0
    for i in range(len(ring) - 1):
        lon1, lat1 = np.radians(ring[i][0]), np.radians(ring[i][1])
        lon2, lat2 = np.radians(ring[i + 1][0]), np.radians(ring[i + 1][1])
        a += (lon2 - lon1) * (2 + np.sin(lat1) + np.sin(lat2))
    return abs(a) * R * R / 2.0


def geom_area(geom):
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    tot = 0.0
    for poly in polys:
        rings = poly if t == "MultiPolygon" else [poly]
        if not rings:
            continue
        tot += ring_area(rings[0])
        for hole in rings[1:]:
            tot -= ring_area(hole)
    return tot / 1e6


def prof(E, mask):
    e = np.clip(E[mask], 0, None)
    e = e[np.isfinite(e)]
    water = e <= 0.4
    d = {
        "n": int(len(e)),
        "water": float(np.mean(water) * 100),
        "mean": float(np.mean(e)),
        "p05": float(np.percentile(e, 5)),
        "p25": float(np.percentile(e, 25)),
        "p50": float(np.percentile(e, 50)),
        "p75": float(np.percentile(e, 75)),
        "p95": float(np.percentile(e, 95)),
        "p999": float(np.percentile(e, 99.9)),
    }
    d["band"] = {f"{a}-{b}": float(np.mean((e >= a) & (e < b)) * 100) for a, b in BANDS}
    # 陆地口径(剔除水面格点):江苏 11% 的面积是水面,不剔除会把水量全算进 0–2 m
    land = e[~water]
    d["land_mean"] = float(np.mean(land))
    d["band_land"] = {f"{a}-{b}": float(np.mean((land >= a) & (land < b)) * 100)
                      for a, b in BANDS}
    return d


def lowpoint(E, lons, lats, mask):
    """陆地最低格点（只认 ≥1 m,避开湖底）。只用于画剖面端点。"""
    e = np.where(mask & (E >= 1.0), E, np.nan)
    if not np.isfinite(e).any():
        return None
    j, i = np.unravel_index(np.nanargmin(e), e.shape)
    return [round(float(lons[i]), 4), round(float(lats[j]), 4), round(float(e[j, i]), 1)]


def highpoint(E, lons, lats, mask, pct=99.5):
    """栅格 99.5 分位所在格点。**不是最高峰**,只用于确定剖面的另一端。"""
    e = np.where(mask, E, np.nan)
    t = np.nanpercentile(e, pct)
    j, i = np.unravel_index(np.nanargmin(np.abs(e - t)), e.shape)
    return [round(float(lons[i]), 4), round(float(lats[j]), 4), round(float(e[j, i]), 1)]


def main():
    dem = DEM(10, "/tmp/jsdem")
    dem.z_hi = None
    cities = load("320000_full.json")
    stats, ext = {}, {}

    for f in cities["features"]:
        nm = f["properties"]["name"]
        code = f["properties"]["adcode"]
        lons, lats, mask = grid(f["geometry"], 0.009)
        E = despike(elev_grid(dem, lons, lats))
        p = prof(E, mask)
        p["area"] = round(geom_area(f["geometry"]), 1)
        p["code"] = code
        ext[nm] = {"hi": highpoint(E, lons, lats, mask),
                   "lo": lowpoint(E, lons, lats, mask)}

        sub = []
        try:
            cj = load(f"{code}_full.json")
        except Exception:
            cj = {"features": []}
        for sf in cj["features"]:
            sl, sa, sm = grid(sf["geometry"], 0.006)
            SE = despike(elev_grid(dem, sl, sa))
            sp = prof(SE, sm)
            sp["name"] = sf["properties"]["name"]
            sp["adcode"] = sf["properties"]["adcode"]
            sp["center"] = sf["properties"]["center"]
            sp["area"] = round(geom_area(sf["geometry"]), 1)
            sp["lo"] = lowpoint(SE, sl, sa, sm)
            sp["hi"] = highpoint(SE, sl, sa, sm)
            sub.append(sp)
        p["sub"] = sub
        stats[nm] = p

        print(f"{nm:8s} 面积{p['area']:8.0f} 均{p['mean']:6.1f} 中位{p['p50']:6.1f} "
              f"p95={p['p95']:6.1f} p99.9={p['p999']:6.1f} "
              f"<5m={p['band']['0-2'] + p['band']['2-5']:5.1f}%")

    (HERE / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    (HERE / "extremes.json").write_text(json.dumps(ext, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    print("saved stats.json / extremes.json")


if __name__ == "__main__":
    main()
