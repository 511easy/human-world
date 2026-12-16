"""配乐分析：找出节拍、重音、能量曲线，让"改朝换代"落在重音上。

只用 numpy + ffmpeg：不引入 librosa（体积大、还得带 soundfile），
但做法是标准的三步：
  1. STFT -> 谱通量（spectral flux）作为起音强度包络
  2. 包络自相关 -> 拍频（BPM），并做倍频/半频纠正
  3. 按拍点累加起音强度 -> 找出"重音"位置
"""
import json
import os
import subprocess
import sys

import numpy as np

SR = 22050
HOP = 512          # 23.2 ms
WIN = 2048


def decode(path, sr=SR):
    """ffmpeg 解码成单声道 float32。"""
    cmd = ['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
           '-f', 'f32le', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def stft_mag(x, win=WIN, hop=HOP):
    w = np.hanning(win).astype(np.float32)
    n = 1 + (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    frames = x[idx] * w
    return np.abs(np.fft.rfft(frames, axis=1)).astype(np.float32)


def onset_envelope(x, sr=SR):
    S = stft_mag(x)
    # 对数压缩，弱音才不会被强音完全掩掉
    L = np.log1p(S * 10.0)
    flux = np.maximum(0.0, np.diff(L, axis=0)).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    # 去均值 + 归一化
    flux -= np.convolve(flux, np.ones(64) / 64, mode='same')
    flux = np.maximum(flux, 0.0)
    m = flux.max() or 1.0
    return flux / m


def fps(sr=SR, hop=HOP):
    return sr / hop


def tempo(env, f_hop=fps()):
    """自相关估拍频，返回 BPM。"""
    e = env - env.mean()
    ac = np.correlate(e, e, 'full')[len(e) - 1:]
    # 只考虑 60—190 BPM
    lo = int(f_hop * 60 / 190)
    hi = int(f_hop * 60 / 60)
    if hi >= len(ac):
        return 120.0
    seg = ac[lo:hi]
    if seg.size == 0:
        return 120.0
    # 抛物线插值取峰
    k = int(np.argmax(seg))
    bpm = 60.0 * f_hop / (lo + k)
    # 倍频纠正：如果 2 倍处能量接近，取慢的那个（人耳倾向）
    for mult in (2.0, 0.5):
        cand = bpm * mult
        lag = f_hop * 60 / cand
        li = int(round(lag))
        if 0 < li < len(ac):
            if ac[li] > 0.72 * ac[lo + k] and 60 <= cand <= 190:
                bpm = cand
                break
    return float(bpm)


def beats(env, bpm, f_hop=fps(), energy_quantile=0.55):
    """按拍网格找起音最强的位置，返回 (beat_times, strength)。"""
    period = 60.0 / bpm
    step = period * f_hop
    n = int(len(env) / step)
    times, strength = [], []
    for i in range(n):
        a = int(i * step)
        b = int((i + 1) * step)
        if b <= a:
            continue
        seg = env[a:b]
        k = int(np.argmax(seg))
        times.append((a + k) / f_hop)
        strength.append(float(seg[k]))
    times = np.array(times)
    strength = np.array(strength)
    th = np.quantile(strength, energy_quantile) if len(strength) else 0
    return times, strength, float(th)


def energy_curve(x, sr=SR, win_s=1.0):
    """每秒 RMS，用于判断哪一段"激昂"。"""
    w = int(sr * win_s)
    n = len(x) // w
    if n == 0:
        return np.zeros(1), 1.0
    e = np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(axis=1))
    return e, float(e.max() or 1.0)


def analyze(path):
    x = decode(path)
    dur = len(x) / SR
    env = onset_envelope(x)
    bpm = tempo(env)
    times, strength, th = beats(env, bpm)
    e, emax = energy_curve(x)
    return {
        'path': path, 'duration': dur, 'bpm': bpm,
        'beats': times.tolist(), 'strength': strength.tolist(),
        'accent_threshold': th,
        'energy': (e / emax).tolist(),
        'peak_db': float(20 * np.log10(max(np.abs(x).max(), 1e-9))),
        'rms': float(np.sqrt((x ** 2).mean())),
    }


def main():
    for p in sys.argv[1:]:
        r = analyze(p)
        out = p + '.beats.json'
        with open(out, 'w', encoding='utf-8') as fh:
            json.dump(r, fh, ensure_ascii=False)
        print(f'{os.path.basename(p)}  {r["duration"]:.1f}s  {r["bpm"]:.1f} BPM  '
              f'{len(r["beats"])} beats  rms={r["rms"]:.3f}  -> {out}')


if __name__ == '__main__':
    main()
