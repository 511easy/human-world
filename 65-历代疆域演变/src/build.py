"""把帧和音乐合成成片。

流程：ffmpeg 吃 rawvideo（stdin）-> H.264，另路输入音乐 -> 直接封装。
不落中间 PNG，省磁盘也省一遍 IO。

用法：
  python src/build.py --music ../my-songs/折神-mv.MOV --total 267
  python src/build.py --music ... --preview 0-20   # 只渲前 20 秒试片
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import beatmap as BM  # noqa: E402
import music as MS  # noqa: E402
import render as RN  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ensure_beats(music):
    p = music + '.beats.json'
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    ana = MS.analyze(music)
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(ana, fh, ensure_ascii=False)
    return ana


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--music', required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--total', type=float, default=None)
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--crf', type=int, default=16)
    # medium：实测 1440p 下 slow 是 3 倍耗时、画质提升肉眼不可见
    ap.add_argument('--preset', default='medium')
    ap.add_argument('--preview', default=None, help='如 0-20，只渲这一段')
    ap.add_argument('--w', type=int, default=2560)
    ap.add_argument('--h', type=int, default=1440)
    args = ap.parse_args()

    ana = ensure_beats(args.music)
    total = args.total or ana['duration']
    sched, meta = BM.build(ana, total=total, verbose=True)
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    sched_path = os.path.join(HERE, 'out/schedule.json')
    BM.write(sched, meta, sched_path)
    print(f'schedule: {meta["n_phases"]} phases, {meta["bpm"]:.1f} BPM, '
          f'{total:.1f}s')

    t_from, t_to = 0.0, total
    if args.preview:
        a, b = args.preview.split('-')
        t_from, t_to = float(a), float(b)

    R = RN.Renderer(args.w, args.h, schedule=sched)

    out = args.out or os.path.join(
        HERE, f'out/draft_{os.path.splitext(os.path.basename(args.music))[0]}.mp4')

    ff = ['ffmpeg', '-v', 'warning', '-y',
          '-f', 'rawvideo', '-pix_fmt', 'rgb24',
          '-s', f'{args.w}x{args.h}', '-r', str(args.fps), '-i', '-',
          # 音乐从同一时间点切入，预览时也对得上
          '-ss', f'{t_from:.3f}', '-t', f'{t_to - t_from:.3f}', '-i', args.music,
          '-map', '0:v:0', '-map', '1:a:0',
          '-c:v', 'libx264', '-preset', args.preset, '-crf', str(args.crf),
          '-pix_fmt', 'yuv420p', '-g', str(args.fps * 2),
          '-c:a', 'aac', '-b:a', '192k', '-shortest',
          '-movflags', '+faststart', out]
    proc = subprocess.Popen(ff, stdin=subprocess.PIPE)

    n = int(round((t_to - t_from) * args.fps))
    t0 = time.time()
    for k in range(n):
        t = t_from + k / args.fps
        img = R.frame(t)
        proc.stdin.write(img.convert('RGB').tobytes())
        if k % 150 == 0:
            el = time.time() - t0
            eta = el / max(k + 1, 1) * (n - k - 1)
            print(f'  {k:5d}/{n}  {100*k/n:5.1f}%  '
                  f'{el:6.1f}s elapsed  eta {eta:6.1f}s', flush=True)
    proc.stdin.close()
    proc.wait()
    print('wrote', out, f'in {time.time()-t0:.1f}s')


if __name__ == '__main__':
    main()
