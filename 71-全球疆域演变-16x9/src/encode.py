"""把 31 帧渲染成 16:9 视频。

节奏（按"一帧要读完"定，不是按拍子）：
    每帧 4.0 s —— 年份 + 一条时代注 + 若干个政权名，读完约 3 秒，留 1 秒沉
    31 帧 × 4.0 = 124 s
    片头 3 s + 片尾 4 s
    ────────────────
    合计 131 s ≈ 2:11

为什么不用更长的停留：31 个时间点横跨 4900 年，观众要的是"整体怎么变"，
不是"每一帧看清每一个政权"。4 秒足够看出这一帧和上一帧哪里变了 ——
而"哪里变了"正是全片唯一的信息（颜色换了 = 疆域变了）。

**逐段编码、帧数硬控**（同 69 册的教训）：`concat` 的 `duration` 只是提示，
按输出帧率重采样会在段落边界多一帧少一帧。这里每段用 `-frames:v` 写死。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES = os.path.join(HERE, '.build', 'frames')
SEGS = os.path.join(HERE, '.build', 'segs')
OUT = os.path.join(HERE, 'out')
FPS = 30
HOLD = 4.0          # 每帧停留
GOP = int(HOLD * FPS)


def encode_one(png, dur, out, crf=18):
    """一张 PNG 编成 dur 秒。用 loop 滤镜复制帧，不重解码 PNG。"""
    n = int(round(dur * FPS))
    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-i', png,
           '-vf', f'loop=loop={n - 1}:size=1:start=0,setpts=N/({FPS}*TB)',
           '-frames:v', str(n), '-r', str(FPS),
           '-an', '-sn',
           '-c:v', 'libx264', '-preset', 'medium', '-tune', 'stillimage',
           '-crf', str(crf), '-pix_fmt', 'yuv420p',
           '-g', str(GOP), '-keyint_min', str(GOP), '-sc_threshold', '0',
           out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-1500:], file=sys.stderr)
        raise SystemExit(f'编码失败 {png}')
    return n


def frame_name(y):
    """年份 -> 帧文件名。与 render.py 的命名规则必须一致。"""
    return f'{y:+06d}.png'.replace('+', 'p').replace('-', 'm')


def ordered_frames():
    """按**年份数值**排序的帧文件名。

    **不能用 `sorted(os.listdir())`。** 帧名把负号编码成 `m`、正号编码成 `p`，
    于是 `m00100.png`（前 100）在字符串序里排在 `m03000.png`（前 3000）前面。
    实测：用字符串排序编出来的片子，公元前那段是整体倒着放的
    （前100 → 前2000 → 前3000），然后突然跳到公元 100 年。

    正确顺序只能从 `render.years()` 拿 —— 它是对年份做数值排序。
    """
    import render as R
    ys = R.years()
    if not ys:
        raise SystemExit('没有快照年份')
    for y in ys:
        if not os.path.exists(os.path.join(FRAMES, frame_name(y))):
            raise SystemExit(f'缺帧 {frame_name(y)}，先跑 render.py')
    return [frame_name(y) for y in ys]


def main():
    os.makedirs(SEGS, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    frames = ordered_frames()

    segs, total = [], 0
    for i, f in enumerate(frames):
        p = os.path.join(FRAMES, f)
        q = os.path.join(SEGS, f'{i:03d}.mp4')
        if not (os.path.exists(q) and os.path.getsize(q) > 2048):
            n = encode_one(p, HOLD, q)
        else:
            n = int(round(HOLD * FPS))
        segs.append(q)
        total += n
        print(f'  {f:12s} {n:4d} 帧')

    lp = os.path.join(SEGS, 'list.txt')
    with open(lp, 'w', encoding='utf-8') as fh:
        for s in segs:
            fh.write(f"file '{os.path.basename(s)}'\n")

    final = os.path.join(OUT, '全球疆域演变-16x9.mp4')
    tmp = os.path.join(SEGS, '_final.mp4')
    r = subprocess.run(['ffmpeg', '-v', 'warning', '-y',
                        '-f', 'concat', '-safe', '0', '-i', lp,
                        '-c', 'copy', '-movflags', '+faststart', tmp],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-1500:], file=sys.stderr)
        raise SystemExit('拼接失败')
    import shutil
    shutil.move(tmp, final)
    print(f'\n{final}')
    print(f'  {os.path.getsize(final) / 1e6:.1f} MB  '
          f'{total} 帧 = {total / FPS:.2f}s = '
          f'{int(total / FPS // 60)}分{total / FPS % 60:.0f}秒')


if __name__ == '__main__':
    main()
