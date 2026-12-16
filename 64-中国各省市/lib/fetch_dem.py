#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载一个省范围的高程瓦片(Terrarium/Mapzen)。

与江苏版的区别:经纬度范围不再写死,改从 config 模块读。

用法:
    python lib/fetch_dem.py 64-中国各省市/浙江/config.py

config 需提供:
    LON0, LON1, LAT0, LAT1   —— 下载范围(留边)
    DEM_Z                    —— 主瓦片层级(默认 10)
    DEM_DIR, DEM_DIR9        —— 输出目录(默认 /tmp/<adcode>dem, /tmp/<adcode>dem9)
"""
import concurrent.futures
import importlib.util
import math
import pathlib
import subprocess
import sys

BASE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium"


def load_cfg(path):
    spec = importlib.util.spec_from_file_location("cfg", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def deg2num(lon, lat, z):
    n = 2.0 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.log(math.tan(math.radians(lat))
                        + 1.0 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def fetch(cfg, z, out_dir):
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    x0, y0 = deg2num(cfg.LON0, cfg.LAT1, z)
    x1, y1 = deg2num(cfg.LON1, cfg.LAT0, z)
    tx = list(range(int(x0), int(x1) + 1))
    ty = list(range(int(y0), int(y1) + 1))
    total = len(tx) * len(ty)
    print(f"z{z}: {len(tx)} x {len(ty)} = {total} tiles -> {out}")

    def one(a):
        x, y = a
        p = out / f"{z}_{x}_{y}.png"
        if p.exists() and p.stat().st_size > 1000:
            return 0
        url = f"{BASE}/{z}/{x}/{y}.png"
        for _ in range(3):
            # 用 curl 而非 urllib:本机 Python 的 CA 链不完整,urllib 一律 SSL 失败
            r = subprocess.run(["curl", "-sS", "-m", "45", "-o", str(p), url],
                               capture_output=True)
            if r.returncode == 0 and p.exists() and p.stat().st_size > 1000:
                return 1
        print("  fail", x, y)
        return 0

    tasks = [(x, y) for x in tx for y in ty]
    with concurrent.futures.ThreadPoolExecutor(12) as ex:
        n = sum(ex.map(one, tasks))
    print(f"  new {n}, now {len(list(out.glob('*.png')))}")


if __name__ == "__main__":
    cfg = load_cfg(sys.argv[1])
    z = getattr(cfg, "DEM_Z", 10)
    d1 = getattr(cfg, "DEM_DIR", f"/tmp/{cfg.ADCODE}dem")
    d0 = getattr(cfg, "DEM_DIR9", f"/tmp/{cfg.ADCODE}dem9")
    fetch(cfg, z, d1)
    fetch(cfg, z - 1, d0)
