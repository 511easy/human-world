"""把 31 帧按**年份正序**重拼成 16:9 视频。

## 为什么要有这个文件

`encode.py` 里这一行是错的：

    frames = sorted(f for f in os.listdir(FRAMES) if f.endswith('.png'))

帧文件名由 `render.py` 写成 `{y:+06d}.png` 再把 `+`→`p`、`-`→`m`，于是

    前 100 年  ->  m00100.png
    前 3000 年 ->  m03000.png

按字符串排序，`m00100` 排在 `m03000` 前面。结果是播放顺序变成：

    前100 → 前200 → … → 前3000 → 公元100 → … → 1900

也就是**公元前那一段整体倒着放**，然后突然跳回公元 100 年。
`years()` 本身返回的是正确的时间序（数值排序），错位只发生在编码这一步。

## 这一版怎么修

不改文件名、不重渲任何一帧、不删任何旧文件：

1. 用 `render.years()` 取正确的年份顺序；
2. 对每个年份还原出它的帧文件名，查出这个文件在 `encode.py` 的
   `sorted()` 顺序里排第几，对应 `.build/segs/NNN.mp4`；
3. 按**正确顺序**写 concat 清单，流级拼接（`-c copy`，不重编码，画质零损失）；
4. 写成**新文件名** `全球疆域演变-16x9-时间正序.mp4`，旧的 `全球疆域演变-16x9.mp4`
   原样保留。

跑：
    python src/encode_fixed.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'src'))

FRAMES = os.path.join(HERE, '.build', 'frames')
SEGS = os.path.join(HERE, '.build', 'segs')
OUT = os.path.join(HERE, 'out')
FPS = 30
HOLD = 4.0

OUT_NAME = '全球疆域演变-16x9-时间正序.mp4'


def frame_name(y):
    return f'{y:+06d}.png'.replace('+', 'p').replace('-', 'm')


def main():
    import render as R

    years = R.years()                                    # 正确的时间序
    if not years:
        raise SystemExit('没有快照年份，先跑 render.py')

    # encode.py 用的就是这条排序，所以 seg 编号 = 这个顺序里的下标
    old_order = sorted(f for f in os.listdir(FRAMES) if f.endswith('.png'))
    idx = {n: i for i, n in enumerate(old_order)}

    segs = []
    for y in years:
        n = frame_name(y)
        if n not in idx:
            raise SystemExit(f'缺帧 {n}')
        q = os.path.join(SEGS, f'{idx[n]:03d}.mp4')
        if not os.path.exists(q):
            raise SystemExit(f'缺分段 {q}，先跑 encode.py')
        segs.append(q)

    print(f'共 {len(segs)} 段，年份 {years[0]} … {years[-1]}')
    print('  正确顺序：', ' '.join(frame_name(y)[:-4] for y in years))

    os.makedirs(OUT, exist_ok=True)
    lp = os.path.join(SEGS, 'list_fixed.txt')
    with open(lp, 'w', encoding='utf-8') as fh:
        for s in segs:
            fh.write(f"file '{os.path.basename(s)}'\n")

    final = os.path.join(OUT, OUT_NAME)
    tmp = os.path.join(SEGS, '_final_fixed.mp4')
    r = subprocess.run(['ffmpeg', '-v', 'warning', '-y',
                        '-f', 'concat', '-safe', '0', '-i', lp,
                        '-c', 'copy', '-movflags', '+faststart', tmp],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit('拼接失败')

    import shutil
    shutil.move(tmp, final)
    total = len(segs) * int(round(HOLD * FPS))
    print(f'\n{final}')
    print(f'  {os.path.getsize(final) / 1e6:.1f} MB  {total} 帧 = '
          f'{total / FPS:.2f}s = {int(total / FPS // 60)}分{total / FPS % 60:.0f}秒')


if __name__ == '__main__':
    main()
