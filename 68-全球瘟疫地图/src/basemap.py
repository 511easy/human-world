"""世界底图：Robinson 投影的地形底。

做法和 .geo/build_atlas.py 一样：先在等经纬网格上算好色彩场（海岸线、起伏、
沙漠、洋流），再按 Robinson 逐行重采样到成片尺寸。这样做的原因是
Robinson 没有闭式反算，逐行把屏幕 y 映射回纬度、再取等经纬图上的一行，
比"给每个多边形做投影"快得多，而且底图和矢量天然同源。

配色刻意压低：底图只是画布，真正要读的是上面的光点、人口条和文字。
所以陆地是灰绿到灰褐，海洋是深板岩蓝，海岸留一圈细冷光。

用法：
  python src/basemap.py 3840 2160
输出：
  out/base_<w>x<h>.png        底图
  out/base_<w>x<h>_cam.json   底图对应的相机（成片按它换算，保证像素对齐）
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import proj as PJ  # noqa: E402
import stage as ST  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAND = os.path.join(HERE, 'data/ne_110m_land.geojson')

W_OUT, H_OUT = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (3840, 2160)
SS = 2.2                       # 等经纬场相对输出宽度的超采样倍数


def noise(shape, cells, seed):
    """可平铺的平滑噪声：小网格上取随机数，放大 + 模糊。"""
    r = np.random.default_rng(seed)
    small = r.random((cells, cells * 2)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8)).resize((shape[1], shape[0]), Image.BICUBIC)
    im = im.filter(ImageFilter.GaussianBlur(shape[1] / (cells * 6.0)))
    a = np.asarray(im, np.float32)
    a -= a.min()
    return a / max(a.max(), 1e-6)


def mix(c0, c1, t):
    t = np.asarray(t, np.float32)[..., None]
    return np.array(c0, np.float32) * (1 - t) + np.array(c1, np.float32) * t


# ============================================================ 等经纬场
TW, TH = int(W_OUT * SS), int(W_OUT * SS / 2)
print(f'equirect field {TW}x{TH}')

gj = PJ.load(LAND)
rings = []
for feat in gj['features']:
    for ring, hole in PJ.rings_of(feat['geometry']):
        if not hole and len(ring) > 3:
            rings.append(ring)

mask = Image.new('L', (TW, TH), 0)
md = ImageDraw.Draw(mask)
for r in rings:
    px = (r[:, 0] + 180.0) / 360.0 * TW
    py = (90.0 - r[:, 1]) / 180.0 * TH
    md.polygon(list(zip(px.tolist(), py.tolist())), fill=255)

land = np.asarray(mask.filter(ImageFilter.GaussianBlur(max(1.0, TW / 2400))), np.float32) / 255.0
land_soft = np.asarray(mask.filter(ImageFilter.GaussianBlur(max(2.0, TW / 700))), np.float32) / 255.0
land_wide = np.asarray(mask.filter(ImageFilter.GaussianBlur(max(6.0, TW / 190))), np.float32) / 255.0

yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
lon = xx / TW * 360.0 - 180.0
lat = 90.0 - yy / TH * 180.0
absLat = np.abs(lat)

# ---- 起伏：多尺度噪声 + 主要山带
relief = np.zeros((TH, TW), np.float32)
for cells, amp in [(5, 0.30), (11, 0.26), (23, 0.20), (46, 0.14), (92, 0.07), (184, 0.03)]:
    relief += noise((TH, TW), cells, cells * 37 + 11) * amp
relief = np.clip((relief - 0.36) * 1.9 + 0.42, 0.02, 1.25)

BELTS = [
    (-72, 8, -70, -40, 1.00), (-110, 50, -106, 26, 0.95),
    (74, 36, 96, 30, 0.95), (44, 39, 62, 33, 0.60),
    (8, 46, 24, 47, 0.50), (37, 12, 40, -6, 0.50),
    (135, 36, 142, 35, 0.35), (86, 28, 95, 28, 0.70),
    (-46, -18, -43, -27, 0.30), (168, -45, 172, -44, 0.25),
]
mount = np.zeros((TH, TW), np.float32)
for lon0, lat0, lon1, lat1, wgt in BELTS:
    k = (lat1 - lat0) / (lon1 - lon0) if abs(lon1 - lon0) > 1e-6 else 0.0
    d = np.abs((lat - lat0) - k * (lon - lon0)) / math.sqrt(1 + k * k)
    inside = (lon >= min(lon0, lon1)) & (lon <= max(lon0, lon1))
    mount += np.exp(-(d / 5.5) ** 2) * inside * wgt
mount = np.asarray(Image.fromarray((np.clip(mount, 0, 1) * 255).astype(np.uint8))
                   .filter(ImageFilter.GaussianBlur(max(3, TW // 400))), np.float32) / 255.0
relief = np.clip(relief + mount * 0.80, 0.02, 1.35)

ice = np.clip((absLat - 62.0) / 14.0, 0, 1) ** 1.2
jungle = np.clip(1.0 - abs(absLat - 4.0) / 24.0, 0, 1)
desert = np.exp(-((absLat - 24.0) / 8.0) ** 2).astype(np.float32)
desert += 0.95 * np.exp(-((lon - 45.0) / 16.0) ** 2) * np.exp(-((lat - 24.0) / 9.0) ** 2)
desert += 0.80 * np.exp(-((lon - 133.0) / 14.0) ** 2) * np.exp(-((lat + 25.0) / 9.0) ** 2)
desert += 0.50 * np.exp(-((lon - 78.0) / 13.0) ** 2) * np.exp(-((lat + 24.0) / 10.0) ** 2)
desert = np.clip(desert, 0, 1)

# ---- 陆色：灰绿的低地 -> 灰褐的高地 -> 冷白冰盖
lc = mix((46, 58, 54), (104, 112, 98), np.clip(relief, 0, 1) * 0.95)
lc = mix(lc, (36, 48, 44), jungle * 0.55)
lc = mix(lc, (150, 136, 106), desert * 0.55)
lc = mix(lc, (216, 226, 234), ice * 0.92)
# 一点冷调偏置，让陆地不要抢暖色文字
lc = lc * np.array([0.97, 1.00, 1.02], np.float32)

gy, gx = np.gradient(relief * 14.0)
shade = np.clip(1.0 + (-gx * 0.45 - gy * 0.38), 0.55, 1.5)
lc = lc * shade[..., None]

# ---- 海色：深板岩，赤道略亮，两极高纬压暗
oc = mix((9, 16, 26), (18, 38, 54), np.clip(1 - absLat / 70.0, 0, 1) ** 1.1)
# 洋流一样的宽条纹
cur = noise((TH, TW), 6, 99) * noise((TH, TW), 13, 707)[::-1, :]
cur = np.asarray(Image.fromarray((cur * 255).astype(np.uint8))
                 .filter(ImageFilter.GaussianBlur(max(4, TW // 120))), np.float32) / 255.0
cur = np.clip((cur - 0.34) * 1.7, 0, 1) * 0.55
oc = oc * (1 - cur[..., None] * 0.42) + np.array((52, 98, 126), np.float32) * cur[..., None] * 0.42

# 大陆架：陆缘一圈稍亮的浅水
shelf = np.clip(land_soft * 2.2, 0, 1) * (1 - land_soft)
oc = oc + shelf[..., None] * np.array((18, 70, 92), np.float32)

rgb = oc * (1 - land_soft[..., None]) + lc * land_soft[..., None]

# 海岸细冷光
halo = np.clip((land_soft - land_wide) * 3.2, 0, 1)
rgb = rgb + halo[..., None] * np.array((96, 170, 196), np.float32) * 0.55

# 极区压暗，画面重心留给中低纬
polar = np.clip((absLat - 58.0) / 32.0, 0, 1)[..., None]
rgb = rgb * (1 - polar * 0.45)

eq_img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), 'RGB')
eq_arr = np.asarray(eq_img)

# ============================================================ 重采样到 Robinson
cam = ST.camera_for(DT.load()['events'], W_OUT, H_OUT)
print('camera', cam.dumps())

xs = (np.arange(W_OUT) + 0.5 - W_OUT / 2.0) / cam.scale + cam.wx
canvas = np.zeros((H_OUT, W_OUT, 3), np.uint8)
LAND_ARR = np.zeros((H_OUT, W_OUT), bool)

for j in range(H_OUT):
    yv = (j + 0.5 - H_OUT / 2.0) / cam.scale + cam.wy
    v = -yv / (PJ.ASPECT * PJ.S)                    # +1=北极, -1=南极
    if abs(v) > 1.0:
        # 窗口之外（被裁掉的极区）：直接给深海底色，不要拿 np.interp 的
        # 边界值去糊 —— 那会把最后一行像素拉成整条横带
        canvas[j] = (14, 24, 36)
        continue
    a = np.interp(abs(v), PJ.ROB_Y, PJ._LATS)        # 该行的纬度绝对值
    xf = np.interp(a, PJ._LATS, PJ.ROB_X)
    lo = xs / (xf * PJ.S) * 180.0
    ok = np.abs(lo) <= 180.0
    lo = np.clip(lo, -180, 180)
    la = a if v > 0 else -a
    sx = np.clip(((lo + 180.0) / 360.0 * TW).astype(np.int32), 0, TW - 1)
    sy = np.clip(((90.0 - la) / 180.0 * TH).astype(np.int32), 0, TH - 1)
    row = eq_arr[sy, sx]
    row[~ok] = (14, 24, 36)                          # 窗口左右之外（已裁掉的海域）
    canvas[j] = row
    LAND_ARR[j] = (land_soft[sy, sx] > 0.5) & ok

img = Image.fromarray(canvas, 'RGB')

# 四周压暗，让图浮在暗底上（文字区也更容易压住）
vya = np.abs((np.arange(H_OUT) + 0.5) / H_OUT - 0.5) * 2
xa = np.abs((np.arange(W_OUT) + 0.5) / W_OUT - 0.5) * 2
vig = np.clip(1.06 - (vya ** 6)[:, None] * 0.55 - (xa ** 8)[None, :] * 0.35, 0.2, 1.05)
arr = np.asarray(img, np.float32) * vig[..., None]

# 压陆地亮度：这张底图原本是给"半透明色块"当画布的，陆地平均亮度 0.69，
# 而鼠疫红点只有 0.46 —— 光点会被背景吞掉（verify.py 里"光点压得住背景"
# 这项会直接报 FAIL）。所以对**亮部**做一次 gamma 压缩，暗部保持不动：
#   亮部（陆地）压到约 0.45 × 原值，暗部（海洋）几乎不变，对比反而更强。
lum = arr @ np.array([0.299, 0.587, 0.114], np.float32)
# 以 0.45 为分界：越亮压得越多
k = np.clip(lum / 255.0, 0, 1)
compress = np.where(k > 0.30, 0.30 + (k - 0.30) * 0.52, k)
scale = np.where(k > 1e-6, compress / np.maximum(k, 1e-6), 1.0)
arr = arr * scale[..., None]

img = Image.fromarray(arr.clip(0, 255).astype(np.uint8), 'RGB')

os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
base = os.path.join(HERE, f'out/base_{W_OUT}x{H_OUT}.png')
img.save(base, optimize=True)
with open(base.replace('.png', '_cam.json'), 'w', encoding='utf-8') as fh:
    json.dump(cam.dumps(), fh, indent=1)

# 陆地掩膜给排字用（标签不出海）
np.save(base.replace('.png', '_land.npy'), LAND_ARR)
print('saved', base, img.size)
