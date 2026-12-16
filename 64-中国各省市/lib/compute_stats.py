#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""计算一个省 N 个市 / M 个县级单元的面积、DEM 派生量、高程分带占比。

与江苏版的区别:
  · 省名、adcode、高程分带、DEM 目录全部从 <省>/config.py 读
  · 分带按省自适应(config.BANDS),因为浙江最高 1929 m、山东 1532 m,
    不能用江苏那套 0–650 m 的固定分带

口径(与正文严格一致):
  · 面积:由 DataV.GeoAtlas 市/县边界按球面积分计算。与统计年鉴可差 1–5%
    (市界口径、含滩涂与否),正文一律引用年鉴值,这里算出的只用于交叉校核。
  · 高程:Terrarium/Mapzen z10,约 150 m/像素。湖面、海域为负值,统计前夹到 0。
  · 去刺:z10 在「大片水面 + 大片农田」处会把鱼塘/大棚/堤上建筑记成孤立尖峰,
    统计前先按 8 邻居中位数替换(见 lib/sample.despike)。
  · **不输出 max**:栅格会削平山顶(如云台山 624.4 只测到 452),
    正文最高峰一律用官方值。stats.json 只给 p99.9。

用法:
    python 64-中国各省市/lib/compute_stats.py 64-中国各省市/浙江
输出:
    <省>/stats.json、<省>/extremes.json
"""
import importlib.util
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dem import DEM            # noqa: E402
from sample import grid, elev_grid, despike, load, set_geo_dir  # noqa: E402

R = 6371008.8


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
    for rings in polys:            # rings = [外环, 内环, ...]
        if not rings:
            continue
        tot += ring_area(rings[0])
        for hole in rings[1:]:
            tot -= ring_area(hole)
    return tot / 1e6


def prof(E, mask, BANDS, BANDS_LOW):
    e = np.clip(E[mask], 0, None)
    e = e[np.isfinite(e)]
    if len(e) == 0:
        return {"n": 0}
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
    edges = sorted(set(BANDS) | set(BANDS_LOW) | {9999})
    d["band"] = {}
    for a, b in zip(edges[:-1], edges[1:]):
        d["band"][f"{a}-{b}"] = float(np.mean((e >= a) & (e < b)) * 100)
    land = e[~water]
    if len(land):
        d["land_mean"] = float(np.mean(land))
        d["band_land"] = {}
        for a, b in zip(edges[:-1], edges[1:]):
            d["band_land"][f"{a}-{b}"] = float(np.mean((land >= a) & (land < b)) * 100)
    return d


def lowpoint(E, lons, lats, mask):
    """陆地最低格点(只认 ≥1 m,避开湖底)。只用于画剖面端点。"""
    e = np.where(mask & (E >= 1.0), E, np.nan)
    if not np.isfinite(e).any():
        return None
    j, i = np.unravel_index(np.nanargmin(e), e.shape)
    return [round(float(lons[i]), 4), round(float(lats[j]), 4), round(float(e[j, i]), 1)]


def highpoint(E, lons, lats, mask, pct=99.5):
    """栅格 99.5 分位所在格点。**不是最高峰**,只用于确定剖面的另一端。"""
    e = np.where(mask, E, np.nan)
    if not np.isfinite(e).any():
        return None
    t = np.nanpercentile(e, pct)
    j, i = np.unravel_index(np.nanargmin(np.abs(e - t)), e.shape)
    return [round(float(lons[i]), 4), round(float(lats[j]), 4), round(float(e[j, i]), 1)]


def main(prov_dir):
    prov_dir = pathlib.Path(prov_dir).resolve()
    spec = importlib.util.spec_from_file_location("cfg", prov_dir / "config.py")
    cfg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cfg)

    geo = prov_dir / "geojson"
    set_geo_dir(geo)
    dem = DEM(cfg.DEM_Z, cfg.DEM_DIR)
    dem.z_hi = None
    codes = [f["properties"]["adcode"] for f in
             json.loads((geo / f"{cfg.ADCODE}_full.json").read_text("utf-8"))["features"]]

    stats, ext = {}, {}
    for code in codes:
        provj = json.loads((geo / f"{cfg.ADCODE}_full.json").read_text("utf-8"))
        nm = next(f["properties"]["name"] for f in provj["features"]
                  if f["properties"]["adcode"] == code)
        f = next(x for x in provj["features"] if x["properties"]["adcode"] == code)

        lons, lats, mask = grid(f["geometry"], 0.009)
        E = despike(elev_grid(dem, lons, lats))
        p = prof(E, mask, cfg.BANDS, cfg.BANDS_LOW)
        p["area"] = round(geom_area(f["geometry"]), 1)
        p["code"] = code
        p["center"] = f["properties"].get("center")
        ext[nm] = {"hi": highpoint(E, lons, lats, mask),
                   "lo": lowpoint(E, lons, lats, mask)}

        sub = []
        cj_path = geo / f"{code}_full.json"
        cj = json.loads(cj_path.read_text("utf-8")) if cj_path.exists() else {"features": []}
        for sf in cj["features"]:
            sl, sa, sm = grid(sf["geometry"], 0.006)
            SE = despike(elev_grid(dem, sl, sa))
            sp = prof(SE, sm, cfg.BANDS, cfg.BANDS_LOW)
            if not sp.get("n"):
                # 退化几何(如飞地环点数不足):不参与统计,但保留名录
                sp = {"n": 0, "water": 0.0, "mean": float("nan"),
                      "p05": 0, "p25": 0, "p50": float("nan"), "p75": 0,
                      "p95": float("nan"), "p999": float("nan"),
                      "band": {}, "land_mean": float("nan"), "band_land": {}}
            sp["name"] = sf["properties"]["name"]
            sp["adcode"] = sf["properties"]["adcode"]
            sp["center"] = sf["properties"]["center"]
            sp["area"] = round(geom_area(sf["geometry"]), 1)
            sp["lo"] = lowpoint(SE, sl, sa, sm)
            sp["hi"] = highpoint(SE, sl, sa, sm)
            if not np.isfinite(sp["mean"]):
                print(f"  ! 退化几何 {sp['name']},已排除统计")
            sub.append(sp)
        p["sub"] = sub
        stats[nm] = p
        if not p.get("n"):
            print(f"{nm:8s} 面积{p['area']:9.0f} **无有效高程格点(几何或瓦片问题)**")
            continue
        print(f"{nm:8s} 面积{p['area']:9.0f} 均{p['mean']:6.1f} 中位{p['p50']:6.1f} "
              f"p95={p['p95']:6.1f} p99.9={p['p999']:6.1f} 县级{len(sub):3d}")

    (prov_dir / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    (prov_dir / "extremes.json").write_text(
        json.dumps(ext, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved stats.json / extremes.json")


if __name__ == "__main__":
    main(sys.argv[1])
