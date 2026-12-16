"""用 Natural Earth I 专业地形栅格生成底图。

## 为什么换掉自己渲的地形

前面花了很长时间手调山体阴影（多尺度权重、垂直夸张、雪线、色阶），结果一直在
"糊 → 发毛 → 一片白 → 发灰"之间来回摆。这不该手调：阴影和配色是地形制图里
最费功夫的部分，Natural Earth 这类现成栅格已经由制图师调好了，山体阴影、雪线、
植被、水系一次到位。

## 但**不能**直接把全球图贴上去

疆域矢量走的是 Albers 等积圆锥投影（`proj.py`），并绑定了一组具体的相机参数
（`Camera`）。拿一张经纬度矩形的地图当背景，色块会整体偏移、变形 —— 而"版图涨缩"
正是这部片子唯一要传达的信息，错位就废了。

所以这里做的是**重投影**：逐像素把屏幕坐标反算成经纬度，再去 NE1 上取样。这样
底图与矢量走完全同一套投影和相机，天然对齐。

## NE1 的分辨率够不够

NE1_HR 是 21600×10800，赤道上 1 px ≈ 1.85 km。我们的画面在 4K 上约 1 px ≈ 2.87 km，
7680 底图约 1.44 km —— **画面上每个像素都能落在 NE1 的不同像素上**，不存在放大糊。
（画面经度跨度 153° × 21600/360 = 9180 px，而我们最多需要 7680，还有余量。）

## 输出

和旧版完全相同的文件契约，这样 `render.py` 不用改：
    base_<W>x<H>.png / _cam.npy / _shade.png
"""
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from proj import (INSET_BBOX, MAIN_BBOX, Camera, _bbox_aspect, safe_rect,
                  unproject)  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NE1 = os.path.join(HERE, 'data/raw/NE1_HR_LC_SR_W_DR.tif')

# NE1_HR 是 21600×10800 = 2.33 亿像素，超过 PIL 默认的 1.79 亿"解压炸弹"阈值。
# 这是本地可信文件，不是用户上传，放宽限制是安全的。
Image.MAX_IMAGE_PIXELS = None


def load_ne1(path=NE1, max_w=21600):
    """读 NE1 栅格，返回 (RGB float32 [H,W,3], lon0, lon1, lat0, lat1)。

    NE1 是全球 -180..180 / -90..90 的等经纬度栅格，所以坐标映射是线性的。
    整张 21600×10800×3 的 float32 是 2.8 GB，太大；这里降到 uint8 存并在采样时
    再归一化，峰值内存约 700 MB。
    """
    im = Image.open(path)
    print(f'  NE1 {im.size} {im.mode}', flush=True)
    if im.size[0] > max_w:
        h = int(round(im.size[1] * max_w / im.size[0]))
        im = im.resize((max_w, h), Image.LANCZOS)
    a = np.asarray(im.convert('RGB'), np.uint8)
    return a, -180.0, 180.0, -90.0, 90.0


def sample_ne1(a, lon, lat):
    """在 NE1 上双线性取样。lon/lat 可以是任意形状数组。"""
    h, w = a.shape[:2]
    x = (np.asarray(lon, np.float64) + 180.0) / 360.0 * (w - 1)
    y = (90.0 - np.asarray(lat, np.float64)) / 180.0 * (h - 1)
    x = np.clip(x, 0, w - 2)
    y = np.clip(y, 0, h - 2)
    x0 = x.astype(np.int32)
    y0 = y.astype(np.int32)
    fx = (x - x0).astype(np.float32)[..., None]
    fy = (y - y0).astype(np.float32)[..., None]
    p00 = a[y0, x0].astype(np.float32)
    p01 = a[y0, x0 + 1].astype(np.float32)
    p10 = a[y0 + 1, x0].astype(np.float32)
    p11 = a[y0 + 1, x0 + 1].astype(np.float32)
    return ((p00 * (1 - fx) + p01 * fx) * (1 - fy) +
            (p10 * (1 - fx) + p11 * fx) * fy) / 255.0


def render(cam, W, H, out, band=512):
    a, lon0, lon1, lat0, lat1 = load_ne1()
    print(f'  栅格 {a.shape}, 覆盖 lon {lon0}..{lon1} lat {lat0}..{lat1}', flush=True)

    rgb = np.zeros((H, W, 3), np.float32)
    for y0 in range(0, H, band):
        y1 = min(y0 + band, H)
        ys = np.arange(y0, y1, dtype=np.float32) + 0.5
        xs = np.arange(0, W, dtype=np.float32) + 0.5
        gx, gy = np.meshgrid(xs, ys)
        wx, wy = cam.to_world(gx, gy)
        lon, lat = unproject(wx, wy)
        rgb[y0:y1] = sample_ne1(a, lon, lat)
        del gx, gy, wx, wy, lon, lat
        if (y0 // band) % 4 == 0:
            print(f'    {y1}/{H}', flush=True)

    img = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), 'RGB')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out)

    # _shade.png：给疆域色块乘的地形起伏。NE1 已把山体阴影烘进 RGB，
    # 用亮度的高通（减去大尺度均值）近似出"起伏图"，只保留方向性的明暗。
    lum = rgb.mean(axis=2)
    lo = coarse_mean(lum, 48)
    sh = lum - lo
    s = float(np.percentile(np.abs(sh), 97)) or 1e-6
    sh = np.clip(0.5 + 1.7 * np.tanh(sh / (s * 1.4)) * 0.5, 0, 1)
    Image.fromarray((sh * 255).astype(np.uint8), 'L').save(
        out.replace('.png', '_shade.png'))

    np.save(out.replace('.png', '_cam.npy'),
            np.array([cam.wx, cam.wy, cam.scale, cam.w, cam.h], np.float64))
    print(f'wrote {out} {img.size}', flush=True)
    return out


def coarse_mean(a, k):
    """大尺度均值，用整数倍块均值再放大回来，充当低频分量。"""
    h, w = a.shape
    kh, kw = max(1, k), max(1, k)
    ph, pw = (-h) % kh, (-w) % kw
    ap = np.pad(a, ((0, ph), (0, pw)), mode='edge')
    m = ap.reshape(ap.shape[0] // kh, kh, ap.shape[1] // kw, kw).mean(axis=(1, 3))
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize(
        (w, h), Image.BILINEAR), np.float32) / 255.0


def build(W=5120, H=2880, out=None):
    lon0, lat0, lon1, lat1 = MAIN_BBOX
    cam = Camera(0, 0, 1.0, W, H).fit_geo_to_rect(
        lon0, lat0, lon1, lat1, safe_rect(W, H))
    out = out or os.path.join(HERE, f'out/base_{W}x{H}.png')
    return render(cam, W, H, out)


def build_inset(IH=1600, out=None):
    lon0, lat0, lon1, lat1 = INSET_BBOX
    IW = int(round(IH * _bbox_aspect(INSET_BBOX)))
    cam = Camera(0, 0, 1.0, IW, IH).fit_geo_to_rect(
        lon0, lat0, lon1, lat1, (0, 0, IW, IH))
    out = out or os.path.join(HERE, f'out/inset_{IW}x{IH}.png')
    return render(cam, IW, IH, out)


if __name__ == '__main__':
    W = int(sys.argv[1]) if len(sys.argv) > 1 else 5120
    H = int(sys.argv[2]) if len(sys.argv) > 2 else 2880
    build(W, H)
    build_inset(1600)
