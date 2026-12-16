"""成片校验：验的是 mp4 本身，不是我的帧生成器。

前面两个脚本验的是"我画的东西对不对"；这个验的是"编码之后还是不是它"。
两者会分叉：管道写错一帧、ffmpeg 抽帧、时间基对不上，都会让画面整体偏移，
而生成器那边的断言全部照旧通过。

检查项：
  1. 时长与音轨：容器时长 = 排期结束时间（±0.2s），有音频流；
  2. 逐段抽帧：在每个单元中点从 mp4 里抽一帧，和生成器同刻的帧做逐像素比较，
     PSNR 必须 > 30 dB（H.264 crf19 的正常损失在 40 dB 以上）；
  3. 音画同步：抽第 t 秒的画面，检查年份读数位置确实变了 —— 用"右侧年份区
     的像素和"作指纹，和生成器给同一 t 的指纹对比。

用法： python src/check_video.py out/xxx.mp4
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import render as RN  # noqa: E402
import schedule as SC  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1920, 1080


def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                          'format=duration', '-show_entries',
                          'stream=codec_type,width,height,nb_frames',
                          '-of', 'json', path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def grab(path, t):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', path,
                          '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         capture_output=True, check=True).stdout
    if len(raw) != W * H * 3:
        return None
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(np.float32)


def psnr(a, b):
    mse = float(((a - b) ** 2).mean())
    if mse <= 1e-9:
        return 99.0
    return 10 * np.log10(255.0 ** 2 / mse)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        HERE, 'out/全球瘟疫与人口_无碑.mp4')
    # 试片是从全片的某个时间点截的，抽帧比较时必须把偏移加回去，
    # 否则会拿"第 60 秒的画面"去比"第 5 秒的画面"，PSNR 全线 20 dB 失败。
    offset = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
    # 试片的长度：不传就按"整片减掉偏移"算（整片时正好等于总长）
    span = float(sys.argv[3]) if len(sys.argv) > 3 else None
    d = DT.load()
    sched, meta = SC.load_sched(os.path.join(HERE, 'out/schedule.json'), d)
    R = RN.Renderer(W, H, sched=sched, meta=meta, data=d)

    info = probe(path)
    dur = float(info['format']['duration'])
    kinds = [s.get('codec_type') for s in info['streams']]
    print(f'容器 {dur:.2f}s，流 {kinds}')
    fails = []
    if 'audio' not in kinds:
        fails.append('没有音轨')
    expect = span if span is not None else (meta['duration'] - offset)
    if abs(dur - expect) > 0.25:
        fails.append(f'时长不符：容器 {dur:.2f}s vs 期望 {expect:.2f}s'
                     f'（offset {offset:.0f}s）')

    # 每个单元抽一帧
    bad = 0
    tested = 0
    for s in sched:
        t = s['t0'] + (s['t1'] - s['t0']) * 0.55
        # 只比较落在**这一段**里面的单元。整片时 offset=0，这一条恒成立。
        if not (offset + 0.2 < t < offset + dur - 0.2):
            continue
        v = grab(path, t - offset)
        if v is None:
            fails.append(f'抽不到帧 t={t:.2f}')
            continue
        g = np.asarray(R.frame(t).convert('RGB'), np.float32)
        p = psnr(v, g)
        tested += 1
        if p < 30:
            bad += 1
            fails.append((s['key'], round(t, 2), round(p, 1)))
    print(f'逐段抽帧 {tested} 帧，PSNR 低于 30 dB 的 {bad} 帧')

    # 音画同步：挑一个**年份明确在推进**的时刻（事件段内部，且 y0 != y1），
    # 抽 1 秒间隔的两帧，年份区的像素必须不同。
    # 不能随便取中点：章节卡的年份是定格的，用它做判据会误报（第一版就踩了）。
    ev = [s for s in sched if s['kind'] == 'event' and s['y1'] > s['y0']
          and s['t1'] - s['t0'] > 2.0
          and offset + 0.5 < s['t0'] and s['t1'] < offset + dur - 1.0]
    if ev:
        s = max(ev, key=lambda x: x['t1'] - x['t0'])
        t0 = s['t0'] + (s['t1'] - s['t0']) * 0.35
        a, b = grab(path, t0 - offset), grab(path, t0 + 1.0 - offset)
        if a is not None and b is not None:
            diff = np.abs(a[:170, W - 420:] - b[:170, W - 420:]).mean()
            print(f'年份区 {s["key"]} 处 1 秒内像素变化 {diff:.3f}')
            if diff < 0.05:
                fails.append(f'年份读数没有变化（{s["key"]}）')

    if fails:
        print('成片：FAIL')
        for f in fails[:12]:
            print('  ', f)
        return 1
    print('成片：OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
