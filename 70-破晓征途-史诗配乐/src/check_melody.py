"""比对**乐谱**与**成品**：主题旋律到底在不在里面。

这是本册最要紧的一道检查。`check.py` 只能证明"响度曲线像一支史诗曲"，
证明不了"里面真的是用户给的那条简谱"。如果旋律被配器盖住了，
别的数字都白搭 —— 那会是一支"听起来有气势、但旋律不是你要的"曲子。

**期望值从哪里来**：从 `score.EV` 里取 `hn`（圆号）声部的实际音符，
不从 `CLIMAX_BARS` 之类上游常量重新拼一遍。之前那一版就是按小节号
"假设"第 43 小节唱 CLIMAX_BARS[0]，而实际唱的是 CLIMAX_BARS[0..3] 两遍，
于是**验错了旋律**却全部通过 —— 检查脚本自己也会骗人，这是最坏的一种错。

判据：对每个旋律音，取它所在的时间窗，比较预期基频与上下各一个半音的能量。

    通过 = 预期半音的能量 ≥ 它的两个邻音

只比 ±1 半音：成品里有混响与和声，用"是不是全程最大峰"会误判；
而在"它自己和邻音"之间选一个，正好抓得到**走调**与**被埋**这两种真错。
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'out')
sys.path.insert(0, HERE)

import score as S  # noqa: E402

SR = 44100
TICK_S = 60.0 / (S.BPM * S.TPB)

# 分段：按小节给，用于报表
REGIONS = [('A  铺垫', 1, 21), ('B  主题①', 22, 29), ('B2 主题②', 30, 37),
           ('T  抬升', 38, 42), ('C  高潮①', 43, 50), ('C2 高潮②', 51, 58),
           ('C3 收束', 59, 63), ('D  回落', 64, 71), ('D2 再蓄力', 72, 75),
           ('E  终段', 76, 83), ('E2 顶峰', 84, 87), ('E3 终止', 88, 90)]


def decode(path, sr=SR):
    cmd = ['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
           '-f', 'f32le', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def three_tones(x, t0, dur, midi_ref, sr=SR):
    """量 midi_ref 与它上下各一个半音的能量（零填充 4 倍的 rFFT 峰值）。"""
    n = int(min(max(dur, 0.08), 0.40) * sr)
    i0 = int(t0 * sr)
    if i0 >= len(x) - 256:
        return None
    seg = x[i0:i0 + n]
    if len(seg) < 256:
        return None
    seg = seg * np.hanning(len(seg))
    N = 1 << int(np.ceil(np.log2(len(seg) * 4)))
    spec = np.abs(np.fft.rfft(seg, N))
    freqs = np.fft.rfftfreq(N, 1.0 / sr)
    out = {}
    for d in (-1, 0, 1):
        f0 = 440.0 * 2 ** ((midi_ref + d - 69) / 12.0)
        m = (freqs >= f0 * 0.985) & (freqs <= f0 * 1.015)
        out[d] = float(spec[m].max()) if m.any() else 0.0
    return out


def melody_notes():
    """从事件表里取圆号声部的音（它承担旋律主体）。"""
    S.EV.clear()
    S.build()
    got = [e for e in S.EV if e['part'] == 'hn']
    got.sort(key=lambda e: e['tick'])
    out = []
    for e in got:
        t0 = e['tick'] * TICK_S
        dur = e['dur'] * TICK_S
        bar = e['tick'] // S.T_BAR + 1
        out.append((t0, dur, e['note'], bar))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', default=os.path.join(OUT, '破晓征途.wav'))
    ap.add_argument('--control', type=int, default=0,
                    help='对照实验：把期望音高整体移多少半音。'
                         '非零值时**应当大面积失败**，否则说明检查没有判别力。')
    args = ap.parse_args()

    print(f'旋律比对 {args.file}')
    x = decode(args.file)
    print(f'  解码 {len(x) / SR:.3f}s')

    notes = melody_notes()
    print(f'  圆号声部 {len(notes)} 个音（期望值来自 score.EV，不另行假设）')

    res = []
    for t0, dur, midi_ref, bar in notes:
        midi_ref = midi_ref + args.control
        best = None
        # 圆号奏原八度；成品里小提琴/小号可能在其上八度或十二度叠置，
        # 所以三个八度都试一次，任一成立即算"在"
        for shift in (0, 12, 24):
            e = three_tones(x, t0, dur, midi_ref + shift)
            if e is None:
                continue
            top = max(e.values())
            if top <= 1e-12:
                continue
            ok = (e[0] >= e[-1]) and (e[0] >= e[1])
            cand = dict(ok=bool(ok), score=float(e[0] / top), shift=shift,
                        t0=float(t0), bar=int(bar), midi=int(midi_ref))
            if best is None or cand['ok'] > best['ok'] or \
                    (cand['ok'] == best['ok'] and cand['score'] > best['score']):
                best = cand
        if best is None:
            best = dict(ok=False, score=0.0, shift=0, t0=float(t0),
                        bar=int(bar), midi=int(midi_ref))
        res.append(best)

    ok = sum(1 for r in res if r['ok'])
    tot = len(res)
    print(f'\n  逐音比对：{ok}/{tot} 通过（{ok / max(tot, 1) * 100:.1f}%）')

    print('\n  分段通过率：')
    for label, b0, b1 in REGIONS:
        sub = [r for r in res if b0 <= r['bar'] <= b1]
        if not sub:
            continue
        k = sum(1 for r in sub if r['ok'])
        avg = float(np.mean([r['score'] for r in sub]))
        flag = '' if k == len(sub) else '  ←'
        print(f'    {label:10s} {k:2d}/{len(sub):2d}  平均突出度 {avg:.2f}{flag}')

    bad = [r for r in res if not r['ok']]
    if bad:
        print('\n  未通过：')
        for r in bad[:20]:
            bar_s = (r['bar'] - 1) * S.BAR
            print(f"    第 {r['bar']:2d} 小节  {bar_s:7.2f}s  MIDI {r['midi']:3d}  "
                  f"突出度 {r['score']:.2f}")

    p = os.path.join(ROOT, '.build', 'melody-check.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(dict(file=args.file, ok=ok, total=tot,
                       bar_sec=round(S.BAR, 6), notes=res),
                  f, ensure_ascii=False, indent=1)
    print(f'\n  明细：{p}')

    rate = ok / max(tot, 1)
    print(f'  通过率 {rate * 100:.1f}%（要求 ≥ 85%）')
    return 0 if rate >= 0.85 else 1


if __name__ == '__main__':
    sys.exit(main())
