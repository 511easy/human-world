"""真实采样音源 —— voices.py 的替代品，接口完全一致。

为什么换：`voices.py` 用 25 个正弦波去逼近钢琴。无论怎么调参数，那都只是
"像钢琴的电子音"，不是钢琴 —— 用户听了三轮，说的都是"没有乐器声、只有杂音"。
声音的**材料**决定了上限，参数救不回来。

这一版改用 macOS 自带的 Roland GS 采样（经 `dlsbank.py` 解析）：

    乐器        来源           采样长   循环相关
    钢琴        prog 0          0.48s    0.98
    bowed pad   prog 92         0.50s    0.97  ← 代替竹笛，「悠远」靠它
    choir       prog 52         0.19s    0.96  ← 代替二胡，人声化的哀
    harp        prog 46         0.17s    0.91  ← 代替钟，拨奏的余音

采样只有 0.2–0.5 秒，所以延音靠**循环**：`dlsbank.find_loop()` 用自相关在
采样里找周期性最强的稳态段（原库的 loop_start 全是 0，直接用会导致每 0.7 秒
把起音重放一遍 —— 实测包络调制 31%，听感是"哒哒"抖；修好后降到 0.1%）。

接口与 voices.py 一致（都收 Hz、都返回 float32），所以 compose.py 只要换一行
import 就能切换。
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dlsbank as DB  # noqa: E402

SR = 44100
_BANK = None
_CACHE = {}

# 各乐器的 GM program 号
PROG = dict(piano=0, pad=92, choir=52, harp=46)


def bank():
    global _BANK
    if _BANK is None:
        _BANK = DB.SoundBank()
    return _BANK


def hz(m):
    """MIDI 音高 -> 频率。与 voices.py 同名同义，compose.py 依赖它。"""
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def _note_of(f0):
    """频率 -> MIDI 音高（浮点，保留音分）。"""
    return 69.0 + 12.0 * math.log2(max(f0, 1e-6) / 440.0)


def _loop_for(prog, note):
    """取采样 + 算循环点，带缓存。"""
    key = (prog, int(round(note)))
    if key in _CACHE:
        return _CACHE[key]
    got = bank().sample(prog, int(round(note)))
    if not got:
        _CACHE[key] = None
        return None
    pcm, rate, semi, r = got
    f0 = DB.estimate_f0(pcm, rate)
    s, L, sc = DB.find_loop(pcm, rate, f0, periods=10)
    body = DB.make_loop_body(pcm, s, L, rate) if L > 0 else None
    d = dict(pcm=pcm, rate=rate, semi=semi + (note - int(round(note))),
             start=s, length=L, body=body, corr=sc)
    _CACHE[key] = d
    return d


def _voice(prog, f0, dur, amp=0.3, decay=None, attack=0.004, release=0.12,
           brightness=1.0, sustain=True):
    """取采样 → 变调 → 循环延音 → 包络 → 归一。

    decay：指数衰减时间常数（秒）。钢琴给 1.2–2.5；pad / choir 给 None（持音）。
    """
    note = _note_of(f0)
    d = _loop_for(prog, note)
    if d is None:
        return np.zeros(max(8, int(dur * SR)), np.float32)

    ratio = 2.0 ** (d['semi'] / 12.0) * (d['rate'] / float(SR))
    n_out = max(64, int(dur * SR))

    use_loop = sustain and d['body'] is not None and d['length'] > 64
    if use_loop:
        head = d['pcm'][:d['start'] + d['length']]
        need = int(n_out * ratio) + 8
        reps = max(1, (need - len(head)) // len(d['body']) + 2)
        src = np.concatenate([head] + [d['body']] * reps)
    else:
        src = d['pcm']

    pos = np.arange(n_out, dtype=np.float64) * ratio
    i0 = pos.astype(np.int64)
    ok = i0 < len(src) - 1
    if not ok.any():
        return np.zeros(n_out, np.float32)
    n_ok = int(np.argmax(~ok)) if not ok.all() else n_out
    i0 = i0[:n_ok]
    fr = (pos[:n_ok] - i0).astype(np.float32)
    y = (src[i0] * (1 - fr) + src[np.minimum(i0 + 1, len(src) - 1)] * fr).astype(np.float32)
    if len(y) < n_out:
        y = np.concatenate([y, np.zeros(n_out - len(y), np.float32)])

    t = np.arange(n_out, dtype=np.float32) / SR
    env = np.ones(n_out, np.float32)
    if decay:
        env *= np.exp(-t / float(decay)).astype(np.float32)
    if attack > 0:
        k = min(int(attack * SR), n_out)
        if k > 2:
            env[:k] *= np.linspace(0, 1, k, dtype=np.float32) ** 0.6
    if release > 0:
        k = min(int(release * SR), n_out // 3)
        if k > 8:
            env[-k:] *= np.linspace(1, 0, k, dtype=np.float32) ** 0.7
    y *= env

    if brightness != 1.0:
        N = 1 << int(np.ceil(np.log2(max(len(y), 2))))
        F = np.fft.rfft(y, N)
        f = np.fft.rfftfreq(N, 1.0 / SR)
        s = np.clip(np.log2(np.maximum(f, 1.0) / 2000.0), 0, 1)
        y = np.fft.irfft(F * (1.0 + (brightness - 1.0) * s), N)[:len(y)].astype(np.float32)

    m = float(np.abs(y).max())
    if m > 1e-9:
        y = y / m
    return (y * amp).astype(np.float32)


# ====================================================================== 乐器
def piano(f0, dur, amp=0.5, velocity=0.75, release=0.55):
    """钢琴：真实采样。采样本身含击键瞬态，不需要再造"哒"的噪声。

    循环仍然开着（采样只有 0.48 秒），但叠一个指数衰减包络 ——
    衰减把循环点的痕迹盖住，听感是"踩了延音踏板的琴"，而不是"平的电子音"。
    """
    return _voice(PROG['piano'], f0, dur, amp=amp,
                  decay=1.6 + 1.1 * (1.0 - velocity),
                  attack=0.002, release=release * 0.5)


def bow(f0, dur, amp=0.25, vib=0.004, vib_hz=5.0, swell=0.4, air=0.0):
    """弓弦 pad（代替竹笛）：慢起音、持音、轻微颤音。

    竹笛在 GM 库里最接近的采样要变调 26 个半音，会失真；bowed pad 的采样
    相关度 0.97、只需 5 个半音，所以用它承担"悠远"那一层 ——
    它本来也不该唱主旋律，它是一层空气。
    """
    y = _voice(PROG['pad'], f0, dur, amp=amp, decay=None,
               attack=max(0.18, dur * swell * 0.5), release=0.35)
    n = len(y)
    if n > 64 and vib:
        t = np.arange(n, dtype=np.float32) / SR
        # 轻微的振幅起伏（弦乐的自然呼吸），不要用频率调制 —— 采样已经带颤音了
        lfo = 1.0 + vib * 3.0 * np.sin(2 * np.pi * vib_hz * t) * np.clip((t - 0.3) / 1.5, 0, 1)
        y = y * lfo.astype(np.float32)
    return y


def erhu(f0, dur, amp=0.3, vib=0.0085, vib_hz=5.4, glide=0.055, bow_noise=0.0):
    """二胡这个声部**不再发声**。

    采样版听起来"嘈杂"，根子在层数：钢琴 + pad + choir + 竖琴 四层同时响，
    每层都带自己的采样底噪。合成版之所以干净，是因为每层都是单一正弦，
    没有底噪可叠。

    所以这里做减法而不是换音色：这个声部本来就只是"对位应答"，
    主旋律在 pad 上、低音在钢琴上、点状音在竖琴上 —— 去掉它，
    织体不会塌，但会立刻变干净。
    """
    return np.zeros(max(8, int(dur * SR)), np.float32)


def dizi(f0, dur, amp=0.3, vib=0.0038, vib_hz=6.1, membrane=0.3, breath=0.1):
    """竹笛的位置由 bow() 承担；保留这个名字只为接口兼容。"""
    return bow(f0, dur, amp=amp, vib=vib, vib_hz=vib_hz)


def bell(f0, dur, amp=0.22, tau=2.2):
    """钟的位置由竖琴承担：拨奏 + 快衰减，比合成钟更自然。"""
    return _voice(PROG['harp'], f0, dur, amp=amp, decay=tau * 0.45,
                  attack=0.001, release=0.08)


def drum(dur=0.5, amp=0.16, f_lo=62, f_hi=110):
    """这套编曲不用鼓。保留接口。"""
    return np.zeros(max(8, int(dur * SR)), np.float32)


def piano_pedal_low(freqs, dur, amp=0.11, step=3.75):
    """低音：钢琴真实采样反复轻击，每一下都听得出来是"敲"。"""
    n = int(dur * SR)
    out = np.zeros(n, np.float32)
    t_hit = 0.0
    while t_hit < dur:
        seg_dur = min(step * 1.05, dur - t_hit + 0.05)
        if seg_dur <= 0.05:
            break
        for i, f0 in enumerate(freqs):
            v = piano(f0, seg_dur, amp=amp / (i + 1.0) ** 0.55, velocity=0.52,
                      release=0.5)
            i0 = int(t_hit * SR)
            m = min(len(v), n - i0)
            if m > 0:
                out[i0:i0 + m] += v[:m]
            # 高八度轻击补中频
            v2 = piano(f0 * 2, seg_dur * 0.9, amp=amp * 0.22, velocity=0.34,
                       release=0.4)
            m2 = min(len(v2), n - i0)
            if m2 > 0:
                out[i0:i0 + m2] += v2[:m2]
        t_hit += step
    return out


def report():
    """打印各乐器实际用到的采样状况 —— 换音色前先跑这个。"""
    bank()
    for name, prog in PROG.items():
        row = []
        for note in (48, 60, 72):
            d = _loop_for(prog, note)
            if d:
                row.append(f'{note}:{len(d["pcm"]) / d["rate"]:.2f}s/r{d["corr"]:.2f}')
            else:
                row.append(f'{note}:—')
        print(f'  {name:7s} prog {prog:3d}  ' + '  '.join(row))


if __name__ == '__main__':
    report()
