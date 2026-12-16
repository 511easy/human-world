"""出片：把 102 张「时间 / 中国 / 世界」便签串成一支无声的片子。

**两条硬约束，都是用户明确要求的：**

1. **没有音轨。** 不是"音量调到 0"，不是"加一条静音轨"，是**没有那条流**。
   ffmpeg 入参里没有音频输入，输出 `-an`。`check_video.py` 数 `codec_type`：
   必须恰好 1 条 video、0 条 audio。
2. **每张便签在画面里不动，直接切卡。** 没有推拉、没有交叉淡化、没有位移。

## 节奏

    片头      4.0
    每张卡     6.0 × 102
    片尾      5.0
    ───────────────
    合计     621.0  = 10 分 21 秒

一张卡 6 秒是量出来的：年代 + 中国图 + 中国栏 + 世界图 + 全球栏，
读完要 4 秒上下，留 2 秒沉一下。这支片子没有配乐，节奏只能由阅读速度给。

## 为什么逐段编码再拼接

一条 `concat` 清单让 ffmpeg 一次编完，实测 73 段会累积出 179 帧（5.97 秒）的偏差 ——
`concat` 的 `duration` 只是提示，它按输出帧率重采样，段落边界上多一帧少一帧说不清。
逐段编码时帧数由 `-frames:v` **硬控**，误差为零。

## 为什么用 loop 滤镜而不是 `-loop 1`

`-loop 1` 会把同一张 PNG **每帧重新解码一次**（6 秒 = 180 次）。
`loop` 滤镜只解码 1 帧，在滤镜链里复制。实测 3.49s → 1.66s，输出字节数完全相同。

跑：
    python src/film.py
    python src/film.py --preview 0-40
    python src/film.py --crf 18
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'src'))

import card as R  # noqa: E402
import table as T  # noqa: E402

OUT = os.path.join(HERE, 'out')
SEG = os.path.join(HERE, '.build/seg')

T_TITLE = 4.0
# 目标总长 **337.000 s = 5:37**，与音乐（101 小节 + 0.333 s 尾音）逐帧对齐。
#   120(片头) + 116×85 + 130(片尾) = 10110 帧 = 337.000 s
T_CARD = 85 / 30.0
T_END = 130 / 30.0

FPS = 30
GOP = int(round(T_CARD * FPS))   # 85：关键帧正好落在切点上


def build_timeline():
    """返回 (items, total)。items = [(png_path, duration)]。"""
    os.makedirs(SEG, exist_ok=True)
    cards = T.build_cards()
    items = []

    def push(name, img, dur):
        p = os.path.join(SEG, name + '.png')
        if not (os.path.exists(p) and os.path.getsize(p) > 4096):
            img.convert('RGB').save(p, compress_level=1)
        items.append((p, dur))

    def _drop_caches():
        """清掉模块级的图缓存。

        `chinamap._land_cache` 与 `mapdraw._land_cache` 都按"年份"缓存整张
        全尺寸图层，而且没有上限。116 张卡一路画下来，缓存里会留 116 张
        1080×1920 的 RGBA（每张约 8 MB）+ 世界图图层 —— 实测直接把 7 GB
        内存吃光，进程被内核 Killed（exit 137）。

        这些缓存只在"同一张图反复画"时有用；片子里每张卡只画一次，
        存着纯属浪费。每 12 张清一次，内存曲线就平了。
        """
        import chinamap as _MC
        import mapdraw as _MW
        _MC._land_cache.clear()
        _MW._land_cache.clear()
        _MW._lit_cache.clear()
        _MW._snap_cache.clear()

    push('00-title', R.draw_title(len(cards)), T_TITLE)
    for i, c in enumerate(cards):
        push(f'{i + 1:03d}-{c["key"]}', R.draw_card(c, i, len(cards)), T_CARD)
        if (i + 1) % 12 == 0:
            _drop_caches()
    _drop_caches()
    push('99-end', R.draw_end(len(cards)), T_END)
    return items, sum(d for _p, d in items)


def encode_segment(png, dur, out_mp4, crf, fps=FPS):
    n = int(round(dur * fps))
    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-i', png,
           '-vf', f'loop=loop={n - 1}:size=1:start=0,setpts=N/({fps}*TB)',
           '-frames:v', str(n), '-r', str(fps),
           '-an', '-sn',
           '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'stillimage',
           '-threads', '1',
           '-crf', str(crf), '-pix_fmt', 'yuv420p',
           '-g', str(GOP), '-keyint_min', str(GOP), '-sc_threshold', '0',
           out_mp4]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f'ffmpeg 段失败: {png}')
    return n


def concat_segments(segs, out_path):
    """拼接。**先写临时文件，成功后再搬到目标路径。**

    为什么：`-movflags +faststart` 要在编码结束后重新打开输出文件，
    把 moov 原子挪到文件头（"shifting data"）。如果直接写目标路径，
    而这个文件上一版还在（或上一版写失败留下半个文件），重开时就会
    报 `Unable to re-open ... for shifting data: No such file or directory`，
    整次渲染白跑。写到 .build 下的临时路径再原子改名，绕开这个坑。
    """
    import shutil
    lp = out_path + '.list'
    with open(lp, 'w', encoding='utf-8') as fh:
        for s in segs:
            fh.write(f"file '{s}'\n")
    tmp = os.path.join(HERE, '.build', '_concat_tmp.mp4')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    if os.path.exists(tmp):
        os.remove(tmp)
    cmd = ['ffmpeg', '-v', 'warning', '-y',
           '-f', 'concat', '-safe', '0', '-i', lp,
           '-c', 'copy', '-movflags', '+faststart', tmp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit('拼接失败')
    if os.path.exists(out_path):
        os.remove(out_path)
    shutil.move(tmp, out_path)
    os.remove(lp)


def render(items, out_path, crf, fps=FPS):
    from concurrent.futures import ThreadPoolExecutor

    tmp = os.path.join(HERE, '.build/segs_mp4')
    os.makedirs(tmp, exist_ok=True)
    jobs = min(4, os.cpu_count() or 2)
    t = time.time()

    def one(arg):
        i, (png, dur) = arg
        p = os.path.join(tmp, f's{i:04d}.mp4')
        # **缓存必须比 PNG 新才算有效。**
        # 只判"文件存在且够大"会复用上一次的片段 —— 实测：PNG 是 22:30 重做的，
        # 而这里拿的是 22:05 的旧 mp4，成片亮度还是旧版的 14.0。
        # 这就是"改了配色却没生效"的原因。
        fresh = (os.path.exists(p) and os.path.getsize(p) > 1024
                 and os.path.getmtime(p) >= os.path.getmtime(png))
        if not fresh:
            encode_segment(png, dur, p, crf, fps)
        return p

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        paths = list(ex.map(one, enumerate(items)))

    total_frames = sum(int(round(d * fps)) for _p, d in items)
    print(f'  编码 {len(paths)} 段（{jobs} 路并行）用 {time.time() - t:.1f}s')
    concat_segments(paths, out_path)
    print(f'wrote {out_path}  {os.path.getsize(out_path) / 1048576:.1f} MB  '
          f'{total_frames} 帧 = {total_frames / fps:.2f}s  （共 {time.time() - t:.1f}s）')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=None)
    ap.add_argument('--preview', default=None, help='如 0-40')
    ap.add_argument('--crf', type=int, default=20)
    ap.add_argument('--fps', type=int, default=FPS)
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    items, total = build_timeline()
    print(f'时间轴 {len(items)} 段, 总长 {total:.2f}s = '
          f'{int(total // 60)}分{total % 60:.0f}秒, '
          f'{int(round(total * args.fps))} 帧'
          f'（写 PNG 用 {time.time() - t0:.1f}s）')

    if args.preview:
        a, b = args.preview.split('-')
        a, b = float(a), float(b)
        sel, t = [], 0.0
        for p, d in items:
            if t + d > a and t < b:
                sel.append((p, min(t + d, b) - max(t, a)))
            t += d
        out = args.out or os.path.join(OUT, f'预览-{args.preview}.mp4')
        render(sel, out, args.crf, args.fps)
    else:
        out = args.out or os.path.join(OUT, '全球历朝历代便签.mp4')
        render(items, out, args.crf, args.fps)


if __name__ == '__main__':
    main()
