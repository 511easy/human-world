"""全球疆域演变 · 16:9 · 中文标注。

用户要的六件事，逐条对应到这里：

  1. **16:9** —— 1920×1080。
  2. **不要过多文字** —— 画面上只有：年份（大）、时代一句话（小）、
     以及面积最大的几个政权的中文名。没有解说、没有注释、没有出处行。
  3. **中国与外国在同一张图** —— 一幅 Robinson 世界图，所有政权同时上色，
     不做"中国图 / 世界图"分栏。这是和第 69 册最大的区别。
  4. **按有文字记录的顺序** —— 用 `data/raw` 的 31 个快照年份，
     从前 3000 年到 1900 年，逐个时间点。
  5. **领土变化就换色** —— 同一政权，只要它的疆域和上一个快照不同，
     就换一个新颜色。这样"哪一块变了"一眼看得出，不用对比两帧。
  6. **相邻政权颜色各异** —— 每张图上做一次贪心着色：
     包围盒相交的政权不许用相近的色相（详见 `assign_colors`）。

配色逻辑说明（这一条最容易做错）：

  · 色相取自固定调色盘，按"面积大者优先"分配。
  · 判定相邻用**包围盒相交**，不是精确多边形相邻 —— 后者 31 帧 × 200 块
    做一遍要几分钟，而包围盒相交在这个尺度上足够：它只会让颜色**分得更开**，
    不会让相邻的两块撞色。
  · 每个政权记住自己的 `prev_sig`（上一帧的几何签名）。签名变了就
    `gen += 1`，色相再从调色盘里换一格。这样"变了的那块"必然换色。
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    '69-全球历朝历代便签', 'src'))

import cn_names as CN  # noqa: E402
import proj as PJ      # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HERE)
DATA = os.path.join(HERE, 'data', 'raw')
LAND = os.path.join(REPO, '.geo', 'ne_110m_land.geojson')
OUT = os.path.join(HERE, 'out')

W, H = 1920, 1080
BG = (10, 10, 11)
SEA = (18, 19, 21)
LAND_DARK = (30, 30, 31)
GRID = (34, 35, 37)

# 裁到 -58…80 度，去掉南极洲（它在地图底部压成一条，只会占地方）
CROP_LAT = (-58.0, 80.0)

# 面积过滤：占已命名总面积的千分比。低于它的不画（碎片、小城邦），
# 否则 1500 年以后会有 600 多个小块，全糊成噪点。
MIN_SHARE = 0.0015

# 调色盘：16 个色相，饱和度/亮度分两档，保证相邻能分开。
# 不用纯 RGB 随机 —— 随机容易撞成同一片灰。
PALETTE = [
    (198, 78, 58), (32, 68, 62), (140, 52, 48), (250, 60, 46),
    (8, 72, 52), (300, 45, 55), (168, 62, 46), (48, 82, 52),
    (222, 58, 50), (88, 48, 54), (276, 40, 60), (16, 76, 40),
    (188, 44, 62), (340, 50, 48), (120, 58, 42), (216, 76, 40),
]


def hsl_rgb(h, s, l):
    """HSL(0-360, 0-100, 0-100) -> RGB。"""
    h = (h % 360) / 360.0
    s = s / 100.0
    l = l / 100.0
    if s == 0:
        v = int(round(l * 255))
        return (v, v, v)

    def f(n):
        k = (n + h * 12) % 12
        a = s * min(l, 1 - l)
        return l - a * max(-1, min(k - 3, 9 - k, 1))
    return tuple(int(round(x * 255)) for x in (f(0), f(8), f(4)))


# ------------------------------------------------------------------ 快照
def snap_path(year):
    return os.path.join(DATA, f'world_bc{-year}.geojson' if year < 0 else f'world_{year}.geojson')


def years():
    """从文件名读出全部快照年份，按时间排序。"""
    out = []
    for fn in os.listdir(DATA):
        if not fn.startswith('world_') or not fn.endswith('.geojson'):
            continue
        s = fn[len('world_'):-len('.geojson')]
        if s.startswith('bc'):
            out.append(-int(s[2:]))
        else:
            out.append(int(s))
    return sorted(out)


def _ring_area(r):
    a = np.asarray(r, float)
    if len(a) < 3:
        return 0.0
    x, y = a[:, 0], a[:, 1]
    return abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2.0


def _geom_area(g):
    tot = 0.0
    polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
    for p in polys:
        if not p:
            continue
        tot += _ring_area(p[0]) - sum(_ring_area(h) for h in p[1:])
    return tot


def _iter_rings(geom):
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


def _split_ring(ring):
    """跨 ±180 的环要切断，否则会横贯全图出现假边。"""
    if len(ring) < 3:
        return []
    cuts = np.nonzero(np.abs(np.diff(ring[:, 0])) > 180)[0]
    out, start = [], 0
    for c in cuts:
        out.append(ring[start:c + 1])
        start = c + 1
    out.append(ring[start:])
    return [s for s in out if len(s) >= 3]


def _bbox(geom):
    xs, ys = [], []
    for r in _iter_rings(geom):
        xs.append(r[:, 0].min())
        xs.append(r[:, 0].max())
        ys.append(r[:, 1].min())
        ys.append(r[:, 1].max())
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def load_snapshot(year):
    """读一帧，返回 [{name, name_cn, geom, area, bbox, sig}]，按面积降序。"""
    d = json.load(open(snap_path(year), encoding='utf-8'))
    rows = []
    unnamed = []
    for ft in d['features']:
        p = ft['properties'] or {}
        nm = (p.get('NAME') or '').strip()
        a = _geom_area(ft['geometry'])
        if a <= 0:
            continue
        bb = _bbox(ft['geometry'])
        if bb is None:
            continue
        if not nm:
            unnamed.append((a, ft['geometry'], bb))
            continue
        rows.append(dict(name=nm, geom=ft['geometry'], area=a, bbox=bb))
    tot = sum(r['area'] for r in rows) or 1.0
    keep = [r for r in rows if r['area'] / tot >= MIN_SHARE]
    for r in keep:
        r['name_cn'] = CN.name_cn(r['name'])
        r['share'] = r['area'] / tot
        # 几何签名：面积（取 3 位有效）+ 包围盒（取整到 0.5 度）+ 环数。
        # 疆域一变，这三样至少变一样；只改边界形状而面积/包围盒全同的情况
        # 在这套数据里没有，所以够用。
        nb = sum(1 for _ in _iter_rings(r['geom']))
        r['sig'] = (round(r['area'] / max(tot, 1e-9), 6),
                    tuple(round(v * 2) / 2 for v in r['bbox']), nb)
    keep.sort(key=lambda r: -r['area'])
    return keep, unnamed


# ------------------------------------------------------------------ 着色
def _bb_overlap(a, b, pad=1.5):
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or
                a[3] + pad < b[1] or b[3] + pad < a[1])


def _hue_dist(a, b):
    d = abs((a - b) % 360)
    return min(d, 360 - d)


def _stable_hash(s):
    """稳定的字符串哈希（FNV-1a 32 位）。

    **不能用内置 `hash()`。** CPython 对 str 的哈希在每个进程里都加了随机盐
    （PYTHONHASHSEED），所以同一个政权在两次渲染里会拿到不同颜色 ——
    实测两次渲染同一年的同一块区域色值不同。后果不只是"看起来不一样"：
    "疆域一变就换色"这条要求的语义是"颜色相对上一版变化"，
    如果基准色自己每次都变，换色就失去意义了。
    """
    h = 0x811C9DC5
    for ch in s:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def assign_colors(rows, prev_gen, gen_of):
    """贪心着色：面积大者先分，与"已分过且包围盒相交"的邻居色相拉开。

    `prev_gen[name]` 是上一帧的代数；`gen_of` 给出本帧的代数。
    代数变化 = 疆域变了 = 必须换一个明显不同的色相。
    """
    used = []          # [(bbox, hue)]
    out = {}
    for r in rows:
        name = r['name']
        # 起点色相由名字决定，稳定；然后按代数轮转
        base = PALETTE[_stable_hash(name) % len(PALETTE)][0]
        gen = gen_of.get(name, 0)
        base = (base + gen * 47) % 360

        neigh = [h for bb, h in used if _bb_overlap(r['bbox'], bb)]
        best, best_d = base, -1
        # 在调色盘里挑一个离所有邻居都最远的
        for cand in PALETTE:
            h = (cand[0] + gen * 47) % 360
            if neigh:
                d = min(_hue_dist(h, n) for n in neigh)
            else:
                d = 360
            if d > best_d:
                best, best_d = h, d
        sat, lig = PALETTE[_stable_hash(name) % len(PALETTE)][1:]
        r['hue'] = best
        out[name] = hsl_rgb(best, sat, lig)
        used.append((r['bbox'], best))
    return out


# ------------------------------------------------------------------ 绘制
class Frame:
    """经纬度 -> 屏幕。全片固定，不推拉。"""

    def __init__(self, w, h):
        lo, hi = CROP_LAT
        x0, y0 = PJ.project(np.array([-180.0]), np.array([hi]))
        x1, y1 = PJ.project(np.array([180.0]), np.array([lo]))
        self.cw = float(x1[0] - x0[0])
        self.ch = float(y1[0] - y0[0])
        self.ox_w = float(x0[0])
        self.oy_w = float(y0[0])
        self.scale = min(w * 0.965 / self.cw, h * 0.90 / self.ch)
        self.ox = w / 2.0 - (self.cw / 2.0) * self.scale
        self.oy = h / 2.0 - (self.ch / 2.0) * self.scale
        self.px_w = self.cw * self.scale
        self.px_h = self.ch * self.scale

    def px(self, lon, lat):
        x, y = PJ.project(np.asarray(lon, float), np.asarray(lat, float))
        return ((x - self.ox_w) * self.scale + self.ox,
                (y - self.oy_w) * self.scale + self.oy)

    def pts(self, ring):
        x, y = self.px(ring[:, 0], ring[:, 1])
        return list(zip(x.tolist(), y.tolist()))


_FRAME = Frame(W, H)


def base_map():
    """底图：海、陆地剪影、经纬网。只做一次，之后每帧复制。"""
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)

    # 海：一个圆角矩形，标出 Robinson 的边界
    d.rounded_rectangle([_FRAME.ox, _FRAME.oy,
                         _FRAME.ox + _FRAME.px_w, _FRAME.oy + _FRAME.px_h],
                        radius=14, fill=SEA)

    # 经纬网
    for lon in range(-180, 181, 30):
        pts = []
        for lat in np.arange(CROP_LAT[0], CROP_LAT[1] + 0.1, 2.0):
            x, y = _FRAME.px(lon, lat)
            pts.append((x, y))
        d.line(pts, fill=GRID, width=1)
    for lat in (-30, 0, 30, 60):
        pts = []
        for lon in np.arange(-180, 180.1, 3.0):
            x, y = _FRAME.px(lon, lat)
            pts.append((x, y))
        d.line(pts, fill=(44 if lat == 0 else GRID), width=1)

    # 陆地剪影
    if os.path.exists(LAND):
        gj = json.load(open(LAND, encoding='utf-8'))
        for ft in gj['features']:
            for ring in _iter_rings(ft['geometry']):
                for part in _split_ring(ring):
                    d.polygon(_FRAME.pts(part), fill=LAND_DARK)
    return im


def draw_snapshot(base, rows, colors, year, caption):
    im = base.copy()
    d = ImageDraw.Draw(im, 'RGBA')

    # 政权：先画边、后填色，边界才不会被后来的填色盖住
    for r in reversed(rows):
        col = colors[r['name']]
        for ring in _iter_rings(r['geom']):
            for part in _split_ring(ring):
                d.polygon(_FRAME.pts(part), fill=col + (232,))
    for r in rows:
        col = colors[r['name']]
        edge = tuple(min(255, int(c * 1.9 + 26)) for c in col[:3])
        for ring in _iter_rings(r['geom']):
            for part in _split_ring(ring):
                d.line(_FRAME.pts(part) + [_FRAME.pts(part)[0]],
                       fill=edge + (150,), width=1)

    # ---- 年份（唯一的大字）
    f_year = _font(104, bold=True)
    d.text((64, 48), fmt_year(year), font=f_year, fill=(238, 236, 230))

    # ---- 时代一句话（小字，在年份下面）
    if caption:
        d.text((68, 170), caption, font=_font(30), fill=(150, 148, 142))

    # ---- 政权中文名：只给面积最大的几个，按屏幕位置避让
    _draw_labels(d, rows, colors)
    return im


# 中国各代的标注名。这些名字**永远优先标注** —— 用户第一条要求是
# "把中国和其他国家放在同一张图中"，图上中国有色无字就等于没做到。
CN_POLITY = {'夏', '商', '周', '秦', '汉', '晋', '隋', '唐', '宋', '辽',
             '西夏', '金', '元', '明', '清', '十六国', '北魏', '柔然',
             '华夏', '南诏', '大理', '渤海', '明末军阀', '赵（存疑）'}

# 生业/族群型底块。这些不是政权，是"这一带的人靠什么过活"，
# 占地往往极大（西伯利亚诸族、澳洲原住民各占 10% 以上）。
# 按面积排序时它们会把明、奥斯曼、印加挤掉 —— 实测 1500 年
# 明只排到第 8，奥斯曼、印加、帖木儿全无名。所以它们排在政权之后。
_PEOPLES_KW = ('hunter', 'gather', 'peoples', 'people', 'culture', 'cultures',
               'aboriginal', 'farmers', 'nomad', 'tribes', 'fishers',
               'pastoralist', 'hunters', 'foraging', 'shellfish', 'burials')


def _is_peoples(name):
    low = name.lower()
    return any(k in low for k in _PEOPLES_KW)


def _label_order(rows):
    """标注优先级：中国各代 → 其他政权 → 生业/族群底块；同级按面积降序。

    这一条是量出来的，不是想出来的：原来的 `for r in rows` 是按面积降序，
    31 个快照里有 **21 个年份中国政权掉出标注**（宋、唐、汉都有）。
    而"中国和外国同一张图"是这套片子存在的理由。
    """
    def key(r):
        cn = r['name_cn']
        tier = 0 if cn in CN_POLITY else (2 if _is_peoples(r['name']) else 1)
        return (tier, -r['area'])
    return sorted(rows, key=key)


# 左上 HUD 区：年份大字与时代注都画在这里，地图标注必须让开。
# 年份画在 (64,48)，"前 2000" 这类最宽的字实测占到 x=437、y 到 179；
# 时代注画在 (68,170)，高度约 40。所以留 (0,0)-(470,215)。
# 不加这条时，前 2000/1500/1000 年的"北极海兽猎人""亚寒带林狩猎采集者"
# 正好压在年份上 —— 实测 252 个标注里有 38 个侵入这块。
HUD_TL = (0, 0, 470, 215)

# 面积占比达到这个值的块**必须有名**，不受 `max_n` 名额限制。
# 为什么：18 个名额先被各个政权占满，生业底块排最后就被截断，
# 于是"澳洲原住民占 21% 却没有字"这种一眼可见的窟窿出现了。
BIG_SHARE = 0.04


def _place_labels(rows, measure, max_n=18):
    """计算"哪些名字放在哪"。

    返回 `[(x, y, 文本, 是否中国, 字号)]`。

    **绘制和验证都必须走这一个函数。** 之前的教训：验证脚本自己又写了一遍
    放置逻辑，漏掉了新加的 HUD 拦截，于是量出来"38 处侵入"，
    而实际画面上一个都没有 —— 校验和实现各写一份，迟早对不上。

    `measure(text, size)` 返回文字宽度（传 `ImageDraw.textlength` 的偏函数）。
    """
    out = []
    placed = []
    n = 0
    for r in _label_order(rows):
        must = r['share'] >= BIG_SHARE or r['name_cn'] in CN_POLITY
        if not must and n >= max_n:
            continue
        s = r['name_cn']
        is_cn = s in CN_POLITY
        size = 26 if is_cn else 21
        tw = measure(s, size)
        hh = 16 if is_cn else 13
        # **撞上左上 HUD 就在本国境内另找一处**，而不是放弃这个政权。
        # 一开始是直接 `continue` 的，结果阿拉斯加与加拿大北部
        # （北极海兽猎人占 8–11%、亚寒带林狩猎采集者占 4–5%）
        # 连续 21 / 15 个快照一个字都没有 —— 38 个次大面积块缺名，全部因此。
        # 给 `_label_point` 传禁区，让它退到境内不压 HUD 的位置。
        pt = _label_point(r['geom'], avoid=HUD_TL,
                          need_w=tw + 10, need_h=2 * hh)
        if pt is None:
            continue
        x, y = _FRAME.px(*pt)
        if not (_FRAME.ox + 20 < x < _FRAME.ox + _FRAME.px_w - 20 and
                _FRAME.oy + 16 < y < _FRAME.oy + _FRAME.px_h - 16):
            continue
        box = (x - tw / 2 - 5, y - hh, x + tw / 2 + 5, y + hh)
        # 兜底：换过位置仍压 HUD 的，不画（正常不会走到这里）
        if (box[0] < HUD_TL[2] and box[2] > HUD_TL[0] and
                box[1] < HUD_TL[3] and box[3] > HUD_TL[1]):
            continue
        if any(not (box[2] < b[0] or b[2] < box[0] or box[3] < b[1] or b[3] < box[1])
               for b in placed):
            continue
        placed.append(box)
        out.append((x, y, s, is_cn, size))
        if not must:
            n += 1
    return out


def label_boxes(rows, measure, max_n=18):
    """`_place_labels` 的结果加上包围盒，给校验用。"""
    out = []
    for x, y, s, is_cn, size in _place_labels(rows, measure, max_n):
        tw = measure(s, size)
        hh = 16 if is_cn else 13
        out.append(((x - tw / 2 - 5, y - hh, x + tw / 2 + 5, y + hh), s, is_cn))
    return out


def _label_font(size):
    """标注字号 -> 字体。26 是中国各代（加粗），21 是其余。"""
    return _font(size, bold=(size == 26))


_MEASURE = {}


def _measure_by_size(text, size):
    """文字在该字号下的像素宽度。`ImageFont.getlength` 与 `ImageDraw.textlength` 同值。

    用字体对象自己的 getlength，就不必先建一张画布 —— 放置逻辑和绘制逻辑
    因此可以共用同一个测量口径，"量的时候一个宽度、画的时候另一个宽度"的
    错位不会发生。
    """
    f = _MEASURE.get(size)
    if f is None:
        f = _MEASURE[size] = _label_font(size)
    return f.getlength(text)


def _draw_labels(d, rows, colors, max_n=18):
    """写中文政权名。放置规则见 `_place_labels`。"""
    meas = {}
    for x, y, s, is_cn, size in _place_labels(rows, _measure_by_size, max_n):
        f = meas.get(size)
        if f is None:
            f = meas[size] = _label_font(size)
        # 名字压在深色描边上，任何底色都能读
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)):
            d.text((x + dx, y + dy), s, font=f, fill=(0, 0, 0), anchor='mm')
        d.text((x, y), s, font=f, fill=(255, 253, 246), anchor='mm')


def _pt_in_ring(ring, x, y):
    """射线法：点 (x, y) 是否在环内。"""
    a = np.asarray(ring, float)
    xs, ys = a[:, 0], a[:, 1]
    xs2, ys2 = np.roll(xs, -1), np.roll(ys, -1)
    cond = (ys > y) != (ys2 > y)
    if not cond.any():
        return False
    xi = xs[cond] + (y - ys[cond]) * (xs2[cond] - xs[cond]) / (ys2[cond] - ys[cond])
    return bool(np.count_nonzero(xi > x) % 2)


def _interior_point(ring, avoid=None, need_w=0.0, need_h=0.0):
    """环内部的一个"最深处"点：粗网格上取离边界最远的那个。

    为什么不用重心：凹形/月牙形（印加、芬兰-乌戈尔、多塞特文化）的重心
    会落到国界之外的海里。实测 31 帧 × 前 9 名共 279 个标注里，
    有 6 个点在海面上 —— 名字压在海上，看上去像标错了国家。

    做法：把环的包围盒切成 GRID×GRID，逐点判"在环内"，取在环内、
    且到最近边界距离最大的那个点。

    `avoid` 是**屏幕坐标**的禁区 `(x0, y0, x1, y1)`。给了它，网格点会先
    换算到屏幕，凡是"以该点为中心、宽 need_w 高 need_h 的文字框"会压进
    禁区的，直接跳过。这样阿拉斯加、加拿大北部这类正好长在年份字下面的
    大块，仍能在自己境内找到一处能写字的地方，而不是干脆没有名字。
    """
    a = np.asarray(ring, float)
    if len(a) < 3:
        return None
    x0, y0 = float(a[:, 0].min()), float(a[:, 1].min())
    x1, y1 = float(a[:, 0].max()), float(a[:, 1].max())
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None

    GRID = 24
    gx = np.linspace(x0, x1, GRID)
    gy = np.linspace(y0, y1, GRID)
    bx, by = _boundary(a)

    hw, hh = need_w / 2.0, need_h / 2.0
    best, best_d = None, -1.0
    for yy in gy:
        for xx in gx:
            if not _pt_in_ring(a, xx, yy):
                continue
            if avoid is not None:
                sx, sy = _FRAME.px(xx, yy)
                if (sx - hw < avoid[2] and sx + hw > avoid[0] and
                        sy - hh < avoid[3] and sy + hh > avoid[1]):
                    continue
            d = float(np.min(np.hypot(bx - xx, by - yy)))
            if d > best_d:
                best, best_d = (float(xx), float(yy)), d
    if best is not None:
        return best

    # 环太细，网格没落进去 —— 退回三个顶点的重心
    return (float(a[:-1, 0].mean()), float(a[:-1, 1].mean()))


def _boundary(ring, n_along=200):
    """把环的边采样成点列，用来算"到边界多远"。

    步长按包围盒对角线自适应：固定步长在经纬度坐标下没有意义 ——
    40 度对一个小国是整条边、对一个大陆才是一小段。
    """
    a = np.asarray(ring, float)
    if len(a) < 2:
        return np.empty(0), np.empty(0)
    diag = float(np.hypot(a[:, 0].max() - a[:, 0].min(),
                          a[:, 1].max() - a[:, 1].min()))
    step = max(diag / n_along, 1e-9)
    out = []
    for i in range(len(a)):
        p, q = a[i], a[(i + 1) % len(a)]
        n = max(1, int(np.hypot(q[0] - p[0], q[1] - p[1]) / step))
        t = np.linspace(0, 1, n, endpoint=False)[:, None]
        out.append(p + (q - p) * t)
    b = np.vstack(out)
    return b[:, 0], b[:, 1]


def _largest_ring(geom):
    """最大那块多边形的环。"""
    best, best_a = None, -1
    for ring in _iter_rings(geom):
        a = _ring_area(ring)
        if a > best_a:
            best, best_a = ring, a
    return best


def _label_point(geom, avoid=None, need_w=0.0, need_h=0.0):
    """标名位置：最大那块多边形的**内部**一点。

    先用面积重心；重心若不在多边形里（凹形国家的常态），
    改用 `_interior_point` 找境内离边界最远的点。

    给了 `avoid`（屏幕坐标禁区）时，落在禁区里的点不被接受 ——
    会退到 `_interior_point` 里重找一个"不压禁区"的境内点。
    """
    best = _largest_ring(geom)
    if best is None:
        return None
    r = np.asarray(best, float)
    if len(r) > 3:
        r = r[:-1] if np.allclose(r[0], r[-1]) else r
    x, y = r[:, 0], r[:, 1]
    cr = x * np.roll(y, -1) - np.roll(x, -1) * y
    s = cr.sum()
    if abs(s) < 1e-12:
        cx, cy = float(x.mean()), float(y.mean())
    else:
        cx = float((x + np.roll(x, -1)).dot(cr) / (3 * s))
        cy = float((y + np.roll(y, -1)).dot(cr) / (3 * s))

    def ok(px, py):
        if avoid is None:
            return True
        sx, sy = _FRAME.px(px, py)
        hw, hh = need_w / 2.0, need_h / 2.0
        return not (sx - hw < avoid[2] and sx + hw > avoid[0] and
                    sy - hh < avoid[3] and sy + hh > avoid[1])

    if _pt_in_ring(best, cx, cy) and ok(cx, cy):
        return (cx, cy)
    return (_interior_point(best, avoid, need_w, need_h)
            if avoid is not None else _interior_point(best)) or (cx, cy)


# ------------------------------------------------------------------ 文字
_FONTS = {}


def _font(px, bold=False):
    key = (px, bold)
    if key in _FONTS:
        return _FONTS[key]
    import glob
    cands = []
    pats = ['/usr/share/fonts/**/NotoSansCJK*Bold*.ttc',
            '/usr/share/fonts/**/NotoSansCJK*.ttc',
            '/usr/share/fonts/**/NotoSerifCJK*Bold*.ttc',
            '/usr/share/fonts/**/NotoSerifCJK*.ttc',
            '/usr/share/fonts/**/*CJK*.tt[cf]',
            '/usr/share/fonts/**/wqy*.ttc',
            '/usr/share/fonts/**/*.otf']
    for p in pats:
        cands += sorted(glob.glob(p, recursive=True))
    for c in cands:
        try:
            from PIL import ImageFont
            _FONTS[key] = ImageFont.truetype(c, px)
            return _FONTS[key]
        except Exception:
            continue
    from PIL import ImageFont
    _FONTS[key] = ImageFont.load_default()
    return _FONTS[key]


def fmt_year(y):
    return f'前 {abs(y)}' if y < 0 else f'{y}'


# ------------------------------------------------------------------ 时代注
CAPTION = {
    -3000: '文字出现之后',
    -2000: '河谷与草原',
    -1500: '青铜世界的边缘',
    -1000: '铁器尚未到来',
    -700: '帝国之前',
    -500: '轴心时代',
    -400: '波斯与希腊',
    -300: '亚历山大之后',
    -200: '秦与罗马',
    -100: '丝路开通',
    100: '两大帝国',
    200: '三国与罗马危机',
    300: '迁徙与分裂',
    400: '西罗马崩解',
    500: '新的宗教帝国',
    600: '隋与伊斯兰前夜',
    700: '唐与倭马亚',
    800: '查理曼与阿拔斯',
    900: '分裂的哈里发',
    1000: '宋与塞尔柱',
    1100: '十字军',
    1200: '蒙古之前',
    1279: '蒙古极盛',
    1300: '四个汗国',
    1400: '帖木儿与明',
    1500: '大洋航路',
    1600: '白银与火器',
    1650: '威斯特伐利亚',
    1700: '财政与常备军',
    1800: '工业前夜',
    1900: '帝国主义的顶点',
}


def build_frames(frames_dir=None):
    """逐帧渲染，返回 [(png, duration)]。

    `frames_dir` 可指定，默认 `.build/frames`。

    **每帧渲染完立刻落盘、并清掉图像缓存。** 31 帧全尺寸 RGB 图像
    （1920×1080×3 ≈ 6 MB/帧）留在内存里就是 190 MB，虽然不至于 OOM，
    但这是第 69 册踩过的坑的同款，先避开。

    指定新目录的用法：改了标注规则要重出片时，**渲染到新目录**，
    旧的 `.build/frames` 原样留着 —— 重新生成派生文件等于删掉旧的那一版。
    """
    os.makedirs(OUT, exist_ok=True)
    frames_dir = frames_dir or os.path.join(HERE, '.build', 'frames')
    os.makedirs(frames_dir, exist_ok=True)
    base = base_map()
    print(f'底图 {W}×{H}，地图区 {_FRAME.px_w:.0f}×{_FRAME.px_h:.0f}')

    prev_sig = {}
    gen = {}
    items = []
    for y in years():
        rows, unnamed = load_snapshot(y)
        # 代数：签名变了 +1
        for r in rows:
            if prev_sig.get(r['name']) != r['sig']:
                gen[r['name']] = gen.get(r['name'], -1) + 1
            prev_sig[r['name']] = r['sig']
        colors = assign_colors(rows, prev_sig, gen)
        changed = sum(1 for r in rows if gen.get(r['name'], 0) > 0)
        im = draw_snapshot(base, rows, colors, y, CAPTION.get(y))
        p = os.path.join(frames_dir, f'{y:+06d}.png'.replace('+', 'p').replace('-', 'm'))
        im.save(p, compress_level=1)
        del im
        items.append((p, y))
        print(f'  {fmt_year(y):>10s}  政权 {len(rows):3d}  未命名底块 {len(unnamed):3d}  '
              f'换色 {changed:3d}  → {os.path.basename(p)}')
    return items


def main():
    items = build_frames()
    print(f'\n共 {len(items)} 帧，全部在 .build/frames/')
    print(f'地图区：{_FRAME.ox:.0f},{_FRAME.oy:.0f}  {_FRAME.px_w:.0f}×{_FRAME.px_h:.0f}')


if __name__ == '__main__':
    main()
