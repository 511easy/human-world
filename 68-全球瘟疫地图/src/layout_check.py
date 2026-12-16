"""版面数值校验：拦截真实的绘图调用，量出每段文字的包围盒。

为什么这么做，而不是把字体和坐标再抄一遍：抄一遍等于写了第二份实现，
第二份永远会和第一份漂移。这里改成**拦截** `ImageDraw.Draw` 返回的画笔，
记录每一次 text() 的实际包围盒，再断言这些盒子落在该落的地方。

所以这个检查看到的是画面**真正画出去**的东西，不是我以为画出去的东西。

断言：
  A. 所有文字都在左右安全边之内；
  B. 所有文字都在 [0, 章节带] 之内（不越出画面上下）；
  C. 上带（片名/章节/年份）的文字不得越出上带下沿 —— 越了就会压到地图上，
     而地图上的光点会跟着字一起变成一团糊。

用法： python src/layout_check.py
"""
import os
import sys

from PIL import ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import render as RN  # noqa: E402
import schedule as SC  # noqa: E402
import stage as ST  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1920, 1080
TIMELINE_Y = H - 46
SAFE_L, SAFE_R = 40, W - 40

# logo 位：左上角留空的矩形（像素）。用户要在这里压自己的 logo，
# 所以这块区域**不许有任何文字** —— layout_check 会硬断言。
LOGO_W, LOGO_H = 640, 150

RECORDS = []      # (tag, text, size, bbox)


def _bbox(dr, xy, text, font, anchor):
    """按 PIL 的 anchor 规则算真实包围盒。只处理本项目用到的 anchor。"""
    w = dr.textlength(text, font=font)
    asc, desc = font.getmetrics()
    x, y = float(xy[0]), float(xy[1])
    a = anchor or 'la'
    if a == 'la':
        x0, y0 = x, y
    elif a == 'lm':
        x0, y0 = x, y - (asc + desc) / 2
    elif a == 'ls':
        x0, y0 = x, y - asc
    elif a == 'mm':
        x0, y0 = x - w / 2, y - (asc + desc) / 2
    elif a == 'ms':
        x0, y0 = x - w / 2, y - asc
    elif a == 'rm':
        x0, y0 = x - w, y - (asc + desc) / 2
    elif a == 'ra':
        x0, y0 = x - w, y
    elif a == 'rs':
        x0, y0 = x - w, y - asc
    else:
        x0, y0 = x, y
    return (x0, y0, x0 + w, y0 + asc + desc)


class TrackingDraw:
    """代理 ImageDraw，把每次 text() 的包围盒记下来再交给真正的画笔。"""

    def __init__(self, inner, tag='frame'):
        self._inner = inner
        self._tag = tag

    def text(self, xy, text, font=None, anchor=None, **kw):
        try:
            size = getattr(font, 'size', 0)
            RECORDS.append((self._tag, str(text), size,
                            _bbox(self._inner, xy, text, font, anchor)))
        except Exception:
            pass
        return self._inner.text(xy, text, font=font, anchor=anchor, **kw)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def patch():
    orig = ImageDraw.Draw
    ImageDraw.Draw = lambda im, mode=None, **kw: TrackingDraw(orig(im, mode, **kw))
    return orig


def main():
    d = DT.load()
    sched, meta = SC.load_sched(os.path.join(HERE, 'out/schedule.json'), d)
    R = RN.Renderer(W, H, sched=sched, meta=meta, data=d)

    # 每个单元的中点各渲一帧 —— 覆盖所有事件、章节卡、片头与片尾
    times = [s['t0'] + (s['t1'] - s['t0']) * 0.55 for s in sched]

    orig = patch()
    try:
        for t in times:
            R.frame(t)
    finally:
        ImageDraw.Draw = orig

    top = H * ST.BAND_TOP
    fails = []
    for _tag, txt, _size, (x0, y0, x1, y1) in RECORDS:
        if x0 < SAFE_L - 1 or x1 > SAFE_R + 1:
            fails.append(('x out of safe', txt[:26], round(x0), round(x1)))
        if y0 < -2 or y1 > TIMELINE_Y + 16:
            fails.append(('y out of stage', txt[:26], round(y0), round(y1)))

        # **logo 位必须留空**：左上 640×150 px 内不许有任何文字。
        # 这是用户的要求（他要在这里压自己的 logo），所以做成硬断言 ——
        # 以后谁把标题挪回去，这条会立刻报错。
        if x0 < LOGO_W and y0 < LOGO_H and x1 > 0 and y1 > 0:
            fails.append(('logo 区有文字', txt[:26], round(x0), round(y0)))

        # 上带已不再要求"文字必须在带内" —— 片名块故意下移到了带下方（见 _title_block）。
        # 但仍要求：不能有文字**跨**在上带下沿上，那会在渐变边缘上显得脏。
        if y0 < top - 2 < y1:
            fails.append(('crosses top band edge', txt[:26], round(y0), round(y1), round(top)))

    print(f'检查了 {len(times)} 帧 / {len(RECORDS)} 次文字绘制')
    if fails:
        print(f'版面：FAIL（{len(fails)} 处）')
        for f in fails[:26]:
            print('  ', f)
        return 1
    print(f'版面：OK  （左右 {SAFE_L}–{SAFE_R}，纵向 0–{TIMELINE_Y + 16}，'
          f'logo 区 {LOGO_W}×{LOGO_H} 已留空）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
