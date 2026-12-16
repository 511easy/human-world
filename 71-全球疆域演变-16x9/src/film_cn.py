"""71 重做：16:9 疆域演变，**地图质量全部复用 69 的管线**。

## 为什么要重写

71 第一版（`render.py`）只借了 69 的 `proj.py` 和 `cn_names.py`，
把 `mapdraw.py` 里的 `Frame` / `land()` / 超采样 / 描边 / 暗角全部自己重写了一遍，
结果丢掉了 69 在 `polity_layers` 的 docstring 里明写的三条做法。
实测差距：

    项            69 v3        71 v6        后果
    ─────────────────────────────────────────────────────
    超采样         SS=2         无           边界全是硬像素
    边界梯度 p90/p50  4.8       7.4          边缘更脆
    过渡像素占比   3.69%        2.52%        抗锯齿少三成
    平均饱和度     0.307        0.513        偏艳
    饱和度 P90     0.462        0.854        大块近纯色
    陆地/底色对比   61 级        12 级        陆地几乎看不见
    陆地描边       有           无           海岸线糊成一团
    暗角           有           无           画面平，没纵深
    地图区宽度     100%         86.7%        四周一圈黑边
    中国           独立图层      同等对待      找不到中国在哪
    跨快照换色     0            95.8%        颜色不承载信息

## 这一版怎么做的

**不再重写任何渲染原语。** 一帧 = `worldfilm.map_plate(snap)` + 自己的 HUD：

* `map_plate()` 负责：超采样 2 倍 + LANCZOS、按面积从大到小画、
  近白描边、中国单独朱红图层、中文标注（含避让与左上禁区）、暗角。
  这些全部已经通过 69 的实测，直接调用即可继承。
* 本文件只管 71 自己的东西：年份放左上、一行时代注、时长与节奏。

好处不只是省代码：69 以后改好了地图，71 自动跟着好；
两份实现永不再分叉。

## 颜色：从"每次换色"改成"定色 + 标记变化"

第一版的需求理解错了。原话是"发生变化紧邻的版本颜色各异，能明显看出差别"，
第一版实现成"疆域一变就换一个色相"，而判定"变"用的是
`share = 面积/全图总面积` —— 分母一变，**每一个政权都被判为变了**：
实测 1210 个跨快照实例里 1159 个换了色（95.8%），满屏彩虹，
反而看不出哪里变。

现在：
  · 颜色只由名字决定（`worldfilm.polity_color`），同一政权跨快照同色，
    观众才能追着它看到"这块地从谁手里到了谁手里"。
  · 疆域**真变了的**（自身面积变化 >2% 或包围盒移动 >1°），
    单独加一圈暖白亮边。变化是"标出来"的，不是"靠全体换色猜"。

## 两种模式

`--mode short`  31 个快照 × 4 秒 = 124 秒，快速浏览版
`--mode long`   连续推进 900 秒，年份一直在走（需要底部两行文字才撑得住时长）

跑：
    python src/film_cn.py --mode short
    python src/film_cn.py --mode long
"""
import argparse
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

import worldfilm as WF   # noqa: E402  69 的渲染核心（超采样/中国图层/暗角/标注）
import mapdraw as MW     # noqa: E402
import table as T        # noqa: E402

W, H = 1920, 1080
FPS = 30

OUT = os.path.join(HERE, 'out')

# 71 自己的 HUD 文案：每个快照一条时代注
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
    """31 个快照年份，按数值升序。

    **不要用 sorted(os.listdir())** —— 第一版 `encode.py` 就是这么排的，
    而帧名把负号编成 `m`、正号编成 `p`，于是公元前整段倒着放
    （前100 → 前2000 → 前3000），再突然跳到公元 100 年。
    """
    d = os.path.join(REPO, '69-全球历朝历代便签', 'data', 'raw')
    out = []
    for fn in os.listdir(d):
        if not (fn.startswith('world_') and fn.endswith('.geojson')):
            continue
        s = fn[len('world_'):-len('.geojson')]
        if s.startswith('bc'):
            out.append(-int(s[2:]))
        else:
            out.append(int(s))
    return sorted(out)


# ------------------------------------------------------------------ 变化检测
def _snapshot_rows(y):
    """该快照的 [(名字, 自身面积, 包围盒)]。"""
    import json
    p = os.path.join(REPO, '69-全球历朝历代便签', 'data', 'raw',
                     f'world_bc{-y}.geojson' if y < 0 else f'world_{y}.geojson')
    d = json.load(open(p, encoding='utf-8'))
    out = []
    for ft in d['features']:
        name = str((ft['properties'] or {}).get('NAME') or '').strip()
        if not name:
            continue
        g = ft['geometry']
        if not g:
            continue
        xs, ys, area = [], [], 0.0
        for ring in MW._iter_rings(g):
            a = np.asarray(ring, float)
            if len(a) < 3:
                continue
            xs += [float(a[:, 0].min()), float(a[:, 0].max())]
            ys += [float(a[:, 1].min()), float(a[:, 1].max())]
            area += abs(float(np.dot(a[:, 0], np.roll(a[:, 1], 1)) -
                              np.dot(a[:, 1], np.roll(a[:, 0], 1)))) / 2.0
        if not xs:
            continue
        out.append((name, area, (min(xs), min(ys), max(xs), max(ys))))
    return out


def changed_by_year():
    """{快照年份: {政权名: 本帧疆域是否相对上一快照真的变了}}。

    **判据是自身面积与包围盒，不是 share。** 第一版用
    `share = 面积 / 全图总面积`，而分母随快照变化，于是"疆域一寸没动"的
    政权也会被判为变了 —— 实测 1210 个跨快照实例里 100% 都被判变，
    最后 95.8% 换了色，满屏彩虹。
    """
    ys = years()
    prev = {}
    out = {}
    for y in ys:
        rows = _snapshot_rows(y)
        cur = {}
        flags = {}
        for name, area, bb in rows:
            cur[name] = (area, bb)
            old = prev.get(name)
            if old is None:
                flags[name] = False          # 首次出现，不算"变了"
                continue
            oa, ob = old
            area_moved = abs(area - oa) > max(0.02 * max(oa, 1.0), 0.5)
            bb_moved = any(abs(a - b) > 1.0 for a, b in zip(bb, ob))
            flags[name] = bool(area_moved or bb_moved)
        out[y] = flags
        prev = cur
    return out


# ------------------------------------------------------------------ 一帧
_CHANGED = None


def _changed_layer(y, names_changed):
    """"疆域变了"的政权加一圈暖白亮边。超采样 2 倍，和 map_plate 同一口径。"""
    if not names_changed:
        return None
    ss = WF.SS
    W2, H2 = W * ss, H * ss
    F = MW.Frame(W2, H2)
    dy = (H2 - max(8, min(F.crop_h, H2))) // 2
    F.oy += dy

    import json
    p = os.path.join(REPO, '69-全球历朝历代便签', 'data', 'raw',
                     f'world_bc{-y}.geojson' if y < 0 else f'world_{y}.geojson')
    d0 = json.load(open(p, encoding='utf-8'))
    layer = Image.new('RGBA', (W2, H2), (0, 0, 0, 0))
    dd = ImageDraw.Draw(layer)
    lw = max(2, int(round(3.2 * ss)))
    for ft in d0['features']:
        name = str((ft['properties'] or {}).get('NAME') or '').strip()
        if name not in names_changed:
            continue
        for ring in MW._iter_rings(ft['geometry']):
            for seg in MW._split_ring(ring):
                pts = F.ring(seg)
                if len(pts) >= 3:
                    dd.line(list(pts) + [pts[0]], fill=(255, 246, 224, 235),
                            width=lw, joint='curve')
    if ss > 1:
        layer = layer.resize((W, H), Image.LANCZOS)
    return layer


def frame_short(y, changed=None, highlight=False):
    """短版的一帧：**69 的地图底板原样 + 只加年份和一句时代注**。

    ## 为什么这里不许再画任何东西

    上一版我在这张底板上又叠了一层"疆域变了的政权加暖白亮边"，
    自以为是增强。实测后果：底色区域被打上 67665 个差异像素（3.26% 画布），
    画面变成一堆白圈，正是用户说的"乱七八糟、一块一块跳来跳去"。

    需求原话是"按照 69 的底色，颜色统一，不要花里胡哨"。
    所以这里只做加法里最小的那一步：年份 + 时代注，位置在左上那块
    地图标注本来就避让开的空地 (0,0)-(620,300) 里，不压任何政权名。

    `changed` / `highlight` 参数保留但默认不生效 —— 亮边那套已经证明是错的，
    留着只是为了 `--highlight` 能复现当时的对比。
    """
    im = WF.map_plate(y).copy()
    if highlight and changed:
        lay = _changed_layer(y, changed)
        if lay is not None:
            im = Image.alpha_composite(im.convert('RGBA'), lay).convert('RGB')
    d = ImageDraw.Draw(im)

    # 年份与时代注都放进左上那块空地 —— 地图标注本来就避让 (0,0)-(620,300)，
    # 所以这里写字不会压到任何政权名。
    d.text((64, 48), WF.fmt_year(y), font=WF.F('heim', 104), fill=WF.PAPER)
    cap = CAPTION.get(y)
    if cap:
        d.text((68, 176), cap, font=WF.F('song', 34), fill=WF.DIM)
    return im


def frame_long(year, card):
    """长版的一帧：连续年份 + 底部两行。文字是撑住 900 秒所必需的。"""
    snap = WF.snap_year(year)
    im = WF.map_plate(snap).copy()
    d = ImageDraw.Draw(im)

    # 年份在左上（71 的风格），不在右上（69 的风格）
    ytxt = WF.fmt_year(year)
    fs = 96
    while fs > 40 and d.textlength(ytxt, font=WF.F('heim', fs)) > 560:
        fs -= 4
    d.text((64, 48), ytxt, font=WF.F('heim', fs), fill=WF.PAPER)
    cap = CAPTION.get(snap)
    if cap:
        d.text((68, 176), cap, font=WF.F('song', 34), fill=WF.DIM)

    # 底部两行：不改表格原文
    yb = H - 96
    d.text((72, yb - 74), '中 国', font=WF.F('hei', 22), fill=WF.RED)
    d.text((162, yb - 78), T.plain(card['china'])[:50], font=WF.F('song', 30),
           fill=WF.PAPER)
    d.text((72, yb - 24), '全 球', font=WF.F('hei', 22), fill=WF.BLUE_EDGE)
    d.text((162, yb - 28), T.plain(card['world'])[:54], font=WF.F('song', 30),
           fill=WF.PAPER)

    # 八段进度条（和 69 同一套样式，让两册在视觉上是一家）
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


# ------------------------------------------------------------------ 出片
def encode_from_frames(frames, out_path, crf=20):
    """按帧序列编码。**逐帧写入子进程，不落 PNG** —— 静帧多时省掉几十 GB 中转。"""
    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
           '-r', str(FPS), '-i', '-', '-an',
           '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'stillimage',
           '-crf', str(crf), '-pix_fmt', 'yuv420p', '-g', str(FPS * 5),
           '-movflags', '+faststart', out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = 0
    for im in frames:
        proc.stdin.write(im.convert('RGB').tobytes())
        n += 1
        if n % 300 == 0:
            print(f'    {n} 帧', flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit('编码失败')
    return n


def run_short(out_path):
    ys = years()
    ch = changed_by_year()
    hold = int(4.0 * FPS)
    print(f'短版：{len(ys)} 个快照 × 4.0s = {len(ys) * hold} 帧 '
          f'= {len(ys) * hold / FPS:.1f}s')

    def gen():
        for y in ys:
            im = frame_short(y, [k for k, v in ch[y].items() if v])
            for _ in range(hold):
                yield im
            print(f'  {WF.fmt_year(y):>9s}  变化块 '
                  f'{sum(1 for v in ch[y].values() if v):3d}', flush=True)
    return encode_from_frames(gen(), out_path)


def run_long(out_path, total=900.0):
    segs, total = WF.build_schedule(total)
    n_frames = int(round(total * FPS))
    print(f'长版：{len(segs)} 个文字节点，{n_frames} 帧，{total:.1f}s')

    def gen():
        for fi in range(n_frames):
            t = fi / float(FPS)
            seg = segs[-1]
            for sg in segs:
                if sg[0] <= t < sg[1]:
                    seg = sg
                    break
            year = seg[2] + (seg[3] - seg[2]) * ((t - seg[0]) / max(seg[1] - seg[0], 1e-9))
            yield frame_long(int(round(year)), seg[4])
            if fi % 900 == 0:
                print(f'    {fi}/{n_frames}  {WF.fmt_year(int(year))}', flush=True)
    return encode_from_frames(gen(), out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['short', 'long'], default='short')
    ap.add_argument('--out', default=None)
    ap.add_argument('--total', type=float, default=900.0)
    ap.add_argument('--crf', type=int, default=20)
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    if args.mode == 'short':
        out = args.out or os.path.join(OUT, '全球疆域演变-16x9-重做短版.mp4')
        n = run_short(out)
    else:
        out = args.out or os.path.join(OUT, '全球疆域演变-16x9-重做长版.mp4')
        n = run_long(out, args.total)

    print(f'\n{out}')
    print(f'  {os.path.getsize(out) / 1e6:.1f} MB  {n} 帧 = {n / FPS:.2f}s '
          f'（共 {time.time() - t0:.0f}s）')


if __name__ == '__main__':
    main()
