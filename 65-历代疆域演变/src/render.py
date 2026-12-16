"""渲染器：把某一秒画成一帧。

分工（也是性能的关键）：
  · 地形底图一张（5120×2880，2 倍于输出的 2560×1440），启动时读入；
  · 每个阶段的"地图层"（底图 + 疆域 + 标注 + 现代国界）按阶段栅格化一次并缓存，
    阶段内部每帧只做混合；
  · 全片固定机位 —— 这是"版图可比较"的前提，不能用推拉代替冲击力；
  · 换朝时的冲击力靠**光效与动效**给：爆闪 + 朝代名砸入 + 画面提亮脉冲。

合成顺序就是可读性顺序：
    地形 -> 疆域填充 -> 疆域描边 -> 今国界虚线 -> 地名 -> 版式（单行 HUD）
"""
import json
import math
import os
import sys
from collections import OrderedDict

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import beatmap as BM  # noqa: E402
from proj import Camera, inset_rect, project, rings_of, safe_rect, simplify  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SONG = '/System/Library/Fonts/Supplemental/Songti.ttc'
HEI = '/System/Library/Fonts/Hiragino Sans GB.ttc'

INK = (16, 14, 12)
GOLD = (198, 154, 62)
ACCENT = (176, 58, 42)
NEUTRAL = (128, 122, 112)
MODERN = (150, 226, 236)      # 今国界：冷青，与所有历史色块的暖色系区分开


# ---------------------------------------------------------------- 朝代色卡
# 为什么不直接用数据里的 tint：实测上游给的色值有相当一部分是"接近地形灰"的暗色
# （战国 #3d3934、秦 #5a554f），压在灰绿地形上几乎分辨不出来。换朝时观众只会觉得
# "画面动了一下"，感觉不到"改朝换代"——这正是"颜色变化没有冲击力"的根因。
#
# 这里按朝代名重定一套色卡，两条原则：
#   1. 相邻朝代色相必须拉开（至少 40°）或明度必须拉开；
#   2. 取色尽量贴合该朝的史实与器物印象（秦尚黑水德、明尚火德朱、清用明黄），
#      这样颜色本身也带信息，不是随便上色。
# 键是"朝代名"，所以夏的三个阶段、周的两个阶段自动同色 —— 观众认的是朝代，
# 不该因为中间多切了一个快照就换颜色。
DYNASTY_COLORS = {
    '夏':        (0xB8, 0x43, 0x2F),   # 朱砂
    '商':        (0xC9, 0x8A, 0x1F),   # 琥珀
    '周':        (0x6E, 0x8B, 0x3D),   # 苔绿
    '春秋':      (0x2E, 0x8B, 0x7A),   # 松石
    '战国':      (0x2F, 0x6E, 0x8F),   # 靛青
    '秦':        (0x44, 0x4A, 0x56),   # 玄墨（秦尚黑，水德）
    '西汉':      (0xA9, 0x3B, 0x4A),   # 绛红
    '东汉':      (0xD2, 0x69, 0x1E),   # 赤橙
    '三国':      (0x4A, 0x7A, 0x9B),   # 石板蓝
    '西晋':      (0xB8, 0x86, 0x0B),   # 土黄
    '东晋十六国': (0x7B, 0x5E, 0xA7),   # 紫
    '南北朝':    (0x4F, 0x8A, 0x7D),   # 青绿
    '隋':        (0x35, 0x62, 0x83),   # 石青
    '唐':        (0xD9, 0x8E, 0x1F),   # 橙金（盛世）
    '五代十国':  (0x8B, 0x5A, 0x3C),   # 褐
    '北宋':      (0x5E, 0x8C, 0x5A),   # 竹青
    '南宋':      (0x36, 0x93, 0x86),   # 湖绿
    '元':        (0x45, 0x61, 0x7F),   # 苍蓝（蒙古尚蓝）
    '明':        (0xC0, 0x39, 0x2B),   # 朱红（明尚火德）
    '清':        (0xE8, 0xC3, 0x3A),   # 明黄（黄龙旗）
}

# 没在色卡里的政权（割据、邻邦）沿用数据里的 tint，但要提亮，否则和地形糊在一起
FALLBACK_TINT = True

# 角色的画法。宽度不写死像素 —— 乘 self.u（= 画面高/1080），
# 这样 1080p 和 1440p 的线条视觉粗细一致。
#
# alpha 值调高过一轮：原来 main=150 时，半透明色块压在灰绿地形上会"发灰"，
# 相邻朝代的色相差异被地形底色吃掉，换朝时观众感觉不到颜色变了。
# 现在 main=192，地形仍透得出来（这是这套图的风格），但色块本身足够醒目。
ROLE_STYLE = {
    'main':         dict(alpha=192, edge=(255, 248, 230, 245), width=3.4, label=1.00),
    'rival':        dict(alpha=170, edge=(255, 248, 230, 215), width=2.4, label=0.72),
    'protectorate': dict(alpha=132, edge=(255, 248, 230, 190), width=2.0, label=0.62),
    'region':       dict(alpha=0,   edge=(255, 250, 240, 74),  width=1.0, label=0.33),
    'neighbor':     dict(alpha=74,  edge=(255, 250, 240, 120), width=1.3, label=0.52),
}


def hex2rgb(h, default=NEUTRAL):
    if not h:
        return default
    h = h.lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def boost(rgb, k=1.0):
    """略微提饱和，让半透明色块在灰绿地形上仍然分得开。"""
    a = np.array(rgb, float)
    g = a.mean()
    return tuple(int(np.clip(v, 0, 255)) for v in (g + (a - g) * k))


def polygon_centroid(ring):
    x, y = ring[:, 0], ring[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cr = x * y1 - x1 * y
    s = cr.sum()
    if abs(s) < 1e-9:
        return float(x.mean()), float(y.mean())
    return float(((x + x1) * cr).sum() / (3 * s)), float(((y + y1) * cr).sum() / (3 * s))


class Renderer:
    @staticmethod
    def _find_base(W):
        """找可用的底图。

        **优先精确匹配输出尺寸。** 相机全片固定（见 `_plan_cameras`），底图不需要
        留推近余量；拿一张大图缩下来只会多一次重采样，每次重采样都在软化画面。
        所以有 `base_<W>x<H>.png` 就直接用，没有才退到最近的同比例尺寸。

        底图必须和输出尺寸同比例，否则地形与矢量会错位。
        """
        exact = os.path.join(HERE, f'out/base_{W}x{W*9//16}.png')
        if os.path.exists(exact):
            return exact
        cands = []
        for f in os.listdir(os.path.join(HERE, 'out')):
            if f.startswith('base_') and f.endswith('.png'):
                try:
                    w, h = (int(x) for x in f[5:-4].split('x'))
                except ValueError:
                    continue
                if abs(w / h - 16 / 9) < 1e-3:
                    cands.append((w, os.path.join(HERE, 'out', f)))
        if not cands:
            raise FileNotFoundError(
                f'没有可用的底图；先跑 python src/basemap.py {W} {W*9//16}')
        # 优先"不小于输出"的最小一张：略大一点靠双线性缩，比放大糊图好；
        # 都不够大就用最大的那张。
        big = [c for c in cands if c[0] >= W]
        best = min(big, key=lambda t: t[0]) if big else max(cands, key=lambda t: t[0])
        print(f'warn: 没有 base_{W}x{W*9//16}.png，改用 '
              f'{os.path.basename(best[1])}')
        return best[1]

    def __init__(self, W=2560, H=1440, schedule=None, sched_path=None):
        self.W, self.H = W, H

        bpath = self._find_base(W)
        base = Image.open(bpath).convert('RGB')
        self.base_img = base
        self.base_wh = base.size
        bwx, bwy, bscale, bw, bh = np.load(bpath.replace('.png', '_cam.npy'))
        self.base_cam = Camera(float(bwx), float(bwy), float(bscale), int(bw), int(bh))

        # 地形起伏图（底图同尺寸的灰度阴影）。用来给疆域填充也加上起伏 ——
        # 主政权 alpha=192 意味着底图只剩 25% 可见，光靠"透出一点底图"永远看不到山。
        # 把起伏乘进填充色本身，颜色是纯的、山也还在。
        spath = bpath.replace('.png', '_shade.png')
        self.shade_img = Image.open(spath).convert('L') if os.path.exists(spath) else None

        if schedule is None:
            path = sched_path or os.path.join(HERE, 'out/schedule.json')
            with open(path, encoding='utf-8') as fh:
                payload = json.load(fh)
            self.meta = payload['meta']
            self.sched = [dict(t0=s['t0'], t1=s['t1'], y0=s['y0'], y1=s['y1'],
                               row=((s['y0'], s['y1'], s['file'], s['key'], s['title'],
                                     s['span'], s['cap'], s['title'])))
                          for s in payload['schedule']]
        else:
            self.sched, self.meta = schedule, {}

        self._cache = OrderedDict()
        self._feat_cache = {}
        self._fonts = {}
        self._base_cache = {}
        self._shade_cache = {}

        # 版式单位：所有字号、线宽、边距都乘以它。这样同一套代码在 1080p 和 1440p
        # 下出来的画面"看起来一样"，只是更清晰 —— 而不是 1440p 里字变小了。
        self.u = self.H / 1080.0

        self.modern = self._load_modern()
        self.inset = self._load_inset()
        self._inset_px_cache = None
        self._vig_cache = None
        self.cameras = self._plan_cameras()

    # ------------------------------------------------------------ 现代疆界
    def _load_modern(self):
        """当代中国国界（含九段线）。文件不存在就返回 None，渲染时自动跳过。

        这是全片唯一常驻的地理参照物：历史色块再怎么变，观众都能指着这一圈虚线说
        "现在是这么多"。没有它，观众只能看到颜色在动，说不出涨缩。
        """
        path = os.path.join(HERE, 'data/modern_cn.json')
        if not os.path.exists(path):
            print('warn: data/modern_cn.json 不存在，跳过今国界层')
            return None
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)

    # ------------------------------------------------------------ 字体
    def font(self, path, size, index=0):
        key = (path, int(size), index)
        f = self._fonts.get(key)
        if f is None:
            f = ImageFont.truetype(path, max(int(size), 6), index=index)
            self._fonts[key] = f
        return f

    # ------------------------------------------------------------ 相机
    def _phase_bbox(self, path):
        """主政权（含护府）的经纬度包围盒；没有就退回整个东亚。"""
        d = self._features(path)
        rings = []
        for f in d['features']:
            p = f.get('properties', {})
            if p.get('layer') != 'polity':
                continue
            if p.get('role') not in ('main', 'protectorate', 'rival'):
                continue
            for ring, hole in rings_of(f.get('geometry')):
                if hole or len(ring) < 3:
                    continue
                rings.append(ring)
                if p.get('role') == 'main':
                    break
        if not rings:
            return None
        allr = np.vstack(rings) if len(rings) > 1 else rings[0]
        return (float(np.percentile(allr[:, 0], 0.5)), float(np.percentile(allr[:, 0], 99.5)),
                float(np.percentile(allr[:, 1], 0.5)), float(np.percentile(allr[:, 1], 99.5)))

    def _plan_cameras(self):
        """全片一个固定机位，且必须与底图完全同源。

        这是这个片子最关键的视觉约定：**不能按朝代缩放**。参考视频全程用的是同一个
        取景框，正因为取景不变，观众才能直接比较"秦有多大、唐有多大、元有多大"。
        一旦按政权包围盒自动缩放，小政权会被放大到填满画面，版图的涨缩就看不出来了。

        做法是从底图存的相机直接换算，而不是重新算一遍 —— 后者只要 SAFE_RECT_FRAC
        或 CN_BBOX 有一处不一致，地形和疆域就会整体平移几个像素。
        """
        bc = self.base_cam
        k = self.W / float(bc.w)
        fixed = Camera(bc.wx, bc.wy, bc.scale * k, self.W, self.H)
        return [Camera(fixed.wx, fixed.wy, fixed.scale, self.W, self.H)
                for _ in self.sched]

    # ------------------------------------------------------------ 数据
    def _features(self, path):
        d = self._feat_cache.get(path)
        if d is None:
            with open(path, encoding='utf-8') as fh:
                d = json.load(fh)
            self._feat_cache[path] = d
        return d

    # ------------------------------------------------------------ 底图
    def _base_for(self, cam):
        """把 4K 底图按相机重采样到输出尺寸（每阶段一次）。"""
        key = (round(cam.wx, 3), round(cam.wy, 3), round(cam.scale, 5))
        hit = self._base_cache.get(key)
        if hit is not None:
            return hit
        bc = self.base_cam
        k = bc.scale / cam.scale          # 输出 1 px -> 底图多少 px
        # p_base = k*(p_out - out/2) + (cam.world - base.world)*bc.scale + base/2
        tx = (cam.wx - bc.wx) * bc.scale + bc.w / 2.0 - k * (self.W / 2.0)
        ty = (cam.wy - bc.wy) * bc.scale + bc.h / 2.0 - k * (self.H / 2.0)
        out = self.base_img.transform(
            (self.W, self.H), Image.AFFINE, (k, 0, tx, 0, k, ty),
            resample=Image.BICUBIC)
        arr = np.asarray(out, np.float32) / 255.0
        if len(self._base_cache) > 8:
            self._base_cache.pop()
        self._base_cache[key] = arr
        return arr

    def _shade_for(self, cam):
        """把山体阴影按同一相机重采样到输出尺寸，返回 [0,1] 灰度。

        与 _base_for 用完全相同的仿射参数 —— 两层的山脊必须逐像素对齐，否则疆域
        色块上的起伏会和底图的起伏错位，看起来像重影。
        """
        if self.shade_img is None:
            return None
        key = ('sh', round(cam.wx, 3), round(cam.wy, 3), round(cam.scale, 5))
        hit = self._shade_cache.get(key)
        if hit is not None:
            return hit
        bc = self.base_cam
        k = bc.scale / cam.scale
        tx = (cam.wx - bc.wx) * bc.scale + bc.w / 2.0 - k * (self.W / 2.0)
        ty = (cam.wy - bc.wy) * bc.scale + bc.h / 2.0 - k * (self.H / 2.0)
        out = self.shade_img.transform(
            (self.W, self.H), Image.AFFINE, (k, 0, tx, 0, k, ty),
            resample=Image.BILINEAR)
        arr = np.asarray(out, np.float32) / 255.0
        if len(self._shade_cache) > 8:
            self._shade_cache.pop()
        self._shade_cache[key] = arr
        return arr

    # ------------------------------------------------------------ 南海诸岛附图
    def _load_inset(self):
        """装载附图底图（一次）。找不到就返回 None，渲染时跳过。

        文件名带尺寸（inset_<W>x<H>.png），而宽度是由数据宽高比推出的，
        所以不能写死名字 —— 扫目录找最大的那张。
        """
        cands = []
        for f in os.listdir(os.path.join(HERE, 'out')):
            if f.startswith('inset_') and f.endswith('.png'):
                try:
                    w, h = (int(x) for x in f[6:-4].split('x'))
                except ValueError:
                    continue
                cands.append((h, w, os.path.join(HERE, 'out', f)))
        if not cands:
            print('warn: 附图底图不存在，跳过南海诸岛附图')
            return None
        cands.sort(reverse=True)
        path = cands[0][2]
        img = Image.open(path).convert('RGB')
        wx, wy, sc, bw, bh = np.load(path.replace('.png', '_cam.npy'))
        cam = Camera(float(wx), float(wy), float(sc), int(bw), int(bh))
        return dict(img=img, cam=cam, wh=(int(bw), int(bh)))

    def _inset_px(self):
        """附图的整数像素矩形 (x0, y0, x1, y1)。

        必须只算一次、两边共用：早先 inset_layer 用 int(round(iy1-iy0)) 得到 518，
        而 composite_inset 用 int(round(iy1)) - int(round(iy0)) 得到 519，
        相差 1 像素直接导致 broadcast 报错。先取整再相减，是唯一稳妥的顺序。
        """
        r = self._inset_px_cache
        if r is None:
            x0, y0, x1, y1 = inset_rect(self.W, self.H)
            r = (int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1)))
            self._inset_px_cache = r
        return r

    def inset_layer(self):
        """右下角的南海诸岛附图（完全静态，只算一次）。

        为什么用附图而不是把南海塞进主图：中国南北跨 50 个纬度，在 Albers 下
        是宽高比 0.87 的"高瘦"形状。塞进 16:9 画幅，要么主体缩到 34.6% 宽、
        要么九段线被 HUD 切掉 —— 这是几何必然。中国标准地图的做法就是加附图，
        这里照做：主图画大陆（占宽 62%），附图单独呈现南海诸岛与九段线。

        附图里只画今国界，不画历史疆域：这个范围在历史上极少出现需要表达的
        政权变化，而保持它是一张纯"参照图"反而更清楚。
        """
        key = ('inset',)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        if self.inset is None:
            self._cache[key] = None
            return None

        ix0, iy0, ix1, iy1 = self._inset_px()
        iw, ih = ix1 - ix0, iy1 - iy0
        src = self.inset['img']
        cam = self.inset['cam']

        # 底图：按附图宽高比裁切，避免拉伸变形
        want = iw / float(ih)
        sw, sh = src.size
        if sw / sh > want:          # 源更宽 -> 裁左右
            nw = int(round(sh * want))
            box = ((sw - nw) // 2, 0, (sw - nw) // 2 + nw, sh)
        else:                       # 源更高 -> 裁上下
            nh = int(round(sw / want))
            box = (0, (sh - nh) // 2, sw, (sh - nh) // 2 + nh)
        base = src.crop(box).resize((iw, ih), Image.LANCZOS)

        # 今国界（含九段线）画在这张小画布上
        lay = Image.new('RGBA', (iw, ih), (0, 0, 0, 0))
        dr = ImageDraw.Draw(lay, 'RGBA')
        if self.modern is not None:
            sc = cam.scale * (iw / float(src.width))
            icam = Camera(cam.wx, cam.wy, sc, iw, ih)
            w = max(2, int(round(2.0 * self.u)))
            dash, gap = float(7 * self.u), float(4.5 * self.u)

            def to_screen(line):
                a = np.asarray(line, float)
                if len(a) < 2:
                    return None
                xs, ys = project(a[:, 0], a[:, 1])
                sx, sy = icam.to_screen(xs, ys)
                return np.column_stack([sx, sy])

            for line in self.modern['nine_dash']:
                pts = to_screen(line)
                if pts is not None:
                    self._dash_line(dr, pts, (10, 24, 30, 130),
                                    w + max(1, int(1.6 * self.u)), dash, gap)
            for line in self.modern['nine_dash']:
                pts = to_screen(line)
                if pts is not None:
                    self._dash_line(dr, pts, MODERN + (245,),
                                    w + max(1, int(0.6 * self.u)), dash, gap)

        out = Image.alpha_composite(base.convert('RGBA'), lay)

        # 边框 + 标题：明确告诉观众这是"附图"，不是地图的一部分
        dr = ImageDraw.Draw(out, 'RGBA')
        bw_px = max(2, int(round(1.8 * self.u)))
        dr.rectangle([0, 0, iw - 1, ih - 1], outline=MODERN + (170,), width=bw_px)
        f = self.font(HEI, 15 * self.u, 2)
        label = '南海诸岛'
        tw = dr.textlength(label, font=f)
        dr.rectangle([0, 0, tw + 16 * self.u, 26 * self.u], fill=(8, 18, 24, 195))
        dr.text((8 * self.u, 13 * self.u), label, font=f, anchor='lm',
                fill=(198, 230, 238, 235))

        arr = np.asarray(out, np.float32) / 255.0
        self._cache[key] = arr
        return arr

    def composite_inset(self, arr):
        """把附图叠到画面上。arr 是 HxWx3 的 np 数组（会被就地修改）。"""
        ins = self.inset_layer()
        if ins is None:
            return arr
        x0, y0, x1, y1 = self._inset_px()
        h, w = y1 - y0, x1 - x0
        if h <= 0 or w <= 0:
            return arr
        crop = ins[:h, :w]
        a = crop[..., 3:4]
        arr[y0:y1, x0:x1] = arr[y0:y1, x0:x1] * (1 - a) + crop[..., :3] * a
        return arr

    # ------------------------------------------------------------ 疆域层
    def _color_of(self, p, dynasty=None, rank=0):
        """决定一个要素的填充色。

        为什么需要 dynasty 参数：春秋战国的"主政权"在数据里是「晋」「楚」「魏」
        这些**国名**，不是朝代名。如果按政权名查色卡，每个国都会撞到不同的颜色，
        整个时期变成调色盘，换朝时反而没有统一的主色相变化。

        所以规则是：
          · 当前朝代的**主政权**（rank=0）用该朝代的色卡颜色；
          · 同期的割据政权（rank>0）用同色相、不同明暗的变体 —— 一眼能看出
            "这些是同一个时期的势力"，同时又能区分彼此；
          · 邻邦一律暖灰，只作地理背景，不参与配色竞争。
        """
        role = p.get('role')
        title = p.get('title') or ''

        if role == 'neighbor':
            return NEUTRAL

        base = None
        if dynasty:
            base = DYNASTY_COLORS.get(dynasty)
            if base is None:
                for name, rgb in DYNASTY_COLORS.items():
                    if name in dynasty or dynasty in name:
                        base = rgb
                        break
        if base is None:
            # 没有朝代信息（例如某些纯邻邦快照）：按政权名兜底
            if title in DYNASTY_COLORS:
                base = DYNASTY_COLORS[title]
            else:
                for name, rgb in DYNASTY_COLORS.items():
                    if name in title or title in name:
                        base = rgb
                        break
        if base is None:
            return boost(hex2rgb(p.get('tint')), 1.10)

        if rank <= 0:
            return base
        # 同色相、不同明暗：交替提亮/压暗，步长随序号增长但收敛
        k = 1.0 + 0.26 * ((rank % 3) - 1) + 0.07 * (rank // 3)
        return tuple(int(np.clip(v * k, 0, 255)) for v in base)

    def _ss_for(self, base_ss=2):
        """超采样倍数：输出越小越需要，输出已是 4K 时就不必了。

        背景：疆域层是在 ss 倍大的画布上栅格化再缩回来的，用来消除硬边锯齿。
        1080p/1440p 下 ss=2 很值；但 4K 输出时 ss=2 会临时申请 15360×8640 的
        float32 缓冲（约 2 GB），既慢又容易把内存顶掉。4K 的像素密度本身已经
        远超需要，用 ss=1 质量没有可见损失。
        """
        if self.W >= 3600:
            return 1
        return base_ss

    def _overlay(self, path, cam, ss=None, dynasty=None):
        ss = self._ss_for() if ss is None else ss
        key = ('ov', path, round(cam.wx, 3), round(cam.wy, 3), round(cam.scale, 5),
               ss, dynasty)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        W, H = self.W * ss, self.H * ss
        sc = Camera(cam.wx, cam.wy, cam.scale * ss, W, H)
        # 起伏层：在输出尺寸上取，超采样时再放大到 ss 倍画布。
        # 不能直接在 ss 画布上重采样底图 —— 那要多算一遍 4 倍的仿射，而山脊的
        # 频率远低于像素，放大后仍然对得上（描边才是需要 ss 的东西）。
        shade = self._shade_for(cam)
        if shade is not None and ss > 1:
            shade = np.asarray(
                Image.fromarray((shade * 255).astype(np.uint8)).resize(
                    (W, H), Image.BILINEAR), np.float32) / 255.0
        data = self._features(path)

        items = []
        for f in data['features']:
            geom = f.get('geometry')
            if not geom:
                continue
            p = f['properties']
            role = p.get('role') or ('neighbor' if p.get('layer') == 'neighbor' else 'rival')
            rs = rings_of(geom)
            if not rs:
                continue
            xs, ys = project(rs[0][0][:, 0], rs[0][0][:, 1])
            area = float((xs.max() - xs.min()) * (ys.max() - ys.min()))
            items.append((area, rs, role, p))
        items.sort(key=lambda it: -it[0])   # 大的先画，小的压上面

        # 主政权 rank=0，割据政权按面积从大到小 rank=1,2,3...
        # 同一朝代内用同色相的不同明暗来区分势力，而不是各给一个色相 ——
        # 否则春秋战国/五代十国会变成调色盘，换朝时的"主色相突变"就没了。
        rank_of = {}
        rk = 0
        for _a, _rs, role, p in items:
            if role == 'main':
                rank_of[id(p)] = 0
        for _a, _rs, role, p in items:
            if role == 'main':
                continue
            if role == 'neighbor':
                rank_of[id(p)] = -1
                continue
            rk += 1
            rank_of[id(p)] = rk

        rgb_c = np.zeros((H, W, 3), np.float32)
        a_c = np.zeros((H, W), np.float32)

        for _area, rs, role, p in items:
            st = ROLE_STYLE.get(role, ROLE_STYLE['rival'])
            a_fill = st['alpha'] / 255.0
            if p.get('schematic'):
                a_fill *= 0.86
            if a_fill <= 0:
                continue
            color = np.array(self._color_of(p, dynasty, rank_of.get(id(p), 1)),
                             np.float32) / 255.0

            box = [1e18, 1e18, -1e18, -1e18]
            proj_rings = []
            for ring, is_hole in rs:
                r = simplify(ring, 0.008)
                if len(r) < 3:
                    continue
                xs, ys = project(r[:, 0], r[:, 1])
                sx, sy = sc.to_screen(xs, ys)
                proj_rings.append((np.column_stack([sx, sy]), is_hole))
                box[0] = min(box[0], float(sx.min()))
                box[1] = min(box[1], float(sy.min()))
                box[2] = max(box[2], float(sx.max()))
                box[3] = max(box[3], float(sy.max()))
            if not proj_rings:
                continue

            x0 = max(int(box[0]) - 3, 0)
            y0 = max(int(box[1]) - 3, 0)
            x1 = min(int(box[2]) + 3, W)
            y1 = min(int(box[3]) + 3, H)
            if x1 <= x0 or y1 <= y0:
                continue

            # ImageDraw 的 polygon 只能叠加不能擦除，所以洞必须画在掩膜里
            m = Image.new('L', (x1 - x0, y1 - y0), 0)
            md = ImageDraw.Draw(m)
            for pts, is_hole in proj_rings:
                p2 = [(float(px) - x0, float(py) - y0) for px, py in pts]
                md.polygon(p2, fill=0 if is_hole else 255)

            mk = np.asarray(m, np.float32) / 255.0 * a_fill
            sub_a = a_c[y0:y1, x0:x1]
            sub_rgb = rgb_c[y0:y1, x0:x1]
            # 填充色乘地形起伏：色相保持不变，明度随山脊走。
            # 只调 alpha 是没用的 —— 底图在 192/255 的填充下只剩 25% 可见，
            # 山会彻底被颜色吃掉。乘在这里，颜色的纯净度和地形都在。
            col = color
            if shade is not None:
                sh = shade[y0:y1, x0:x1]
                # 以 0.5 为中位，起伏幅度 ~±26%，足够看出山脉又不破坏"这一块是什么颜色"
                k = 0.74 + 0.52 * sh
                col = color * k[..., None]
            sub_rgb[:] = sub_rgb * (1 - mk[..., None]) + col * mk[..., None]
            sub_a[:] = sub_a * (1 - mk) + mk

        img = Image.fromarray(np.dstack([rgb_c * 255, a_c * 255]).astype(np.uint8), 'RGBA')

        # 描边单独一遍。线宽乘 self.u，保证 1440p 下线条的视觉粗细与 1080p 一致。
        dr = ImageDraw.Draw(img, 'RGBA')
        for _area, rs, role, p in items:
            st = ROLE_STYLE.get(role, ROLE_STYLE['rival'])
            wdt = max(1, int(round(st['width'] * ss * self.u)))
            for ring, is_hole in rs:
                if is_hole:
                    continue
                r = simplify(ring, 0.008)
                if len(r) < 3:
                    continue
                xs, ys = project(r[:, 0], r[:, 1])
                sx, sy = sc.to_screen(xs, ys)
                pts = [(float(a), float(b)) for a, b in zip(sx, sy)]
                pts.append(pts[0])
                dr.line(pts, fill=st['edge'], width=wdt, joint='curve')

        if ss > 1:
            img = img.resize((self.W, self.H), Image.LANCZOS)
        arr = np.asarray(img, np.float32) / 255.0
        self._cache[key] = arr
        while len(self._cache) > 10:
            self._cache.popitem(last=False)
        return arr

    # ------------------------------------------------------------ 标注
    def _labels(self, path, cam):
        key = ('lab', path, round(cam.wx, 3), round(cam.wy, 3), round(cam.scale, 5))
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        img = Image.new('RGBA', (self.W, self.H), (0, 0, 0, 0))
        self._draw_labels(ImageDraw.Draw(img, 'RGBA'), self._features(path), cam)
        arr = np.asarray(img, np.float32) / 255.0
        self._cache[key] = arr
        while len(self._cache) > 10:
            self._cache.popitem(last=False)
        return arr

    def _draw_labels(self, draw, data, cam):
        placed = []

        def hits(box):
            for b in placed:
                if not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]):
                    return True
            return False

        order = {'main': 0, 'rival': 1, 'protectorate': 2, 'region': 3, 'neighbor': 4}
        feats = []
        for f in data['features']:
            p = f['properties']
            if not p.get('title'):
                continue
            role = 'region' if p.get('layer') == 'region' else (p.get('role') or 'rival')
            feats.append((order.get(role, 3), f, role))
        feats.sort(key=lambda x: x[0])

        for _o, f, role in feats:
            geom, p = f.get('geometry'), f['properties']
            title = p['title']
            st = ROLE_STYLE.get(role, ROLE_STYLE['rival'])

            if geom:
                rs = rings_of(geom)
                an = p.get('anchor')
                # 面积决定字号；锚点（数据里人工挑的）决定位置，保证落在境内
                barea = 0.0
                for ring, hole in rs:
                    if hole or len(ring) < 3:
                        continue
                    xs, ys = project(ring[:, 0], ring[:, 1])
                    sx, sy = cam.to_screen(xs, ys)
                    barea = max(barea, abs((sx.max() - sx.min()) * (sy.max() - sy.min())))
                if barea < 300 and role not in ('main',):
                    continue
                if an:
                    sx, sy = cam.to_screen(*project(np.array([an[0]]), np.array([an[1]])))
                    sx, sy = float(sx[0]), float(sy[0])
                else:
                    best, bw = None, 0
                    for ring, hole in rs:
                        if hole or len(ring) < 3:
                            continue
                        xs, ys = project(ring[:, 0], ring[:, 1])
                        x2, y2 = cam.to_screen(xs, ys)
                        a = abs((x2.max() - x2.min()) * (y2.max() - y2.min()))
                        if a > bw:
                            best, bw = ring, a
                    if best is None:
                        continue
                    cx, cy = polygon_centroid(best)
                    sx, sy = cam.to_screen(*project(np.array([cx]), np.array([cy])))
                    sx, sy = float(sx[0]), float(sy[0])
                size = min(max(math.sqrt(barea) * 0.055, 12), 86) * st['label'] * self.u
            else:
                an = p.get('anchor')
                if not an:
                    continue
                sx, sy = cam.to_screen(*project(np.array([an[0]]), np.array([an[1]])))
                sx, sy = float(sx[0]), float(sy[0])
                size = 20 * st['label'] * self.u

            if not (-90 < sx < self.W + 90 and -70 < sy < self.H + 70):
                continue

            fnt = self.font(SONG, size, 2)
            tw = draw.textlength(title, font=fnt)
            box = (sx - tw / 2 - 4, sy - size * 0.72, sx + tw / 2 + 4, sy + size * 0.56)
            if role in ('region', 'neighbor') and hits(box):
                continue
            placed.append(box)

            # 描边随字号走，且下限更高：这是"文字看不清"的主要修法。
            # 地形是连续色阶，字若只靠 1px 描边，在雪线或沙漠亮部会整个糊掉。
            if role == 'main':
                draw.text((sx, sy), title, font=fnt, anchor='mm',
                          fill=(255, 252, 246, 255),
                          stroke_width=max(3, int(size * 0.075)),
                          stroke_fill=(20, 14, 10, 235))
            elif role == 'region':
                draw.text((sx, sy), title, font=fnt, anchor='mm',
                          fill=(250, 246, 238, 168),
                          stroke_width=max(2, int(size * 0.08)),
                          stroke_fill=(18, 14, 10, 130))
            else:
                draw.text((sx, sy), title, font=fnt, anchor='mm',
                          fill=(255, 253, 248, 242),
                          stroke_width=max(2, int(size * 0.08)),
                          stroke_fill=(22, 16, 12, 200))

    # ------------------------------------------------------------ 今国界
    def _dash_line(self, draw, pts, color, width, dash, gap):
        """手工画虚线。

        PIL 没有虚线支持，而 cv2 只认 uint8 图像。这里按弧长切段，是唯一能
        同时控制"虚线段长度"和"线宽带抗锯齿"的做法。

        要点：每段虚线的两个端点必须用**参数插值**算出来，不能只从原折线顶点里挑。
        我第一版就是这么错的 —— 当一段虚线（约 15px）正好落在一条长折线段内部时，
        挑不出任何中间顶点，整段被跳过，结果是国界只画出零星几点、北段完全消失。
        """
        if len(pts) < 2:
            return
        arr = np.asarray(pts, np.float64)
        seg = np.diff(arr, axis=0)
        seglen = np.hypot(seg[:, 0], seg[:, 1])
        total = float(seglen.sum())
        if total < 1e-6:
            return
        cum = np.concatenate([[0.0], np.cumsum(seglen)])

        def at(t):
            j = int(np.searchsorted(cum, t, side='right') - 1)
            j = max(0, min(j, len(seg) - 1))
            L = seglen[j]
            if L < 1e-12:
                return arr[j]
            return arr[j] + seg[j] * ((t - cum[j]) / L)

        s = 0.0
        while s < total:
            e = min(s + dash, total)
            sub = [at(s)]
            # 把落在 (s, e) 之间的折线顶点也串进去，避免长直线段被拉直
            k0 = int(np.searchsorted(cum, s, side='right'))
            k1 = int(np.searchsorted(cum, e, side='right'))
            for k in range(k0, k1):
                if s < cum[k] < e:
                    sub.append(arr[k])
            sub.append(at(e))
            if len(sub) >= 2:
                draw.line([(float(a), float(b)) for a, b in sub],
                          fill=color, width=width, joint='curve')
            s += dash + gap

    def modern_layer(self, cam):
        """常驻的当代中国国界（虚线）。

        它在所有历史色块之上、地名之下 —— 位置很关键：
          · 压在色块之上，才能保证任何朝代都看得见这条参照线；
          · 在地名之下，才不会把"吐蕃""回鹘"这些标注割断。
        颜色用冷青（MODERN），与历史疆域的暖色系（土黄/赭红/橄榄）明确分开，
        观众不会把它误认成某个朝代的疆域。
        """
        key = ('modern', round(cam.wx, 3), round(cam.wy, 3), round(cam.scale, 5))
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        img = Image.new('RGBA', (self.W, self.H), (0, 0, 0, 0))
        if self.modern is not None:
            dr = ImageDraw.Draw(img, 'RGBA')
            w = max(2, int(round(2.4 * self.u)))
            # 先在外圈铺一层暗色，冷青压在深绿地形上才不会发灰
            halo = (10, 24, 30, 120)
            col = MODERN + (238,)
            dash = float(11 * self.u)
            gap = float(7 * self.u)

            def to_screen(line):
                a = np.asarray(line, float)
                if len(a) < 2:
                    return None
                xs, ys = project(a[:, 0], a[:, 1])
                sx, sy = cam.to_screen(xs, ys)
                return np.column_stack([sx, sy])

            # 先画一遍粗的暗色底线，再画一遍细的亮色虚线，形成"描边"感
            for line in self.modern['border']:
                pts = to_screen(line)
                if pts is None:
                    continue
                self._dash_line(dr, pts, halo, w + max(1, int(1.6 * self.u)),
                                dash, gap)
            for line in self.modern['border']:
                pts = to_screen(line)
                if pts is None:
                    continue
                self._dash_line(dr, pts, col, w, dash, gap)
            # 九段线用同样的手法，但更粗一点，因为它是"线"不是"界"
            for line in self.modern['nine_dash']:
                pts = to_screen(line)
                if pts is None:
                    continue
                self._dash_line(dr, pts, halo, w + max(1, int(2.0 * self.u)),
                                dash, gap)
            for line in self.modern['nine_dash']:
                pts = to_screen(line)
                if pts is None:
                    continue
                self._dash_line(dr, pts, col, w + max(1, int(0.8 * self.u)),
                                dash, gap)

        arr = np.asarray(img, np.float32) / 255.0
        self._cache[key] = arr
        while len(self._cache) > 10:
            self._cache.popitem(last=False)
        return arr

    # ------------------------------------------------------------ 地图层
    def map_layer(self, i):
        """第 i 阶段的地图层（底图 + 疆域 + 今国界 + 标注 + 附图），缓存。

        附图在这里合成、并随阶段一起缓存 —— 它是完全静态的，每帧再叠一次纯属浪费。
        实测：放在 frame() 里每帧叠，热帧 96ms；挪进这里后附图成本摊到每阶段一次。
        """
        key = ('map', i)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        row = self.sched[i]['row']
        cam = self.cameras[i]
        base = self._base_for(cam)
        # row[4] 是朝代名（timeline.py 的 row 结构），配色以它为准
        ov = self._overlay(row[2], cam, dynasty=row[4])
        oa = ov[..., 3:4]
        comp = base * (1 - oa) + ov[..., :3] * oa
        # 今国界夹在疆域与地名之间（顺序见 modern_layer 的注释）
        md = self.modern_layer(cam)
        ma = md[..., 3:4]
        comp = comp * (1 - ma) + md[..., :3] * ma
        lab = self._labels(row[2], cam)
        la = lab[..., 3:4]
        comp = comp * (1 - la) + lab[..., :3] * la
        arr = np.clip(comp, 0, 1)
        # 附图叠在地图之上、HUD 之下。必须作用在副本上：composite_inset 是就地写入，
        # 而这里已经是要存进缓存的数组，直接改没坏处；但若将来改成返回引用就会
        # 把附图永久烧进下层缓存（下一帧再叠一次，alpha 会累积偏移）。
        arr = self.composite_inset(arr.copy())
        self._cache[key] = arr
        while len(self._cache) > 10:
            self._cache.popitem(last=False)
        return arr

    # ------------------------------------------------------------ 版式
    @staticmethod
    def year_text(year):
        y = int(round(year))
        if y <= 0:
            return '公元前', str(-y if y < 0 else 0)
        return '公元', str(y)

    def _vignette(self):
        """上下暗压边。整幅渐变带与阶段、时间都无关，只算一次。

        返回**副本**：调用方会在这上面继续画文字，直接返回缓存对象会把文字
        永久烙进缓存（下一帧越画越多）。
        """
        if self._vig_cache is None:
            W, H = self.W, self.H
            ys = np.arange(H, dtype=np.float32)
            top = max(int(H * 0.115), 1)
            bot = max(int(H * 0.135), 1)
            k_top = np.clip(1.0 - ys / top, 0, 1) ** 2.0
            k_bot = np.clip(1.0 - (H - 1 - ys) / bot, 0, 1) ** 1.85
            alpha = np.maximum(k_top * 128, k_bot * 190).astype(np.uint8)
            alpha = np.repeat(alpha[:, None], W, axis=1)
            img = Image.new('RGBA', (W, H), (5, 5, 7, 255))
            img.putalpha(Image.fromarray(alpha, 'L'))
            self._vig_cache = img
        return self._vig_cache.copy()

    def draw_hud(self, img, t, year, row, phase_i, burst=0.0, dyn_scale=1.0):
        """单行 HUD。

        为什么是单行：底部要同时放"我在哪个朝代、这是哪一年、整条时间轴"三件事，
        分三行排会吃掉 ~290px（1080p），把地理区压掉四分之一。合并成一条后只占
        ~100px，腾出的空间让中国全境（含九段线南端）能完整入画。

        版式（从左到右，同一条基线上）：
            大字朝代名 | 起讫 + 一句事略 | 朝代进度条（细线） | 公元 XXXX 年
        """
        W, H = self.W, self.H
        u = self.u
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))

        # ---- 上下暗压边。整幅渐变带只算一次（与阶段、时间都无关），缓存起来。
        layer = self._vignette()
        dr = ImageDraw.Draw(layer, 'RGBA')

        # ---- 左上：总标题 + 当前朝代
        dr.text((72 * u, 40 * u), '中 国 历 代 疆 域 演 变',
                font=self.font(SONG, 27 * u, 2), fill=(236, 219, 184, 228))
        # 换朝时朝代名"砸入"：字号从 1.34 倍回落到 1.0，锚点在左下，
        # 视觉上像从上方压下来。用字号而不是位移，是为了不撞到下面的金线。
        f_dyn = self.font(SONG, 52 * u * dyn_scale, 2)
        dr.text((70 * u, 128 * u), row[4], font=f_dyn, anchor='ls',
                fill=(232, 86, 62, 255),
                stroke_width=max(2, int(2.4 * u)), stroke_fill=(18, 10, 8, 215))
        dr.line([(74 * u, 148 * u), (382 * u, 148 * u)], fill=GOLD + (150,),
                width=max(1, int(1.6 * u)))

        # ---- 右上：体例 + 今国界图例
        fm = self.font(HEI, 19 * u, 2)
        rx = W - 72 * u
        dr.text((rx, 48 * u), '编 年 体', font=fm, anchor='ra',
                fill=(236, 228, 210, 158))
        dr.text((rx, 76 * u), '公元前 2070 — 公元 1911', font=fm, anchor='ra',
                fill=(236, 228, 210, 124))
        # 图例：一小段虚线 + 说明。观众必须一眼知道那圈青线是什么。
        ly = 108 * u
        seg = np.column_stack([np.linspace(rx - 210 * u, rx - 176 * u, 12),
                               np.full(12, ly)])
        self._dash_line(dr, seg, MODERN + (240,), max(2, int(2.2 * u)),
                        float(8 * u), float(5 * u))
        dr.text((rx, ly), '今中国疆界（对照）', font=fm, anchor='rm',
                fill=(188, 226, 232, 205))

        # ---- 底部单行
        y_fold = H - 44 * u          # 文字基线
        y_line = H - 82 * u          # 朝代条基线

        # 左：大字朝代名
        f_big = self.font(SONG, 38 * u, 2)
        dr.text((74 * u, y_fold), row[4], font=f_big, anchor='ls',
                fill=(240, 224, 196, 255),
                stroke_width=max(1, int(1.6 * u)), stroke_fill=(16, 12, 10, 200))
        x = 74 * u + dr.textlength(row[4], font=f_big) + 20 * u

        # 中左：起讫 + 一句事略
        f_span = self.font(HEI, 18 * u, 2)
        if row[5]:
            dr.text((x, y_fold - 2 * u), row[5], font=f_span, anchor='ls',
                    fill=(224, 212, 190, 172))
            x += dr.textlength(row[5], font=f_span) + 16 * u
        cap = (row[6] or '').split(' · ')[-1] or (row[6] or '')
        if cap:
            sep = '·' if row[5] else ''
            if sep:
                dr.text((x, y_fold - 2 * u), sep, font=f_span, anchor='ls',
                        fill=(190, 178, 158, 120))
                x += dr.textlength(sep, font=f_span) + 10 * u
            f_cap = self.font(SONG, 21 * u, 2)
            # 事略太长会压到年份，按可用宽度截断
            avail = W - 74 * u - 470 * u - x
            txt = cap
            while dr.textlength(txt, font=f_cap) > avail and len(txt) > 4:
                txt = txt[:-2]
            if txt != cap:
                txt = txt[:-1] + '…'
            dr.text((x, y_fold), txt, font=f_cap, anchor='ls',
                    fill=(230, 92, 66, 226))

        # ---- 右下：年份读数
        head, num = self.year_text(year)
        fh = self.font(HEI, 26 * u, 2)
        fn = self.font(SONG, 62 * u, 2)
        nw = dr.textlength(num, font=fn)
        hw = dr.textlength(head, font=fh)
        yw = dr.textlength('年', font=fh)
        g = 12 * u
        x0 = W - 74 * u - (hw + g + nw + g * 0.6 + yw)
        dr.text((x0, y_fold), head, font=fh, anchor='ls', fill=(238, 230, 212, 212))
        dr.text((x0 + hw + g, y_fold), num, font=fn, anchor='ls',
                fill=(236, 92, 44, 255),
                stroke_width=max(2, int(2.2 * u)), stroke_fill=(22, 12, 8, 175))
        dr.text((x0 + hw + g + nw + g * 0.6, y_fold), '年', font=fh, anchor='ls',
                fill=(238, 230, 212, 212))

        # ---- 朝代条：穿在文字基线之上的一条细线
        self.draw_ribbon(dr, year, row, y_line)

        out = Image.alpha_composite(img, layer)

        # ---- 换朝爆闪。必须作用在**合成后**的整幅画面上：
        # 早先我把它加在 HUD 层里，那一层绝大部分像素 alpha=0，加亮后依然被丢弃，
        # 实测平均亮度几乎没变化（82.8 -> 82.4），等于没做。
        if burst > 0.01:
            out = self._flash(out, burst)
        return out

    def _flash(self, img, k):
        """换朝的光效：全屏暖金提亮 + 一道向下扫过的亮带。

        k 是强度 0..1，由 frame() 按时间算。为什么用"提亮"而不是"缩放/推镜"：
        镜头必须固定，否则版图大小就没法跨朝比较；冲击力只能从光上来。
        """
        W, H = img.size
        arr = np.asarray(img.convert('RGB'), np.float32) / 255.0
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        # 中心强、四周弱的暖金
        cy = H * 0.44
        rad = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - cy) / (H * 0.66)) ** 2)
        glow = np.clip(1.0 - rad, 0, 1) ** 1.4
        rgb = arr + (glow * k * 0.55)[..., None] * np.array([1.0, 0.82, 0.52])

        # 一道从上往下扫过的亮带（随时间下移），强化"翻页"感
        pos = 0.10 + 0.78 * np.clip(1.0 - k, 0, 1)
        band = np.clip(1.0 - np.abs(yy / H - pos) / 0.26, 0, 1) ** 2.2
        rgb = rgb + (band * k * 0.42)[..., None]

        # 轻微的暖色偏移，避免"发白"而显得廉价
        rgb = rgb * np.array([1.0, 0.985, 0.955])
        return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), 'RGB')

    def draw_ribbon(self, dr, year, row, y):
        """朝代条：按"朝代名"分组，同名阶段合并成一段。

        先秦被拆成了多个阶段（夏的三个、周的两个），如果按 key 分组，
        条子上会出现三个"夏"、两个"周"，读起来像重复。这里按标题归并。
        """
        W = self.W
        u = self.u
        # 左右要避开左下角的朝代大字和右下角的年份读数
        left = 74 * u + 190 * u
        right = W - 74 * u - 400 * u
        span = 1911 - (-2070)

        def X(yr):
            return left + (yr + 2070) / span * (right - left)

        dr.line([(left, y), (right, y)], fill=(226, 214, 192, 52),
                width=max(1, int(1.2 * u)))

        groups = OrderedDict()
        for s in self.sched:
            title = s['row'][4]
            lo, hi = groups.get(title, (s['y0'], s['y1']))
            groups[title] = (min(lo, s['y0']), max(hi, s['y1']))

        f_lab = self.font(SONG, 11 * u, 2)
        for title, (lo, hi) in groups.items():
            x0, x1 = X(lo), X(hi)
            on = title == row[4]
            dr.line([(x0, y), (max(x1, x0 + 2 * u), y)],
                    fill=(GOLD if on else (212, 198, 174)) + (238 if on else 74,),
                    width=max(2, int((3.4 if on else 1.8) * u)))
            if x1 - x0 > 46 * u:
                dr.text(((x0 + x1) / 2, y - 6 * u), title, font=f_lab, anchor='ms',
                        fill=(242, 230, 206, 210 if on else 86))

        xp = X(year)
        dr.polygon([(xp, y - 2 * u), (xp - 6 * u, y + 8 * u), (xp + 6 * u, y + 8 * u)],
                   fill=ACCENT + (255,))
        dr.ellipse([xp - 3.4 * u, y - 8 * u, xp + 3.4 * u, y - 1.2 * u],
                   fill=(252, 248, 240, 245))

    # ------------------------------------------------------------ 帧
    def burst_at(self, t):
        """返回 (burst, dyn_scale)，都在 0..1 / 1 附近。

        burst 是换朝光效强度；dyn_scale 是左上/底部朝代名的缩放（砸入效果）。

        只在**朝代交界**给满强度，同一朝代内的阶段变化只给很轻的反馈。
        这个区分很重要：观众要能分出"疆域微调"和"改朝换代"两件事，
        如果每个阶段都爆闪，真正的大坎就淹没了。
        """
        i = BM.phase_at(self.sched, t)
        s = self.sched[i]
        prev_key = self.sched[i - 1]['row'][3] if i > 0 else None
        is_border = prev_key is not None and s['row'][3] != prev_key
        dt = t - s['t0']
        if is_border:
            dur = 0.30
            if dt >= dur:
                return 0.0, 1.0
            p = dt / dur
            # 快速起、缓慢落：0 时刻最强
            amp = (1.0 - p) ** 1.5
            scale = 1.0 + 0.25 * (1.0 - p) ** 2.6
            return amp, scale
        # 同朝内阶段：只给一点点边缘提亮，避免"什么都没发生"的观感
        dur = 0.16
        if dt >= dur:
            return 0.0, 1.0
        p = dt / dur
        return 0.10 * (1.0 - p) ** 2.0, 1.0

    def frame(self, t):
        i = BM.phase_at(self.sched, t)
        s = self.sched[i]
        year = BM.year_at(self.sched, t)
        map_arr = self.map_layer(i)

        prev_key = self.sched[i - 1]['row'][3] if i > 0 else None
        is_border = prev_key is not None and s['row'][3] != prev_key
        # 换朝用短促溶解（0.18s）+ 爆闪；同朝内阶段用更快的溶解
        fade = (0.18 if is_border else 0.12)
        k = 1.0 if fade <= 0 else min(1.0, max(0.0, (t - s['t0']) / fade))
        if k < 1.0 and i > 0:
            prev = self.map_layer(i - 1)
            # 换朝时用 smoothstep，中段更快，观感更"切"
            kk = k * k * (3 - 2 * k) if is_border else k
            map_arr = prev * (1 - kk) + map_arr * kk

        burst, dyn_scale = self.burst_at(t)
        img = Image.fromarray((map_arr * 255).astype(np.uint8), 'RGB').convert('RGBA')
        return self.draw_hud(img, t, year, s['row'], i, burst=burst,
                             dyn_scale=dyn_scale)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--t', type=float, default=0.0)
    ap.add_argument('--out', default=None)
    ap.add_argument('--sched', default=None)
    ap.add_argument('--w', type=int, default=2560)
    ap.add_argument('--h', type=int, default=1440)
    args = ap.parse_args()
    R = Renderer(args.w, args.h, sched_path=args.sched)
    out = args.out or os.path.join(HERE, f'out/qa_{args.t:.1f}.png')
    R.frame(args.t).convert('RGB').save(out)
    print('wrote', out)


if __name__ == '__main__':
    main()
