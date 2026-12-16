"""用《West and East》那张图做底图。

三件事必须同时成立，否则光点会飞出大陆：

1. **那张图的投影公式和我们的不一样。** 它是 `.geo/build_atlas.py` 的输出
   （2400×1350 缩到 1672×941），其中
       atlas_x = W/2 · (1 + u),  u = xi(lat) · lon / 180
       atlas_y = H/2 · (1 − v),  v = yi(lat) · sign(lat)
   而我们的 proj 里 y 还乘了 ASPECT。也就是说那张图是**纵向拉伸过 11%** 的：
   横向 0.836 px/世界px，纵向 0.928 px/世界px。所以不能直接贴上去 ——
   必须逐像素反查、重采样到我们的均匀投影。

2. **它比我们原来的底图"吵"。** 图上已经有 The West/The East 两个大标题、
   十几个地名、十一座建筑图标、罗盘、云、右上角太阳光。这些东西和我们的
   光点、地名、HUD 抢注意力。所以做三重压处理：压暗、降饱和、加暗角 ——
   让它退成"画布"，而光点仍是画面里最亮的东西。

3. **分辨率不够。** 1672 宽的图要放到 3840 的底图，2.3 倍上采样。所以
   Lanczos 之后补一次 unsharp，并且**不去放大细节**（宁可略软，不能出现
   上采样振铃）。

用法：
  python src/basemap_atlas.py 3840 2160
输出：
  out/base_3840x2160.png        底图（我们的均匀 Robinson）
  out/base_3840x2160_cam.json   相机（全世界按宽度铺满）
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import proj as PJ  # noqa: E402
import stage as ST  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ATLAS = os.path.join(HERE, '../media/West and East_ A Civilizational Atlas.png')

W_OUT, H_OUT = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (3840, 2160)

# 这三档是"让图退成画布"的全部参数。改大了图就糊、改小了光点压不住它。
# 整体亮度。这个值不是"看着办"——它由光点对比度反解出来。
# 实测原图在君士坦丁堡一带的陆地亮度是 0.475，而鼠疫红点的亮度只有 0.461：
# 光点比背景**还暗**（Δ −0.014），等于消失。要让每个光点都至少亮出 Δ0.10，
# 背景在那一带就得压到 0.36 以下。0.495 是同时满足"图还看得清"与"点看得见"
# 的那个值（压到 0.26 能让对比更强，但图就成了灰底，违背了换这张图的初衷）。
DARKEN = 0.495
DESAT = 0.60         # 饱和度（1 = 原样）
VIGNETTE = 0.42      # 四角压暗量


def atlas_px(lon, lat, aw, ah):
    """经纬度 -> 原图像素（复刻 build_atlas.py 的公式，含那次纵向拉伸）。"""
    a = np.clip(np.abs(lat), 0.0, 90.0)
    xi = np.interp(a, PJ._LATS, PJ.ROB_X)
    yi = np.interp(a, PJ._LATS, PJ.ROB_Y)
    u = xi * lon / 180.0
    v = yi * np.where(lat >= 0, 1.0, -1.0)
    return aw * 0.5 * (1 + u), ah * 0.5 * (1 - v)


def main():
    src = Image.open(ATLAS).convert('RGB')
    aw, ah = src.size
    print(f'原图 {aw}×{ah}（宽高比 {aw / ah:.4f}）')
    a = np.asarray(src, np.float32)
    ah_i, aw_i = a.shape[:2]

    # **不抹图上的字**。那两行 "The West / The East" 是这幅画的一部分 ——
    # 它标的是"西/东"这个分界本身，删掉反而让中间那道金色分界失去解释。
    # 之前试过扩散填充与镜像借纹理，前者把海面填得比海还光滑（梯度 9.9 vs 18.1），
    # 后者找不到足够宽的干净海面供体（框宽 600 px 超出图幅）—— 都是在解决一个
    # 不该解决的问题。真正的冲突只有一处：它和我们左上角的片名重复，而它在
    # 画面正中、片名在角落，两者并不抢位置。
    # 要做的只是把它压暗，让光点仍是画面里最亮的东西。
    ah_i, aw_i = a.shape[:2]

    # **必须沿用影片原来的事件取景相机**。这张原图覆盖全世界，所以任何窗口都能
    # 从它采样；但如果为了"铺满世界"而换相机，之前那套"光点连脉冲环都落在
    # 安全带内"的构造就白做了 —— 伦敦与莫斯科会重新压到上暗带上。
    events = DT.load()['events']
    cam = ST.camera_for(events, W_OUT, H_OUT)
    print('camera', cam.dumps())

    out = np.zeros((H_OUT, W_OUT, 3), np.float32)
    xs = np.arange(W_OUT, dtype=np.float64)
    for j in range(H_OUT):
        # 屏幕 -> 世界像素
        wx, wy = cam.to_world(xs, np.full(W_OUT, j + 0.5))
        # 世界像素 -> 经纬度（用我们自己的投影反算，保证与 stage 一致）
        lon, lat = PJ.unproject(wx, wy)

        # 经纬度 -> 原图像素（那张图的公式）
        ax, ay = atlas_px(lon, lat, aw, ah)
        ax = np.clip(ax.astype(np.float32), 0, aw_i - 1.001)
        ayf = np.clip(ay.astype(np.float32), 0, ah_i - 1.001)
        x0 = ax.astype(np.int32)
        y0 = ayf.astype(np.int32)
        fx = (ax - x0)[:, None]
        fy = (ayf - y0)[:, None]
        x1 = np.minimum(x0 + 1, aw_i - 1)
        y1 = np.minimum(y0 + 1, ah_i - 1)
        top = a[y0, x0] * (1 - fx) + a[y0, x1] * fx
        bot = a[y1, x0] * (1 - fx) + a[y1, x1] * fx
        out[j] = top * (1 - fy) + bot * fy

    # 窗口之外（那张图没覆盖到的海域）—— 原图本身就是全世界，不会出现；
    # 但为了防御，边缘像素做一下夹取之后的暗化
    img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGB')
    img = img.filter(ImageFilter.UnsharpMask(radius=1.4, percent=55, threshold=2))

    arr = np.asarray(img, np.float32) / 255.0
    # ---- 让图退成画布：压暗 + 降饱和 + 暗角
    lum = arr @ np.array([0.299, 0.587, 0.114], np.float32)
    arr = lum[..., None] + (arr - lum[..., None]) * DESAT
    arr = arr * DARKEN

    yy = np.abs((np.arange(H_OUT) + 0.5) / H_OUT - 0.5) * 2
    xx = np.abs((np.arange(W_OUT) + 0.5) / W_OUT - 0.5) * 2
    vig = 1.0 - VIGNETTE * (np.clip((xx[None, :] ** 2 * 0.75 + yy[:, None] ** 2 * 0.95), 0, 1) ** 1.35)
    arr = arr * vig[..., None]

    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), 'RGB')
    out_path = os.path.join(HERE, f'out/base_{W_OUT}x{H_OUT}.png')
    img.save(out_path, optimize=True)
    with open(out_path.replace('.png', '_cam.json'), 'w', encoding='utf-8') as fh:
        json.dump(cam.dumps(), fh, indent=1)

    # 陆地掩膜（给 verify 用）：用我们自己的投影算，和底图同源
    land = np.zeros((H_OUT, W_OUT), bool)
    m = Image.new('L', (W_OUT, H_OUT), 0)
    from PIL import ImageDraw
    d2 = ImageDraw.Draw(m)
    for f in PJ.load(os.path.join(HERE, 'data/ne_110m_land.geojson'))['features']:
        for ring, hole in PJ.rings_of(f['geometry']):
            if hole or len(ring) < 3:
                continue
            x, y = PJ.project(ring[:, 0], ring[:, 1])
            sx, sy = cam.to_screen(x, y)
            d2.polygon(list(zip(sx.tolist(), sy.tolist())), fill=255)
    land = np.asarray(m) > 127
    np.save(out_path.replace('.png', '_land.npy'), land)

    print('wrote', out_path)

    # ---- 自检：事件点必须落在陆地上
    bad = []
    for e in DT.load()['events']:
        x, y = cam.pt(e['lon'], e['lat'])
        xi_, yi_ = int(round(x)), int(round(y))
        win = land[max(0, yi_ - 6):yi_ + 7, max(0, xi_ - 6):xi_ + 7]
        if not win.any():
            bad.append((e['id'], e['place'], round(x), round(y)))
    print(f'事件落在陆地：{"OK" if not bad else bad}')

    # 事件点必须在安全带内
    top, bot = H_OUT * ST.BAND_TOP, H_OUT * (1 - ST.BAND_BOT)
    k = W_OUT / 1920.0
    out_of_band = []
    for e in DT.load()['events']:
        x, y = cam.pt(e['lon'], e['lat'])
        r = ST.extent_1080(e) * k
        if y - r < top or y + r > bot:
            out_of_band.append((e['id'], round(y - r), round(y + r)))
    print(f'事件在安全带内：{"OK" if not out_of_band else out_of_band}')


if __name__ == '__main__':
    main()
