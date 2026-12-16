"""出片：帧直接走管道进 ffmpeg，同时混入配乐。不留中间 PNG。

用法：
  python src/build.py --music ../my-songs/云间月落-图片.MOV
  python src/build.py --music ... --preview 0-20      # 试片
  python src/build.py --music ... --stills 30,90,150  # 只出几张静帧核对
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import music as MS  # noqa: E402
import narration as NR  # noqa: E402
import render as RN  # noqa: E402
import schedule as SC  # noqa: E402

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
    ap.add_argument('--crf', type=int, default=18)
    ap.add_argument('--preset', default='medium')
    ap.add_argument('--w', type=int, default=1920)
    ap.add_argument('--h', type=int, default=1080)
    ap.add_argument('--preview', default=None, help='如 0-20，只渲这一段')
    ap.add_argument('--stills', default=None, help='逗号分隔的秒数，只出静帧')
    # 标题与说明写进容器：视频被转发出去时，播放器里显示的仍然是这套措辞，
    # 而不是文件名。默认值就是发布说明里的主标题。
    ap.add_argument('--title', default='全球瘟疫与人口：按史料记录排的 2,400 年')
    ap.add_argument('--comment', default='按史料记录逐年排；不按发源地排，也不指认谁造成的。'
                                        '36 场大疫 · 9 章 · 证据等级 A–D 逐条标注。')
    ap.add_argument('--artist', default='68-全球瘟疫地图 / my-history')
    ap.add_argument('--no-audio', action='store_true')
    # 字幕默认不烧进画面。视频的信息量已经很高，烧字幕是使用者的选择，不是默认。
    ap.add_argument('--subs', action='store_true', help='把解说字幕烧进画面（默认不烧）')
    args = ap.parse_args()

    d = DT.load()
    ana = ensure_beats(args.music)
    total = args.total or ana['duration']
    sched, meta = SC.build(ana, d, total=total, verbose=True)
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    SC.write(sched, meta, os.path.join(HERE, 'out/schedule.json'))

    # 字幕文件每次都写：成片默认不烧字幕，所以 srt 是字幕的唯一出口，
    # 不能等使用者想起来了再手动跑 narration.py —— 那样它会和成片的排期脱节。
    sub_units = NR.units_with_text(sched)
    NR.check(sub_units, verbose=False)
    NR.write_srt(sub_units, os.path.join(HERE, 'out/解说.srt'))
    print(f'  {meta["n_units"]} 单元 / {meta["n_events"]} 场疫  total {total:.1f}s'
          f'  字幕 {"烧进画面" if args.subs else "不烧（可另加载 out/解说.srt）"}')

    R = RN.Renderer(args.w, args.h, sched=sched, meta=meta, data=d, subs=args.subs)

    if args.stills:
        for sec in [float(x) for x in args.stills.split(',')]:
            img = R.frame(sec)
            p = os.path.join(HERE, f'out/still_{sec:07.2f}.png')
            img.convert('RGB').save(p)
            print('wrote', p)
        return

    t_from, t_to = 0.0, total
    if args.preview:
        a, b = args.preview.split('-')
        t_from, t_to = float(a), float(b)

    name = os.path.splitext(os.path.basename(args.music))[0]
    out = args.out or os.path.join(HERE, f'out/全球瘟疫与人口_{name}.mp4')

    ff = ['ffmpeg', '-v', 'warning', '-y',
          '-f', 'rawvideo', '-pix_fmt', 'rgb24',
          '-s', f'{args.w}x{args.h}', '-r', str(args.fps), '-i', '-']
    if not args.no_audio:
        ff += ['-ss', f'{t_from:.3f}', '-t', f'{t_to - t_from:.3f}', '-i', args.music]
        ff += ['-map', '0:v:0', '-map', '1:a:0', '-c:a', 'aac', '-b:a', '192k', '-shortest']
    ff += ['-c:v', 'libx264', '-preset', args.preset, '-crf', str(args.crf),
           '-pix_fmt', 'yuv420p', '-g', str(args.fps * 2),
           '-metadata', f'title={args.title}',
           '-metadata', f'comment={args.comment}',
           '-metadata', f'artist={args.artist}',
           '-metadata', f'album=全球瘟疫与人口',
           '-movflags', '+faststart', out]

    proc = subprocess.Popen(ff, stdin=subprocess.PIPE)
    n = int(round((t_to - t_from) * args.fps))
    t0 = time.time()
    for k in range(n):
        t = t_from + k / args.fps
        proc.stdin.write(R.frame(t).convert('RGB').tobytes())
        if k % 150 == 0:
            el = time.time() - t0
            eta = el / max(k + 1, 1) * (n - k - 1)
            print(f'  {k:5d}/{n}  {100 * k / n:5.1f}%  {el:6.1f}s  eta {eta:6.1f}s', flush=True)
    proc.stdin.close()
    proc.wait()
    print('wrote', out, f'in {time.time() - t0:.1f}s')


if __name__ == '__main__':
    main()
