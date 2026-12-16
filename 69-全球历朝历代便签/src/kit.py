"""9:16 竖屏便签的基础件：画布、字体、颜色、纸纹、暗角、字距。

一套原则：**全片只用一套色、一套字**。67 张卡剪在一起要像一部片，
而不是九组风格各异的信息图。颜色沿用 `06-隋/video/kit.py` 的同一组
（近黑底 / 纸白 / 石青 / 朱 / 金），这样"中国历朝历代便签"和
"全球历朝历代便签"是同一个家族的两册，不是两个项目。

版面全部按 1080 宽设计，换分辨率只改 W、H。
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
UNIT = W / 1080.0

# ---------------------------------------------------------------- 颜色
BG = (38, 36, 33)            # 深灰，带一点暖 —— 原 (13,12,11) 太黑，实测 93% 像素 <32
PAPER = (238, 230, 212)      # 纸白
PAPER_DIM = (178, 170, 155)  # 次级
PAPER_FAINT = (118, 112, 103) # 三级 / 网格
INK = (26, 24, 21)
STONE = (78, 132, 172)       # 石青
STONE_LIT = (120, 180, 220)  # 石青提亮（水 / 光点）
RED = (206, 76, 56)          # 朱
GOLD = (225, 182, 82)        # 金

# 陆地的三档，从远到近。世界图上一律低对比 —— 地图是背景，不是主角
LAND = (74, 71, 66)
LAND_EDGE = (104, 100, 93)
GRID = (66, 63, 58)

# ---------------------------------------------------------------- 字体
# Noto CJK 的 ttc face 顺序是 JP/KR/SC/TC/HK，**简体在 index 2**。
# 用错会出日文字形（"直"少一横、"骨"上部朝右），中文读者一眼能看出来。
_FONTS = {
    'song_black': [('/System/Library/Fonts/Supplemental/Songti.ttc', 0),
                   ('/usr/share/fonts/opentype/noto/NotoSerifCJK-Black.ttc', 2)],
    'song_bold':  [('/System/Library/Fonts/Supplemental/Songti.ttc', 1),
                   ('/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc', 2)],
    'song_light': [('/System/Library/Fonts/Supplemental/Songti.ttc', 3),
                   ('/usr/share/fonts/opentype/noto/NotoSerifCJK-Light.ttc', 2)],
    'hei_w3':     [('/System/Library/Fonts/Hiragino Sans GB.ttc', 0),
                   ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 2)],
    'hei_w6':     [('/System/Library/Fonts/Hiragino Sans GB.ttc', 2),
                   ('/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc', 2)],
}


def _resolve(key):
    for path, idx in _FONTS[key]:
        if os.path.exists(path):
            return path, idx
    raise SystemExit(f'找不到字体 {key}；Linux 上装一次：sudo apt install fonts-noto-cjk')


_cache = {}


def f(path, size, index=0):
    px = max(8, int(round(size * UNIT)))
    key = (path, px, index)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(path, px, index=index)
    return _cache[key]


def song(size, weight='bold'):
    path, idx = _resolve(f'song_{weight}')
    return f(path, size, idx)


def hei(size, weight='w3'):
    path, idx = _resolve(f'hei_{weight}')
    return f(path, size, idx)


# ---------------------------------------------------------------- 画布
def canvas(bg=BG, w=W, h=H):
    im = Image.new('RGB', (w, h), bg)
    return im, ImageDraw.Draw(im)


_noise_cache = {}


def grain(im, amount=5.0, seed=7):
    """纸纹。强度必须小于 8 —— 超过会在视频压缩后变成脏噪点，尤其暗部。

    噪声图按 (尺寸, seed) 缓存：63 张卡各用不同 seed，但同一 seed 只生成一次；
    真正省的是 `np.random.normal` 对大数组的分配 —— 实测单张 0.15s。
    """
    key = (im.size, round(amount, 2), seed)
    n = _noise_cache.get(key)
    if n is None:
        rng = np.random.default_rng(seed)
        n = rng.normal(0.0, amount, (im.size[1], im.size[0], 1)).astype(np.float32)
        if len(_noise_cache) > 40:
            _noise_cache.clear()
        _noise_cache[key] = n
    a = np.asarray(im).astype(np.float32) + n
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), im.mode)


_vig_cache = {}


def vignette(im, strength=0.44):
    """暗角。竖屏四角压黑，把视线收到中间。

    遮罩按 (尺寸, 强度) 缓存 —— 全片 1080×1920 只要算一次。
    """
    key = (im.size, round(strength, 3))
    mask = _vig_cache.get(key)
    if mask is None:
        w, h = im.size
        yy, xx = np.mgrid[0:h, 0:w]
        cx, cy = w / 2.0, h / 2.0
        r = np.hypot((xx - cx) / (w * 0.62), (yy - cy) / (h * 0.62))
        mask = np.clip(1.0 - strength * np.clip(r - 0.45, 0, None) ** 1.6,
                       0.0, 1.0)[:, :, None].astype(np.float32)
        _vig_cache[key] = mask
    a = np.asarray(im).astype(np.float32) * mask
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), im.mode)


# ---------------------------------------------------------------- 文字
def text_spaced(d, xy, s, font, fill=PAPER, gap=8, anchor='la'):
    """逐字绘制以控制字距。anchor 只支持 l/m/r + a/m/s/d 的简化版。"""
    gap = gap * UNIT
    widths = [d.textlength(ch, font=font) for ch in s]
    total = sum(widths) + gap * max(0, len(s) - 1)
    x = xy[0]
    if anchor[0] == 'm':
        x -= total / 2.0
    elif anchor[0] == 'r':
        x -= total
    for ch, w in zip(s, widths):
        d.text((x, xy[1]), ch, font=font, fill=fill, anchor='l' + anchor[1])
        x += w + gap
    return total


def wrap(d, s, font, maxw):
    """按真实字宽折行（中文无空格，只能逐字累加）。"""
    lines, cur = [], ''
    for ch in s:
        if d.textlength(cur + ch, font=font) <= maxw or not cur:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def hline(d, x0, x1, y, fill, w=1):
    d.line([(x0, y), (x1, y)], fill=fill, width=max(1, int(w * UNIT)))


def vline(d, x, y0, y1, fill, w=1):
    d.line([(x, y0), (x, y1)], fill=fill, width=max(1, int(w * UNIT)))


def save(im, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, quality=95)
    return path
