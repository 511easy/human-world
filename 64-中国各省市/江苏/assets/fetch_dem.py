#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载江苏范围的高程瓦片(Terrarium/Mapzen,z10 与 z9)。

输出:
    /tmp/jsdem      z10 瓦片(约 150 m/px,本册全部统计用这一级)
    /tmp/jsdem9     z9 瓦片(约 300 m/px,备用)

为什么要单独写一个脚本:
    瓦片有 450 个,总约 21 MB,不放进仓库;但重算必须能一键复原。

用法:
    source .venv/bin/activate
    python 64-中国各省市/江苏/assets/fetch_dem.py
"""
import concurrent.futures
import math
import pathlib
import urllib.request

BASE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium"
# 江苏范围(留边):lon 116.0–122.4,lat 30.25–35.45
LON0, LON1, LAT0, LAT1 = 116.00, 122.40, 30.25, 35.45


def deg2num(lon, lat, z):
    n = 2.0 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.log(math.tan(math.radians(lat))
                        + 1.0 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def fetch(z, out_dir):
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    x0, y0 = deg2num(LON0, LAT1, z)
    x1, y1 = deg2num(LON1, LAT0, z)
    tx = list(range(int(x0), int(x1) + 1))
    ty = list(range(int(y0), int(y1) + 1))
    print(f"z{z}: {len(tx)} × {len(ty)} = {len(tx) * len(ty)} 个瓦片")

    def one(a):
        x, y = a
        p = out / f"{z}_{x}_{y}.png"
        if p.exists() and p.stat().st_size > 1000:
            return 0
        url = f"{BASE}/{z}/{x}/{y}.png"
        for _ in range(3):
            try:
                with urllib.request.urlopen(url, timeout=45) as r:
                    b = r.read()
                if len(b) > 1000:
                    p.write_bytes(b)
                    return 1
            except Exception:
                pass
        print("  fail", x, y)
        return 0

    tasks = [(x, y) for x in tx for y in ty]
    with concurrent.futures.ThreadPoolExecutor(12) as ex:
        n = sum(ex.map(one, tasks))
    print(f"  新增 {n},现有 {len(list(out.glob('*.png')))}")


if __name__ == "__main__":
    fetch(10, "/tmp/jsdem")
    fetch(9, "/tmp/jsdem9")
