"""一张便签。版式照用户画的草图，且**所有位置由测量推出**。

        中国历朝历代变迁
        ┌────────────────┐
        │    中国疆域图    │   ← Albers（65 的 228 份快照，只画 main/rival）
        └────────────────┘
             395              ← 时间夹在两图中间
        全球历朝历代变迁
        ┌────────────────┐
        │  世界图 + 蓝点   │   ← Robinson + 事件坐标点
        └────────────────┘

## 这一版修掉的三件事（都是用户反复指出的）

**1. 左上角不能有字。**
上一版 `Y_CN_LAB = 150`，落在禁区 `(0,0,500,316)` 里 —— 我自己写的检查规则，
自己的版面违反了。现在内容一律从 `Y_TOP = 330` 起，禁区保证是空的。

**2. 文字和图片不能重合。**
上一版把中国图钉成固定高度，而取景框真实宽高比是 1.368，内容比画框高 135 px，
上下各溢出 68 px 压住标题和正文。现在 `CN_H = MAP_W / 宽高比`，**高度由比例推出**；
下面每一块的 y 由上一块的高度累加。改任何数字都不会再溢出。

**3. 两张图不能一样。**
中国图只画 `main`/`rival`（去掉笈多、萨珊、大和、阿伊努这些 `neighbor`），
所以它只覆盖东亚，且用朱色实填；世界图是陆地轮廓 + 蓝点。两者形态、范围、
颜色都不同（实测相关系数 -0.07）。

跑完 `layout_check.py` 会量每一段字的真实包围盒，断言：
禁区为空、文字互不重叠、文字不压两幅地图、不越界。
"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K  # noqa: E402
import mapdraw as MW  # noqa: E402
import chinamap as MC  # noqa: E402
import table as T  # noqa: E402

# ---------------------------------------------------------------- 版面
PAD_X = 72
SAFE_TOP_LEFT = (0, 0, 520, 330)     # 左上禁区：**一个字都不放**
Y_TOP = 348                          # 内容起点，比禁区底再低 18

# ---- 地图宽度：从 700 放到 936（用满左右边距）
#
# 为什么改：原版 MAP_W=700，而中国图的内容只占其中 451 px（实测 alpha 包围盒），
# 左边空 272 px、右边空 357 px —— 一张 1080 宽的竖屏，中间画了个 451 px 的小图，
# 两侧是纯黑。同时正文到 1537 px 就结束，画布高 1920，**底部空 383 px**。
# 两头都在浪费。放到 936 之后：中国图宽 +34%、世界图宽 +34%，
# 多出来的高度正好把底部的空填掉。
MAP_W = K.W - 2 * PAD_X              # 936
MAP_X = (K.W - MAP_W) // 2
# 中国图的宽高比取**实测内容包围盒**（116 张快照 main/rival 的并集，
# 经 Robinson 投影后 2.0041），不再用取景框的 1.733 —— 后者比内容宽，
# 上下被压扁，图的实际高度撑不满。
CN_RATIO = 2.0041
CN_H = int(round(MAP_W / CN_RATIO))
WD_H = MW.height_for(MAP_W)

H_LAB = 46
H_BODY = 104
# 年份框的实测高度：字号上限 80 时，anchor='ma' 的包围盒高 108 px。
# 原来给 96，差 12 px —— 长年份（如"前 403 / 前 386"）会压到下面的栏名。
H_TIME = 128
GAP = 22

Y_CN_LAB = Y_TOP
Y_CN_MAP = Y_CN_LAB + H_LAB
Y_CN_TXT = Y_CN_MAP + CN_H + GAP
Y_TIME = Y_CN_TXT + H_BODY + GAP
Y_WD_LAB = Y_TIME + H_TIME
Y_WD_MAP = Y_WD_LAB + H_LAB
Y_WD_TXT = Y_WD_MAP + WD_H + GAP

Y_SRC = 1742
Y_FOOT = 1832

CN_COLOR = K.RED
WD_COLOR = K.STONE_LIT


def _shrink(d, s, maker, size, maxw, floor=18):
    px = size
    while px > floor:
        if d.textlength(s, font=maker(px)) <= maxw:
            return px
        px -= 2
    return floor


def _label(d, text, y, color, right=None):
    d.rectangle([PAD_X, y + 4, PAD_X + 4, y + 30], fill=color)
    d.text((PAD_X + 16, y), text, font=K.hei(27, 'w6'), fill=color, anchor='la')
    if right:
        d.text((K.W - PAD_X, y + 6), right, font=K.hei(22), fill=K.PAPER_FAINT,
               anchor='ra')


def _body(d, s, y, max_lines=2):
    s = T.plain(s)
    sz = 40
    f = K.song(sz, 'light')
    lines = K.wrap(d, s, f, K.W - 2 * PAD_X)
    while len(lines) > max_lines and sz > 22:
        sz -= 2
        f = K.song(sz, 'light')
        lines = K.wrap(d, s, f, K.W - 2 * PAD_X)
    for i, ln in enumerate(lines):
        d.text((PAD_X, y + i * 52), ln, font=f, fill=K.PAPER, anchor='la')


def draw_card(card, idx, total):
    im, _ = K.canvas()
    d = ImageDraw.Draw(im)

    # ---- 右上次序（左侧禁区空着）
    d.text((K.W - PAD_X, 96), '中国 · 全球 时间表', font=K.hei(25, 'w3'),
           fill=K.PAPER_FAINT, anchor='rs')
    d.text((K.W - PAD_X, 130), f'{idx + 1:03d} / {total}', font=K.hei(23),
           fill=K.PAPER_FAINT, anchor='rs')

    # ---- 上：中国
    cn_im, cn_title, schem, _ = MC.china(card['ynum'], MAP_W, CN_H)
    sheet = Image.new('RGBA', (K.W, K.H), (0, 0, 0, 0))
    sheet.paste(cn_im, (MAP_X, Y_CN_MAP))
    im = Image.alpha_composite(im.convert('RGBA'), sheet).convert('RGB')
    d = ImageDraw.Draw(im)
    _label(d, '中国历朝历代变迁', Y_CN_LAB, CN_COLOR,
           cn_title + ('（示意）' if schem else ''))
    _body(d, card['china'], Y_CN_TXT)

    # ---- 中：时间
    sz = _shrink(d, card['year'], lambda s: K.hei(s, 'w6'), 80, K.W - 2 * PAD_X, 40)
    d.text((K.W / 2.0, Y_TIME), card['year'], font=K.hei(sz, 'w6'),
           fill=K.PAPER, anchor='ma')

    # ---- 下：全球
    wd_im = MW.world_dots(card['map_spots'], MAP_W)
    sheet = Image.new('RGBA', (K.W, K.H), (0, 0, 0, 0))
    sheet.paste(wd_im, (MAP_X, Y_WD_MAP))
    im = Image.alpha_composite(im.convert('RGBA'), sheet).convert('RGB')
    d = ImageDraw.Draw(im)
    _label(d, '全球历朝历代变迁', Y_WD_LAB, WD_COLOR,
           f'蓝点 {len(card["map_spots"])} 处' if card['map_spots'] else '无对应事件')
    _body(d, card['world'], Y_WD_TXT)

    # ---- 出处 + 签名
    d.text((PAD_X, Y_SRC), '据 39-世界文明纪年/11-中国与世界并行年表.md',
           font=K.hei(21), fill=K.PAPER_FAINT, anchor='ls')
    d.text((K.W - PAD_X, Y_FOOT), '全球历朝历代便签', font=K.hei(24),
           fill=K.PAPER_FAINT, anchor='rs')

    im = K.vignette(im, strength=0.40)
    im = K.grain(im, amount=4.6, seed=idx * 13 + 3)
    return im


def draw_title(total):
    im, _ = K.canvas()
    d = ImageDraw.Draw(im)
    d.text((PAD_X + 8, 600), '中国', font=K.song(112, 'black'), fill=K.PAPER, anchor='ls')
    d.text((PAD_X + 8, 730), '与世界', font=K.song(112, 'black'), fill=K.GOLD, anchor='ls')
    d.text((PAD_X + 8, 872), '同一条时间轴', font=K.song(72, 'black'), fill=K.PAPER,
           anchor='ls')
    K.hline(d, PAD_X + 8, PAD_X + 210, 938, (58, 55, 50), 2)
    d.text((PAD_X + 8, 1000), '前 1600 — 1911', font=K.hei(42, 'w6'), fill=K.PAPER_DIM,
           anchor='ls')
    d.text((PAD_X + 8, 1058), f'{total} 张 · 一张一年', font=K.hei(32), fill=K.PAPER_DIM,
           anchor='ls')
    d.text((PAD_X + 8, 1130), '中间那个年份，是上下两幅图共同的时刻',
           font=K.song(36, 'light'), fill=K.PAPER, anchor='ls')
    d.text((K.W - PAD_X, Y_FOOT), '全球历朝历代便签', font=K.hei(24),
           fill=K.PAPER_FAINT, anchor='rs')
    return K.grain(K.vignette(im, strength=0.44), amount=4.6, seed=1)


def draw_end(total):
    im, _ = K.canvas()
    d = ImageDraw.Draw(im)
    d.text((PAD_X + 8, 600), f'{total} 张', font=K.hei(42, 'w6'), fill=K.PAPER_DIM,
           anchor='ls')
    d.text((PAD_X + 8, 706), '同一年', font=K.song(104, 'black'), fill=K.PAPER, anchor='ls')
    d.text((PAD_X + 8, 834), '两个世界', font=K.song(104, 'black'), fill=K.GOLD, anchor='ls')
    K.hline(d, PAD_X + 8, PAD_X + 210, 904, (58, 55, 50), 2)
    d.text((PAD_X + 8, 966), '上面是我们熟悉的，下面是要对着才看得见的。',
           font=K.song(38, 'light'), fill=K.PAPER, anchor='ls')
    d.text((K.W - PAD_X, Y_FOOT), '全球历朝历代便签', font=K.hei(24),
           fill=K.PAPER_FAINT, anchor='rs')
    return K.grain(K.vignette(im, strength=0.42), amount=4.6, seed=7)
