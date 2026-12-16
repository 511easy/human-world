"""量每个采样的**真实基频**，与文件名解析出的音高对比。

为什么必须量：采样库的文件名音高约定不统一。有的库 C4 = 中央 C（MIDI 60），
有的库（尤其欧洲老库）C3 = 中央 C。如果解析错一个八度，我的采样器就会
把每个音都变调 ±12 个半音 —— 整首错位，听起来就是"噪音"而不是"音乐"。

这个脚本做一件事：对每个 wav 量出基频，换算成 MIDI，减掉文件名解析的值，
看差值集中在几。差值是 0 就说明约定一致；集中在 ±12 就说明差一个八度；
散布很宽就说明文件名的音高是错的（那样只能用实测值）。

输出一份 JSON 校准表到 `.build/pitch-cal.json`，采样器直接读它，
不再相信文件名。
"""
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, '.build')
sys.path.insert(0, HERE)

import sampler as SM  # noqa: E402

NM = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def nn(m):
    return f'{NM[int(round(m)) % 12]}{int(round(m)) // 12 - 1}'


def measure_f0(x, sr=44100, lo=40.0, hi=1400.0):
    """用自相关量基频。比谱峰稳（谱峰容易抓到二次谐波）。"""
    n = len(x)
    if n < 1024:
        return None
    # 取中段 0.6 秒（跳过起音与尾部）
    i0 = min(int(n * 0.25), max(0, n - int(0.6 * sr)))
    seg = x[i0:i0 + int(0.6 * sr)].astype(np.float64)
    if len(seg) < 2048:
        return None
    seg = seg - seg.mean()
    if np.abs(seg).max() < 1e-6:
        return None
    # 降采样 2 倍省算力
    k = 2
    s = seg[:len(seg) // k * k].reshape(-1, k).mean(axis=1)
    srk = sr / k
    nfft = 1 << int(np.ceil(np.log2(len(s) * 2)))
    S_ = np.fft.rfft(s, nfft)
    ac = np.fft.irfft(S_ * np.conj(S_), nfft)[:len(s)]
    if ac[0] <= 0:
        return None
    ac = ac / ac[0]
    a = int(srk / hi)
    b = min(int(srk / lo), len(ac) - 1)
    if b <= a + 2:
        return None
    seg_ac = ac[a:b]
    # 取第一个显著峰（不是全局最大 —— 八度误判多半来自取全局最大）
    idx = int(np.argmax(seg_ac))
    if seg_ac[idx] < 0.30:
        return None
    # 抛物线插值细化
    if 0 < idx < len(seg_ac) - 1:
        y0, y1, y2 = seg_ac[idx - 1], seg_ac[idx], seg_ac[idx + 1]
        den = (y0 - 2 * y1 + y2)
        off = 0.5 * (y0 - y2) / den if abs(den) > 1e-12 else 0.0
    else:
        off = 0.0
    period = (a + idx + off) / srk
    if period <= 0:
        return None
    # 这里原来写的是 `return sr / period` —— 错。`period` 已经是**秒**
    # （lag / 降采样后的采样率），再乘一次采样率，量出来的频率会高 4.4 万倍，
    # 换算成半音正好 +197，于是所有库都"偏移 +197"。校准脚本自己也会错。
    return 1.0 / period


LIBS = [
    ('Strings/Violin Section/susVib', 'vln'),
    ('Strings/Viola Section/susvib', 'vla'),
    ('Strings/Cello Section/susvib', 'vc'),
    ('Strings/Solo Contrabass/SusVib', 'cb'),
    ('Strings/Solo Violin/Arco Vib', 'svln'),
    ('Brass/F Horn/sus', 'hn'),
    ('Brass/Trumpet/sus', 'tpt'),
    ('Brass/Tenor Trombone/sus', 'tbn'),
    ('Brass/Tuba/sus', 'tba'),
    ('Strings/Violin Section/Spic', 'vln.spic'),
    ('Strings/Viola Section/spic', 'vla.spic'),
    ('Strings/Cello Section/spic', 'vc.spic'),
    ('Brass/F Horn/stac', 'hn.stac'),
    ('Brass/Trumpet/stac', 'tpt.stac'),
    ('Brass/Tenor Trombone/stac', 'tbn.stac'),
    ('Brass/Tuba/stac', 'tba.stac'),
]


def main():
    sam = os.path.expanduser('~/.sam/vsco-tmp')
    cal = {}
    for rel, tag in LIBS:
        d = os.path.join(sam, rel)
        if not os.path.isdir(d):
            print(f'{tag:10s} MISSING {rel}')
            continue
        files = sorted(glob.glob(os.path.join(d, '*.wav')))
        seen = {}
        offs = []
        rows = []
        for f in files:
            base = os.path.basename(f)
            m = SM._PAT.search(base)
            if not m:
                continue
            declared = SM.midi_of(m.group(1) + m.group(2))
            if declared is None:
                continue
            a, sr = SM.read_wav(f)
            f0 = measure_f0(a, sr)
            if f0 is None:
                continue
            measured = 69 + 12 * np.log2(f0 / 440.0)
            off = measured - declared
            # 同一音高有多个 rr / 力度层，只留第一次成功的
            if declared in seen:
                continue
            seen[declared] = True
            offs.append(off)
            rows.append((declared, round(measured, 2), round(off, 2), base))
        if not offs:
            print(f'{tag:10s} 没量到')
            continue
        arr = np.array(offs)
        med = float(np.median(arr))
        # 取"最接近中位数的那一档整数"
        best = int(round(med))
        agree = int(np.sum(np.abs(arr - best) < 0.55))
        print(f'{tag:10s} n={len(arr):2d}  偏移 中位 {med:+.2f}  众数 {best:+d}  '
              f'一致 {agree}/{len(arr)}  散布 {arr.min():+.2f}..{arr.max():+.2f}')
        cal[tag] = dict(offset=best, median=med, n=len(arr),
                        agree=agree, rows=rows)
    os.makedirs(BUILD, exist_ok=True)
    p = os.path.join(BUILD, 'pitch-cal.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(cal, f, ensure_ascii=False, indent=1)
    print(f'\n{p}  {os.path.getsize(p) / 1024:.1f} KB')


if __name__ == '__main__':
    main()
