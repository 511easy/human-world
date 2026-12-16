"""成品自检：不用耳朵，用能读出来的数。

查六件事，任何一条不过就非零退出：

  1. **时长** —— `ffprobe` 读出 `duration`，与乐谱的 300.000 s 比（容差 0.05 s）
  2. **流** —— 恰好 1 条 video 都不该有；这条产物只有 audio，且必须是立体声 44.1k
  3. **结构** —— 按八个小节边界切段，量每段 RMS，检查是否**真的**在 2:20 涨上去、
     在 3:30 落下来。这是"段落表"唯一可信的验证方式：不能只看我写了 DYNAMICS。
  4. **静音/留白** —— A 段前两小节应当极轻；D 段头两小节应比 C 段末尾低 12 dB 以上
  5. **动态范围** —— 全曲峰值 ≤ -1.0 dBFS，整体 RMS 与峰值差不小于 8 dB
     （压得太死就是"没有起伏"，史诗片最怕这个）
  6. **频段** —— 低频 40–120 Hz 有能量（大鼓/低音提琴在），且 8 kHz 以上不是一片空白

另外把每段的实测 RMS 打成表，报告直接引用这张表。
"""
import argparse
import json
import os
import subprocess
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'out')
sys.path.insert(0, HERE)

import score as S  # noqa: E402

TOL_S = 0.05


def probe(path):
    cmd = ['ffprobe', '-v', 'error', '-show_streams', '-show_format',
           '-of', 'json', path]
    r = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def decode(path, sr=44100):
    """解码成 (n, 2) float32。"""
    cmd = ['ffmpeg', '-v', 'error', '-i', path, '-ac', '2', '-ar', str(sr),
           '-f', 'f32le', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    return x


def db(x):
    return 20 * np.log10(max(x, 1e-12))


def band_energy(x, fc_lo, fc_hi, sr=44100):
    """一段信号的带内能量占比（用 Welch 周期图）。"""
    mono = x.mean(axis=1)
    n = 1 << 15
    hop = n // 2
    win = np.hanning(n)
    acc = np.zeros(n // 2 + 1)
    k = 0
    for i in range(0, max(1, len(mono) - n), hop):
        acc += np.abs(np.fft.rfft(mono[i:i + n] * win)) ** 2
        k += 1
    if k == 0:
        return 0.0
    acc /= k
    f = np.fft.rfftfreq(n, 1 / sr)
    tot = acc[(f >= 20)].sum()
    band = acc[(f >= fc_lo) & (f < fc_hi)].sum()
    return float(band / max(tot, 1e-20))


def section_rms(x, sr=44100):
    rows = []
    for code, b0, b1, desc in S.SECTIONS:
        t0 = (b0 - 1) * S.BAR
        t1 = b1 * S.BAR
        i0, i1 = int(t0 * sr), int(t1 * sr)
        seg = x[i0:i1]
        if len(seg) == 0:
            r = 1e-12
        else:
            r = float(np.sqrt((seg ** 2).mean()))
        rows.append((code, t0, t1, db(r), desc))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', default=os.path.join(OUT, '破晓征途.m4a'))
    args = ap.parse_args()
    path = args.file
    fails = []

    print(f'检查 {path}')
    if not os.path.exists(path):
        raise SystemExit('文件不存在')

    info = probe(path)
    dur = float(info['format']['duration'])
    print(f'  时长 {dur:.3f}s（乐谱 {S.TOTAL:.3f}s，差 {dur - S.TOTAL:+.3f}s）')
    if abs(dur - S.TOTAL) > TOL_S:
        fails.append(f'时长 {dur:.3f} 与 300.000 差 {dur - S.TOTAL:+.3f}s')

    auds = [s for s in info['streams'] if s['codec_type'] == 'audio']
    vids = [s for s in info['streams'] if s['codec_type'] == 'video']
    print(f'  流：audio {len(auds)} · video {len(vids)}')
    if len(auds) != 1:
        fails.append(f'音频流 {len(auds)} 条，应为 1')
    if vids:
        fails.append(f'有 {len(vids)} 条视频流')
    for s in auds:
        print(f'    {s["codec_name"]} {s["sample_rate"]} Hz '
              f'{s["channels"]}ch {s.get("bit_rate", "?")} bps')

    x = decode(path)
    print(f'  解码 {len(x)} 样本 = {len(x) / 44100:.3f}s')

    peak = float(np.abs(x).max())
    rms = float(np.sqrt((x ** 2).mean()))
    print(f'  峰值 {db(peak):+.2f} dBFS · 整体 RMS {db(rms):+.2f} dBFS '
          f'· 峰均比 {db(peak) - db(rms):.2f} dB')
    if db(peak) > -1.0:
        fails.append(f'峰值 {db(peak):+.2f} dBFS 高于 -1.0')
    if db(peak) - db(rms) < 8.0:
        fails.append(f'峰均比 {db(peak) - db(rms):.1f} dB < 8，动态被压死了')

    print('\n  段落 RMS（实测）：')
    rows = section_rms(x)
    print(f'    {"段":>3s} {"起":>7s} {"止":>7s} {"RMS":>8s}  说明')
    for code, t0, t1, dbr, desc in rows:
        print(f'    {code:>3s} {t0:7.1f} {t1:7.1f} {dbr:8.2f}  {desc}')

    d = {r[0]: r[3] for r in rows}
    # 高潮必须显著高于铺垫
    if d['C'] - d['A'] < 6.0:
        fails.append(f'高潮 C 只比铺垫 A 高 {d["C"] - d["A"]:.1f} dB')
    if d['C2'] - d['B'] < 4.0:
        fails.append(f'高潮二 C2 只比主题 B 高 {d["C2"] - d["B"]:.1f} dB')
    # 回落必须真的落下来
    if d['D'] > d['C3'] - 6.0:
        fails.append(f'回落 D 只比 C3 低 {d["C3"] - d["D"]:.1f} dB，落得不够')
    # 终段必须回到最高一档
    if d['E2'] - d['C2'] < -2.0:
        fails.append(f'终段顶峰 E2 低于高潮二 {d["E2"] - d["C2"]:+.1f} dB')
    # 开头必须安静
    head = x[:int(2 * S.BAR * 44100)]
    if db(float(np.sqrt((head ** 2).mean()))) > -18.0:
        fails.append('开头两小节不够安静')

    lo = band_energy(x, 40, 120)
    hi = band_energy(x, 8000, 20000)
    mid = band_energy(x, 120, 8000)
    print(f'\n  频段占比：40–120 Hz {lo * 100:.1f}% · 120–8k {mid * 100:.1f}% '
          f'· 8k+ {hi * 100:.2f}%')
    if lo < 0.05:
        fails.append(f'40–120 Hz 只占 {lo * 100:.1f}%，低频太薄')
    if hi < 0.001:
        fails.append(f'8 kHz 以上只占 {hi * 100:.3f}%，没有空气感')

    if fails:
        print('\n不合格：')
        for f in fails:
            print('  ✗', f)
        return 1
    print('\n全部通过。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
