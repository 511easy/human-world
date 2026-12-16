"""地形底图 = Natural Earth I 专业栅格，重投影到**目标分辨率**，一次采样到位。

## 为什么是这个结构

相机全片固定（`render._plan_cameras()`），所以底图不需要"超大尺寸留余量再缩"。
那种做法的唯一作用是支持推近镜头，而这部片子没有推镜头 —— 却因此多了一次重采样，
每一次重采样都在软化画面。这里改成：**每个目标尺寸独立渲一张，源数据直接抽到
目标像素格上，中间不落任何东西。**

## 数据

NE1_HR_LC_SR_W_DR（Natural Earth I，带山体阴影 / 水系 / 排水线），21600×10800。
用它而不是自己从 DEM 渲地形，是因为山体阴影、雪线、植被色、水系这些是地形制图里
最费功夫的部分，专业栅格已经调好了；自己调的结果是"糊 → 发毛 → 一片白 → 发灰"
来回摆，海岸还压出一条可见的痕（实测海岸梯度 p50=39，专业栅格只有 21）。

## 三个必须守住的技术点

1. **按目标分辨率选 mip。** NE1 赤道 1px ≈ 1.86 km。输出 1920 宽时 1px ≈ 5.7 km，
   源比输出细 3.8 倍，直接双线性抽会有混叠（细碎山脊变成噪点）；输出 3840 时
   只细 1.9 倍，用原图就够。所以按倍率挑 mip 级别，让源与输出接近 1:1。

2. **不跨日界线。** 画面东端算到 181.0°E，越过 180。NE1 到 180° 就结束，越界后
   采样会取到 -180° 那侧（白令海），在画面右缘接出一块完全无关的地形。这里把经度
   **钳在 179.99**：值在 180° 连续，越界那 1° 只是把末尾一列延展一下。那片是开阔
   深海，视觉上就是一片均匀深色，不会出现接缝。1° 换 25 像素，但值连续就看不见边。

3. **不在管线里做掩膜。** 海和陆是同一张栅格里的连续像素，没有任何"判断这里是不是
   海"的步骤 —— 也就不会出现阈值线来回跳造成的阶梯色块。
"""
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from proj import (INSET_BBOX, MAIN_BBOX, Camera, _bbox_aspect, safe_rect,
                  unproject)  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NE1 = os.path.join(HERE, 'data/raw/NE1_HR_LC_SR_W_DR.tif')

# NE1_HR 是 2.33 亿像素，超过 PIL 默认的解压炸弹阈值（1.79 亿）。
# 这是本仓库内的可信文件，放宽限制。
Image.MAX_IMAGE_PIXELS = None

_LEVELS = {}          # level -> (np.uint8 [H,W,3])
_SRC_W = 21600        # NE1 原始宽度
LON_MAX = 179.99      # 不跨日界线


def _load_level(level):
    """取出第 level 级 mip 的数组，按需构建。

    level 0 = 21600×10800 原图；每 +1 宽高各减半（BOX 均值，等于面积平均）。
    只构建到实际用到的级别：4K 用 level 0，1920 用 level 1，两者都不会白占内存。
    """
    if level in _LEVELS:
        return _LEVELS[level]
    if level > 0:
        parent = _load_level(level - 1)
        im = Image.fromarray(parent).resize(
            (max(parent.shape[1] // 2, 1), max(parent.shape[0] // 2, 1)), Image.BOX)
        _LEVELS[level] = np.asarray(im, np.uint8)
    else:
        im = Image.open(NE1).convert('RGB')
        if im.size[0] != _SRC_W:
            im = im.resize((_SRC_W, im.size[1] * _SRC_W // im.size[0]), Image.LANCZOS)
        _LEVELS[0] = np.asarray(im, np.uint8)
    return _LEVELS[level]


def pick_level(cam):
    """选 mip：让源像素尺度与输出像素尺度尽量接近 1:1。

    `r` 是"源比输出细多少倍"。取 floor(log2 r)：r=1.9 用原图（剩余 1.9 倍交给
    双线性的 4 个采样点去平均），r=3.8 用 level 1（降到 1.9 倍，同理）。
    一直用原图会在低分辨率下混叠，降到过粗的级别又会糊 —— 这个折中两头都不亏。
    """
    km_out = 6.0 / cam.scale                 # 输出 1px 的公里数
    km_src = (111.32 / (_SRC_W / 360.0)) * math.cos(math.radians(cam.lat))
    r = max(km_src / km_out, 1.0)
    return max(0, min(int(math.floor(math.log2(r))), 4))


def _sample(arr, lon, lat):
    """在等经纬度栅格上双线性取样，返回 [0,1] 的 RGB。

    NE1 覆盖 -180..180 / -90..90，坐标映射是线性的。
    """
    h, w = arr.shape[:2]
    x = (np.clip(np.asarray(lon, np.float64), -180.0, LON_MAX) + 180.0) / 360.0 * (w - 1)
    y = (90.0 - np.asarray(lat, np.float64)) / 180.0 * (h - 1)
    x = np.clip(x, 0, w - 2)
    y = np.clip(y, 0, h - 2)
    x0 = x.astype(np.int32)
    y0 = y.astype(np.int32)
    fx = (x - x0).astype(np.float32)[..., None]
    fy = (y - y0).astype(np.float32)[..., None]
    p00 = arr[y0, x0].astype(np.float32)
    p01 = arr[y0, x0 + 1].astype(np.float32)
    p10 = arr[y0 + 1, x0].astype(np.float32)
    p11 = arr[y0 + 1, x0 + 1].astype(np.float32)
    return ((p00 * (1 - fx) + p01 * fx) * (1 - fy) +
            (p10 * (1 - fx) + p11 * fx) * fy) / 255.0


def _shade(rgb_u8, block=40):
    """从栅格的亮度里提取"起伏图"，给疆域色块用。

    NE1 已经把山体阴影烘进 RGB，所以亮度的高通就直接是起伏：减去大尺度均值，
    剩下的就是山脊/沟谷的明暗。`render.py` 把它乘到半透明填充上，色块才有立体感。

    为什么是 block=40 而不是更小：这个低频尺度决定"什么算起伏"。取太小会把细碎纹理
    也当成山；取 40（4K 下约 115 km）刚好对应山脉与盆地的尺度。
    """
    g = np.asarray(Image.fromarray(rgb_u8).convert('L'), np.float32) / 255.0
    h, w = g.shape
    small = Image.fromarray((g * 255).astype(np.uint8)).resize(
        (max(w // block, 1), max(h // block, 1)), Image.BOX)
    low = np.asarray(small.resize((w, h), Image.BILINEAR), np.float32) / 255.0
    d = g - low
    s = float(np.percentile(np.abs(d), 96)) or 1e-6
    return np.clip(0.5 + 0.5 * np.tanh(d / s), 0.0, 1.0)


def render(cam, W, H, out, band=512):
    lvl = pick_level(cam)
    t0 = time.time()
    arr = _load_level(lvl)
    print(f'  {W}x{H}  mip{lvl} ({arr.shape[1]}x{arr.shape[0]})  '
          f'{6.0/cam.scale:.2f} km/px', flush=True)

    rgb = np.empty((H, W, 3), np.float32)
    for y0 in range(0, H, band):
        y1 = min(y0 + band, H)
        ys = np.arange(y0, y1, dtype=np.float32) + 0.5
        xs = np.arange(0, W, dtype=np.float32) + 0.5
        gx, gy = np.meshgrid(xs, ys)
        wx, wy = cam.to_world(gx, gy)
        lon, lat = unproject(wx, wy)
        rgb[y0:y1] = _sample(arr, lon, lat)
        del gx, gy, wx, wy, lon, lat

    u8 = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    Image.fromarray(u8, 'RGB').save(out)

    sh = _shade(u8)
    Image.fromarray((sh * 255).astype(np.uint8), 'L').save(
        out.replace('.png', '_shade.png'))

    np.save(out.replace('.png', '_cam.npy'),
            np.array([cam.wx, cam.wy, cam.scale, cam.w, cam.h], np.float64))
    print(f'  wrote {os.path.basename(out)} {W}x{H}  {time.time()-t0:.1f}s', flush=True)
    return out


def build(W=5120, H=2880, out=None):
    """主图底图：把 MAIN_BBOX 装进版式安全区。相机与 render.py 完全同源。"""
    lon0, lat0, lon1, lat1 = MAIN_BBOX
    cam = Camera(0, 0, 1.0, W, H).fit_geo_to_rect(
        lon0, lat0, lon1, lat1, safe_rect(W, H))
    out = out or os.path.join(HERE, f'out/base_{W}x{H}.png')
    return render(cam, W, H, out)


def build_inset(IH=1600, out=None):
    """南海诸岛附图底图。宽度由数据宽高比推出，不写死（写死会拉伸或裁切）。"""
    lon0, lat0, lon1, lat1 = INSET_BBOX
    IW = int(round(IH * _bbox_aspect(INSET_BBOX)))
    cam = Camera(0, 0, 1.0, IW, IH).fit_geo_to_rect(
        lon0, lat0, lon1, lat1, (0, 0, IW, IH))
    out = out or os.path.join(HERE, f'out/inset_{IW}x{IH}.png')
    return render(cam, IW, IH, out)


if __name__ == '__main__':
    sizes = [(5120, 2880)]
    if len(sys.argv) > 2:
        sizes = [(int(sys.argv[1]), int(sys.argv[2]))]
    for W, H in sizes:
        build(W, H)
    build_inset(1600)
