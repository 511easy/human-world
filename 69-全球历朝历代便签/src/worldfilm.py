"""全球疆域演变 —— 照 65 的体例做全球版。

65 那一支是「全屏地图 + 年份读数 + 底部朝代条」，横屏、固定机位、
年份连续推进。本文件把同一套体例搬到全球：

    · 底图：全世界的陆地轮廓（Natural Earth，Robinson 投影），全片不动
    · 疆域：每年把 **当年所有政权** 填色 —— 中国用朱，其余用石青
    · 读数：年份在右上，大号；中国/全球两行事略在底部
    · 进度条：底部八段，表示处在哪个时段

**左上角整块留空**，这是用户第一条要求，HUD 一个像素都不放进去。

数据：
    · 世界疆域 —— historical-basemaps 的 31 个年份快照（GPL-3.0，近似边界）
    · 时间与事略 —— 39/11-中国与世界并行年表 的 116 行

跑：
    python src/worldfilm.py --preview 0-30
    python src/worldfilm.py
"""
import argparse
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'src'))

import mapdraw as MW  # noqa: E402
import table as T  # noqa: E402
import names as NM  # noqa: E402

W, H = 1920, 1080
FPS = 30
TOTAL = 900.0          # 全片 15 分钟：年份连续推进，每帧读数都不同
SAFE_TL = (0, 0, 620, 300)      # 左上禁区

# 颜色（与卡片同一套）
BG = (13, 12, 11)
PAPER = (232, 220, 196)
DIM = (150, 143, 130)
FAINT = (88, 84, 78)
RED = (176, 58, 42)
RED_FILL = (150, 54, 44)
RED_EDGE = (216, 140, 122)
BLUE_FILL = (52, 84, 112)
BLUE_EDGE = (120, 166, 198)
GOLD = (198, 154, 62)

_FONTS = {
    'song': [('/System/Library/Fonts/Supplemental/Songti.ttc', 2),
             ('/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc', 2)],
    'hei':  [('/System/Library/Fonts/Hiragino Sans GB.ttc', 0),
             ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 2)],
    'heim': [('/System/Library/Fonts/Hiragino Sans GB.ttc', 2),
             ('/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc', 2)],
}
_fc = {}


def F(kind, size):
    size = int(round(size))
    key = (kind, size)
    if key in _fc:
        return _fc[key]
    for path, idx in _FONTS[kind]:
        if os.path.exists(path):
            _fc[key] = ImageFont.truetype(path, size, index=idx)
            return _fc[key]
    raise SystemExit(f'找不到字体 {kind}')


CHAPTERS = [
    ('起源', -1600, -1200), ('轴心与帝国', -800, 200), ('宗教帝国', 200, 800),
    ('三洲并立', 800, 1200), ('打碎与重组', 1200, 1400), ('白银与火器', 1400, 1600),
    ('财政与工业', 1600, 1800), ('大分流', 1800, 1912),
]

def ynum(s):
    """'前 1600' -> -1600；'420–589' -> 420；'1911 / 1912' -> 1911。"""
    import re
    m = re.match(r'前\s*(\d+)', s)
    if m:
        return -int(m.group(1))
    m = re.search(r'(\d{3,4})', s)
    return int(m.group(1)) if m else None


def build_schedule(total=TOTAL):
    """年份连续推进的时间轴。

    为什么不再"一张卡 4 秒"：116 张卡就是 116 个离散时间点，
    平均每 30 年跳一次，且 16 行是跨几十上百年的区间（最长 420–589 跨 169 年）。
    观众看到的是"跳格"，不是"演变"。

    现在按 sqrt(年数) 加权分配时长 —— 和 65 同一条判断：
    按年数线性分，跨度 169 年的南北朝会吃掉一大块，可它只是一段；
    按段数平分，公元前那些几百年的段又短到看不清。sqrt 是实测折中。
    """
    import math
    rows = T.read_table()
    ys = [ynum(r['year']) for r in rows]
    n = len(rows)
    # 每段年数
    span = []
    for i in range(n):
        a = ys[i]
        b = ys[i + 1] if i + 1 < n else 1912
        span.append(max(b - a, 1))
    w = [math.sqrt(x) for x in span]
    sw = sum(w)
    durs = [total * x / sw for x in w]

    segs, t = [], 0.0
    for i, r in enumerate(rows):
        segs.append((t, t + durs[i], ys[i], (ys[i + 1] if i + 1 < n else 1912), r))
        t += durs[i]
    return segs, t


def card_at(segs, year):
    """这个年份落在哪一段（用于取文字与快照）。"""
    for t0, t1, a, b, r in segs:
        if a <= year < b or (year <= a and a == -1600):
            return r
    return segs[-1][4]


_land = None


def land_base():
    """全世界的陆地底图，1920×1080，透明底。只算一次。"""
    global _land
    if _land is None:
        # **edge=False**：陆地只填色、不勾线。
        # 第一版把"现代海岸线描边"与"历史政权描边"两套线都画上了 ——
        # 实测两套线分别 17,366 与 353,577 个像素，叠在同一张图上，
        # 肉眼看到的就是 **两张地图重合**（用户反复指的就是这个）。
        # 现在只保留政权边界这一套线，画面干净，也符合"看的是历史疆域"这件事。
        _land = MW.land(W, H, edge=False)
    return _land


_snap = {}


def snapshot(year):
    """最接近的世界快照。"""
    if year in _snap:
        return _snap[year]
    p = os.path.join(HERE, 'data/raw',
                     f'world_bc{-year}.geojson' if year < 0 else f'world_{year}.geojson')
    import json
    with open(p, encoding='utf-8') as fh:
        d = json.load(fh)
    _snap[year] = d
    return d


CN_NAMES = {x.lower() for x in
            ('Sinic', 'Zhou states', 'Qin', 'Han Empire', 'Han', 'Sui Empire',
             'Tang Empire', 'Song Empire', 'Great Khanate', 'Ming Chinese Empire',
             'Manchu Empire', 'Qing Empire', 'Sixteen Kingdoms', 'Jin', 'Jin Empire',
             'Northern Liang', 'Yue', 'Min-Yue', 'Nan-Yue', 'Wu', 'Zhoa', 'Xixia',
             'Liao', 'Goryeo')}

# 描边用**近白**而不是带色的浅蓝/浅朱。
# 65 的 ROLE_STYLE 里 edge 是 (255,248,230)——暖白。带色的描边会让整片图
# 泛出同一个色调，看起来像"一层半透明滤镜盖在地图上"，也就是"糊"的观感来源。
EDGE_MAIN = (255, 248, 230)
EDGE_OTHER = (236, 232, 220)

SS = 2          # 超采样倍数。1080p 下 2 倍足够，4K 时不必（像素密度已够）


def polity_layers(year, img_size, ss=SS):
    """把该年所有政权画成两层：中国 / 其余。返回 (中国层, 其余层, 标注点)。

    三条来自 `65-历代疆域演变/src/render.py` 的做法，第一版全都没做：

    1. **超采样（`_ss_for`）**：在 ss 倍大的画布上栅格化，再 LANCZOS 缩回来。
       PIL 的 polygon 不做抗锯齿，1 倍渲染时每个边界都是硬像素 —— 那就是"糊"。
    2. **按面积从大到小画**：大的先铺，小的压在上面。反过来的话，
       俄罗斯这种巨块会把旁边的小国盖掉。
    3. **描边用近白、线宽随分辨率放大**：带色描边会让整图泛同一个色调。

    另外必须和 `land()` 用同一个垂直位移：land() 把世界画进一张高 crop_h 的
    临时画布再居中贴到 h 高的画布（位移 (h-crop_h)/2），而 Frame.ring()
    直接给 0..crop_h 的坐标。第一版两边差 140 px，画面上就是同一张地图出现两次。
    """
    from mapdraw import Frame, _iter_rings, _split_ring

    W0, H0 = img_size
    W, H = W0 * ss, H0 * ss

    F = Frame(W, H)
    dy = (H - max(8, min(F.crop_h, H))) // 2
    F.oy += dy

    # ---- 先收集 + 按面积排序（大的先画）
    items = []
    for feat in snapshot(year)['features']:
        name = str(feat['properties'].get('NAME') or '')
        if not name:
            continue
        rings = []
        area = 0.0
        for ring in _iter_rings(feat['geometry']):
            for seg in _split_ring(ring):
                if len(seg) < 3:
                    continue
                pts = F.ring(seg)
                if len(pts) < 3:
                    continue
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                area = max(area, (max(xs) - min(xs)) * (max(ys) - min(ys)))
                rings.append(pts)
        if rings:
            items.append((area, rings, name))
    items.sort(key=lambda it: -it[0])      # 大的先画

    cn = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    rest = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dc, dr = ImageDraw.Draw(cn), ImageDraw.Draw(rest)

    # ---- 填充
    for _area, rings, name in items:
        is_cn = name.lower() in CN_NAMES
        d = dc if is_cn else dr
        fill = RED_FILL if is_cn else polity_color(name)
        a = 232 if is_cn else 214
        for pts in rings:
            d.polygon(pts, fill=fill + (a,))

    # ---- 描边（近白，线宽按 ss 放大，保证缩小后视觉粗细一致）
    lw_cn = max(1, int(round(2.6 * ss)))
    lw_rest = max(1, int(round(1.7 * ss)))
    for _area, rings, name in items:
        is_cn = name.lower() in CN_NAMES
        d = ImageDraw.Draw(cn if is_cn else rest)
        col = EDGE_MAIN if is_cn else EDGE_OTHER
        a = 246 if is_cn else 188
        lw = lw_cn if is_cn else lw_rest
        for pts in rings:
            d.line(pts + [pts[0]], fill=col + (a,), width=lw, joint='curve')

    if ss > 1:
        cn = cn.resize((W0, H0), Image.LANCZOS)
        rest = rest.resize((W0, H0), Image.LANCZOS)

    # 标注点用**输出尺寸**的 Frame 算，和上面 ss 画布无关
    F0 = Frame(W0, H0)
    F0.oy += (H0 - max(8, min(F0.crop_h, H0))) // 2
    labels = polity_labels(year, F0, CN_NAMES)
    return cn, rest, labels


def _bbox_center(pts):
    xs, ys = pts[:, 0], pts[:, 1]
    return float((xs.min() + xs.max()) / 2.0), float((ys.min() + ys.max()) / 2.0)


def _in_poly(pts, x, y):
    """射线法判断点是否在多边形内。"""
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < xin:
                inside = not inside
    return inside


def _inside_point(pts, cx, cy):
    """在本国境内找一个离 (cx, cy) 最近的点。

    为什么需要它：印加那种月牙形沿海国，多边形重心落在太平洋里，
    标注就飘到海上了。做法是在多边形内部按网格采样，取离重心最近的样本。
    """
    if _in_poly(pts, cx, cy):
        return cx, cy
    xs, ys = pts[:, 0], pts[:, 1]
    x0, x1 = float(xs.min()), float(xs.max())
    y0, y1 = float(ys.min()), float(ys.max())
    step = max(2.0, min(x1 - x0, y1 - y0) / 24.0)
    best, bd = (cx, cy), float('inf')
    y = y0
    while y <= y1:
        x = x0
        while x <= x1:
            if _in_poly(pts, x, y):
                d = (x - cx) ** 2 + (y - cy) ** 2
                if d < bd:
                    bd, best = d, (x, y)
            x += step
        y += step
    return best


def polity_labels(year, F, cn_names):
    """各政权的标注点：取**最大那块多边形**的内部一点，太小的不标。

    两个坑（都实测撞过）：
      · 用整个政权的重心不行 —— `Manchu Empire` 横跨万里，重心在西伯利亚无人区；
        所以取最大块多边形。
      · 用最大块的重心也不行 —— 印加是月牙形，重心在太平洋里。所以最后再
        做一次"点是否在本国境内"的判断，不在就取境内离重心最近的样本点。
    """
    from mapdraw import _iter_rings, _split_ring
    out = []
    min_area = (F.w * F.h) * 0.0009      # 小于画幅 0.09% 的不标

    for feat in snapshot(year)['features']:
        name = str(feat['properties'].get('NAME') or '')
        cn = NM.NAME_CN.get(name)
        if not cn:
            continue

        best = None                       # (面积, pts)
        for ring in _iter_rings(feat['geometry']):
            if len(ring) < 6:
                continue
            pts = np.asarray(F.ring(ring), float)
            if len(pts) < 6:
                continue
            xs, ys = pts[:, 0], pts[:, 1]
            area = abs(float(np.dot(xs, np.roll(ys, 1)) -
                             np.dot(ys, np.roll(xs, 1)))) / 2.0
            if best is None or area > best[0]:
                best = (area, pts)

        if not best or best[0] < min_area:
            continue

        cx, cy = _bbox_center(best[1])
        lx, ly = _inside_point(best[1], cx, cy)
        # 第 5 项是面积：放置名字时要按"中国优先、其次面积大者"排序，
        # 否则 886 个名字谁也压谁。
        out.append((lx, ly, cn, name.lower() in cn_names, float(best[0])))

    return out


def _label_priority(labels, snap=None):
    """标注的放置顺序：中国各代在前，同档按面积降序。

    为什么需要顺序：`polity_labels` 是照快照 `features` 的原序遍历的，
    和面积无关 —— 原顺序其实是上游 GeoJSON 的落盘顺序。
    补译名之前全片只有 244 个名字，直接画还看得过去；
    实测补到 886 个之后，不排序又不避让就会叠成一团。
    """
    def key(it):
        is_cn = bool(it[3])
        area = float(it[4]) if len(it) > 4 and it[4] is not None else 0.0
        return (0 if is_cn else 1, -area)
    return sorted(labels, key=key)


def vignette_mask():
    key = (W, H)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot((xx - W / 2) / (W * 0.62), (yy - H / 2) / (H * 0.62))
    return np.clip(1.0 - 0.52 * np.clip(r - 0.40, 0, None) ** 1.5, 0, 1)[:, :, None]


_VIG = None


_MAP_CACHE = {}


def polity_color(name):
    """按政权名分配一个确定的颜色（同一个名字永远同一个色）。

    为什么必须这样做：第一版所有非中国政权都用同一个 BLUE_FILL，
    实测地图区 99% 的像素是同一种 RGB(43,63,77) —— 一整片蓝，
    分不出谁是谁，看起来就是"地图上只有一个中国，其他都没有"。
    65 的做法是每政权一色，这里照同一思路：
      · 中国固定朱红（它是主角）
      · 其余用低饱和的冷/暖色轮，相邻政权不撞色
      · 明度统一压到"比陆地亮、比文字暗"的区间，不抢注意力
    """
    import colorsys
    h = 0
    for ch in name:
        h = (h * 131 + ord(ch)) & 0xFFFFFF
    hue = (h % 360) / 360.0
    # 饱和度 0.30–0.52，明度 0.34–0.52：能分辨，但不至于变调色盘
    sat = 0.30 + ((h >> 8) % 23) / 100.0
    val = 0.34 + ((h >> 16) % 19) / 100.0
    r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
    return int(r * 255), int(g * 255), int(b * 255)


def map_plate(snap):
    """某个快照年的地图底板（陆地 + 政权 + 标注 + 暗角），缓存。

    为什么必须缓存：全片 27000 帧，但地图只随 **31 个快照** 变化。
    第一版每帧都重画几千个多边形，实测 25 ms/帧 → 全片 11 分钟；
    缓存之后每帧只合成一张现成图 + 画文字，约 3 ms。
    """
    if snap in _MAP_CACHE:
        return _MAP_CACHE[snap]
    global _VIG
    if _VIG is None:
        _VIG = vignette_mask()
    plate = Image.new('RGB', (W, H), BG)
    cn_l, rest_l, labels = polity_layers(snap, (W, H))
    im = Image.alpha_composite(plate.convert('RGBA'), land_base())
    im = Image.alpha_composite(im, rest_l)
    im = Image.alpha_composite(im, cn_l)
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    do = ImageDraw.Draw(ov)
    f_lab = F('song', 20)
    # 避让：名字不许互相压。
    # 补译名之前这里只有 244 个名字，直接画还看得过去；补到 886 之后
    # 不避让就会叠成一团。所以按"中国优先、其次面积大者"的顺序放，
    # 框与框相交就放弃这一个 —— 宁可少写一个名字，也不让两个字糊在一起。
    placed = []
    for lx, ly, txt, is_cn, _area in _label_priority(labels, snap):
        if lx < 8 or lx > W - 8 or ly < 8 or ly > H - 8:
            continue
        tw = do.textlength(txt, font=f_lab)
        box = (lx - tw / 2 - 4, ly - 13, lx + tw / 2 + 4, ly + 13)
        # **左上禁区一个字都不许进。**
        # 这是用户明说的第一条要求（"左上角不要加任何的字"），
        # 它管的不只是 HUD，地图上的政权名也算字。
        # 实测：补译名把标注从 244 涨到 886 之后，阿拉斯加与白令海一带的
        # 生业底块名字（"北极海兽猎人""亚寒带林狩猎采集者"）正好落进
        # (0,0)-(620,300)，31 个快照里有 30 个中招、共 184 处。
        # 旧版只标 244 个名字时是 0 处 —— 也就是说这是我补译名时带进来的回归。
        if (box[0] < SAFE_TL[2] and box[2] > SAFE_TL[0] and
                box[1] < SAFE_TL[3] and box[3] > SAFE_TL[1]):
            continue
        if any(not (box[2] < b[0] or b[2] < box[0] or box[3] < b[1] or b[3] < box[1])
               for b in placed):
            continue
        placed.append(box)
        col = (255, 210, 196, 245) if is_cn else (198, 220, 232, 200)
        do.text((lx, ly), txt, font=f_lab, fill=col, anchor='mm',
                stroke_width=2, stroke_fill=(10, 9, 8, 215))
    im = Image.alpha_composite(im, ov).convert('RGB')
    a = np.asarray(im).astype(np.float32) * _VIG
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    _MAP_CACHE[snap] = out
    return out


def render_frame(year, card, idx=0, total=0):
    """一帧 = 缓存好的地图底板 + 年份读数 + 两行事略 + 进度条。"""
    snap = snap_year(year)
    im = map_plate(snap).copy()
    d = ImageDraw.Draw(im)

    # ---- 右上：标题 + 连续年份（左上整块留空）
    d.text((W - 72, 52), '全 球 疆 域 演 变', font=F('song', 30), fill=PAPER,
           anchor='ra')
    d.text((W - 72, 96), '编年体 · 前 1600 — 1911', font=F('hei', 21), fill=FAINT,
           anchor='ra')

    ytxt = fmt_year(year)
    fs = 86
    while fs > 40 and d.textlength(ytxt, font=F('heim', fs)) > 720:
        fs -= 4
    d.text((W - 72, 150), ytxt, font=F('heim', fs), fill=PAPER, anchor='ra')

    # ---- 底部：中国 / 全球 两行
    yb = H - 96
    d.text((72, yb - 74), '中 国', font=F('hei', 22), fill=RED, anchor='la')
    d.text((162, yb - 78), T.plain(card['china'])[:50], font=F('song', 30),
           fill=PAPER, anchor='la')
    d.text((72, yb - 24), '全 球', font=F('hei', 22), fill=BLUE_EDGE, anchor='la')
    d.text((162, yb - 28), T.plain(card['world'])[:54], font=F('song', 30),
           fill=PAPER, anchor='la')

    # ---- 进度条：八段，按年份点亮
    n = len(CHAPTERS)
    gap = 8
    bw = (W - 144 - gap * (n - 1)) / n
    cur = 0
    for i, (_nm, a, b) in enumerate(CHAPTERS):
        if a <= year < b:
            cur = i
    for i in range(n):
        x0 = 72 + i * (bw + gap)
        col = GOLD if i == cur else (RED if i < cur else (46, 44, 41))
        d.rectangle([x0, H - 44, x0 + bw, H - 40], fill=col)

    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=None)
    ap.add_argument('--preview', default=None, help='如 0-30（秒）')
    ap.add_argument('--crf', type=int, default=22)
    ap.add_argument('--total', type=float, default=TOTAL)
    args = ap.parse_args()

    segs, total = build_schedule(args.total)
    n_frames = int(round(total * FPS))
    print(f'{len(segs)} 个文字节点，{n_frames} 帧，总长 {total:.1f}s')
    print(f'年份 {segs[0][2]} → {segs[-1][3]}，每秒推进 '
          f'{(segs[-1][3] - segs[0][2]) / total:.2f} 年')

    out = args.out or os.path.join(HERE, 'out', '全球疆域演变.mp4')
    os.makedirs(os.path.dirname(out), exist_ok=True)

    f0, f1 = 0, n_frames
    if args.preview:
        a, b = [float(x) for x in args.preview.split('-')]
        f0, f1 = int(a * FPS), int(b * FPS)

    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
           '-i', '-', '-an',
           '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'stillimage',
           '-crf', str(args.crf), '-pix_fmt', 'yuv420p', '-g', str(FPS * 5),
           '-movflags', '+faststart', out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    t0 = time.time()
    for fi in range(f0, f1):
        t = fi / float(FPS)
        # 这一段覆盖的年份区间
        seg = segs[-1]
        for sg in segs:
            if sg[0] <= t < sg[1]:
                seg = sg
                break
        t0s, t1s, ya, yb, row = seg
        # 年份在该段内线性插值 —— 读数连续流动，不是跳格
        p = 0.0 if t1s <= t0s else (t - t0s) / (t1s - t0s)
        year = int(round(ya + (yb - ya) * p))
        fr = render_frame(year, row, fi, n_frames)
        proc.stdin.write(np.asarray(fr, dtype=np.uint8).tobytes())
        if fi % (FPS * 30) == 0:
            el = time.time() - t0
            done = fi - f0 + 1
            eta = el / done * ((f1 - f0) - done)
            print(f'  {done}/{(f1 - f0)}  {fmt_year(year):>10}  '
                  f'{el:6.1f}s  eta {eta:6.1f}s', flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit('ffmpeg 失败')
    print(f'wrote {out}  {os.path.getsize(out)/1048576:.1f} MB')

def snap_year(year):
    """最近的世界快照年份（31 个之一）。"""
    import json
    global _SNAP_LIST
    try:
        _SNAP_LIST
    except NameError:
        d = json.load(open(os.path.join(HERE, 'data/name_index.json'), encoding='utf-8'))
        _SNAP_LIST = sorted(int(k) for k in d)
    return min(_SNAP_LIST, key=lambda y: (abs(y - year), -y))


def fmt_year(y):
    if y < 0:
        return f'前 {-y}'
    return str(y)


if __name__ == "__main__":
    main()
