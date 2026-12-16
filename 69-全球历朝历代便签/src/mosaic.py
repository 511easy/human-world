"""便签世界：63 张卡铺在一张画布上，镜头飞过去，飞到哪张哪张亮。

这是和 `film.py` 完全不同的镜头语言：

* `film.py` 是**切**：一张卡占满画幅，靠交叉淡化过渡。
* 本文件是**飞**：所有卡同时存在于一个"桌面"上，相机在桌面上移动。
  被飞向的那张全亮，其余的压到 52% 亮度 —— 观众始终知道"还有很多张，
  我正在看其中一张"。这个"还有很多"就是"全球历朝历代"这句话的画面形式。

三条关键决定：

**1. 相机是唯一的。** 世界坐标里只有一条相机轨道，所有卡用它投影。
   不做"每张卡自己居中的小动画" —— 那样接起来会像幻灯片，而不是一个空间。

**2. 桌面不旋转、卡不旋转。** 斜放会更像散落的纸条，但会让 1px 的边框
   变成锯齿，而且文字在倾斜时锐度下降。宁可整齐，靠明暗分出前后。
   物理感由**边框 + 阴影 + 亮度差**给，不由倾斜给。

**3. 四级 mipmap。** 相机从 0.14（整桌）推到 0.84（一张卡占 84% 宽），
   跨度 6 倍。只用原图，缩小时每帧要重采样二十多张 1080 宽的图，跑不动；
   只在 1080 上按需缩放，放大时又会糊。所以每一级取"够用且不小于目标"的
   那一层，剩下的比例用 bilinear 补 —— 任何一帧的重采样比都不超过 2:1。

跑：
    python src/mosaic.py --preview 0-30      # 前 30 秒
    python src/mosaic.py                     # 全片
    python src/mosaic.py --stills 8,120,300  # 抽几帧看图
"""
import argparse
import math
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'src'))

import card as R  # noqa: E402
import cards as C  # noqa: E402
import kit as K  # noqa: E402

OUT = os.path.join(HERE, 'out')
CACHE = os.path.join(HERE, '.build/cards')
W, H = 1080, 1920

# ---------------------------------------------------------------- 桌面布局
COLS = 6
GAP_X = 300
GAP_Y = 300
NOTE_W, NOTE_H = 1080, 1920
PITCH_X = NOTE_W + GAP_X
PITCH_Y = NOTE_H + GAP_Y

# 相机
S_FOCUS = 0.84        # 一张卡占画幅宽度的 84%（四周留出邻卡）
S_OVER = 0.150        # 整桌
FOCUS_LIFT = 0.0      # 被聚焦的卡微微"抬起"（不旋转，只提亮）

# 亮度
DIM = 0.50            # 邻卡压到 50%

# 节奏
T_INTRO = 3.4         # 开场：整桌停留
T_TRAVEL = 2.05       # 同章内飞行
T_TRAVEL_CH = 2.75    # 跨章飞行（中间拉高一次）
T_HOLD = 4.55         # 停留（读字时间）
T_TAIL = 5.2          # 收尾：拉回整桌

MIP = [1080, 540, 270, 135]


def ease(p):
    """smoothstep：两端速度为 0。飞行的"起"与"落"都必须慢，
    否则 2 秒的移动会像被拽了一下。"""
    p = min(max(p, 0.0), 1.0)
    return p * p * (3.0 - 2.0 * p)


def ease_io5(p):
    p = min(max(p, 0.0), 1.0)
    return p ** 3 * (p * (p * 6 - 15) + 10)


def layout():
    """返回 [(key, card, x, y)] 与桌面尺寸。蛇形排布，相邻的卡挨着。

    蛇形而不是行优先：镜头永远在"隔壁"，很少出现横穿整块画布的长途。
    只有跨章那几次值得拉远一次。
    """
    slots, n = [], 0
    seq = [dict(key='__title__', ch=-1)] + C.CARDS + [dict(key='__end__', ch=-2)]
    for i, c in enumerate(seq):
        r, col = divmod(i, COLS)
        if r % 2 == 1:                       # 奇数行反向，形成蛇形
            col = COLS - 1 - col
        slots.append((i, c, col * PITCH_X, r * PITCH_Y))
        n = i
    rows = n // COLS + 1
    w = COLS * PITCH_X - GAP_X
    h = rows * PITCH_Y - GAP_Y
    return slots, w, h


# ---------------------------------------------------------------- 烘焙
def bake_card(card, idx, total, per_ch, in_ch):
    """把一张卡烘成 1080×1920 的图，并落盘。

    落盘是为了**第二次跑不用重算**：建图要 60–80 ms 一张，65 张约 5 秒，
    但一次全片要跑十几分钟，调试时每次都重算很浪费。`.build/` 已在 .gitignore。
    """
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, f'{card["key"]}.png')
    if os.path.exists(p) and os.path.getsize(p) > 4096:
        return Image.open(p).convert('RGB').copy()
    im, _bb, _mk = R.draw_card(card, idx, total, C.CHAPTERS[card['ch']],
                              card['ch'], per_ch[card['ch']],
                              in_ch=in_ch, vig=0.34)
    im.save(p)
    return im


def bake_all():
    per = {}
    for c in C.CARDS:
        per[c['ch']] = per.get(c['ch'], 0) + 1
    seen = {}
    imgs = {}
    t = time.time()
    for i, c in enumerate(C.CARDS):
        seen[c['ch']] = seen.get(c['ch'], 0) + 1
        imgs[c['key']] = bake_card(c, i, len(C.CARDS), per, seen[c['ch']])
    imgs['__title__'] = R.draw_title(len(C.CARDS)).convert('RGB')
    imgs['__end__'] = R.draw_end(len(C.CARDS)).convert('RGB')
    print(f'烘焙 {len(imgs)} 张，{time.time() - t:.1f}s')
    return imgs


def build_mips(imgs):
    """每一级 mipmap：原图 + 540 + 270 + 135。"""
    mips = {}
    for k, im in imgs.items():
        lv = {1080: im}
        for s in MIP[1:]:
            lv[s] = im.resize((s, int(round(s * H / W))), Image.LANCZOS)
        mips[k] = lv
    return mips


# ---------------------------------------------------------------- 相机轨道
def keyframes(slots, w, h):
    """返回 [(t, cx, cy, s, focus_key)]，按时间升序。

    每个节拍两个关键帧：到达（焦点）与离开（同位置，形成停留）。
    跨章时在两卡之间插一个"拉高"的中间帧 —— 一次跨章 2.75 秒里，
    前 0.9 秒拉远、后 1.85 秒推进，观众先看见"换了一区"，再落到新卡上。
    """
    cx0, cy0 = w / 2.0, h / 2.0
    ks = []
    t = 0.0
    # 开场：整桌，缓慢推进一点
    ks.append((t, cx0, cy0, S_OVER * 0.92, None))
    ks.append((t + T_INTRO, cx0, cy0, S_OVER * 1.06, None))
    t += T_INTRO

    prev = None
    for i, c, x, y in slots:
        fx = x + NOTE_W / 2.0
        fy = y + NOTE_H / 2.0
        if prev is not None:
            same = (c['ch'] == prev[1]['ch'])
            dur = T_TRAVEL if same else T_TRAVEL_CH
            if not same and c['ch'] >= 0 and prev[1]['ch'] >= 0:
                px = prev[2] + NOTE_W / 2.0
                py = prev[3] + NOTE_H / 2.0
                ks.append((t + dur * 0.34, (px + fx) / 2.0, (py + fy) / 2.0, 0.30, None))
            t += dur
        ks.append((t, fx, fy, S_FOCUS, c['key']))
        t += T_HOLD
        prev = (i, c, x, y)

    # 收尾：拉回整桌
    ks.append((t + T_TAIL * 0.62, cx0, cy0, S_OVER * 1.02, None))
    ks.append((t + T_TAIL, cx0, cy0, S_OVER * 0.96, None))
    return ks, t + T_TAIL


class Cam:
    def __init__(self, cx, cy, s):
        self.cx, self.cy, self.s = cx, cy, s

    def rect(self, x, y, w, h):
        """世界矩形 -> 屏幕矩形（浮点）。"""
        return ((x - self.cx) * self.s + W / 2.0,
                (y - self.cy) * self.s + H / 2.0,
                w * self.s, h * self.s)

    def view_bounds(self):
        hw, hh = W / 2.0 / self.s, H / 2.0 / self.s
        return self.cx - hw, self.cy - hh, self.cx + hw, self.cy + hh


def cam_at(ks, t):
    """在关键帧之间插值。位置与缩放**同时**线性插值到同一个 ease 上，
    保证镜头走的是直线、缩放不跳。"""
    if t <= ks[0][0]:
        return Cam(ks[0][1], ks[0][2], ks[0][3])
    if t >= ks[-1][0]:
        return Cam(ks[-1][1], ks[-1][2], ks[-1][3])
    for i in range(len(ks) - 1):
        t0, x0, y0, s0, _k0 = ks[i]
        t1, x1, y1, s1, _k1 = ks[i + 1]
        if t0 <= t <= t1:
            p = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
            e = ease(p)
            return Cam(x0 + (x1 - x0) * e, y0 + (y1 - y0) * e, s0 + (s1 - s0) * e)
    return Cam(ks[-1][1], ks[-1][2], ks[-1][3])


# ---------------------------------------------------------------- 桌面底
_bg_cache = {}


def table_bg(w, h):
    """桌面：比卡片更暗一层，加极淡的格线。卡片才有"放在上面"的感觉。"""
    key = (int(w), int(h))
    if key in _bg_cache:
        return _bg_cache[key]
    im = Image.new('RGB', (int(w), int(h)), (9, 9, 8))
    d = ImageDraw.Draw(im)
    step = 270
    for x in range(0, int(w), step):
        d.line([(x, 0), (x, int(h))], fill=(14, 14, 12), width=1)
    for y in range(0, int(h), step):
        d.line([(0, y), (int(w), y)], fill=(14, 14, 12), width=1)
    _bg_cache[key] = im
    return im


# ---------------------------------------------------------------- 单帧
_resize_cache = {}


def _pick_level(s):
    need = NOTE_W * s
    for lv in MIP:
        if lv >= need:
            return lv
    return MIP[-1]


def _card_bitmap(mips, key, s, bright):
    """取一张卡在比例 s、亮度 bright 下的位图。缓存按 (key, 目标宽, 亮度 1/32) 分桶。"""
    lv = _pick_level(s)
    tw = max(8, int(round(NOTE_W * s / 2.0)) * 2)      # 取偶数宽，缩小一半时不丢半像素
    th = max(8, int(round(tw * H / W)))
    bq = int(round(bright * 32))
    ck = (key, tw, bq)
    hit = _resize_cache.get(ck)
    if hit is not None:
        return hit

    src = mips[key][lv]
    im = src.resize((tw, th), Image.BILINEAR)
    if bq < 32:
        a = np.asarray(im).astype(np.float32) * (bq / 32.0)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if len(_resize_cache) > 900:
        _resize_cache.clear()
    _resize_cache[ck] = im
    return im


def render_frame(cam, mips, slots, fade=1.0):
    vx0, vy0, vx1, vy1 = cam.view_bounds()
    # 背景只画可见部分（用最近的一级网格对齐，避免每帧重建整张桌面）
    frame = Image.new('RGB', (W, H), (9, 9, 8))

    vis = []
    for i, c, x, y in slots:
        if x > vx1 or x + NOTE_W < vx0 or y > vy1 or y + NOTE_H < vy0:
            continue
        sx, sy, sw, sh = cam.rect(x, y, NOTE_W, NOTE_H)
        ccx, ccy = sx + sw / 2.0, sy + sh / 2.0
        # 与画幅中心的归一化距离 —— 越靠中间越亮
        d = math.hypot((ccx - W / 2.0) / W, (ccy - H / 2.0) / H)
        prox = math.exp(-(d / 0.34) ** 2)
        z = min(cam.s / S_FOCUS, 1.0)
        bright = DIM + (1.0 - DIM) * prox * z
        vis.append((sx, sy, sw, sh, bright, c['key']))

    # 远的先画，近的后画（这里没有真正的 z 排序，按面积升序即可）
    vis.sort(key=lambda v: v[2])

    for sx, sy, sw, sh, bright, key in vis:
        im = _card_bitmap(mips, key, cam.s, bright)
        tw, th = im.size
        px = int(round(sx + (sw - tw) / 2.0))
        py = int(round(sy + (sh - th) / 2.0))
        # 阴影：在卡下方压一层纯黑，便宜且足够
        if bright > DIM + 0.02:
            sh_w = max(2, int(tw * 0.03))
            ImageDraw.Draw(frame).rectangle(
                [px + sh_w, py + sh_w, px + tw + sh_w, py + th + sh_w],
                fill=(4, 4, 3))
        frame.paste(im, (px, py))

    # 边框：1–2 px。没有它，暗卡与暗桌分不开
    lw = 2 if cam.s > 0.3 else 1
    d = ImageDraw.Draw(frame)
    for sx, sy, sw, sh, bright, key in vis:
        im = _card_bitmap(mips, key, cam.s, bright)
        tw, th = im.size
        px = int(round(sx + (sw - tw) / 2.0))
        py = int(round(sy + (sh - th) / 2.0))
        edge = int(28 + 70 * (bright - DIM) / (1.0 - DIM))
        d.rectangle([px - lw, py - lw, px + tw + lw - 1, py + th + lw - 1],
                    outline=(edge, edge, min(255, edge + 6)), width=lw)

    frame = _vignette(frame, 0.46)
    if fade < 1.0:
        a = np.asarray(frame).astype(np.float32) * fade
        frame = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return frame, len(vis)


_vig_cache = {}


def _vignette(im, strength):
    key = (im.size, round(strength, 3))
    if key not in _vig_cache:
        w, h = im.size
        yy, xx = np.mgrid[0:h, 0:w]
        cx, cy = w / 2.0, h / 2.0
        r = np.hypot((xx - cx) / (w * 0.66), (yy - cy) / (h * 0.66))
        _vig_cache[key] = np.clip(
            1.0 - strength * np.clip(r - 0.42, 0, None) ** 1.5, 0.0, 1.0)[:, :, None]
    return Image.fromarray(np.clip(np.asarray(im).astype(np.float32) *
                                   _vig_cache[key], 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- 出片
def render(out_path, slots, mips, ks, total, fps=30, crf=18, t_from=0.0, t_to=None):
    t_to = total if t_to is None else min(t_to, total)
    f0, f1 = int(round(t_from * fps)), int(round(t_to * fps))
    n = f1 - f0

    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps),
           '-i', '-', '-an',
           '-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf),
           '-pix_fmt', 'yuv420p', '-g', str(fps * 2),
           '-movflags', '+faststart', out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    t_start = time.time()
    fade_in = min(0.5, total * 0.02)
    fade_out = 0.7
    for fi in range(f0, f1):
        t = fi / float(fps)
        cam = cam_at(ks, t)
        fade = 1.0
        if t < fade_in:
            fade = t / fade_in
        if t > total - fade_out:
            fade = max(0.0, (total - t) / fade_out)
        fr, _nv = render_frame(cam, mips, slots, fade)
        proc.stdin.write(np.asarray(fr, dtype=np.uint8).tobytes())
        if fi % (fps * 10) == 0:
            el = time.time() - t_start
            done = fi - f0 + 1
            eta = el / done * (n - done)
            print(f'  {done}/{n} {100.0 * done / max(n, 1):5.1f}% '
                  f'{el:6.1f}s  eta {eta:6.1f}s  s={cam.s:.3f}', flush=True)

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit(f'ffmpeg 失败 rc={proc.returncode}')
    print(f'wrote {out_path}  {os.path.getsize(out_path) / 1048576:.1f} MB')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=None)
    ap.add_argument('--preview', default=None, help='如 0-30')
    ap.add_argument('--stills', default=None, help='如 8,120,300 只出这几帧')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--crf', type=int, default=18)
    args = ap.parse_args()

    slots, w, h = layout()
    ks, total = keyframes(slots, w, h)
    print(f'桌面 {w}×{h}，{len(slots)} 张，{len(ks)} 个关键帧，总长 '
          f'{total:.1f}s = {int(total // 60)}分{total % 60:.0f}秒')

    imgs = bake_all()
    mips = build_mips(imgs)
    os.makedirs(OUT, exist_ok=True)

    if args.stills:
        sd = os.path.join(OUT, 'stills')
        os.makedirs(sd, exist_ok=True)
        for s in args.stills.split(','):
            t = float(s)
            fr, nv = render_frame(cam_at(ks, t), mips, slots)
            p = os.path.join(sd, f't{t:07.1f}.png')
            fr.save(p)
            print(f'  {p}  ({nv} 张可见)')
        return

    if args.preview:
        a, b = args.preview.split('-')
        out = args.out or os.path.join(OUT, f'预览-{args.preview}.mp4')
        render(out, slots, mips, ks, total, args.fps, args.crf, float(a), float(b))
    else:
        out = args.out or os.path.join(OUT, '全球历朝历代便签.mp4')
        render(out, slots, mips, ks, total, args.fps, args.crf)


if __name__ == '__main__':
    main()
