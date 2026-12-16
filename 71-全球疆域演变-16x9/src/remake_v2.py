"""按修好后的标注规则重出 16:9 成片，**全部写新文件名**。

## 相对第一版（`encode.py` + `.build/frames`）改了什么

1. **时间顺序**：第一版 `encode.py` 用 `sorted(os.listdir())` 排帧，
   而帧名把负号编成 `m`、正号编成 `p`，于是公元前那段整体倒着放
   （前100 → 前2000 → 前3000），然后突然跳到公元 100 年。
   现在按 `render.years()` 的数值顺序。

2. **中国必须有名**：第一版按面积取前 9 个写名字，31 个快照里
   **21 个年份中国政权有色无字**（宋、唐、汉都被西伯利亚诸族挤掉）。
   现在"中国各代 → 其他政权 → 生业底块"分三档排优先级，31/31 帧都有。

3. **标注点不许落海**：第一版取最大块多边形的面积重心，凹形/月牙形国家
   （印加、芬兰-乌戈尔、多塞特）的重心在海上。实测 279 个标注点里 6 个落海。
   现在重心不在境内就改取"境内离边界最远的点"，实测 558 个标注点 0 个落海。

## 为什么全都写新路径

`.build/frames`、`.build/segs`、`out/全球疆域演变-16x9*.mp4` 都是已存在的
派生文件。重新生成它们等于把旧版本删掉。所以：

    .build/frames-v2/      ← 新帧
    .build/segs-v2/        ← 新分段
    out/全球疆域演变-16x9-重制.mp4   ← 新成片

旧的一律不动。

跑：
    python src/remake_v2.py
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(
    os.path.dirname(HERE), '69-全球历朝历代便签', 'src'))

TAG = os.environ.get('REMAKE_TAG', 'v2')
OUT_NAME = os.environ.get('REMAKE_OUT', '全球疆域演变-16x9-重制.mp4')

FRAMES_V2 = os.path.join(HERE, '.build', 'frames-' + TAG)
SEGS_V2 = os.path.join(HERE, '.build', 'segs-' + TAG)
OUT = os.path.join(HERE, 'out')

FPS = 30
HOLD = 4.0          # 每帧停留 4 秒，与第一版一致
GOP = int(HOLD * FPS)


def encode_one(png, dur, out, crf=18):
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
    return f'{y:+06d}.png'.replace('+', 'p').replace('-', 'm')


def main():
    import render as R

    t0 = time.time()
    print(f'渲染到 {FRAMES_V2}')
    R.build_frames(frames_dir=FRAMES_V2)
    print(f'  渲染完成 {time.time() - t0:.1f}s')

    years = R.years()
    os.makedirs(SEGS_V2, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)

    segs, total = [], 0
    for i, y in enumerate(years):
        p = os.path.join(FRAMES_V2, frame_name(y))
        if not os.path.exists(p):
            raise SystemExit(f'缺帧 {p}')
        q = os.path.join(SEGS_V2, f'{i:03d}.mp4')
        # 断点续跑：**缓存必须比 PNG 新才算有效。**
        # 只判"文件存在且够大"会复用上一次的片段 —— 第 69 册踩过：
        # PNG 22:30 重做的，这里拿的是 22:05 的旧 mp4，成片亮度还是旧版。
        fresh = (os.path.exists(q) and os.path.getsize(q) > 2048
                 and os.path.getmtime(q) >= os.path.getmtime(p))
        if fresh:
            n = int(round(HOLD * FPS))
            print(f'  {frame_name(y):12s} {n:4d} 帧  （复用已有分段）')
        else:
            n = encode_one(p, HOLD, q)
            print(f'  {frame_name(y):12s} {n:4d} 帧')
        segs.append(q)
        total += n

    lp = os.path.join(SEGS_V2, 'list.txt')
    with open(lp, 'w', encoding='utf-8') as fh:
        for s in segs:
            fh.write(f"file '{os.path.basename(s)}'\n")

    final = os.path.join(OUT, OUT_NAME)
    tmp = os.path.join(SEGS_V2, '_final.mp4')
    r = subprocess.run(['ffmpeg', '-v', 'warning', '-y',
                        '-f', 'concat', '-safe', '0', '-i', lp,
                        '-c', 'copy', '-movflags', '+faststart', tmp],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit('拼接失败')

    import shutil
    shutil.move(tmp, final)
    print(f'\n{final}')
    print(f'  {os.path.getsize(final) / 1e6:.1f} MB  '
          f'{total} 帧 = {total / FPS:.2f}s = '
          f'{int(total / FPS // 60)}分{total / FPS % 60:.0f}秒  '
          f'（共 {time.time() - t0:.0f}s）')


if __name__ == '__main__':
    main()
