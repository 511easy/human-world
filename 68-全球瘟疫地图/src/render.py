"""渲染器：把某一秒画成一帧。

构图约定（先说清，因为它决定了所有坐标）：
  · **固定机位**，全世界一次取景，全片不动。版图比较、光点累积都靠它；
  · 上下各留一条暗带 —— 上带放标题与年份，下带压在南极与南大洋上，
    那里本来没有任何事件，牺牲它换一整块干净的信息区；
  · 地图中央（北纬 60° 到南纬 45°）永远是空的，所有光点都落在这里。

图层顺序 = 阅读顺序：
  底图 → 已出场光点（暗） → 传播路线 → 当前光点（脉冲） → 地名标注 → 版式

性能：底图与"已出场光点"按单元缓存，一帧只重画脉冲、路线头和版式。
"""
import json
import math
import os
import sys
from collections import OrderedDict

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import proj as PJ  # noqa: E402
import schedule as SC  # noqa: E402
import stage as ST  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SONG = '/System/Library/Fonts/Supplemental/Songti.ttc'
HEI = '/System/Library/Fonts/Hiragino Sans GB.ttc'
F_SERIF = 1      # Songti SC Bold
F_SERIF_R = 6    # Songti SC Regular
F_SANS = 2       # Hiragino Sans GB W6
F_SANS_L = 0     # Hiragino Sans GB W3

PAPER = (250, 246, 238)
GOLD = (198, 160, 88)
ACCENT = (214, 84, 62)
DIM = (150, 146, 138)
INK = (10, 12, 7)

BAND_TOP = ST.BAND_TOP
BAND_BOT = ST.BAND_BOT
# 上暗带**视觉渐变**的实际长度（占比）。比 BAND_TOP 长，因为片名块下移到了
# y≈166–276，需要更长的渐变把它托住。两者分开：BAND_TOP 管"光点禁入"，
# BAND_TOP_VISUAL 管"暗到哪儿"。
BAND_TOP_VISUAL = 0.315

# 脉冲环的最大外径 = 核心半径 × 这个倍数。verify.py 用它算"会不会压进暗带"，
# 所以必须由渲染器提供，不能两边各写一个数。
CORE_MULT = ST.CORE_MULT
RING_GROWTH = ST.RING_GROWTH
RING_MAX = ST.RING_MAX


def wrap_cn(draw, text, fnt, max_w, balance=True, widow_frac=0.28):
    """按字符折行（中文没有空格，只能逐字量）。标点不出现在行首。

    balance：**避免孤字**。逐字贪心折行的典型结果是"第一行塞满、第二行只剩
    一个「层。」"—— 视觉上像掉了一个字，而且白占一行高度。所以折完之后如果
    末行短于 widow_frac × max_w，就把折行宽度往回收，重新折一次，让两行接近
    平衡。收窄量按比例逐档试，找不到就保留原样（宁可孤字，也不硬压字号）。

    这个规则对**所有**卡片生效，不需要逐条改文案 —— 文案会变，排版规则不该跟着变。
    """
    def wrap_at(w):
        lines, cur = [], ''
        for ch in text:
            trial = cur + ch
            if draw.textlength(trial, font=fnt) > w and cur:
                if ch in '，。、；：）」』！？%':
                    lines.append(trial)
                    cur = ''
                    continue
                lines.append(cur)
                cur = ch
            else:
                cur = trial
        if cur:
            lines.append(cur)
        return lines

    lines = wrap_at(max_w)
    if not balance or len(lines) < 2:
        return lines
    last = draw.textlength(lines[-1], font=fnt)
    if last >= max_w * widow_frac:
        return lines
    # 逐档收窄，取第一个"末行过线"的宽度
    for k in range(1, 13):
        w = max_w * (1.0 - k * 0.035)
        cand = wrap_at(w)
        if len(cand) < 2:
            continue
        if draw.textlength(cand[-1], font=fnt) >= max_w * widow_frac:
            return cand
    return lines


class Renderer:
    def __init__(self, W=1920, H=1080, sched=None, meta=None, data=None, subs=False):
        self.W, self.H = int(W), int(H)
        # 解说字幕默认**关**。这是刻意的：视频本身已经用卡片把「什么病、在哪、
        # 死多少」写清了，字幕是可选的附加物，不该由渲染器替使用者决定。
        # 要字幕就传 subs=True（build.py --subs），或者在播放器里加载 out/解说.srt。
        self.subs = bool(subs)
        self.d = data or DT.load()
        self.f = {}

        bpath = os.path.join(HERE, 'out/base_3840x2160.png')
        cam = PJ.Camera.loads(json.load(open(bpath.replace('.png', '_cam.json'), encoding='utf-8')))
        self.cam = cam.rescaled(self.W, self.H)
        # 输出只要 1920 宽，底图 3840 —— 直接缩一次，省掉每帧重采样
        base = Image.open(bpath).convert('RGB').resize((self.W, self.H), Image.LANCZOS)
        self.base = np.asarray(base, np.float32) / 255.0

        if sched is None:
            sched, meta = SC.load_sched(os.path.join(HERE, 'out/schedule.json'), self.d)
        self.sched, self.meta = sched, meta

        self._dots_cache = OrderedDict()
        self._hud_cache = {}

        # 每个事件的屏幕坐标只算一次
        for e in self.d['events']:
            e['sx'], e['sy'] = self.cam.pt(e['lon'], e['lat'])

        self.total_events = sum(1 for s in self.sched if s['kind'] == 'event')

    # ------------------------------------------------------------ 字体
    def font(self, path, size, index=0):
        key = (path, int(size), index)
        f = self.f.get(key)
        if f is None:
            f = ImageFont.truetype(path, max(int(size), 6), index=index)
            self.f[key] = f
        return f

    def serif(self, size, bold=True):
        return self.font(SONG, size, F_SERIF if bold else F_SERIF_R)

    def sans(self, size, bold=True):
        return self.font(HEI, size, F_SANS if bold else F_SANS_L)

    # ------------------------------------------------------------ 地图层
    def _dots_layer(self, i):
        """截至第 i 单元，已出场事件的静态部分（暗点 + 旧路线）。缓存。"""
        key = ('dots', i)
        hit = self._dots_cache.get(key)
        if hit is not None:
            self._dots_cache.move_to_end(key)
            return hit

        img = Image.new('RGBA', (self.W, self.H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(img, 'RGBA')
        past = [s['event'] for s in self.sched[:i] if s['kind'] == 'event']
        for e in past:
            r = max(2.4, e['radius'] * 0.55)
            x, y = e['sx'], e['sy']
            col = e['rgb']
            dr.ellipse([x - r, y - r, x + r, y + r], fill=col + (58,))
            dr.ellipse([x - r * 0.42, y - r * 0.42, x + r * 0.42, y + r * 0.42],
                       fill=(255, 250, 240, 120))
        # 旧路线：保留为一条极暗的细线，让观众看见"病走过的路"
        for e in past:
            for seg in self._route_polys(e, 1.0):
                dr.line(seg, fill=e['rgb'] + (44,), width=2, joint='curve')

        arr = np.asarray(img, np.float32) / 255.0
        self._dots_cache[key] = arr
        while len(self._dots_cache) > 6:
            self._dots_cache.popitem(last=False)
        return arr

    # ------------------------------------------------------------ 路线
    def _route_polys(self, e, frac=1.0, head=False):
        """把 route（一串途经点）画成弧线。frac 控制"已经走了多少"。

        弧线不是大圆，是世界坐标里的二次贝塞尔：控制点在中点往垂直方向抬一点。
        大圆更"正确"，但在这个尺度上肉眼分不出，而贝塞尔好算、好截断。
        """
        rt = e.get('route') or []
        if not rt:
            return []
        pts = [(e['lon'], e['lat'])] + [(p[0], p[1]) for p in rt]
        polys = []
        # 每一段按 t 参数画成折线；累积长度决定 frac 停在哪里
        segs = []
        for k in range(len(pts) - 1):
            (lo0, la0), (lo1, la1) = pts[k], pts[k + 1]
            x0, y0 = PJ.project(lo0, la0)
            x1, y1 = PJ.project(lo1, la1)
            mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            dx, dy = x1 - x0, y1 - y0
            # 抬 12% 长度，向北偏（屏幕上是 y 减小）
            cx, cy = mx - dy * 0.12, my + dx * 0.12 - abs(dy) * 0.10 - 6.0
            segs.append((x0, y0, cx, cy, x1, y1))
        total = float(len(segs))
        budget = frac * total
        for k, (x0, y0, cx, cy, x1, y1) in enumerate(segs):
            take = min(max(budget - k, 0.0), 1.0)
            if take <= 0:
                break
            ts = np.linspace(0, take, max(3, int(26 * take) + 3))
            xs = (1 - ts) ** 2 * x0 + 2 * (1 - ts) * ts * cx + ts ** 2 * x1
            ys = (1 - ts) ** 2 * y0 + 2 * (1 - ts) * ts * cy + ts ** 2 * y1
            sx, sy = self.cam.to_screen(xs, ys)
            polys.append([(float(a), float(b)) for a, b in zip(sx, sy)])
        return polys

    def _route_head(self, e, frac):
        polys = self._route_polys(e, frac)
        if not polys:
            return None
        return polys[-1][-1]

    # ------------------------------------------------------------ 当前光点
    def _draw_focus(self, img, t, s):
        """当前事件：脉冲环 + 地名 + 死亡数；全球性事件画一个大范围光晕。

        画在**独立图层**上，再按地图矩形裁一次 —— 全球性光晕按大陆尺度算半径，
        会从光点一直扩到画外；不裁的话它会糊进上下暗带，把标题和数字压灰。
        """
        e = s['event']
        layer = Image.new('RGBA', (self.W, self.H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(layer, 'RGBA')
        x, y = e['sx'], e['sy']
        dur = max(s['t1'] - s['t0'], 1e-3)
        u = min(max((t - s['t0']) / dur, 0.0), 1.0)
        col = e['rgb']
        base_r = e['radius'] * CORE_MULT

        # 全球性事件：一圈扩散到整个大陆的柔和光晕
        if e.get('scope') == 'global':
            m, c = ST.GLOBAL_GLOW
            R = base_r * m + c * 0.55 * (1 + 0.45 * math.sin(math.pi * u))
            glow = Image.new('L', (int(R * 2 + 4), int(R * 2 + 4)), 0)
            ImageDraw.Draw(glow).ellipse([1, 1, glow.width - 2, glow.height - 2], fill=90)
            glow = glow.filter(ImageFilter.GaussianBlur(R * 0.42))
            tint = Image.new('RGBA', glow.size, col + (255,))
            img.paste(tint, (int(x - glow.width / 2), int(y - glow.height / 2)), glow)

        # 入场：先小后大，落在拍点上的那一下是"炸开"
        pop = 0.35 + 0.65 * min(u / 0.16, 1.0)
        r = base_r * pop
        # 三层脉冲环，错开相位，像水波。最外环半径 = r × (1 + RING_GROWTH)，
        # 这个上限同时决定取景余量（stage.extent_1080），所以两边必须同一套常数。
        for k in range(3):
            ph = ((u * 1.25 + k * 0.33) % 1.0)
            rr = r * (1.0 + RING_GROWTH * ph)
            a = int(150 * (1 - ph) ** 1.6)
            if a <= 0:
                continue
            dr.ellipse([x - rr, y - rr, x + rr, y + rr], outline=col + (a,),
                       width=max(1, int(2.4 - ph)))
        # 暗底：先铺一层近乎不透明的深色圆盘，再画彩色。
        # 为什么必须要它：底图陆地亮度在 0.6 左右，而鼠疫红点只有 0.46 ——
        # 光点会被背景吞掉。暗底从 96 提到 150：底图为了看清国界已经调亮了，
        # 光点必须跟着加暗底，否则 verify.py 的"光点压得住背景"会整片 FAIL。
        dr.ellipse([x - r * 1.15, y - r * 1.15, x + r * 1.15, y + r * 1.15],
                   fill=(8, 10, 12, 150))
        # 核心
        dr.ellipse([x - r * 0.62, y - r * 0.62, x + r * 0.62, y + r * 0.62], fill=col + (58,))
        dr.ellipse([x - r * 0.34, y - r * 0.34, x + r * 0.34, y + r * 0.34], fill=col + (190,))
        dr.ellipse([x - r * 0.13, y - r * 0.13, x + r * 0.13, y + r * 0.13], fill=(255, 252, 244, 245))

        # 路线：动画头
        if e.get('route'):
            frac = min(u / 0.72, 1.0)
            for poly in self._route_polys(e, frac):
                if len(poly) > 1:
                    dr.line(poly, fill=col + (170,), width=3, joint='curve')
            hp = self._route_head(e, frac)
            if hp:
                for rr, aa in ((9, 40), (5, 90), (2.6, 220)):
                    dr.ellipse([hp[0] - rr, hp[1] - rr, hp[0] + rr, hp[1] + rr],
                               fill=(255, 250, 240, aa))

        # 地名：位置在圆心右上方，但**必须夹回地图矩形内** —— 最东（日本）和最西
        # （1918 起源地）的点，标签会超出画面。夹回来的代价是标签可能压到别的光点上，
        # 那比"字跑出画外"好得多。
        f = self.sans(17)
        tw = dr.textlength(e['place'], font=f)
        lx0, _, lx1, _ = ST.map_rect(self.W, self.H)
        tx = x + r + 12
        if tx + tw > lx1 - 10:
            tx = x - r - 12 - tw
        tx = min(max(tx, lx0 + 10), lx1 - 10 - tw)
        ty = y - 10
        if ty - 20 < self.H * BAND_TOP:
            ty = y + r + 12
        dr.text((tx, ty), e['place'], font=f, fill=(255, 250, 240, 235),
                stroke_width=2, stroke_fill=(8, 10, 12, 200))

        # 把图层合成回去，但**纵向裁在地图带内**。
        # 全球性光晕的半径按大陆尺度算，会一路扩到画外；不裁的话它会糊进上下
        # 暗带，标题和年份读数就跟着发灰。裁切线用 BAND_TOP / 1-BAND_BOT，
        # 和取景、和 verify 的判据是同一个数。
        a = np.asarray(layer, np.float32)[..., 3]
        yy = np.arange(self.H, dtype=np.float32)
        top = self.H * ST.BAND_TOP
        bot = self.H * (1 - ST.BAND_BOT)
        fade = np.clip((yy - (top - 1)) / 2.0, 0, 1) * np.clip(((bot + 1) - yy) / 2.0, 0, 1)
        a *= fade[:, None]
        layer.putalpha(Image.fromarray(a.clip(0, 255).astype(np.uint8), 'L'))
        img.alpha_composite(layer)

    # ------------------------------------------------------------ 版式
    def _scrim(self):
        """上下两条暗带 + 左右轻微压角。缓存成一层，每帧直接叠。

        上带的形状是**全宽信箱 + 长渐变**，不是"一条窄带 + 局部补丁"：

            0 ── 150 px    不透明度 0.92（全宽）  ← logo 位，必须是干净的深色
            150 ── 360 px  从 0.92 平滑降到 0     ← 片名块（166–276）落在这里
            360 以下        0

        为什么这么改（第三版）：
          · 第一版：暗带在 y=162 线性降到 0。结果 y≈120–150 只剩 0.35 的暗度，
            底图的亮色陆地透出来（logo 区实测 1287 个像素亮度 >90，最亮 121）——
            看起来就是一块"水印"。
          · 第二版：在左上角补一块 660×440 的矩形渐变。这块的直边（x=700、y=440）
            在画面上是一道可见的边界，用户一眼就看出来了。
          · 现在：不再有任何局部暗块。上面那 150 px 是**整幅宽度**的实心暗场，
            和电影上下黑边同理，不会被读成"污渍"；下面接一条等宽的渐变把字托住。
            横向零边界，纵向只有一条平滑过渡。

        BAND_TOP（0.150）仍然只管"光点不许进到这里"，和视觉暗带的长度解耦。
        """
        if 'scrim' in self._hud_cache:
            return self._hud_cache['scrim']
        W, H = self.W, self.H
        band = Image.new('L', (1, H), 0)
        px = band.load()
        y_solid = int(H * 0.139)      # 150 px @1080p：实心区
        y_fade = int(H * 0.333)       # 360 px @1080p：渐变到此归零
        bot = int(H * (1 - BAND_BOT))
        for y in range(H):
            if y < y_solid:
                # **完全不透明**。这一块要放 logo，必须是纯色。
                # 之前写 235（92%），剩下的 8% 把底图的亮色陆地透了出来
                # （实测该区域底图最亮 115，成片里能看到 17–18 的灰印）——
                # 那就是用户说的"水印"。logo 位不能"近似黑"，只能是黑。
                a = 255
            elif y < y_fade:
                # 从 255 开始降，不能从 235 —— 上一版实心区改成 255 之后，
                # 这里还留着 235，于是在 y=150 处有一个 **255→235 的阶跃**，
                # 在纯黑上就是那一条可见的横线。
                # 用余弦过渡：两端导数为 0，和实心区、和下方空白都接得平。
                t = (y - y_solid) / max(y_fade - y_solid, 1)
                a = int(255 * (0.5 + 0.5 * math.cos(math.pi * t)))
            elif y > bot:
                a = int(238 * min(1.0, (y - bot) / max(H - bot, 1) * 2.6) ** 0.85)
            else:
                a = 0
            px[0, y] = a
        mask = band.resize((W, H))
        layer = Image.new('RGBA', (W, H), (6, 8, 10, 255))
        layer.putalpha(mask)
        arr = np.asarray(layer, np.float32) / 255.0
        self._hud_cache['scrim'] = arr
        return arr

    def _rule(self, dr, x0, x1, y, alpha=120):
        dr.line([(x0, y), (x1, y)], fill=GOLD + (alpha,), width=2)
        dr.polygon([(x0 - 5, y), (x0, y - 4), (x0 + 5, y), (x0, y + 4)], fill=GOLD + (alpha + 60,))

    def _timeline(self, dr, year, s):
        """底部章节带：九章等宽（不是年份等宽）。

        为什么不按年份等比例？-430 到 2023 共 2,453 年，其中 33 个事件里有
        12 个挤在最后 100 年，等比例会把它们叠成一团黑点。按章等宽，
        每章内部再按年份线性排 —— 牺牲了"时间比例"，换到了"每个事件都看得见"。
        这一点在 README 里写明，不假装是等时轴。
        """
        W, H = self.W, self.H
        left, right = 74, W - 74
        y = H - 46
        chs = self.d['chapters']
        n = len(chs)
        seg = (right - left) / n
        cur_id = (s.get('chapter') or {}).get('id')

        dr.line([(left, y), (right, y)], fill=(226, 214, 192, 40), width=1)
        for k, ch in enumerate(chs):
            x0 = left + k * seg
            x1 = x0 + seg
            on = ch['id'] == cur_id
            if on:
                dr.rectangle([x0 + 1, y - 4, x1 - 1, y + 4], fill=GOLD + (52,))
            dr.line([(x0 + 2, y), (x1 - 2, y)], fill=(GOLD if on else (198, 190, 176)) + (235 if on else 58,),
                    width=3 if on else 1)
            f = self.serif(13, bold=on)
            dr.text(((x0 + x1) / 2, y - 14), ch['name'], font=f, anchor='ms',
                    fill=(240, 228, 204, 205 if on else 78))

            # 该章的事件刻度
            evs = [e for e in self.d['events'] if e['chapter'] == ch['id']]
            lo, hi = float(ch['from']), float(max(ch['to'], ch['from'] + 1))
            for e in evs:
                fy = (min(max((e['year0'] - lo) / (hi - lo), 0.0), 1.0))
                ex = x0 + 6 + fy * (seg - 12)
                done = e['sx'] is not None and s['t0'] >= 0 and (
                    any(ss['kind'] == 'event' and ss['event']['id'] == e['id'] and ss['t0'] <= s['t0']
                        for ss in self.sched))
                dr.line([(ex, y - 6), (ex, y + 6)],
                        fill=(e['rgb'] + (215,)) if done else ((170, 166, 156, 60)), width=2)

        # 年份指针
        k = next((i for i, ch in enumerate(chs) if ch['id'] == cur_id), 0)
        lo, hi = float(chs[k]['from']), float(max(chs[k]['to'], chs[k]['from'] + 1))
        fy = min(max((year - lo) / (hi - lo), 0.0), 1.0)
        xp = left + k * seg + 6 + fy * (seg - 12)
        dr.polygon([(xp, y - 4), (xp - 8, y + 11), (xp + 8, y + 11)], fill=ACCENT + (255,))
        dr.ellipse([xp - 3.4, y - 8.4, xp + 3.4, y - 1.6], fill=(252, 248, 240, 245))

    def _pop_chart(self, dr, year, cur):
        """世界人口小图：log 纵轴，从 −500 到 2023。"""
        x0, x1 = self.W - 560, self.W - 78
        y0, y1 = self.H * (1 - BAND_BOT) + 40, self.H - 92
        yr0, yr1 = -500, 2023
        pmin, pmax = math.log(8e7), math.log(8.4e9)

        def P(yr, pop):
            fx = (yr - yr0) / (yr1 - yr0)
            fy = (math.log(pop) - pmin) / (pmax - pmin)
            return x0 + fx * (x1 - x0), y1 - fy * (y1 - y0)

        f_lab = self.serif(15, bold=False)
        f_sm = self.sans(14, bold=False)
        dr.text((x0, y0 - 22), '世 界 人 口', font=self.serif(17), fill=(226, 214, 190, 200))

        # 网格：1 亿 / 10 亿 / 80 亿
        for p, lab in ((1e8, '1 亿'), (1e9, '10 亿'), (8e9, '80 亿')):
            _, gy = P(yr0, p)
            dr.line([(x0, gy), (x1, gy)], fill=(220, 214, 200, 26), width=1)
            dr.text((x0 - 8, gy), lab, font=f_sm, anchor='rm', fill=(214, 208, 194, 110))

        # 曲线（已走过的部分亮，未走的暗）
        ys = [p[0] for p in DT.WORLD_POP]
        ps = [p[1] for p in DT.WORLD_POP]
        pts = [P(y, p) for y, p in zip(ys, ps)]
        # n_cur 是"已经走过的点数"。年份到达最后一个采样点时它会等于 len(pts)，
        # 直接拿去索引就越界（片尾 year=2023 正好踩到）。
        n_cur = min(max(1, sum(1 for y in ys if y <= year)), len(pts) - 1)
        dr.line(pts, fill=(150, 146, 138, 46), width=2)
        dr.line(pts[:n_cur + 1], fill=(226, 196, 132, 210), width=3, joint='curve')
        # 已走过的区域填一层极淡的光
        if n_cur > 2:
            poly = pts[:n_cur + 1] + [(pts[n_cur][0], y1), (x0, y1)]
            dr.polygon(poly, fill=(198, 160, 88, 20))

        cx, cy = P(year, DT.world_pop(year))
        dr.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(255, 246, 224, 240))
        dr.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], outline=(255, 220, 150, 90), width=2)
        dr.text((cx, cy - 16), DT.num_cn(DT.world_pop(year)), font=self.serif(19),
                anchor='ms', fill=(255, 240, 210, 235))
        dr.text((x0 + 2, y1 + 12), '公元前 500', font=f_sm, fill=(206, 200, 188, 105))
        dr.text((x1, y1 + 12), '2023', font=f_sm, anchor='ra', fill=(206, 200, 188, 105))

    def _pop_bar(self, dr, e, x, y, w):
        """当前事件的人口影响。

        分两种，因为**方向可能相反**：

        · 区域事件（`pop`）—— 人口 before → after，条子收缩。黑死病让欧洲从
          8,000 万掉到 5,000 万，这是真的下降，条子长短就是下降幅度。
        · 全球事件（`share`）—— **世界人口在这些年里其实是在涨的**（1918 年
          18 亿 → 20 亿，2020 年 77.9 亿 → 2023 年 80.4 亿）。画一条"收缩的人口条"
          等于暗示人口掉了，这是错的。所以改成"死者占世界人口的比例"，用一条
          细的长条 + 一个极小的实心块，让"占比极小"本身成为信息。

        第一版给新冠写了「78.0 亿 → 77.8 亿，−0.2%」，那是把"死亡数"当成了
        "人口减少数" —— 而同期世界人口是净增的。这种错误比数字不准更糟：
        它给了一个错误的方向。

        返回占用高度 —— 两者都没有就返回 0，让下面的说明文字顶上来。
        """
        p = e.get('pop')
        sh = e.get('share')
        bh = 12
        f_lab = self.serif(15, bold=False)
        f = self.sans(17, bold=False)

        if sh:
            deaths = float(sh['deaths'])
            world = float(sh['world'])
            frac = deaths / max(world, 1.0)
            dr.text((x, y + 4), '占 世 界 人 口', font=f_lab, fill=(206, 198, 184, 170),
                    anchor='lm')
            bx, bw = x + 150, w
            dr.rectangle([bx, y - 2, bx + bw, y + bh], fill=(150, 146, 138, 34))
            # 最小可见宽度 3 px：0.2% 在 180 px 上只有 0.4 px，完全看不见，
            # 而"看不见"会被误读成"没有"。给一个可见的最小刻度，同时在数字上写真值。
            wpx = max(3.0, bw * frac)
            dr.rectangle([bx, y - 2, bx + wpx, y + bh], fill=(226, 186, 116, 230))
            s = f'{DT.num_cn(deaths)} 死 · 约 {frac * 100:.2f}%'
            dr.text((bx + bw + 14, y + 4), s, font=f, anchor='lm', fill=(244, 236, 220, 228))
            return 30

        if not p:
            return 0
        be, af = float(p['before']), float(p['after'])
        k = max(0.06, min(1.0, af / max(be, 1.0)))
        dr.text((x, y + 4), '人 口', font=f_lab, fill=(206, 198, 184, 170), anchor='lm')
        if p.get('label'):
            dr.text((x + 46, y + 4), p['label'], font=self.sans(13, bold=False),
                    anchor='lm', fill=(188, 182, 170, 120))
        bx, bw = x + 150, w
        dr.rectangle([bx, y - 2, bx + bw, y + bh], fill=(150, 146, 138, 34))
        dr.rectangle([bx, y - 2, bx + bw * k, y + bh], fill=(226, 186, 116, 214))
        dr.rectangle([bx + bw * k, y - 2, bx + bw, y + bh], outline=(214, 84, 62, 96), width=1)
        a_s, b_s = DT.pair_cn(be, af)
        s = f'{a_s} → {b_s}'
        dr.text((bx + bw + 14, y + 4), s, font=f, anchor='lm', fill=(244, 236, 220, 228))
        if k < 0.92:
            pct = (1 - k) * 100
            if pct >= 0.4:
                # 百分比也按量级选精度：−0% 是读数里最糟的一种错误，看着像"没有变化"
                ps = f'−{pct:.1f}%' if pct < 1 else f'−{round(pct)}%'
                dr.text((bx + bw + 20 + dr.textlength(s, font=f), y + 4), ps,
                        font=self.sans(17), anchor='lm', fill=ACCENT + (245,))
        return 30

    def _event_card(self, dr, s, t):
        """左下：当前事件的全部读数。

        纵向是硬约束：底带从 0.725H 开始，章节带在 H−46，也就是说可用的净高
        只有约 210 px（1080p）。所以顺序按"最想让人读到的排最上"：
        病名 > 地点年份 > 死亡数 > 人口变化 > 一句说明（最多两行）。
        """
        e = s['event']
        W, H = self.W, self.H
        x = 74
        ytop = H * (1 - BAND_BOT) + 16
        col = e['rgb']

        # ── 病名
        f_d = self.serif(42)
        dr.text((x, ytop), e['disease'], font=f_d, fill=(252, 246, 234, 250))
        dx = x + dr.textlength(e['disease'], font=f_d) + 16
        if e.get('doubt'):
            f_t = self.sans(15)
            tw = dr.textlength('病原未定', font=f_t)
            dr.rounded_rectangle([dx, ytop + 8, dx + tw + 16, ytop + 30], radius=4,
                                 outline=(208, 152, 122, 160), width=1)
            dr.text((dx + 8, ytop + 19), '病原未定', font=f_t, anchor='lm', fill=(228, 174, 142, 235))
            dx += tw + 28
        dr.text((dx, ytop + 19), f'证据 {e.get("grade", "C")} · {DT.grade_note(e)}',
                font=self.sans(15), anchor='lm', fill=(200, 194, 182, 145))

        # ── 地点、年份跨度、疫种
        f_p = self.sans(20, bold=False)
        sub = e['place']
        sub += f"　{e['year0']}" + (f"–{e['year1']}" if e['year1'] != e['year0'] else '')
        dr.text((x, ytop + 52), sub, font=f_p, fill=(214, 206, 192, 190))

        # ── 死亡数（这一行是主角，用疫种的颜色）
        f_n = self.serif(31)
        dr.text((x, ytop + 82), e['deaths'], font=f_n, fill=col + (252,))
        dr.text((x + dr.textlength(e['deaths'], font=f_n) + 14, ytop + 95), '死',
                font=self.sans(17, bold=False), fill=(206, 198, 186, 165))

        # ── 人口条
        y = ytop + 126
        used = self._pop_bar(dr, e, x, y + 8, 180)
        cy = y + (used or 0) + 12

        # ── 一句说明：两行，宽 900（不会碰到右侧人口图）
        f_c = self.serif(18, bold=False)
        for i, ln in enumerate(wrap_cn(dr, e['caption'], f_c, 900)[:2]):
            dr.text((x, cy + i * 26), ln, font=f_c, fill=(226, 220, 206, 205))

    def _title_block(self, dr, s):
        """左上：常驻片名 + 当前章节。

        位置：**从 y=166 起**，整块下移约 130 px。
        为什么：用户要在左上角压自己的 logo，所以 y<150、x<640 这块必须留空。
        原来的位置（34–160）正好在 logo 位，整块搬下来之后
        `layout_check.py` 会断言"左上 640×150 内不许有文字"。

        代价是文字现在压在地图上（而不是压在上暗带的纯黑里），
        所以 `_title_scrim()` 在它背后铺了一层柔化暗底 ——
        否则光点从字底下扫过时，字会被吃掉。
        """
        ch = s.get('chapter')
        Y0, Y1, Y2, Y3 = 166, 194, 254, 276
        dr.text((74, Y0), '全 球 瘟 疫 与 人 口', font=self.serif(21), fill=(216, 196, 160, 190))
        if ch:
            k = next((i for i, c in enumerate(self.d['chapters']) if c['id'] == ch['id']), 0)
            dr.text((74 + dr.textlength('全 球 瘟 疫 与 人 口', font=self.serif(21)) + 26, Y0),
                    f'第 {k + 1:02d} 章 / 共 {len(self.d["chapters"])} 章',
                    font=self.sans(16, bold=False), fill=(190, 184, 172, 150))
        dr.text((74, Y1), ch['name'] if ch else '前 430 — 2023',
                font=self.serif(42), fill=(242, 232, 210, 255),
                stroke_width=2, stroke_fill=(8, 10, 12, 150))
        if ch:
            evs = [e for e in self.d['events'] if e['chapter'] == ch['id']]
            dr.text((74, Y2), ch['sub'], font=self.serif(17, bold=False), fill=(212, 202, 180, 190))
            dr.text((74, Y3), f'本章 {len(evs)} 场疫', font=self.sans(15, bold=False),
                    fill=(196, 190, 178, 145))
        else:
            dr.text((74, Y2), '九章 · 二千四百年 · 从雅典到新冠',
                    font=self.serif(17, bold=False), fill=(212, 202, 180, 190))

    def _year_block(self, dr, year, s):
        """右上：年份读数 + 第几场。整块收在上暗带内（约 0.155H）。

        年份是全片唯一连续变化的数字，所以给它最大字号；但字号一大，
        基线上方就会顶出画面，所以这里按"右下角对齐"排版，让数字往上长。
        """
        W = self.W
        head, num = DT.year_cn(year)
        fh = self.sans(22, bold=False)
        fn = self.serif(86)
        fw = self.sans(22, bold=False)
        nw = dr.textlength(num, font=fn)
        hw = dr.textlength(head, font=fh)
        ww = dr.textlength('年', font=fw)
        gap = 12
        baseline = 118
        x0 = W - 74 - (hw + gap + nw + gap * 0.6 + ww)
        dr.text((x0, baseline), head, font=fh, anchor='ls', fill=(230, 222, 206, 200))
        dr.text((x0 + hw + gap, baseline), num, font=fn, anchor='ls',
                fill=(242, 228, 198, 255), stroke_width=2, stroke_fill=(18, 14, 10, 175))
        dr.text((x0 + hw + gap + nw + gap * 0.6, baseline), '年', font=fw, anchor='ls',
                fill=(230, 222, 206, 200))

        # 第几场 / 共几场（贴着年份下方，仍在带内）
        idx = 0
        for ss in self.sched:
            if ss['kind'] == 'event':
                idx += 1
                if ss is s:
                    break
        if s['kind'] == 'event':
            lab = f'第 {idx:02d} 场 / 共 {self.total_events} 场'
        elif s['kind'] == 'chapter':
            k = next((j for j, c in enumerate(self.d['chapters'])
                      if c['id'] == s['chapter']['id']), 0)
            lab = f'第 {k + 1:02d} 章 / 共 {len(self.d["chapters"])} 章'
        elif s['kind'] == 'intro':
            lab = '序'
        else:
            lab = '尾声'
        dr.text((W - 74, baseline + 18), lab, font=self.sans(16, bold=False), anchor='ra',
                fill=(196, 190, 178, 140))

    def _plate(self, i):
        """第 i 单元的底板：底图 + 已出场光点 + 上下暗带。

        这三层在一个单元内是**常量**，所以合成一次就够，按单元缓存。
        不缓存的话每帧都要做三次 1080p 的浮点混合，实测占一帧 84 ms 里的 56 ms ——
        而画面在这三层上根本没变过，纯属白算。
        """
        key = ('plate', i)
        hit = self._hud_cache.get(key)
        if hit is not None:
            return hit

        dots = self._dots_layer(i)
        img = self.base * (1 - dots[..., 3:4]) + dots[..., :3] * dots[..., 3:4]
        scr = self._scrim()
        a = scr[..., 3:4]
        img = img * (1 - a) + scr[..., :3] * a

        plate = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), 'RGB')
        self._hud_cache[key] = plate
        while len(self._hud_cache) > 12:
            # 只淘汰 plate，常量的底（scrim / tscrim）留着
            k = next((k for k in self._hud_cache if k != 'scrim'), None)
            if k is None:
                break
            self._hud_cache.pop(k)
        return plate

    # ------------------------------------------------------------ 帧
    def frame(self, t):
        i = SC.at(self.sched, t)
        s = self.sched[i]
        year = SC.year_at(self.sched, t)

        comp = self._plate(i).convert('RGBA')
        if s['kind'] == 'event':
            self._draw_focus(comp, t, s)
        # 左上角暗底已并入 _plate()（随底板缓存），这里不再逐帧混合。
        dr = ImageDraw.Draw(comp, 'RGBA')

        if s['kind'] in ('intro',):
            self._intro(comp, dr, t, s)
        elif s['kind'] == 'outro':
            self._outro(comp, dr, t, s, year)
        elif s['kind'] == 'chapter':
            self._title_block(dr, s)
            self._year_block(dr, year, s)
            self._chapter_card(dr, s)
            self._timeline(dr, year, s)
        else:
            self._title_block(dr, s)
            self._year_block(dr, year, s)
            self._pop_chart(dr, year, s)
            self._event_card(dr, s, t)
            self._timeline(dr, year, s)

        # 解说字幕（可选）：盖在所有图层之上，但压在章节带之下
        if self.subs:
            self._subtitle(dr, t)
        return comp

    def _subtitle(self, dr, t):
        """解说字幕：地图带内居中，带半透明暗底，并**动态避开当前事件的脉冲环**。

        位置的约束是硬的（1080p）：
          · 左下事件卡 y 783–1000、x 74–980；右下人口图 x 1360–1842；
          · 章节带 y 1034；地图带有效区 y 162–767。

        实测没有一条"静态空带"可用：把每个事件连脉冲环一起算，最深的
        hiv1981 下缘到 760.3，事件卡上沿 783 —— 只剩 23 px。所以改成
        **按当前事件避让**：在 [180, 720] 里挑一个与当前事件范围不相交的 y，
        优先低位（字幕惯例在下方），实在不行往上让。

        只避让**当前**事件：已经出场的点都压暗了，字幕的暗底盖过它们不损失信息；
        而当前这一场正是观众在读的，绝不能被字幕切一半。
        """
        import narration as NR
        import stage as ST
        if not hasattr(self, '_subs'):
            self._subs = NR.units_with_text(self.sched)
        text, alpha = NR.subtitle_at(self._subs, t)
        if not text or alpha <= 0.01:
            return

        # 先量出要画几行、多宽（两行以内）
        f = self.serif(27, bold=False)
        lines, cur = [], ''
        for ch in text:
            if dr.textlength(cur + ch, font=f) > 780 and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
        lines = lines[:2]
        lh = 40
        h = lh * len(lines)
        tw = max(dr.textlength(ln, font=f) for ln in lines)
        box_h = h + 16

        # 当前事件占的纵向范围（含脉冲环）
        i = SC.at(self.sched, t)
        s = self.sched[i]
        if s['kind'] == 'event':
            e = s['event']
            r = ST.extent_1080(e) * (self.W / 1920.0)
            cy = e['sy']
            busy = (cy - r - 12, cy + r + 12)
        else:
            busy = None

        top_lim = self.H * ST.BAND_TOP + 18
        bot_lim = self.H * (1 - ST.BAND_BOT) - box_h - 10

        # 候选顺序：**先下端、再上端、最后才是中间**。
        # 为什么不能直接从下往上逐个试：那一场事件的脉冲环常常占满下半幅，
        # 逐格往上试会一路走到画面正中（实测 americas1600 时字幕落到了 y≈500），
        # 视觉上就从"字幕"变成了"标题"，还压住地图上的 The West/The East。
        # 地图中部是这张图自己的叙事区，字幕不该停在那里。
        cands = []
        cands += list(range(int(bot_lim), max(int(bot_lim) - 150, int(top_lim)), -8))
        cands += list(range(int(top_lim), min(int(top_lim) + 150, int(bot_lim)), 8))
        cands += list(range(int(bot_lim), int(top_lim) - 1, -8))
        y0 = None
        for cand in cands:
            if busy and not (cand + box_h < busy[0] or cand > busy[1]):
                continue
            y0 = cand
            break
        if y0 is None:
            y0 = int(bot_lim)

        cx = self.W / 2
        box = [cx - tw / 2 - 22, y0 - 8, cx + tw / 2 + 22, y0 + box_h]
        a = int(alpha * 168)
        dr.rounded_rectangle(box, radius=8, fill=(8, 10, 12, a))
        for k, ln in enumerate(lines):
            dr.text((cx, y0 + 8 + k * lh + lh / 2), ln, font=f, anchor='mm',
                    fill=(246, 240, 226, int(alpha * 248)),
                    stroke_width=1, stroke_fill=(6, 8, 10, int(alpha * 180)))

    def _chapter_card(self, dr, s):
        """章节卡：一个可以呼吸的顿点。

        没有它，33 场疫就是 33 个光点连着闪，观众会失去"现在跳到另一个世纪"的感觉。
        所以每章开头单独一拍：章号 + 章名 + 一句提要 + 本章几场疫。
        """
        ch = s['chapter']
        W, H = self.W, self.H
        idx = next((i for i, c in enumerate(self.d['chapters']) if c['id'] == ch['id']), 0)
        n = len(self.d['chapters'])
        x = 74
        y = H * (1 - BAND_BOT) + 40

        dr.text((x, y + 30), f'{idx + 1:02d} / {n:02d}', font=self.serif(76),
                fill=(GOLD[0], GOLD[1], GOLD[2], 60))
        dr.line([(x, y + 96), (x + 168, y + 96)], fill=GOLD + (110,), width=2)

        dr.text((x + 210, y - 6), ch['name'], font=self.serif(60), fill=(246, 236, 214, 252))
        dr.text((x + 210, y + 74), ch['sub'], font=self.serif(23, bold=False), fill=(206, 196, 176, 200))

        evs = [e for e in self.d['events'] if e['chapter'] == ch['id']]
        dr.text((x + 210, y + 112), f'本章 {len(evs)} 场疫　·　{evs[0]["year0"]} – {evs[-1]["year1"]}',
                font=self.sans(18, bold=False), fill=(196, 190, 178, 150))
        # 本章病种的色点，一行小预览
        bx = x + 210
        for e in evs:
            dr.ellipse([bx, y + 140, bx + 9, y + 149], fill=e['rgb'] + (230,))
            bx += 20

    def _intro(self, comp, dr, t, s):
        W, H = self.W, self.H
        u = min(max((t - s['t0']) / max(s['t1'] - s['t0'], 1e-3), 0.0), 1.0)
        fade = min(1.0, u / 0.28)
        cx, cy = W / 2, H * 0.40
        dr.text((cx, cy - 70), '全 球 瘟 疫 与 人 口', font=self.serif(78),
                anchor='mm', fill=(246, 236, 214, int(255 * fade)))
        self._rule(dr, cx - 300, cx + 300, cy + 4, int(150 * fade))
        dr.text((cx, cy + 44), '什么病 · 在哪 · 哪一年 · 死了多少 · 人口从多少到多少',
                font=self.serif(26, bold=False), anchor='mm', fill=(214, 204, 186, int(210 * fade)))
        dr.text((cx, cy + 92),
                f'前 430 年 —  2023 年　·　{len(self.d["chapters"])} 章　·　{self.total_events} 场大疫',
                font=self.sans(20, bold=False), anchor='mm', fill=(198, 188, 168, int(170 * fade)))

    def _outro(self, comp, dr, t, s, year):
        W, H = self.W, self.H
        cx = W / 2
        y = H * 0.30
        dr.text((cx, y), '二 千 四 百 年', font=self.serif(64), anchor='mm', fill=(246, 236, 214, 250))
        self._rule(dr, cx - 240, cx + 240, y + 62, 140)

        rows = [
            ('世界人口', '1 亿  →  80 亿'),
            ('最重的一次（按比例）', '美洲　−90%'),
            ('最重的一次（按人数）', '黑死病　7,500 万 – 2 亿'),
            ('唯一被消灭的', '天花　1980'),
        ]
        y0 = y + 116
        for k, (a, b) in enumerate(rows):
            f = self.serif(24, bold=False)
            dr.text((cx - 30, y0 + k * 52), a, font=f, anchor='rm', fill=(200, 192, 176, 190))
            dr.text((cx + 30, y0 + k * 52), b, font=self.serif(24), anchor='lm',
                    fill=(240, 226, 196, 240))

        dr.text((cx, H - 150), '名气最大的病，不是杀人最多的病。',
                font=self.serif(30), anchor='mm', fill=(226, 210, 178, 235))
        dr.text((cx, H - 108), '鼠疫被记住，是因为它反复光顾留下文字；真正吃掉最多人的是天花、结核、疟疾、麻疹 —— 它们只制造基线。',
                font=self.serif(19, bold=False), anchor='mm', fill=(198, 190, 176, 165))
