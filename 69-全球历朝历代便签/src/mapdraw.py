"""世界图：陆地底图 + 当年点亮区域。

两台东西分工明确：

* **陆地轮廓**来自 `.geo/ne_110m_land.geojson`（Natural Earth 110m，公有领域）。
  它是**现代海岸线**，全片不变 —— 只有它不动，观众才可能比较"这次点亮了哪里"。
* **点亮区域**来自 historical-basemaps 的**当年快照**（GPL-3.0）。它回答
  "这一年谁占了这块地"，不回答"边界在哪一条线"。上游自己写着
  `work in progress: verify the maps by comparison to other sources`，
  所以每张卡的地图下都有一行"位置示意" —— 硬规则第 3 条在画面上的落实：
  **凡非当朝原状的素材，必须自己声明是示意。**

投影用 Robinson（`proj.py`）：它的用途就是世界全图，高纬变形小，
整体轮廓是大家认得的那个椭圆矩形。等积投影适合单国，放世界图上会让
非洲缩水、格陵兰膨胀，观众第一眼就觉得"不对"。

**相机全片不动**（和 `65` `68` 同一条判断）：一旦按点亮区自动取景，
小政权会被放大到填满画面，"它只占世界一角落"这个信息就消失了 ——
而那正是"全球"这个词唯一要传达的东西。

坐标系：`proj.project` 以**赤道与中央经线为原点**，x∈[-1000,1000]，
y∈[-507,507]（向南为负）。所以屏幕 x = wx·scale + w/2。
把原点当左上角是这类图最经典的 bug，会让整块地图缩在左下角。
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proj as PJ  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
LAND_PATH = os.path.join(ROOT, '.geo/ne_110m_land.geojson')
RAW = os.path.join(HERE, 'data/raw')

WORLD_W = 2.0 * PJ.S                    # 2000
WORLD_H = 2.0 * PJ.S * PJ.ASPECT        # ≈1014
ASPECT = WORLD_H / WORLD_W              # ≈0.5072，全世界宽高比

# **纵向裁到 -58°…79°，把南极洲去掉。**
# 不裁的话，南极洲会在地图矩形底部形成一条 42 行高、1059 宽的地带 ——
# 实测位置 y 1257..1298，而主大陆在 y 775..1151。两者一上一下，
# 看起来就是"一大一小两个地图叠在一起"（用户指的就是这个）。
# 全片 63 张卡没有一张讲南极，留着它只有坏处：占高度、制造错觉。
LAT_S, LAT_N = -58.0, 79.0
_xx, _yy_s = PJ.project(np.array([0.0]), np.array([LAT_S]))
_xx, _yy_n = PJ.project(np.array([0.0]), np.array([LAT_N]))
CROP_TOP = float(_yy_n[0])      # 北侧边界（世界坐标 y 为负）
CROP_BOT = float(_yy_s[0])      # 南侧边界（y 为正）
CROP_H = CROP_BOT - CROP_TOP


LAND_FILL = (74, 71, 66)
LAND_EDGE = (104, 100, 93)
GRID = (78, 74, 68)
LIT_FILL = (120, 180, 220)
LIT_EDGE = (200, 232, 250)
GLOW = (110, 170, 210)
CN_RED = (206, 76, 56)       # 世界图上的中国，与上图的朱色一致
CN_EDGE = (245, 176, 156)


def _fname(y):
    return f'world_bc{-y}.geojson' if y < 0 else f'world_{y}.geojson'


# 地图容器的固定高度。**这个值不能因为裁切而改变** ——
# 它决定卡片上所有文字的位置。裁切只改"框里画什么"，不改"框在哪里"。
BOX_H = 548


def height_for(w):
    """给定宽度，裁切后世界图的高度（-58°…79°，宽高比 2.4:1）。

    **这里原本被我写死成 `return BOX_H`（548）**，为了让旧版面不动。
    结果 `layer()` 用这个值建了 548 高的画布，而 900 宽的正确高度只有 375 ——
    多出 173 px，把下面「全球」那一栏挤到压住出处行。
    实测 102 张卡里 101 张有文字重叠，就是这一个常数造成的。
    """
    return int(round(w * CROP_H / WORLD_W))


def _split_ring(ring):
    """跨 ±180 的环要在接缝处切断，否则会出现一条横贯全图的假边。"""
    if len(ring) < 3:
        return []
    cuts = np.nonzero(np.abs(np.diff(ring[:, 0])) > 180)[0]
    out, start = [], 0
    for c in cuts:
        out.append(ring[start:c + 1])
        start = c + 1
    out.append(ring[start:])
    return [s for s in out if len(s) >= 3]


def _iter_rings(geom):
    """摊平 Polygon / MultiPolygon，只取外环（内环在这个尺度看不见）。"""
    if not geom:
        return
    t, c = geom.get('type'), geom.get('coordinates')
    if t == 'Polygon':
        if c:
            yield np.asarray(c[0], float)
    elif t == 'MultiPolygon':
        for poly in c:
            if poly:
                yield np.asarray(poly[0], float)


class Frame:
    """把世界坐标投到 w×h 的方框里。等比、居中、全片不变。"""

    def __init__(self, w, h):
        self.w, self.h = int(w), int(h)
        self.scale = min(w / WORLD_W, h / CROP_H)
        # 横向：世界 x 以中央经线为 0，原点在 w/2。
        # 纵向：**裁切区上边贴 0**。真正的裁剪在 land()/lit() 里做 ——
        # 只改 oy 不裁剪的话，南极洲照样会被画出来（它落在容器底部，
        # 看起来就是"下面又压了一个扁地图"）。
        self.ox = w / 2.0
        self.oy = -CROP_TOP * self.scale
        # 裁切区在这个比例下占多少像素高。内容就画这么高，再居中进容器。
        self.crop_h = int(round(CROP_H * self.scale))

    def px(self, lon, lat):
        x, y = PJ.project(np.asarray(lon), np.asarray(lat))
        return x * self.scale + self.ox, y * self.scale + self.oy

    def ring(self, ring):
        x, y = self.px(ring[:, 0], ring[:, 1])
        return [tuple(p) for p in np.stack([x, y], axis=1)]


# ---------------------------------------------------------------- 底图
_land_cache = {}


def _draw_world(w, h, draw_fn):
    """按裁切区绘制，然后把结果居中放进 w×h 的容器。

    两步必须分开：`draw_fn` 拿到的是"裁切区高度"的画布，画完才是容器。
    只改坐标映射而不裁剪，会留下容器底部那截南极洲 —— 它在画面上
    表现为"主大陆下面又压了一个扁长的小地图"（用户指的就是这个）。
    """
    F = Frame(w, h)
    ch = max(8, min(F.crop_h, h))
    tmp = Image.new('RGBA', (w, ch), (0, 0, 0, 0))
    draw_fn(tmp, ImageDraw.Draw(tmp), F)
    if ch == h:
        return tmp
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    out.paste(tmp, (0, (h - ch) // 2))
    return out


def land(w, h, grid=False, edge=True):
    """世界陆地底图。返回 RGBA（透明背景）。

    **默认不画经纬网。** 网格只画在地图矩形内，到矩形边界就断 ——
    那条边界本身就是"这里贴了另一张图"的提示。底色与卡片同为 (13,12,11)，
    跨边界的逐行均值实测 11.1–11.5（连续，无台阶），所以去掉网格后
    矩形就看不出来了，只剩陆地形状。
    """
    key = (w, h, grid, edge)
    if key in _land_cache:
        return _land_cache[key]

    with open(LAND_PATH, encoding='utf-8') as fh:
        gj = json.load(fh)

    def draw(im, d, F):
        if grid:
            for lon in range(-180, 180, 30):
                pts = F.ring(np.array([[lon, -50], [lon, 70]], float))
                d.line(pts, fill=GRID + (255,), width=1)
            for lat in range(-50, 80, 30):
                lon = np.linspace(-180, 180, 361)
                pts = F.ring(np.stack([lon, np.full_like(lon, lat)], axis=1))
                d.line(pts, fill=GRID + (255,), width=1)

        for feat in gj['features']:
            for ring in _iter_rings(feat['geometry']):
                for seg in _split_ring(ring):
                    pts = F.ring(seg)
                    if len(pts) >= 3:
                        d.polygon(pts, fill=LAND_FILL + (255,))
        if edge:
            for feat in gj['features']:
                for ring in _iter_rings(feat['geometry']):
                    for seg in _split_ring(ring):
                        pts = F.ring(seg)
                        if len(pts) >= 3:
                            d.line(pts, fill=LAND_EDGE + (255,), width=1)

    im = _draw_world(w, h, draw)
    _land_cache[key] = im
    return im


# ---------------------------------------------------------------- 点亮层
_lit_cache = {}
_snap_cache = {}


def snapshot(year):
    if year not in _snap_cache:
        with open(os.path.join(RAW, _fname(year)), encoding='utf-8') as fh:
            _snap_cache[year] = json.load(fh)
    return _snap_cache[year]


def lit(year, names, w, h):
    """点亮层。返回 (RGBA, 包围盒, 定位环)。

    只点亮名字**精确匹配**的要素，不做模糊匹配 —— "点亮错地方"是这类图
    最容易被看出来的错，宁可少亮一块。名字是否真的存在由 `check.py` 提前断言。

    和 `land()` 一样走 `_draw_world`：先画在裁切区高度的画布上，再居中进容器，
    所以包围盒也必须加上同样的纵向位移。
    """
    key = (year, tuple(names), w, h)
    if key in _lit_cache:
        return _lit_cache[key]

    F = Frame(w, h)
    want = set(names)
    hit, allpts = [0], []

    # 空名单是合法的：这一年的"世界"栏没有任何能映射到多边形的事件。
    # 此时只画陆地，不点亮 —— 不能退回去点亮中国（那会和上面的中国图重复）。
    if not want:
        blank = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        _lit_cache[key] = (blank, (0, 0, 0, 0), None)
        return _lit_cache[key]

    def draw(im, d, F):
        for feat in snapshot(year)['features']:
            if feat['properties'].get('NAME') not in want:
                continue
            hit[0] += 1
            for ring in _iter_rings(feat['geometry']):
                for seg in _split_ring(ring):
                    pts = F.ring(seg)
                    if len(pts) >= 3:
                        d.polygon(pts, fill=LIT_FILL + (225,))
                        allpts.extend(pts)

    core = _draw_world(w, h, draw)
    assert hit[0], f'{year} 年里没有 {sorted(want)} —— 应由 check.py 提前拦下'
    dy = (h - max(8, min(F.crop_h, h))) // 2.0

    # 包围盒：点是在"裁切区画布"坐标系里收集的，加 dy 才是容器坐标
    xs = [p[0] for p in allpts]
    ys = [p[1] + dy for p in allpts]
    bbox = (min(xs), min(ys), max(xs), max(ys))

    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    # 柔光在 1/4 尺寸上做，再放大 —— 它本来就是模糊的，损失不可见，
    # 而全分辨率的 MaxFilter(9) 是 rank filter，实测单张卡要 0.55 秒。
    sw, sh = max(8, w // 4), max(8, h // 4)
    small = core.resize((sw, sh), Image.BILINEAR)
    for _ in range(2):
        small = small.filter(ImageFilter.MaxFilter(5))
    small = small.filter(ImageFilter.GaussianBlur(max(1.2, sw / 90.0)))
    glow_small = Image.new('RGBA', (sw, sh), GLOW + (0,))
    glow_small.putalpha(small.split()[3].point(lambda v: int(v * 0.62)))
    glow_im = glow_small.resize((w, h), Image.BICUBIC)
    out = Image.alpha_composite(out, glow_im)
    out = Image.alpha_composite(out, core)

    # 描边：直接在容器坐标上重画，避免在裁切画布与容器之间做二次合成
    de = ImageDraw.Draw(out)
    lw = max(1, int(round(w / 640.0)))
    F2 = Frame(w, h)
    F2.oy = F.oy + dy
    for feat in snapshot(year)['features']:
        if feat['properties'].get('NAME') not in want:
            continue
        for ring in _iter_rings(feat['geometry']):
            for seg in _split_ring(ring):
                pts = F2.ring(seg)
                if len(pts) >= 3:
                    de.line(pts, fill=LIT_EDGE + (240,), width=lw)

    # 小区块（城邦、岛国）在 1000px 宽的世界图上不到 6 px，看不见。
    # 给它套一个小环 —— 这是"指出来"，不是"放大"。
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    marker = None
    if max(bw, bh) < w * 0.022:
        cx, cy = (bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0
        r = max(7.0, w * 0.011)
        de.ellipse([cx - r, cy - r, cx + r, cy + r], outline=LIT_EDGE + (245,), width=lw + 1)
        de.ellipse([cx - r * 2.4, cy - r * 2.4, cx + r * 2.4, cy + r * 2.4],
                   outline=LIT_EDGE + (110,), width=1)
        marker = (cx, cy, r)

    _lit_cache[key] = (out, bbox, marker)
    return _lit_cache[key]


def layer(year, names, w, h=None):
    """地图图层：**透明底**的 RGBA，只包含陆地与点亮区。

    为什么不返回贴好底色的 RGB：
    用 `im.paste(rgb, box)` 贴一张 RGB，即使底色和卡片一模一样，
    它仍然是"一整块被覆盖的矩形" —— 卡片那一带的纸纹被盖掉了，
    肉眼看到的就是"上面又叠了一层图"。用户连着三次说的都是这件事。

    返回透明图层、用 alpha_composite 叠上去，地图空白处就露出卡片自己的
    纹理，整张卡是**一张图**，没有第二个矩形。
    """
    if h is None:
        h = height_for(w)
    base = land(w, h)
    lit_im, bbox, marker = lit(year, names, w, h)
    return Image.alpha_composite(base, lit_im), bbox, marker


def world(year, names, w, h=None):
    """底图 + 点亮，压成 RGB（给需要独立图片的场合用）。"""
    im, bbox, marker = layer(year, names, w, h)
    flat = Image.new('RGB', im.size, (13, 12, 11))
    flat.paste(im, (0, 0), im)
    return flat, bbox, marker

def dots(spots, w, h):
    """在经纬度上画蓝点（透明图层）。spots = [(lon, lat), ...]。

    世界图不用"点亮政权多边形"，而用点 —— 因为表里那些事件
    （"阿肯那顿宗教改革""《十二铜表法》"）在快照里没有同名多边形，
    按名字查会有一半的卡查不到、地图空着。
    """
    if not spots:
        return Image.new('RGBA', (w, h), (0, 0, 0, 0))
    F = Frame(w, h)
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = max(3.5, w / 190.0)
    for lon, lat in spots:
        x, y = F.px(lon, lat)
        x, y = float(x), float(y)
        if not (-40 <= x <= w + 40 and -40 <= y <= h + 40):
            continue
        d.ellipse([x - r * 2.6, y - r * 2.6, x + r * 2.6, y + r * 2.6],
                  outline=GLOW + (95,), width=1)
        d.ellipse([x - r * 1.7, y - r * 1.7, x + r * 1.7, y + r * 1.7],
                  fill=GLOW + (55,))
        d.ellipse([x - r, y - r, x + r, y + r], fill=LIT_EDGE + (235,))
    return layer


def world_dots(spots, w, h=None):
    """陆地 + 蓝点，透明底。"""
    if h is None:
        h = height_for(w)
    base = land(w, h)
    return Image.alpha_composite(base, dots(spots, w, h))


def overlay_lonlat(rings_ll, w, h, fill, alpha=210, edge=None, lw=1):
    """把一组经纬度环投影到**世界图同一台相机**上，返回透明图层。

    用途：把中国疆域画在世界图的尺度上，看"中国占世界多大"。
    这和上面那张中国本土图（Albers 放大）不是一回事 ——
    一个看形状与内部分区，一个看相对体量。
    """
    F = Frame(w, h)
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for ring in rings_ll:
        if len(ring) < 3:
            continue
        x, y = PJ.project(ring[:, 0], ring[:, 1])
        pts = [tuple(p) for p in
               np.stack([np.asarray(x) * F.scale + F.ox,
                         np.asarray(y) * F.scale + F.oy], axis=1)]
        if len(pts) >= 3:
            d.polygon(pts, fill=fill + (alpha,))
    if edge:
        for ring in rings_ll:
            if len(ring) < 3:
                continue
            x, y = PJ.project(ring[:, 0], ring[:, 1])
            pts = [tuple(p) for p in
                   np.stack([np.asarray(x) * F.scale + F.ox,
                             np.asarray(y) * F.scale + F.oy], axis=1)]
            if len(pts) >= 3:
                d.line(pts, fill=edge + (235,), width=lw)
    return layer

def world_with_china(spots, cn_rings, w, h=None):
    """世界图：陆地 + 蓝点（事件）+ **中国填红**（看它占多大）。

    为什么把"中国同尺度"并进这张图，而不单开第三张：
    两张都用同一张世界底图，无论怎么调色都躲不开"看起来重合"。
    并成一张之后，一张图同时回答两个问题 ——
    中国占世界多大（红块），事件发生在哪（蓝点）。
    另一张（中国本土放大）形态完全不同，不会混。
    """
    if h is None:
        h = height_for(w)
    base = land(w, h)
    if cn_rings:
        base = Image.alpha_composite(
            base, overlay_lonlat(cn_rings, w, h, CN_RED, 225, CN_EDGE,
                                 max(1, int(w / 700))))
    return Image.alpha_composite(base, dots(spots, w, h))
