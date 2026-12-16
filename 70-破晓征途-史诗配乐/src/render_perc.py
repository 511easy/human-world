"""打击乐分轨：从乐谱里的 timp / drum 事件合成两条 wav。

为什么单独一个脚本：见 `perc.py` 开头 —— 这台机器的 FluidSynth 打击乐通道
输出全零（实测 peak 0.000000），所以鼓不能走 MIDI。

读的是 `score.EV`，所以鼓点位置与乐谱**同一份数据**，不存在"手抄一遍对不上"。
输出长度固定 = 300.000 s（13,230,000 样本），与其它分轨、与成品一致。
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, '.build')
sys.path.insert(0, HERE)

import perc as P  # noqa: E402
import score as S  # noqa: E402

SR = 44100
N = int(round(S.TOTAL * SR))          # 13,230,000
TICK_S = 60.0 / (S.BPM * S.TPB)       # 每 tick 秒数


def _add(buf, x, t, gain=1.0):
    i = int(round(t * SR))
    if i >= len(buf):
        return
    m = min(len(x), len(buf) - i)
    if m <= 0:
        return
    buf[i:i + m] += x[:m] * gain


def pan_st(x, p):
    """p ∈ [-1,1]，等功率。"""
    th = (p + 1.0) * np.pi / 4.0
    return np.stack([x * np.cos(th), x * np.sin(th)], axis=1).astype(np.float32)


def build_drums():
    """大鼓 + 吊镲 + 通通鼓。"""
    L = np.zeros(N, np.float32)
    R = np.zeros(N, np.float32)
    rng = np.random.default_rng(2026)

    def add(x, t, pan=0.0, gain=1.0):
        st = pan_st(x, pan)
        i = int(round(t * SR))
        if i >= N:
            return
        m = min(len(st), N - i)
        L[i:i + m] += st[:m, 0] * gain
        R[i:i + m] += st[:m, 1] * gain

    # 先缓存几个不同调制的样本，避免每个击点都是同一个波形（听得出"复制粘贴"）
    kicks = [P.bassdrum(amp=0.95, dur=1.3, rng=np.random.default_rng(10 + i))
             for i in range(3)]
    crashes = [P.crash(amp=0.42, dur=4.2, rng=np.random.default_rng(20 + i))
               for i in range(2)]
    sus = [P.crash(amp=0.20, dur=3.6, soft=True, rng=np.random.default_rng(30 + i))
           for i in range(2)]
    toms = {m: P.tom(P.hz(m), amp=0.5, dur=1.3) for m in (43, 45, 48, 50)}

    n_kick = n_crash = n_sus = 0
    for e in S.EV:
        if e['part'] != 'drum':
            continue
        t = e['tick'] * TICK_S
        v = e['vel'] / 127.0
        note = e['note']
        if note in (35, 36):
            add(kicks[n_kick % len(kicks)], t, pan=0.0, gain=0.95 * v)
            n_kick += 1
        elif note in (49, 57):                 # 吊镲
            add(crashes[n_crash % len(crashes)], t, pan=0.28, gain=1.05 * v)
            n_crash += 1
        elif note == 52:                       # 中国镲
            add(crashes[n_crash % len(crashes)], t, pan=-0.26, gain=0.95 * v)
            n_crash += 1
        elif note == 55:                       # 吊镲轻击
            add(sus[n_sus % len(sus)], t, pan=-0.3, gain=1.2 * v)
            n_sus += 1
        elif note in toms:
            add(toms[note], t, pan=0.12, gain=0.9 * v)

    print(f'  drums  kick×{n_kick}  crash×{n_crash}  sus×{n_sus}')
    return np.stack([L, R], axis=1)


def build_timp():
    """定音鼓。音高按乐谱里给的 MIDI 走，滚奏自然连成一条。"""
    L = np.zeros(N, np.float32)
    R = np.zeros(N, np.float32)
    cache = {}

    def add(x, t, pan=0.0, gain=1.0):
        st = pan_st(x, pan)
        i = int(round(t * SR))
        if i >= N:
            return
        m = min(len(st), N - i)
        L[i:i + m] += st[:m, 0] * gain
        R[i:i + m] += st[:m, 1] * gain

    cnt = 0
    for e in S.EV:
        if e['part'] != 'timp':
            continue
        key = e['note']
        if key not in cache:
            cache[key] = P.timpani(P.hz(key) if key > 20 else 45.0,
                                   amp=0.55, dur=3.2)
        # 滚奏的每个音很短，尾音会互相叠；dur 按乐谱时值裁一下
        x = cache[key]
        dur_s = e['dur'] * (60.0 / S.BPM)
        m = min(len(x), int(max(dur_s, 0.06) * SR) + int(0.5 * SR))
        add(x[:m], e['tick'] * TICK_S, pan=-0.08, gain=0.62 * (e['vel'] / 127.0))
        cnt += 1
    print(f'  perc   定音鼓×{cnt}')
    return np.stack([L, R], axis=1)


def write_wav(path, st):
    import struct
    n, ch = st.shape
    data = np.ascontiguousarray(st, dtype='<f4').tobytes()
    with open(path, 'wb') as f:
        f.write(b'RIFF')
        f.write(struct.pack('<I', 36 + len(data)))
        f.write(b'WAVEfmt ')
        f.write(struct.pack('<IHHIIHH', 16, 3, ch, SR, SR * ch * 4, ch * 4, 32))
        f.write(b'data')
        f.write(struct.pack('<I', len(data)))
        f.write(data)


def main():
    S.EV.clear()
    S.build()
    os.makedirs(BUILD, exist_ok=True)
    for name, st in (('drums', build_drums()), ('perc', build_timp())):
        p = os.path.join(BUILD, f'stem-{name}.wav')
        write_wav(p, st)
        r = float(np.sqrt((st ** 2).mean()))
        print(f'  {p}  {len(st) / SR:.3f}s  '
              f'peak={np.abs(st).max():.3f}  rms={20 * np.log10(max(r, 1e-9)):+.2f} dBFS')


if __name__ == '__main__':
    main()
