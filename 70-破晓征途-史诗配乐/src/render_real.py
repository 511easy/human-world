"""用真实管弦录音渲染全曲：乐谱 → 7 条分轨 wav。

这是本册真正的音频生成环节。之前那版走 FluidSynth + General MIDI，音色是
几十年前的合成采样 —— 那不是"音源差一点"，那是**根本不对**。这一版全部换成
真录音：

    弦乐   VSCO-2-CE  Strings/{Violin Section, Viola Section, Cello Section,
                               Solo Contrabass, Solo Violin}
    铜管   VSCO-2-CE  Brass/{F Horn, Trumpet, Tenor Trombone, Tuba}
    合唱   epic-choir  真人 SATB 的 ah / oh（VocalSet 20 位歌手叠加）
    竖琴   VSCO-2-CE  Strings/Harp
    打击   VSCO-2-CE  Percussion/{Timpani, bassdrum, cymbal-crash, susCymb, Glock}

三件事决定"像不像真的"：

  1. **按音域配器，不按算法硬压。** 谱子里每个声部的音域表（`score.LIB_RANGE`）
     是从采样库实测出来的。`fit_events()` 按"声部 × 段落"整段归位，
     保证一个乐句在一个把位上奏完，不会句中跳八度。
  2. **短音用短音采样。** 断奏走 spiccato / staccato，长音走 susVib。
     第一版拿 10 秒长音硬切成 0.4 秒弹八分音符 —— 那是噪音的主要来源。
  3. **长音循环一小段稳态。** 采样 9–15 秒，够覆盖绝大多数音；
     超出的（A 段持续低音 16.7 秒）在 55% 位置起循环 1.2 秒，接缝 60 ms 交叉淡化。

输出到 `.build/stem-*.wav`（float32 立体声 44.1k，长度固定 300.000 s），
文件名与 `mix.py` 期待的完全一致，所以混音链路不用改。
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, '.build')
SAM = os.path.expanduser('~/.sam')
sys.path.insert(0, HERE)

import sampler as SM  # noqa: E402
import score as S    # noqa: E402

SR = 44100
N = int(round(S.TOTAL * SR))          # 13,230,000
TICK_S = 60.0 / (S.BPM * S.TPB)

# 每个声部：长音库、短音库（没有就回落长音）、包络参数
# (long_lib, short_lib, fade_in, fade_out, loop)
VOICE = {
    'cb':   ('Strings/Solo Contrabass/SusVib', 'Strings/Solo Contrabass/Spic', 0.030, 0.26, True),
    'vc':   ('Strings/Cello Section/susvib', 'Strings/Cello Section/spic', 0.030, 0.24, True),
    'vla':  ('Strings/Viola Section/susvib', 'Strings/Viola Section/spic', 0.028, 0.22, True),
    'vln1': ('Strings/Violin Section/susVib', 'Strings/Violin Section/Spic', 0.025, 0.20, True),
    'vln2': ('Strings/Violin Section/susVib', 'Strings/Violin Section/Spic', 0.025, 0.20, True),
    'svln': ('Strings/Solo Violin/Arco Vib', 'Strings/Solo Violin/spic', 0.025, 0.22, True),
    'trem': ('Strings/Violin Section/Trem', 'Strings/Violin Section/Trem', 0.040, 0.24, True),
    'hn':   ('Brass/F Horn/sus', 'Brass/F Horn/stac', 0.022, 0.22, True),
    'tpt':  ('Brass/Trumpet/sus', 'Brass/Trumpet/stac', 0.018, 0.20, True),
    'tbn':  ('Brass/Tenor Trombone/sus', 'Brass/Tenor Trombone/stac', 0.026, 0.22, True),
    'tba':  ('Brass/Tuba/sus', 'Brass/Tuba/stac', 0.030, 0.24, True),
    'brs':  ('Brass/Tenor Trombone/sus', 'Brass/Tenor Trombone/stac', 0.026, 0.22, True),
    'chA':  ('choir:ah', 'choir:ah', 0.060, 0.45, True),
    'chO':  ('choir:oh', 'choir:oh', 0.070, 0.50, True),
    'harp': ('Strings/Harp', 'Strings/Harp', 0.004, 0.30, False),
    # **钟琴必须走 Glock 库。**
    # 上一版这两行漏了，`lib_for()` 找不到就 `return 'hn'` —— 也就是拿圆号采样
    # 去奏钟琴的音高 81–101。圆号最高录到 77，等于变调 **36 个半音**：
    # 实测输出相邻样本跳变 0.116，听起来就是"哔哔"的噪音。
    # 这是整个"噪音"问题里最确定的一条根因，不是听感、是变调倍数。
    'glk':  ('Percussion/Glock', 'Percussion/Glock', 0.002, 0.24, False),
    # 氛围垫：用中提琴长音 + 强低通（详见 `_pad_lowpass`）。
    # 采样库里没有 pad 音色，但真实管弦乐做长音铺底本来就是"弱奏 + 弱音器"，
    # 拿中提琴低通出来比拿圆号变调靠谱得多。
    'pad':  ('Strings/Viola Section/susvib', 'Strings/Viola Section/susvib',
             0.120, 0.55, True),
}

# 短音阈值：短于这个时值的音走 staccato / spiccato
SHORT = 0.85

STEM_OF = {p: v['stem'] for p, v in S.PARTS.items()}

_LIBS = {}


def lib_for(part, dur):
    """取该声部该时值应使用的采样库（带缓存）。"""
    key = part if part in VOICE else 'hn'
    long_lib, short_lib, fi, fo, loop = VOICE[key]
    which = short_lib if dur < SHORT else long_lib
    if which in _LIBS:
        return _LIBS[which], fi, fo, loop
    if which.startswith('choir:'):
        vowel = which.split(':')[1]
        libs = []
        for part_name in ('S', 'A'):
            l = SM.Lib(os.path.join(SAM, 'choir', 'samples', part_name),
                       vowel=vowel)
            libs.append(l)
        _LIBS[which] = ('choir', vowel, libs)
    else:
        p = os.path.join(SAM, 'vsco-tmp', which)
        if not os.path.isdir(p):
            print(f'  ! 缺采样库 {which}，回落 susvib')
            p = os.path.join(SAM, 'vsco-tmp', 'Strings/Viola Section/susvib')
        _LIBS[which] = SM.Lib(p)
    return _LIBS[which], fi, fo, loop


def vel_layer(vel):
    """MIDI 力度 → 采样力度层 1/2/3。"""
    if vel < 55:
        return 1
    if vel < 92:
        return 2
    return 3


def render_part(part, events):
    """渲染一个声部为 (N,2) 立体声。"""
    key = part if part in VOICE else 'hn'
    buf = np.zeros((N, 2), np.float32)
    pan = (S.PARTS[part]['pan'] - 64) / 64.0        # -1..1
    th = (pan + 1.0) * np.pi / 4.0
    gl, gr = np.cos(th), np.sin(th)
    rr = 0
    n_ok = n_skip = 0
    cache = {}
    for e in events:
        dur = e['dur'] * TICK_S
        # 音符之间留一点空隙，避免循环段首尾相连变成持续音墙
        dur = max(dur, 0.06)
        lib, fi, fo, loop = lib_for(part, dur)
        vl = vel_layer(e['vel'])
        rr += 1
        got = None
        if isinstance(lib, tuple) and lib[0] == 'choir':
            _, vowel, libs = lib
            # 女高 + 女低各取一个，混成"声部"而不是"一个人"
            sigs = []
            for l in libs:
                g = SM.render_note(l, e['note'], dur, vel_layer=vl, rr=rr,
                                   fade_in=fi, fade_out=fo, loop=loop)
                if g is not None:
                    sigs.append(g)
            if sigs:
                got = np.mean(sigs, axis=0).astype(np.float32)
        else:
            ck = (id(lib), e['note'], vl, round(dur, 3))
            got = SM.render_note(lib, e['note'], dur, vel_layer=vl, rr=rr,
                                 fade_in=fi, fade_out=fo, loop=loop)
        if got is None:
            n_skip += 1
            continue
        i0 = int(round(e['tick'] * TICK_S * SR))
        if i0 >= N:
            continue
        m = min(len(got), N - i0)
        if m <= 0:
            continue
        g = (e['vel'] / 104.0) ** 1.4      # 力度对音量的贡献（采样层已带一部分）
        buf[i0:i0 + m, 0] += got[:m] * gl * g
        buf[i0:i0 + m, 1] += got[:m] * gr * g
        n_ok += 1
    return buf, n_ok, n_skip


# ------------------------------------------------------------------ 打击乐
def timp_pitch(midi):
    """把谱面音高移到定音鼓可奏的范围（F2≈41 至 D3≈50 附近）。"""
    lo, hi = 41, 50
    while midi < lo:
        midi += 12
    while midi > hi:
        midi -= 12
    return midi


def render_perc():
    """定音鼓：用 5 个真实鼓采样，按音高选最近的鼓再微调。"""
    tp = os.path.join(SAM, 'vsco-tmp', 'Percussion/Timpani')
    drums = []
    for i in range(1, 6):
        cands = [f'{tp}/Timpani{i}_Hit_v{v}_rr1_Sum.wav' for v in (3, 4, 1)]
        for c in cands:
            if os.path.exists(c):
                a, sr = SM.read_wav(c)
                f0 = _f0(a, sr)
                drums.append((f0, a, sr))
                break
    drums.sort(key=lambda d: d[0])
    print(f'  定音鼓采样 {len(drums)} 个：' +
          ' '.join(f'{d[0]:.1f}Hz' for d in drums))

    buf = np.zeros((N, 2), np.float32)
    th = (0.0 + 1.0) * np.pi / 4.0
    gl, gr = np.cos(th), np.sin(th)
    n_ok = 0
    for e in S.EV:
        if e['part'] != 'timp':
            continue
        target = timp_pitch(e['note'])
        f_t = 440.0 * 2 ** ((target - 69) / 12.0)
        f0, a, sr = min(drums, key=lambda d: abs(np.log2(d[0] / f_t)))
        ratio = f_t / f0
        m = int(len(a) / ratio)
        if m < 16:
            continue
        y = np.interp(np.arange(m, dtype=np.float64) * ratio,
                      np.arange(len(a), dtype=np.float64), a).astype(np.float32)
        # 定音鼓一击的尾巴随力度变长
        g = 0.35 + 0.65 * (e['vel'] / 127.0)
        i0 = int(round(e['tick'] * TICK_S * SR))
        if i0 >= N:
            continue
        k = min(len(y), N - i0)
        seg = np.array(y[:k], dtype=np.float32, copy=True)
        # **必须给尾巴做淡化。**
        # 上一版直接 `y[:k]`，一刀切在非零样本上 —— 那是方波边沿，
        # 每次滚奏的每一击都带一个咔哒。实测全曲有 1487 个样本跳变 >0.29，
        # 聚成 13 组、全落在小节线上，就是这个原因。
        # 淡 25 ms：鼓的余韵本来就长，25 ms 收尾听不出来，但足够消掉边沿。
        fo = min(int(0.025 * SR), k // 3)
        if fo > 4:
            seg[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32) ** 1.5
        fi = min(int(0.001 * SR), k // 3)
        if fi > 2:
            seg[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
        buf[i0:i0 + k, 0] += seg * gl * g
        buf[i0:i0 + k, 1] += seg * gr * g
        n_ok += 1
    return buf, n_ok


def _f0(a, sr=44100):
    seg = a[:int(0.5 * sr)]
    if len(seg) < 512:
        return 100.0
    n = 1 << int(np.ceil(np.log2(len(seg) * 2)))
    S_ = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), n))
    fr = np.fft.rfftfreq(n, 1.0 / sr)
    m = (fr >= 50) & (fr <= 260)
    return float(fr[m][np.argmax(S_[m])])


def render_drums():
    """大鼓 + 吊镲 + 吊镲滚：全部用真实采样。"""
    pd = os.path.join(SAM, 'vsco-tmp', 'Percussion')
    import glob
    kicks = [SM.read_wav(f) for f in sorted(glob.glob(f'{pd}/bassdrum_rub*_v1.wav'))[:4]]
    if not kicks:
        kicks = [SM.read_wav(f) for f in sorted(glob.glob(f'{pd}/BDrumNewhit_v*_rr1_Sum.wav'))[:4]]
    crashes = {}
    for tag in ('pp', 'mp', 'mf', 'f', 'ff'):
        fs = sorted(glob.glob(f'{pd}/cymbal-crash1_{tag}_rr*.wav'))
        if fs:
            crashes[tag] = [SM.read_wav(f) for f in fs]
    sus = [SM.read_wav(f) for f in sorted(glob.glob(f'{pd}/susCymb1-hit_*_rr1.wav'))[:4]]
    cres = sorted(glob.glob(f'{pd}/susCymb1-cresc-*.wav'))

    print(f'  大鼓 {len(kicks)} · 吊镲 ' +
          ' '.join(f'{k}×{len(v)}' for k, v in crashes.items()) +
          f' · 吊镲轻击 {len(sus)}')

    buf = np.zeros((N, 2), np.float32)
    n_ok = 0

    def put(y, sr, i0, gain, pan=0.0):
        nonlocal n_ok
        if y is None:
            return
        if sr != SR:
            m = int(len(y) * SR / sr)
            y = np.interp(np.arange(m) * (sr / SR),
                          np.arange(len(y), dtype=np.float64), y).astype(np.float32)
        i0 = int(i0)
        if i0 >= N:
            return
        th = (pan + 1.0) * np.pi / 4.0
        k = min(len(y), N - i0)
        buf[i0:i0 + k, 0] += y[:k] * np.cos(th) * gain
        buf[i0:i0 + k, 1] += y[:k] * np.sin(th) * gain
        n_ok += 1

    for e in S.EV:
        if e['part'] != 'drum':
            continue
        t = e['tick'] * TICK_S
        i0 = t * SR
        v = e['vel'] / 127.0
        note = e['note']
        if note in (35, 36):
            pool = kicks or sus
            if pool:
                a, sr = pool[(e['tick'] // 7) % len(pool)]
                put(a, sr, i0, 1.15 * v, pan=0.0)
        elif note in (49, 57, 52):
            tag = 'ff' if v > 0.85 else ('f' if v > 0.7 else ('mf' if v > 0.5 else 'mp'))
            pool = crashes.get(tag) or crashes.get('mf')
            if pool:
                a, sr = pool[(e['tick'] // 5) % len(pool)]
                put(a, sr, i0, 1.0 * v, pan=0.22 if note != 52 else -0.24)
        elif note == 55:
            pool = sus or kicks
            if pool:
                a, sr = pool[(e['tick'] // 3) % len(pool)]
                put(a, sr, i0, 0.55 * v, pan=-0.26)
    return buf, n_ok


def _norm_active(st, loud_db=-15.0, ceil_db=-1.5, win_s=1.0):
    """按**最响那 1 秒**的 RMS 定电平，然后限幅。

    为什么不用全曲 RMS：合唱只在高潮出现（97 个音，大多在 140–210 s），
    按全曲 RMS 归一会把它抬到跟弦乐齐平；而弦乐从头响到尾。
    用"最响 1 秒"当基准，等于问"这条分轨最响的时候有多响"，那才是配平要控制的量。

    为什么之后还要限幅：终止和弦十几个声部同时打在一拍上（实测峰值比
    全曲 RMS 高 27 dB）。不限的话写进文件就是削顶，那是失真。
    """
    sr = SR
    win = max(1, int(win_s * sr))
    mono = np.abs(st).max(axis=1)
    nb = len(mono) // win
    if nb < 1:
        return st
    lv = np.sqrt((mono[:nb * win].reshape(nb, win) ** 2).mean(axis=1))
    ref = float(np.percentile(lv, 99.0))
    if ref < 1e-9:
        return st
    g = (10 ** (loud_db / 20.0)) / ref
    out = _limit((st * g).astype(np.float32), ceil_db)
    return out


def _limit(x, ceil_db=-1.5, atk=0.002, rel=0.08, blk=64):
    """块包络 + 前视的峰值限制器。只削尖顶，不动整体。"""
    ceil = 10 ** (ceil_db / 20.0)
    mono = np.abs(x).max(axis=1)
    n = len(mono)
    nb = n // blk
    if nb < 2:
        return x
    peak = mono[:nb * blk].reshape(nb, blk).max(axis=1)
    req = np.minimum(1.0, ceil / np.maximum(peak, 1e-9))
    r = np.pad(req, (2, 2), mode='edge')
    req = np.minimum(np.minimum(r[:-4], r[1:-3]), np.minimum(r[2:-2], r[3:-1]))
    rate = SR / blk
    a_atk = np.exp(-1.0 / max(atk * rate, 1e-6))
    a_rel = np.exp(-1.0 / max(rel * rate, 1e-6))
    g = np.empty(nb, np.float32)
    e = 1.0
    for i in range(nb):
        v = req[i]
        e = (a_atk if v < e else a_rel) * e + (1 - (a_atk if v < e else a_rel)) * v
        g[i] = e
    gg = np.repeat(g, blk)
    if len(gg) < n:
        gg = np.concatenate([gg, np.full(n - len(gg), gg[-1], np.float32)])
    return x * gg[:n, None]


def legacy_norm_by_rms(st, target_rms_db=-20.0, peak_ceiling_db=-1.0):
    """（已不用）按全曲 RMS 归一。留在文件里说明为什么不用它。"""
    """把一条分轨的 RMS 归一到目标值，同时守住峰值上限。

    为什么需要它：真采样的原始电平差得很远 —— 实测定音鼓采样录得极轻
    （整条分轨 RMS −47.5 dBFS），而弦乐叠加 7 个声部之后峰值冲到 +0.46 dBFS。

    **用 99.9 分位数判峰值，不用绝对值。** 实测：strings 分轨的绝对峰值
    −1.0 dBFS 出现在 293.5 s —— 那是最后的终止和弦，十几个声部同时打在一拍上。
    用绝对峰值定电平，整首会被这一个和弦压到 RMS −28.5 dBFS（其它段落听着像
    没开声音）。用 99.9 分位（约 3 ms 以外的绝大部分内容）就没这个问题，
    剩下的尖峰交给母带限制器 —— 它本来就是干这个的。
    """
    cur = float(np.sqrt((st ** 2).mean()))
    if cur < 1e-9:
        return st
    g = (10 ** (target_rms_db / 20.0)) / cur
    a = np.abs(st)
    p999 = float(np.percentile(a, 99.9))
    pk = p999 * g
    ceil = 10 ** (peak_ceiling_db / 20.0)
    if pk > ceil:
        g *= ceil / pk
    return (st * g).astype(np.float32)


def write_stem(name, st):
    p = os.path.join(BUILD, f'stem-{name}.wav')
    _write_float_wav(p, st)
    r = float(np.sqrt((st ** 2).mean()))
    pk = float(np.abs(st).max())
    print(f'  {name:8s} {len(st) / SR:7.3f}s  '
          f'peak={20 * np.log10(max(pk, 1e-9)):+7.2f} dBFS  '
          f'rms={20 * np.log10(max(r, 1e-9)):+7.2f} dBFS  '
          f'{os.path.getsize(p) / 1e6:6.1f} MB')
    return p


def _write_float_wav(path, st):
    import struct
    n, ch = st.shape
    data = np.ascontiguousarray(np.clip(st, -1.0, 1.0), dtype='<f4').tobytes()
    with open(path, 'wb') as f:
        f.write(b'RIFF')
        f.write(struct.pack('<I', 36 + len(data)))
        f.write(b'WAVEfmt ')
        f.write(struct.pack('<IHHIIHH', 16, 3, ch, SR, SR * ch * 4, ch * 4, 32))
        f.write(b'data')
        f.write(struct.pack('<I', len(data)))
        f.write(data)


def main():
    t_all = time.time()
    print('生成乐谱事件……')
    S.EV.clear()
    S.build()
    rep = S.fit_events()
    clip = [r for r in rep if r[5] == 'clip!']
    print(f'  {len(S.EV)} 个音；音域归位：'
          f'{sum(1 for r in rep if r[5] == "shift")} 段移位，'
          f'{sum(1 for r in rep if r[5] == "ok")} 段原位，{len(clip)} 段越界')
    for c in clip[:5]:
        print(f'    ! {c}')

    by_stem = {}
    for e in S.EV:
        by_stem.setdefault(STEM_OF[e['part']], {}).setdefault(e['part'], []).append(e)

    print('渲染……')
    for stem in ('strings', 'horn', 'brass', 'choir', 'color'):
        if stem not in by_stem:
            continue
        t0 = time.time()
        buf = np.zeros((N, 2), np.float32)
        tot_ok = tot_skip = 0
        for part, evs in by_stem[stem].items():
            print(f'  {stem}/{part} ({len(evs)} 音) ……', end='', flush=True)
            b, ok, skip = render_part(part, evs)
            buf += b
            tot_ok += ok
            tot_skip += skip
            print(f' {ok} 成 / {skip} 缺  {time.time() - t0:.1f}s')
        print(f'  {stem:8s} 原始 rms={20 * np.log10(max(float(np.sqrt((buf ** 2).mean())), 1e-9)):+7.2f} '
              f'peak={20 * np.log10(max(float(np.abs(buf).max()), 1e-9)):+7.2f} → 归一', end='')
        buf = _norm_active(buf, -15.0, -1.5)
        print(f' rms={20 * np.log10(max(float(np.sqrt((buf ** 2).mean())), 1e-9)):+6.2f} '
              f'peak={20 * np.log10(max(float(np.abs(buf).max()), 1e-9)):+6.2f}')
        write_stem(stem, buf)
        del buf

    t0 = time.time()
    b, n = render_perc()
    print(f'  perc 定音鼓 {n} 击  {time.time() - t0:.1f}s')
    b = _norm_active(b, -15.0, -1.5)
    write_stem('perc', b)
    del b

    t0 = time.time()
    b, n = render_drums()
    print(f'  drums {n} 击  {time.time() - t0:.1f}s')
    b = _norm_active(b, -15.0, -1.5)
    write_stem('drums', b)
    del b

    print(f'\n总计 {time.time() - t_all:.1f}s')


if __name__ == '__main__':
    main()
