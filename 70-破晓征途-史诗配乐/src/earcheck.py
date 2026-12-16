"""客观判断"这段音频是乐音还是噪声"。

我不能用耳朵，所以用三个能量化的指标。它们各自回答一个问题：

  · **谱平坦度（spectral flatness）** —— 是"噪声"还是"有音高"。
    白噪声接近 1.0；小提琴长音约 0.001–0.02；铜管 0.002–0.03。
    实测 >0.15 基本可以认定"听起来像噪声"。

  · **谐波性（harmonicity）** —— 能量是否集中在整数倍频上。
    做法：对每个帧估基频，算"基频整数倍处的能量 / 该频段总能量"。
    乐音 0.4–0.9；噪声 <0.15。

  · **谱质心（spectral centroid）** —— 亮度是否合理。
    圆号长音约 400–900 Hz；如果跑到 4 kHz 以上，说明高频被抬爆或全是噪声。

用法：
    python src/earcheck.py 某段.wav --expect-hz 220
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

SR = 44100


def decode(path, sr=SR):
    cmd = ['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
           '-f', 'f32le', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def frames(x, n=4096, hop=None):
    hop = hop or n // 2
    for i in range(0, max(1, len(x) - n), hop):
        yield x[i:i + n]


def spectral_flatness(x):
    """几何均值 / 算术均值。1 = 白噪声，0 = 纯正弦。"""
    vals = []
    for seg in frames(x):
        if len(seg) < 512:
            continue
        S_ = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) + 1e-12
        f = np.fft.rfftfreq(len(seg), 1.0 / SR)
        m = (f >= 60) & (f <= 12000)
        v = S_[m]
        gm = np.exp(np.mean(np.log(v)))
        am = np.mean(v)
        vals.append(float(gm / am))
    return float(np.median(vals)) if vals else 0.0


def centroid(x):
    vals = []
    for seg in frames(x):
        if len(seg) < 512:
            continue
        S_ = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) + 1e-12
        f = np.fft.rfftfreq(len(seg), 1.0 / SR)
        m = (f >= 40) & (f <= 16000)
        w = S_[m] ** 2
        vals.append(float((f[m] * w).sum() / max(w.sum(), 1e-12)))
    return float(np.median(vals)) if vals else 0.0


def harmonicity(x, f0_hint=None):
    """基频整数倍处的能量占比。f0_hint 给了就固定用它，否则逐帧取最大峰。"""
    vals = []
    for seg in frames(x):
        if len(seg) < 1024:
            continue
        S_ = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) + 1e-9
        f = np.fft.rfftfreq(len(seg), 1.0 / SR)
        m = (f >= 40) & (f <= 8000)
        if f0_hint:
            f0 = f0_hint
        else:
            mm = (f >= 60) & (f <= 1200)
            if not mm.any():
                continue
            f0 = float(f[mm][np.argmax(S_[mm])])
        if f0 <= 0:
            continue
        bands = []
        for k in range(1, 9):
            fc = f0 * k
            if fc > 8000:
                break
            b = (f >= fc * 0.97) & (f <= fc * 1.03)
            bands.append(S_[b].sum())
        tot = S_[m].sum()
        if tot > 0:
            vals.append(float(sum(bands) / tot))
    return float(np.median(vals)) if vals else 0.0


def peak(x):
    return float(np.abs(x).max())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='+')
    ap.add_argument('--expect-hz', type=float, default=None)
    args = ap.parse_args()

    print(f'{"文件":38s} {"平坦度":>8s} {"谐波性":>7s} {"质心":>9s} {"峰值":>7s}  判定')
    bad = 0
    for p in args.files:
        if not os.path.exists(p):
            print(f'{os.path.basename(p):38s} 不存在')
            continue
        x = decode(p)
        fl = spectral_flatness(x)
        hm = harmonicity(x, args.expect_hz)
        ct = centroid(x)
        pk = peak(x)
        ok = (fl < 0.15) and (hm > 0.15) and (pk < 0.999)
        if not ok:
            bad += 1
        why = []
        if fl >= 0.15:
            why.append(f'平坦度 {fl:.3f} 偏高 → 像噪声')
        if hm <= 0.15:
            why.append(f'谐波性 {hm:.3f} 偏低 → 没有音高')
        if pk >= 0.999:
            why.append('削顶')
        print(f'{os.path.basename(p):38s} {fl:8.4f} {hm:7.3f} {ct:9.0f} {pk:7.3f}  '
              f'{"OK" if ok else "! " + "；".join(why)}')
    print(f'\n{len(args.files) - bad}/{len(args.files)} 通过')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
