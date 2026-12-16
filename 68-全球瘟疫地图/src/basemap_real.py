"""68 的底图（第三版）：真实地形 + 国界 + 经纬网 + 地名。

前两版都不合格，原因不同：

  · 第一版（`basemap.py`）：程序生成的噪声地形。海岸线是对的，但**陆地上是
    一团灰绿**，没有山、没有沙漠、没有河 —— 观众无法判断"这里是哪一块大陆"。
  · 第二版（`basemap_atlas.py`）：把一张插画重采样。但插画本身不遵循精确投影，
    实测纽约、悉尼、里约都落在海里，台湾海峡显示成陆地 —— 经纬度是错的。

这一版用**真实数据**：

    地形底图   Natural Earth I (NE1_HR_LC_SR_W_DR) 21600×10800 等经纬
               —— 有山脊、沙漠、雨林、冰盖，大陆一眼可辨
    国界       Natural Earth 110m admin-0 countries，177 国
    经纬网     每 30° 一条，让观众能定位
    地名       22 个（大洲 + 与影片事件相关的国家/区域）

投影仍然用本项目的 Robinson，且**必须沿用事件取景相机** —— 否则光点会偏离大陆。

输出与第一版同名（`out/base_3840x2160.png` + `_cam.json` + `_land.npy`），
所以 render / verify / poster 都不用改。

用法：
    python src/basemap_real.py 3840 2160
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import proj as PJ  # noqa: E402
import stage as ST  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NE1 = os.path.join(HERE, '../65-历代疆域演变/data/raw/NE1_HR_LC_SR_W_DR.tif')
COUNTRIES = os.path.join(HERE, 'data/ne_110m_countries.geojson')
LAND = os.path.join(HERE, 'data/ne_110m_land.geojson')

W_OUT, H_OUT = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (3840, 2160)

# 让真实地形退成"画布"，压到光点之下。
#
# 这三个值是两难的结果：压得越暗，光点越突出，但**国界与地名也越看不见**。
# 第一版取 0.52，结果国界 alpha 52 叠加后基本消失 —— 用户的原话是
# "光看世界地图，看不出来是哪几个国家"。地图连国家都认不出，就没法定位事件。
# 所以放宽到 0.64：地形仍然暗于光点，但国界与地名读得出来。
DARKEN = 0.64
DESAT = 0.78
VIGNETTE = 0.26

SONG = '/System/Library/Fonts/Supplemental/Songti.ttc'
HEI = '/System/Library/Fonts/Hiragino Sans GB.ttc'

# 地名：(文字, 经度, 纬度, 字号基准, 是否大洲)
# 只放与影片事件相关的地方 —— 不追求完整，追求"看到点就知道大概在哪"。
LABELS = [
    ('北 美 洲', -100.0, 45.0, 30, True),
    ('南 美 洲', -60.0, -15.0, 30, True),
    ('欧 洲', 15.0, 50.0, 26, True),
    ('非 洲', 20.0, 5.0, 30, True),
    ('亚 洲', 90.0, 45.0, 32, True),
    ('大 洋 洲', 134.0, -25.0, 24, True),
    ('美国', -100.0, 38.0, 19, False),
    ('墨西哥', -102.0, 23.0, 17, False),
    ('秘鲁', -75.0, -10.0, 16, False),
    ('巴西', -52.0, -10.0, 18, False),
    ('英国', -3.0, 54.0, 15, False),
    ('法国', 2.5, 46.5, 15, False),
    ('意大利', 12.5, 43.0, 14, False),
    ('德国', 10.0, 51.0, 14, False),
    ('俄罗斯', 95.0, 60.0, 20, False),
    ('埃及', 30.0, 26.0, 15, False),
    ('印度', 78.0, 22.0, 19, False),
    ('中国', 108.0, 34.0, 22, False),
    ('日本', 138.0, 37.0, 15, False),
    ('朝鲜半岛', 127.5, 40.5, 13, False),
    ('东南亚', 105.0, 12.0, 15, False),
    ('中东', 45.0, 30.0, 16, False),
    ('中亚', 68.0, 44.0, 15, False),
    ('南非', 25.0, -29.0, 14, False),
]


def main():
    events = DT.load()['events']
    cam = ST.camera_for(events, W_OUT, H_OUT)
    print('camera', cam.dumps())

    # ---------------- 1. 真实地形：等经纬 -> Robinson 窗口
    Image.MAX_IMAGE_PIXELS = None
    src = Image.open(NE1).convert('RGB')
    # 缩到够用即可（输出 3840 宽，Robinson 窗口还不到全球，8192 足够）
    tw = min(src.size[0], 8192)
    th = tw // 2
    src = src.resize((tw, th), Image.LANCZOS)
    eq = np.asarray(src, np.float32)
    print(f'地形底图 {tw}×{th}')

    out = np.zeros((H_OUT, W_OUT, 3), np.float32)
    xs = np.arange(W_OUT, dtype=np.float64)
    outside = 0
    for j in range(H_OUT):
        wx, wy = cam.to_world(xs, np.full(W_OUT, j + 0.5))
        lon, lat = PJ.unproject(wx, wy)
        # 越过极点的行（Robinson 在 ±90° 之外没有定义）：整行填深海底色。
        # 不处理的话 lat 会被夹到 ±90，整行取同一条像素 —— 画面上就是一条横贯的拖影。
        v = -np.asarray(wy, dtype=np.float64) / (PJ.ASPECT * PJ.S)
        ok = np.abs(v) <= 1.001
        if not ok.any():
            out[j] = (10, 18, 28)
            outside += 1
            continue
        px = np.clip((lon + 180.0) / 360.0 * tw, 0, tw - 1.001)
        py = np.clip((90.0 - lat) / 180.0 * th, 0, th - 1.001)
        x0 = px.astype(np.int32)
        y0 = py.astype(np.int32)
        fx = (px - x0)[:, None]
        fy = (py - y0)[:, None]
        x1 = np.minimum(x0 + 1, tw - 1)
        y1 = np.minimum(y0 + 1, th - 1)
        top = eq[y0, x0] * (1 - fx) + eq[y0, x1] * fx
        bot = eq[y1, x0] * (1 - fx) + eq[y1, x1] * fx
        row = top * (1 - fy) + bot * fy
        if not ok.all():
            row[~ok] = (10, 18, 28)
            outside += int((~ok).sum())
        out[j] = row
    print(f'极点之外：{outside} 个像素填为深海底色')

    base = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGB')

    # ---------------- 2. 叠国界 + 经纬网 + 地名（单独一层，最后混合）
    layer = Image.new('RGBA', (W_OUT, H_OUT), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer, 'RGBA')
    k = W_OUT / 1920.0        # 1080p 基准

    def S(lon, lat):
        x, y = PJ.project(lon, lat)
        sx, sy = cam.to_screen(x, y)
        return float(sx), float(sy)

    # 经纬网：每 30°，极暗
    for lon in range(-150, 181, 30):
        pts = [S(lon, la) for la in np.arange(-85, 86, 5)]
        dr.line(pts, fill=(180, 210, 230, 16), width=max(1, int(1 * k)))
        tx, ty = S(lon, -52)
        if 0 < tx < W_OUT and 0 < ty < H_OUT:
            f = ImageFont.truetype(HEI, int(13 * k), index=0)
            lab = f'{abs(lon)}°{"E" if lon > 0 else ("W" if lon < 0 else "")}'
            dr.text((tx, ty), lab, font=f, anchor='mm', fill=(170, 200, 220, 46))
    for lat in range(-60, 91, 30):
        pts = [S(lo, lat) for lo in np.arange(-180, 181, 5)]
        dr.line(pts, fill=(180, 210, 230, 16), width=max(1, int(1 * k)))
        tx, ty = S(-176, lat)
        if 0 < tx < W_OUT and 0 < ty < H_OUT:
            f = ImageFont.truetype(HEI, int(13 * k), index=0)
            lab = f'{abs(lat)}°{"N" if lat > 0 else ("S" if lat < 0 else "")}'
            dr.text((tx, ty), lab, font=f, anchor='lm', fill=(170, 200, 220, 46))

    # 国界
    gj = PJ.load(COUNTRIES)
    nborder = 0
    for feat in gj['features']:
        props = feat.get('properties', {})
        # 只要主权国家，跳过分隔线一类的附属要素
        if props.get('featurecla') != 'Admin-0 country':
            continue
        for ring, hole in PJ.rings_of(feat.get('geometry')):
            if len(ring) < 3:
                continue
            r = PJ.simplify(ring, 0.10)
            if len(r) < 3:
                continue
            pts = [S(lo, la) for lo, la in r]
            # 跳到画外的段不画（否则会有横穿画面的直线）
            seg = []
            for p in pts:
                if -80 < p[0] < W_OUT + 80 and -80 < p[1] < H_OUT + 80:
                    seg.append(p)
                else:
                    if len(seg) > 1:
                        dr.line(seg, fill=(238, 228, 206, 132), width=max(1, int(1.35 * k)))
                    seg = []
            if len(seg) > 1:
                dr.line(seg, fill=(238, 228, 206, 132), width=max(1, int(1.35 * k)))
            nborder += 1
    print(f'国界：{nborder} 条环')

    # 地名：先放大洲，再放国家；重叠就跳过
    placed = []
    f_cont = ImageFont.truetype(SONG, int(30 * k), index=1)
    f_cnt = ImageFont.truetype(HEI, int(18 * k), index=2)
    dummy = ImageDraw.Draw(Image.new('RGB', (8, 8)))

    def hits(box, tol=0):
        for b in placed:
            if not (box[2] + tol < b[0] or box[0] - tol > b[2] or
                    box[3] + tol < b[1] or box[1] - tol > b[3]):
                return True
        return False

    order = sorted(LABELS, key=lambda t: (not t[4], -t[3]))
    for text, lon, lat, size, is_cont in order:
        x, y = S(lon, lat)
        if not (60 < x < W_OUT - 60 and 80 < y < H_OUT - 60):
            continue
        f = ImageFont.truetype(SONG if is_cont else HEI, int(size * k * 1.25),
                               index=1 if is_cont else 2)
        tw = dummy.textlength(text, font=f)
        asc, desc = f.getmetrics()
        box = (x - tw / 2 - 8 * k, y - asc / 2 - 4 * k, x + tw / 2 + 8 * k, y + desc / 2 + 4 * k)
        # 大洲可以先占位；国家必须避开已占位
        if not is_cont and hits(box, tol=6 * k):
            continue
        if is_cont and hits(box):
            continue
        placed.append(box)
        if is_cont:
            dr.text((x, y), text, font=f, anchor='mm',
                    fill=(250, 240, 218, 152),
                    stroke_width=max(1, int(1.6 * k)), stroke_fill=(10, 12, 14, 70))
        else:
            dr.text((x, y), text, font=f, anchor='mm',
                    fill=(248, 240, 222, 232),
                    stroke_width=max(1, int(1.4 * k)), stroke_fill=(8, 10, 12, 150))
    print(f'地名：放下 {len(placed)} / {len(LABELS)}')

    # ---------------- 3. 压暗 / 降饱和 / 暗角，然后把标注层叠上去
    arr = np.asarray(base, np.float32) / 255.0
    lum = arr @ np.array([0.299, 0.587, 0.114], np.float32)
    arr = lum[..., None] + (arr - lum[..., None]) * DESAT
    arr = arr * DARKEN

    # 亮部再压一档：沙漠与冰盖太亮，会盖过光点
    kk = np.clip(arr @ np.array([0.299, 0.587, 0.114], np.float32), 0, 1)
    comp = np.where(kk > 0.30, 0.30 + (kk - 0.30) * 0.74, kk)
    arr = arr * np.where(kk > 1e-6, comp / np.maximum(kk, 1e-6), 1.0)[..., None]

    yy = np.abs((np.arange(H_OUT) + 0.5) / H_OUT - 0.5) * 2
    xx = np.abs((np.arange(W_OUT) + 0.5) / W_OUT - 0.5) * 2
    vig = 1.0 - VIGNETTE * (np.clip(xx[None, :] ** 2 * 0.7 + yy[:, None] ** 2 * 0.9, 0, 1) ** 1.3)
    arr = arr * vig[..., None]

    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), 'RGB').convert('RGBA')
    img.alpha_composite(layer)
    img = img.convert('RGB')

    # ---------------- 4. 存盘
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    p = os.path.join(HERE, f'out/base_{W_OUT}x{H_OUT}.png')
    img.save(p, optimize=True)
    with open(p.replace('.png', '_cam.json'), 'w', encoding='utf-8') as fh:
        json.dump(cam.dumps(), fh, indent=1)

    # 陆地掩膜（给 verify 用）—— 用 110m land 投影，与底图同源同相机
    m = Image.new('L', (W_OUT, H_OUT), 0)
    d2 = ImageDraw.Draw(m)
    for f in PJ.load(LAND)['features']:
        for ring, hole in PJ.rings_of(f['geometry']):
            if hole or len(ring) < 3:
                continue
            pts = [S(lo, la) for lo, la in ring]
            d2.polygon(pts, fill=255)
    np.save(p.replace('.png', '_land.npy'), np.asarray(m) > 127)
    print('wrote', p)

    # ---------------- 5. 自检
    land = np.asarray(m) > 127
    bad = []
    for e in events:
        x, y = cam.pt(e['lon'], e['lat'])
        bx, by = int(round(x)), int(round(y))
        if not land[max(0, by - 4):by + 5, max(0, bx - 4):bx + 5].any():
            bad.append(e['id'])
    print(f'事件落在陆地：{"OK" if not bad else bad}')

    a = np.asarray(img, np.float32) / 255.0
    L = a @ np.array([0.299, 0.587, 0.114], np.float32)
    dim = []
    for e in events:
        x, y = cam.pt(e['lon'], e['lat'])
        bx, by = int(round(x)), int(round(y))
        bg = float(L[max(0, by - 12):by + 13, max(0, bx - 12):bx + 13].mean())
        dl = float((np.array(e['rgb'], np.float32) / 255.0)
                   @ np.array([0.299, 0.587, 0.114], np.float32))
        if dl - bg < 0.08:
            dim.append((e['id'], round(dl - bg, 3)))
    print(f'光点压得住背景：{"OK" if not dim else dim}')


if __name__ == '__main__':
    main()
