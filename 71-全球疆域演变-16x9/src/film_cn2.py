"""71 重做 v2：**统一色调 + 满幅**的地图演变片。参考 65 的做法。

## 用户的五条要求，逐条落到这里

1. **按 69 的底色** —— 海、陆地、暗角、描边全部沿用 `worldfilm.map_plate`，
   一个像素都不重画。底色仍是 69 的 (13,12,11) 与陆地 (74,71,66)。

2. **颜色统一，不要一块一块跳来跳去** —— 这是关键的一条。
   69 的 `polity_color(name)` 给每个政权分配一个**独立色相**（红橙黄绿青蓝紫），
   1500 年那一帧有 19 个主色块、色相跨度 303°，整张图像调色盘。
   这一版改成**单一色系**：非中国政权全部落在石青一带（色相 200–213°），
   只靠**明度 6 档 + 微饱和**区分；中国单独用朱红。
   于是整张图是"一片冷灰蓝 + 一处红"，而不是彩虹。
   颜色只由政权名决定（`_hash32` 纯函数），跨快照**永不变化** ——
   同一块地从 1000 年到 1500 年一直是同一个色，观众才能追着看它换了主人。

3. **不要花里胡哨** —— 上一版我自作主张给"疆域变了的政权"叠了暖白亮边，
   实测在底色区打上 67665 个差异像素（3.26% 画布），画面变成一堆白圈，
   正是"乱七八糟"的来源。**这一版没有任何高亮层**，只有底色 + 边界 + 标注。

4. **整个地图铺满，不要留白** —— 69 的成片里地图只占画布高 74%
   （上下各 140px 黑边），根因是 Robinson 全世界宽高比 1.97 塞进 16:9 的 1.78。
   这一版：纬度取全世界（-85…90），并按高度反算出**比画布更宽**的画布
   （2129×1080）渲染，再居中裁掉两侧 104px —— 地图纵向 100% 铺满。

5. **参考 65 的源码** —— 取它三件事：
   · `ROLE_STYLE` 的思路：不用彩虹，靠角色分层的明度差；
   · 小块过滤（`barea < 300` 不标），避免碎块糊成噪点；
   · 目标分辨率直接渲染，不做"大图再缩"的二次重采样。

## 为什么另写一个文件

`film_cn.py` 是这一轮里我建的，已经出过短版和长版。
重新生成它会覆盖那两个成片所对应的产物，所以新开一个文件，旧的照旧留着。

跑：
    python src/film_cn2.py --mode short
    python src/film_cn2.py --mode long
"""
import argparse
import colorsys
import json
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(REPO, '69-全球历朝历代便签', 'src'))

import worldfilm as WF   # noqa: E402  69 的渲染核心
import mapdraw as MW     # noqa: E402
import proj as PJ        # noqa: E402
import table as T        # noqa: E402

W, H = 1920, 1080
FPS = 30
OUT = os.path.join(HERE, 'out')
RAW = os.path.join(REPO, '69-全球历朝历代便签', 'data', 'raw')

# 纬度取全世界，换 100% 纵向铺满（69 用 -58…79，只占 74%）
LAT_S, LAT_N = -85.0, 90.0

CAPTION = {
    -3000: '文字出现之后', -2000: '河谷与草原', -1500: '青铜世界的边缘',
    -1000: '铁器尚未到来', -700: '帝国之前', -500: '轴心时代',
    -400: '波斯与希腊', -300: '亚历山大之后', -200: '秦与罗马',
    -100: '丝路开通', 100: '两大帝国', 200: '三国与罗马危机',
    300: '迁徙与分裂', 400: '西罗马崩解', 500: '新的宗教帝国',
    600: '隋与伊斯兰前夜', 700: '唐与倭马亚', 800: '查理曼与阿拔斯',
    900: '分裂的哈里发', 1000: '宋与塞尔柱', 1100: '十字军',
    1200: '蒙古之前', 1279: '蒙古极盛', 1300: '四个汗国',
    1400: '帖木儿与明', 1500: '大洋航路', 1600: '白银与火器',
    1650: '威斯特伐利亚', 1700: '财政与常备军', 1800: '工业前夜',
    1900: '帝国主义的顶点',
}


def years():
    """31 个快照年份，**按数值升序**。

    不能用 sorted(os.listdir())：帧名把负号编成 m、正号编成 p，
    字符串序会把公元前整段倒着排（前100 → 前2000 → 前3000）。
    """
    out = []
    for fn in os.listdir(RAW):
        if not (fn.startswith('world_') and fn.endswith('.geojson')):
            continue
        s = fn[len('world_'):-len('.geojson')]
        out.append(-int(s[2:]) if s.startswith('bc') else int(s))
    return sorted(out)


# ---------------------------------------------------------------- 统一色调
def _hash32(s):
    """FNV-1a。**不能用内置 hash()** —— CPython 每次进程加随机盐，
    同一政权两次渲染会拿到不同颜色，"跨快照稳定"就无从谈起。"""
    h = 0x811C9DC5
    for ch in s:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def unified_color(name):
    """非中国政权：**同一色系**（石青 200–213°），只靠明度分级。

    为什么这样做：69 的 `polity_color` 是每个名字一个随机色相，
    1500 年一帧里 19 个主色块色相跨度 303° —— 就是用户说的
    "一块块颜色跳来跳去、花里胡哨"。这里把色相钉死在一小段里，
    相邻政权靠**明度差**分开（6 档，跨度 0.29–0.50），
    整张图读起来是"一张冷色调的图"，而不是"一盒蜡笔"。
    """
    h = _hash32(name)
    hue = 200 + (h % 14)                       # 200–213，石青一带
    sat = 0.13 + ((h >> 8) % 4) * 0.028        # 0.13–0.214，很淡
    lig = 0.29 + ((h >> 12) % 6) * 0.042       # 0.29–0.50，六档
    r, g, b = colorsys.hls_to_rgb(hue / 360.0, lig, sat)
    return int(r * 255), int(g * 255), int(b * 255)


_ORIG_COLOR = WF.polity_color
_ORIG_CROP = (MW.CROP_TOP, MW.CROP_BOT, MW.CROP_H)


def use_unified(on=True):
    WF.polity_color = unified_color if on else _ORIG_COLOR
    WF._MAP_CACHE.clear()


# ---------------------------------------------------------------- 满幅底板
def _set_lat(lo, hi):
    _, ys = PJ.project(np.array([0.0]), np.array([lo]))
    _, yn = PJ.project(np.array([0.0]), np.array([hi]))
    MW.CROP_TOP = float(yn[0])
    MW.CROP_BOT = float(ys[0])
    MW.CROP_H = MW.CROP_BOT - MW.CROP_TOP


def _clear():
    MW._land_cache.clear()
    WF._land = None
    WF._MAP_CACHE.clear()


_PLATES = {}


def plate(snap):
    """满幅底板：按高度反算出更宽的画布，渲染后居中裁到 1920×1080。

    为什么不"渲染 1920 再拉伸"：纵向拉伸会把 Robinson 拉变形。
    也不"渲染 1920 再裁"：那样裁完只有 1731px 宽，要再放大，边缘会糊。
    按 `H / CROP_H` 反算真实需要的宽度（本例 2129），一次画到位。
    """
    if snap in _PLATES:
        return _PLATES[snap]

    oW, oH = WF.W, WF.H
    try:
        _set_lat(LAT_S, LAT_N)
        need = int(round(H * (MW.WORLD_W / MW.CROP_H)))
        need = max(need, W)
        WF.W, WF.H = need, H
        _clear()
        im = WF.map_plate(snap)
        if need > W:
            x0 = (need - W) // 2
            im = im.crop((x0, 0, x0 + W, H))
    finally:
        WF.W, WF.H = oW, oH
        MW.CROP_TOP, MW.CROP_BOT, MW.CROP_H = _ORIG_CROP
        _clear()
    _PLATES[snap] = im
    return im


def fill_stats():
    """算一遍满幅的几何参数，用于报告（不参与绘制）。"""
    o = MW.CROP_H
    try:
        _set_lat(LAT_S, LAT_N)
        need = int(round(H * (MW.WORLD_W / MW.CROP_H)))
        cut_px = max(0, (need - W) // 2)
        cut_deg = cut_px / need * 360.0
        return dict(need_w=need, cut_px=cut_px, cut_deg=cut_deg,
                    fill_h=100.0 * MW.CROP_H * (H / MW.CROP_H) / H)
    finally:
        MW.CROP_TOP, MW.CROP_BOT, MW.CROP_H = _ORIG_CROP


# ---------------------------------------------------------------- 一帧
def _hud(im, ytxt, cap):
    """只写字：年份 + 一句时代注，都在左上那块标注避让开的空地里。"""
    d = ImageDraw.Draw(im)
    d.text((64, 44), ytxt, font=WF.F('heim', 104), fill=WF.PAPER)
    if cap:
        d.text((68, 172), cap, font=WF.F('song', 34), fill=WF.DIM)
    return im


def frame_short(y):
    im = plate(y).copy()
    return _hud(im, WF.fmt_year(y), CAPTION.get(y))


def frame_long(year, card, snap):
    im = plate(snap).copy()
    ytxt = WF.fmt_year(year)
    d = ImageDraw.Draw(im)
    fs = 96
    while fs > 40 and d.textlength(ytxt, font=WF.F('heim', fs)) > 560:
        fs -= 4
    d.text((64, 44), ytxt, font=WF.F('heim', fs), fill=WF.PAPER)
    cap = CAPTION.get(snap)
    if cap:
        d.text((68, 172), cap, font=WF.F('song', 34), fill=WF.DIM)

    yb = H - 96
    d.text((72, yb - 74), '中 国', font=WF.F('hei', 22), fill=WF.RED)
    d.text((162, yb - 78), T.plain(card['china'])[:50], font=WF.F('song', 30),
           fill=WF.PAPER)
    d.text((72, yb - 24), '全 球', font=WF.F('hei', 22), fill=WF.BLUE_EDGE)
    d.text((162, yb - 28), T.plain(card['world'])[:54], font=WF.F('song', 30),
           fill=WF.PAPER)

    n = len(WF.CHAPTERS)
    gap = 8
    bw = (W - 144 - gap * (n - 1)) / n
    cur = 0
    for i, (_nm, a, b) in enumerate(WF.CHAPTERS):
        if a <= year < b:
            cur = i
    for i in range(n):
        x0 = 72 + i * (bw + gap)
        col = WF.GOLD if i == cur else (WF.RED if i < cur else (46, 44, 41))
        d.rectangle([x0, H - 44, x0 + bw, H - 40], fill=col)
    return im


# ---------------------------------------------------------------- 出片
def encode(frames, out_path, crf=19):
    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
           '-r', str(FPS), '-i', '-', '-an',
           '-c:v', 'libx264', '-preset', 'slow', '-tune', 'stillimage',
           '-crf', str(crf), '-pix_fmt', 'yuv420p', '-g', str(FPS * 5),
           '-movflags', '+faststart', out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = 0
    for im in frames:
        proc.stdin.write(im.convert('RGB').tobytes())
        n += 1
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit('编码失败')
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['short', 'long'], default='short')
    ap.add_argument('--out', default=None)
    ap.add_argument('--total', type=float, default=900.0)
    ap.add_argument('--rainbow', action='store_true',
                    help='用 69 的随机色相（对比用），默认统一色调')
    ap.add_argument('--crf', type=int, default=19)
    ap.add_argument('--still', default=None, help='只出一张静帧，如 1500')
    args = ap.parse_args()

    use_unified(not args.rainbow)
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()

    if args.still:
        y = int(args.still)
        frame_short(y).save(os.path.join(OUT, f'静帧-{y}.png'), compress_level=1)
        print(f'{os.path.join(OUT, f"静帧-{y}.png")}')
        return

    if args.mode == 'short':
        ys = years()
        hold = int(4.0 * FPS)
        print(f'短版 {len(ys)} 个快照 × 4s = {len(ys)*hold} 帧')
        print('  预渲染底板...', flush=True)
        for y in ys:
            plate(y)
        print(f'  底板齐（{time.time()-t0:.0f}s）')

        def gen():
            for y in ys:
                im = frame_short(y)
                for _ in range(hold):
                    yield im
        out = args.out or os.path.join(OUT, '全球疆域演变-16x9-满幅短版.mp4')
        n = encode(gen(), out, args.crf)
    else:
        segs, total = WF.build_schedule(args.total)
        nf = int(round(total * FPS))
        print(f'长版 {len(segs)} 节点 {nf} 帧 {total:.0f}s')
        years_needed = sorted({WF.snap_year(int(round(s[2]))) for s in segs} |
                              {WF.snap_year(int(round(s[3]))) for s in segs})
        print('  预渲染底板...', flush=True)
        for y in years_needed:
            plate(y)
        print(f'  底板齐（{time.time()-t0:.0f}s）')

        def gen2():
            for fi in range(nf):
                t = fi / float(FPS)
                seg = segs[-1]
                for sg in segs:
                    if sg[0] <= t < sg[1]:
                        seg = sg
                        break
                yr = seg[2] + (seg[3] - seg[2]) * ((t - seg[0]) / max(seg[1] - seg[0], 1e-9))
                y = int(round(yr))
                yield frame_long(y, seg[4], WF.snap_year(y))
        out = args.out or os.path.join(OUT, '全球疆域演变-16x9-满幅长版.mp4')
        n = encode(gen2(), out, args.crf)

    print(f'\n{out}')
    print(f'  {os.path.getsize(out)/1e6:.1f} MB  {n} 帧 = {n/FPS:.2f}s '
          f'（共 {time.time()-t0:.0f}s）')


if __name__ == '__main__':
    main()
