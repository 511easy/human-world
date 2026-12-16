"""版面断言：不许有字落在左上禁区，不许文字互压，不许文字压图。

用户从一开始就要求**左上角不要加任何的字**，后来又连着指出"文字和图片重合"、
"文字互相重合"。这些都不能靠"我看了一眼觉得没事"来交付，所以这里全部靠量：

1. 把 `ImageDraw.text` 换成会记录调用的包装；
2. 用 `textbbox()` + `anchor` 算出**每一段字的真实包围盒**（不是"字号×字数"的估算）；
3. 断言：
   * 与左上禁区 `SAFE_TOP_LEFT` 不相交；
   * 任意两段字互不相交；
   * 与两幅地图的矩形都不相交；
   * 不越出画布左右与下边界。

跑：
    python src/layout_check.py
    python src/layout_check.py --verbose
"""
import os
import sys

from PIL import ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'src'))

import card as R  # noqa: E402
import table as T  # noqa: E402

VERBOSE = '--verbose' in sys.argv

_records = []
_orig = ImageDraw.ImageDraw.text


def _patched(self, xy, text, *a, **kw):
    font = kw.get('font')
    anchor = kw.get('anchor') or 'la'
    if font is not None and text:
        bb = self.textbbox(xy, text, font=font, anchor=anchor)
        if bb[2] > bb[0] or bb[3] > bb[1]:
            _records.append((str(text), bb))
    return _orig(self, xy, text, *a, **kw)


def hit(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def main():
    ImageDraw.ImageDraw.text = _patched
    errs, n_text = [], 0

    CN = (R.MAP_X, R.Y_CN_MAP, R.MAP_X + R.MAP_W, R.Y_CN_MAP + R.CN_H)
    WD = (R.MAP_X, R.Y_WD_MAP, R.MAP_X + R.MAP_W, R.Y_WD_MAP + R.WD_H)
    print(f'左上禁区 {R.SAFE_TOP_LEFT}')
    print(f'中国图   {CN}')
    print(f'世界图   {WD}')

    cards = T.build_cards()

    def check_page(tag, has_maps=True):
        """has_maps=False 用于片头/片尾 —— 那两页没有地图，不该拿地图矩形去套。"""
        nonlocal n_text
        n_text += len(_records)
        for s, bb in _records:
            if hit(bb, R.SAFE_TOP_LEFT):
                errs.append(f'{tag}: {s!r} 落进左上禁区 {tuple(round(v) for v in bb)}')
            if has_maps and hit(bb, CN):
                errs.append(f'{tag}: {s!r} 压到中国图 {tuple(round(v) for v in bb)}')
            if has_maps and hit(bb, WD):
                errs.append(f'{tag}: {s!r} 压到世界图 {tuple(round(v) for v in bb)}')
            if bb[0] < 6:
                errs.append(f'{tag}: {s!r} 越过左边界 x={bb[0]:.0f}')
            if bb[2] > 1074:
                errs.append(f'{tag}: {s!r} 越过右边界 x1={bb[2]:.0f}')
            if bb[3] > 1908:
                errs.append(f'{tag}: {s!r} 掉出下边界 y1={bb[3]:.0f}')
        for i in range(len(_records)):
            for j in range(i + 1, len(_records)):
                if hit(_records[i][1], _records[j][1]):
                    errs.append(f'{tag}: 文字互压 {_records[i][0]!r} ↔ {_records[j][0]!r}')

    _records.clear()
    R.draw_title(len(cards))
    check_page('片头', has_maps=False)

    for k, c in enumerate(cards):
        _records.clear()
        R.draw_card(c, k, len(cards))
        check_page(f"卡{k + 1:03d}/{c['year']}")
        if VERBOSE:
            print(f"-- {c['year']}")
            for s, bb in _records:
                print(f'     {tuple(round(v) for v in bb)}  {s!r}')

    _records.clear()
    R.draw_end(len(cards))
    check_page('片尾', has_maps=False)

    print(f'\n共量了 {n_text} 段文字（{len(cards)} 张卡 + 片头 + 片尾）')

    assert R.SAFE_TOP_LEFT == (0, 0, 520, 330), '禁区被改动过，请同步本脚本'
    assert R.Y_TOP > R.SAFE_TOP_LEFT[3], '内容起点落在禁区里'

    if errs:
        print(f'\n错误 {len(errs)} 条:')
        for e in errs[:40]:
            print('  ✗', e)
        sys.exit(1)

    print('左上禁区无字；文字互不重叠；文字不压两幅地图；无越界。')


if __name__ == '__main__':
    main()
