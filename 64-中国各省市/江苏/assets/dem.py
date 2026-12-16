#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Terrarium/Marble 高程瓦片读取与采样。

瓦片格式：elevation = (R*256 + G + B/256) - 32768（米）

用法：
    from dem import DEM
    d = DEM(10, "/tmp/jsdem")
    d.at(118.8, 32.05)        # (海拔, 有效?)
"""
import math
import pathlib

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def deg2num(lon, lat, z):
    n = 2.0 ** z
    x = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(lat)
    y = (1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n
    return x, y


class DEM:
    """把若干 z 级瓦片拼成一张大图，按经纬度双线性采样。"""

    def __init__(self, z, tile_dir, z_hi=None, tile_dir_hi=None):
        self.z = z
        self.dir = pathlib.Path(tile_dir)
        self.z_hi = z_hi
        self.dir_hi = pathlib.Path(tile_dir_hi) if tile_dir_hi else None
        self._mosaic = None
        self._hi = {}

        xs, ys = [], []
        for p in self.dir.glob(f"{z}_*_*.png"):
            _, a, b = p.stem.split("_")
            xs.append(int(a))
            ys.append(int(b))
        if not xs:
            raise RuntimeError(f"没有瓦片：{self.dir}")
        self.x0, self.x1 = min(xs), max(xs)
        self.y0, self.y1 = min(ys), max(ys)
        self.nx = self.x1 - self.x0 + 1
        self.ny = self.y1 - self.y0 + 1

        arr = np.full((self.ny * 256, self.nx * 256), np.nan, dtype=np.float32)
        for p in self.dir.glob(f"{z}_*_*.png"):
            _, a, b = p.stem.split("_")
            a, b = int(a), int(b)
            if not (self.x0 <= a <= self.x1 and self.y0 <= b <= self.y1):
                continue
            try:
                im = Image.open(p).convert("RGB")
            except Exception:
                continue
            rgb = np.asarray(im).astype(np.float32)
            if rgb.shape[0] != 256 or rgb.shape[1] != 256:
                continue
            e = (rgb[..., 0] * 256.0 + rgb[..., 1] + rgb[..., 2] / 256.0) - 32768.0
            iy = (b - self.y0) * 256
            ix = (a - self.x0) * 256
            arr[iy:iy + 256, ix:ix + 256] = e
        self._mosaic = arr

    # ---------------------------------------------------------------- 采样
    def _px(self, z, lon, lat):
        x, y = deg2num(lon, lat, z)
        return x, y

    def at(self, lon, lat, z_hi=True):
        """返回 (海拔 m, 是否有效)。z_hi=True 时优先用高精度瓦片。"""
        if z_hi and self.z_hi and self.dir_hi is not None:
            v = self._hi_at(lon, lat)
            if v is not None:
                return v, True
        z = self.z
        x, y = deg2num(lon, lat, z)
        fx = (x - self.x0) * 256.0 - 0.5
        fy = (y - self.y0) * 256.0 - 0.5
        ix, iy = int(math.floor(fx)), int(math.floor(fy))
        if not (0 <= ix < self._mosaic.shape[1] - 1 and 0 <= iy < self._mosaic.shape[0] - 1):
            return np.nan, False
        tx, ty = fx - ix, fy - iy
        a = self._mosaic[iy, ix]
        b = self._mosaic[iy, ix + 1]
        c = self._mosaic[iy + 1, ix]
        d = self._mosaic[iy + 1, ix + 1]
        v = (a * (1 - tx) * (1 - ty) + b * tx * (1 - ty) + c * (1 - tx) * ty + d * tx * ty)
        if not np.isfinite(v):
            return np.nan, False
        return float(v), True

    def _hi_at(self, lon, lat):
        z = self.z_hi
        x, y = deg2num(lon, lat, z)
        tile = (int(x), int(y))
        if tile not in self._hi:
            p = self.dir_hi / f"{z}_{tile[0]}_{tile[1]}.png"
            if not p.exists():
                self._hi[tile] = None
            else:
                try:
                    im = Image.open(p).convert("RGB")
                    rgb = np.asarray(im).astype(np.float32)
                    if rgb.shape[0] != 256 or rgb.shape[1] != 256:
                        self._hi[tile] = None
                    else:
                        e = (rgb[..., 0] * 256.0 + rgb[..., 1] + rgb[..., 2] / 256.0) - 32768.0
                        self._hi[tile] = e
                except Exception:
                    self._hi[tile] = None
        arr = self._hi[tile]
        if arr is None:
            return None
        fx = (x - tile[0]) * 256.0 - 0.5
        fy = (y - tile[1]) * 256.0 - 0.5
        ix, iy = int(math.floor(fx)), int(math.floor(fy))
        ix = min(max(ix, 0), 254)
        iy = min(max(iy, 0), 254)
        tx, ty = fx - ix, fy - iy
        v = (arr[iy, ix] * (1 - tx) * (1 - ty) + arr[iy, ix + 1] * tx * (1 - ty)
             + arr[iy + 1, ix] * (1 - tx) * ty + arr[iy + 1, ix + 1] * tx * ty)
        if not np.isfinite(v):
            return None
        return float(v)

    # ---------------------------------------------------------------- 整幅输出
    def extent_grid(self):
        """返回 (arr, extent=[lon0,lon1,lat0,lat1]) —— 整幅镶嵌图，供 imshow 用。"""
        def num2deg(x, y):
            n = 2.0 ** self.z
            lon = x / n * 360.0 - 180.0
            lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
            return lon, lat
        lon_l, lat_t = num2deg(self.x0, self.y0)
        lon_r, lat_b = num2deg(self.x1 + 1, self.y1 + 1)
        arr = self._mosaic[::-1]          # 图上行 = 北大
        return arr, [lon_l, lon_r, lat_b, lat_t]

    # ---------------------------------------------------------------- 栅格化
    def raster(self, lon0, lon1, lat0, lat1, step=0.01):
        """在给定经纬度范围内按 step 度采样，返回 (lon, lat, elev) 网格。"""
        lons = np.arange(lon0, lon1 + 1e-9, step)
        lats = np.arange(lat0, lat1 + 1e-9, step)
        E = np.full((len(lats), len(lons)), np.nan, dtype=np.float32)
        for j, la in enumerate(lats):
            for i, lo in enumerate(lons):
                v, ok = self.at(lo, la)
                if ok:
                    E[j, i] = v
        return lons, lats, E
