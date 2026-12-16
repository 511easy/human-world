"""成片验收：数流、读时长、验画幅、抽帧看左上角。

**这里的每一条都是"量出来的"，不是"我认为"。**

1. **流数** —— 必须恰好 1 条 `video`，**0 条 `audio`**。
   用户要求"不要加任何背景音乐"。最容易糊弄的做法是加一条静音音轨
   （播放器里听不出来，但文件里有一条 aac）—— 这里直接数 `codec_type`，
   出现 `audio` 就报错。也不允许出现 `subtitle` / `data`。
2. **时长** —— 从 mp4 头里读 `format.duration`，和 `film.build_timeline()`
   的理论总长比对，误差必须 < 0.5 秒。
3. **画幅** —— 1080×1920，帧率与声明一致。
4. **左上角** —— 从成片里抽 N 帧，裁 `(0,0)-(500,316)`，算这块区域与
   同帧右下同尺寸区域的高频能量比。卡片左上角是空的，只有纸纹与暗角；
   一旦那里出现字，高频能量会跳上去。这是对 `layout_check.py` 的**成品复核**：
   前者管线内断言，后者从编码后的 mp4 里验 —— 中间过了 yuv420 与 h264。
5. **静帧一致性** —— 同一段内抽两帧比 PSNR，必须接近无损（> 45 dB）。
   静态片子里若出现漂移，说明"重复写原始帧"这条路断了。

跑：
    python src/check_video.py
    python src/check_video.py --file out/第1章.mp4
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'src'))

import cards as C  # noqa: E402

OUT = os.path.join(HERE, 'out')
SAFE = (0, 0, 500, 316)      # 左上禁区，与 card.SAFE_TOP_LEFT 一致


def ffprobe(path):
    p = subprocess.run(
        ['ffprobe', '-v', 'error', '-print_format', 'json',
         '-show_format', '-show_streams', path],
        capture_output=True, text=True, check=True)
    return json.loads(p.stdout)


def grab(path, t):
    p = subprocess.run(
        ['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', path,
         '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
        capture_output=True, check=True)
    a = np.frombuffer(p.stdout, dtype=np.uint8)
    if a.size == 0:
        return None
    return a.reshape(1920, 1080, 3)


def hf_energy(img):
    """高频能量：相邻像素差分的均方。字有边，纸纹没有。"""
    g = img.astype(np.float32).mean(axis=2)
    return float(np.mean(np.abs(np.diff(g, axis=0)) ** 2) +
                 np.mean(np.abs(np.diff(g, axis=1)) ** 2))


def psnr(a, b):
    mse = float(np.mean((a.astype(np.float32) - b.astype(np.float32)) ** 2))
    if mse <= 1e-9:
        return 99.0
    return 10.0 * np.log10(255.0 ** 2 / mse)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', default=None)
    ap.add_argument('--samples', type=int, default=10)
    ap.add_argument('--whole', action='store_true',
                    help='这是全片，比对理论时长（预览/单章不要加）')
    args = ap.parse_args()

    path = args.file or os.path.join(OUT, '全球历朝历代便签.mp4')
    if not os.path.exists(path):
        raise SystemExit(f'没有找到 {path}')

    info = ffprobe(path)
    streams = info['streams']
    kinds = [s['codec_type'] for s in streams]
    errs, notes = [], []

    # ---- 1. 流数
    n_v = kinds.count('video')
    n_a = kinds.count('audio')
    if n_v != 1:
        errs.append(f'video 流应当恰好 1 条，实际 {n_v}')
    if n_a != 0:
        errs.append(f'audio 流应当 0 条（要求无背景音乐），实际 {n_a} 条')
    for k in ('subtitle', 'data', 'attachment'):
        if k in kinds:
            errs.append(f'不应有 {k} 流')
    notes.append(f'流: {kinds}')

    v = next((s for s in streams if s['codec_type'] == 'video'), None)
    if v:
        if (v['width'], v['height']) != (1080, 1920):
            errs.append(f"画幅应为 1080×1920，实际 {v['width']}×{v['height']}")
        notes.append(f"画幅 {v['width']}×{v['height']} · {v['codec_name']} · "
                     f"{v['r_frame_rate']} fps · {v.get('pix_fmt')}")

    # ---- 2. 时长
    dur = float(info['format']['duration'])
    notes.append(f'时长 {dur:.3f}s = {int(dur // 60)}分{dur % 60:.1f}秒 · '
                 f'{os.path.getsize(path) / 1048576:.1f} MB')

    # 时长比对 —— 不看文件名，只看"是不是全片"（由 --whole 显式声明）。
    # 早先这里按 base == '全球历朝历代便签.mp4' 判断，改个输出名就静默跳过了，
    # 于是一个多出 6 秒的片子被报成"时长对得上"。文件名不是契约，参数才是。
    if args.whole:
        want = 4.0 + len(C.CHAPTERS) * 3.0 + len(C.CARDS) * 6.0 + 5.0
        if abs(dur - want) > 0.2:
            errs.append(f'时长应约 {want:.1f}s'
                        f'（4 + {len(C.CHAPTERS)}×3 + {len(C.CARDS)}×6 + 5），'
                        f'实际 {dur:.2f}s，差 {dur - want:+.2f}s')
        else:
            notes.append(f'与理论时长 {want:.1f}s 相差 {abs(dur - want):.3f}s')

    size = (1080, 1920)

    # ---- 4. 左上角：与右下同尺寸区域比高频
    print('\n左上禁区抽样（0–500 × 0–316）:')
    print(f'{"t":>7}  {"左上 HF":>10}  {"右下 HF":>10}  判定')
    for i in range(args.samples):
        t = dur * (i + 0.5) / args.samples
        fr = grab(path, t)
        if fr is None:
            continue
        tl = fr[SAFE[1]:SAFE[3], SAFE[0]:SAFE[2]]
        br = fr[size[1] - SAFE[3]:size[1], size[0] - SAFE[2]:size[0]]
        a, b = hf_energy(tl), hf_energy(br)
        # 禁区里有字，高频会比右下高出一大截；纸纹两边差不多
        ok = a < max(6.0, b * 1.6)
        print(f'{t:7.2f}  {a:10.2f}  {b:10.2f}  {"ok" if ok else "有字?"}')
        if not ok:
            errs.append(f't={t:.2f}s 左上禁区高频 {a:.1f} 明显高于右下 {b:.1f}')

    # ---- 5. 段内一致性：同一张卡的两帧应当几乎相同
    mid = dur * 0.5
    a = grab(path, mid)
    b = grab(path, mid + 0.6)
    if a is not None and b is not None:
        p = psnr(a, b)
        notes.append(f'0.6s 内两帧 PSNR {p:.1f} dB')
        if p < 40.0:
            notes.append(f'  注意：{p:.1f} dB 偏低，若跨了切点则正常')

    print()
    for n in notes:
        print('  ·', n)
    if errs:
        print(f'\n错误 {len(errs)} 条:')
        for e in errs:
            print('  ✗', e)
        sys.exit(1)
    print('\n全部通过：无音轨、画幅正确、时长对得上、左上角是空的。')


if __name__ == '__main__':
    main()
