"""编曲与合成：《无碑》 —— 钢琴、二胡、竹笛，64 BPM，300 秒。

三个词对应三个决定：

  · **悠扬** —— 羽调式（A 自然小调）的五声骨干，乐句 3–6 拍、呼吸口清楚；
    竹笛唱主旋律，因为它的高频成分能"穿"过钢琴织体。
  · **哀伤** —— 低音走 A–G–F–E 的下行四音。这是西方最古老的"哀歌低音"
    (lament bass)，珀塞尔《狄多与埃涅阿斯》的 "When I am laid in earth" 就是它；
    中国一侧靠羽调式本身 + 一处清角(F)、一处变宫(G#) 的暗色，不做大跳。
  · **悠远** —— 4.6 秒厅堂混响 + 竹笛的笛膜毛边 + 二胡的揉弦，让每个音后面
    都拖着东西。第 6 轮是全曲唯一的"痛"（v 换 V，出现变宫 G#），之后一路收回。

结构（每轮 30 秒 = 4 个和弦 × 7.5 秒）：

    轮  1        2     3     4     5     6     7     8     9     10
    钢琴 低音     +分解 +分解 +分解 +加密 +加密 +加密 +分解 +分解  低音
    笛子 —       主旋  主旋  主旋  主旋  主旋  主旋  主旋  尾声   —
    二胡 —       —     对位  对位  对旋  对旋  对旋  对位  —      —
    钟   —       1      —     —     1     —     —     —     —      1

为什么第 6 轮最满、第 10 轮只剩钢琴：一首哀歌的力度曲线应当是"迟到的顶点"，
然后迅速退去。第 9 轮让笛子吹一个下行尾声（旋律 5），第 10 轮只留钢琴低音，
最后一枚钟在 -10 秒，尾巴交给混响。
"""
import argparse
import json
import os
import subprocess
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 音源默认用**正弦合成**（voices.py）—— 这是用户认可的那一版。
# 采样版（sampled.py）听起来更"嘈杂"：三层采样各自带底噪，叠起来比单音正弦脏。
# 保留开关只为了将来能回看，不再作为默认。
#   MYH_VOICE=synth（默认） / sampled
_WHICH = os.environ.get('MYH_VOICE', 'synth').lower()
if _WHICH == 'sampled':
    import sampled as V  # noqa: E402
else:
    import voices as V  # noqa: E402

SR = V.SR
BPM = 64.0
BEAT = 60.0 / BPM                # 0.9375 s
CHORD_BEATS = 8                  # 每个和弦 8 拍
CHORD_SEC = CHORD_BEATS * BEAT   # 7.5 s
CYCLE_SEC = 4 * CHORD_SEC        # 30 s
N_CYCLE = 10
DUR = CYCLE_SEC * N_CYCLE        # 300 s

hz = V.hz

# ------------------------------------------------------------------ 和声
# 低音：A2 G2 F2 E2 —— 下行四音，哀歌低音
CHORDS = [
    dict(name='i',   bass=45, voices=[57, 60, 64]),    # Am : A3 C4 E4
    dict(name='VII', bass=43, voices=[55, 59, 62]),    # G  : G3 B3 D4
    dict(name='VI',  bass=41, voices=[53, 57, 60]),    # F  : F3 A3 C4
    dict(name='v',   bass=40, voices=[52, 55, 59]),    # Em : E3 G3 B3
]
CHORDS_PEAK = CHORDS[:3] + [dict(name='V', bass=40, voices=[52, 56, 59])]  # Em→E 大

# ------------------------------------------------------------------ 旋律
# (拍, midi, 时值拍)。每轮 32 拍。
MEL = {
    # 1：第一句，纯五声，落在 A
    1: [(0, 69, 3), (3, 67, 2), (5, 64, 3),
        (8, 62, 3), (11, 60, 2), (13, 59, 3),
        (16, 60, 3), (19, 57, 2), (21, 55, 3),
        (24, 57, 5), (29, 59, 3)],
    # 2：上行到 65(F)，清角第一次出现
    2: [(0, 64, 2), (2, 65, 2), (4, 64, 4),
        (8, 62, 3), (11, 64, 2), (13, 62, 3),
        (16, 60, 3), (19, 62, 2), (21, 60, 3),
        (24, 59, 4), (28, 57, 4)],
    # 3：最高一句，到 72(C5)
    3: [(0, 69, 2), (2, 72, 2), (4, 69, 4),
        (8, 67, 3), (11, 69, 2), (13, 67, 3),
        (16, 65, 3), (19, 64, 2), (21, 62, 3),
        (24, 64, 6), (30, 62, 2)],
    # 4：变宫 G# —— 全曲唯一一次"痛"
    4: [(0, 72, 3), (3, 71, 2), (5, 69, 3),
        (8, 71, 3), (11, 67, 2), (13, 64, 3),
        (16, 69, 3), (19, 65, 2), (21, 64, 3),
        (24, 68, 4), (28, 71, 4)],
    # 5：尾声，一路下行回 A
    5: [(0, 69, 2), (2, 67, 2), (4, 64, 4),
        (8, 62, 3), (11, 60, 2), (13, 59, 3),
        (16, 57, 3), (19, 55, 2), (21, 53, 3),
        (24, 52, 8)],
}

# 二胡对位：在笛子长音的缝隙里应答。写作 (拍, midi, 时值拍)。
# 一律比笛子低六度到八度 —— 二胡在低音区最像人声在叹气。
ERHU = {
    2: [(6, 57, 2), (14, 55, 2), (22, 52, 2), (30, 55, 2)],
    3: [(4, 60, 2), (14, 59, 2), (22, 57, 3), (29, 60, 2)],
    4: [(2, 64, 2), (6, 62, 2), (14, 60, 2), (22, 57, 3), (30, 59, 2)],
    5: [(1, 64, 2), (6, 60, 2), (14, 57, 2), (22, 52, 2)],
}

ARRANGE = [1, 2, 3, 3, 4, 4, 3, 2, 5, None]

# 上一版编曲有个致命问题：轮 1 没有旋律（ARRANGE[0]=None），笛子要 DENSITY>=2
# 才进（轮 3 = 第 60 秒）。所以**前 60 秒完全没有旋律**，只有低音 + 分解和弦。
# 一段没有旋律的开头不可能"悠扬"，而剩下的低音长音正好被听成一支笛子在拖长音 ——
# 用户第一次试听说的"像笛子"就是这么来的，不是音色问题，是编曲问题。
#
# 现在把第一句旋律提到轮 1（第 0 秒就开始唱）。为了保住"渐强"，
# 轮 1 只给旋律 + 低音（不加分解和弦），让开头干净而不是空。
# 厚度含义：0 只低音；1 加分解；2 加笛子；3 加二胡；4 加密
DENSITY = [1, 1, 2, 3, 4, 4, 3, 3, 2, 0]

# 指挥层：每一轮的整体音量系数。
#
# 为什么需要它：光靠"加不加乐器"做不出力度曲线 —— 实测每轮 RMS 只差 ±1.5 dB，
# 因为笛子在轮 2–9 一直都在，它太响，盖住了配器厚度带来的差别。所以再叠一条
# 连续的音量弧线：从 0.5 起，第 6 轮（唯一的"痛"）到顶 1.0，之后收回去。
# 系数乘在**总线**上，等于演奏者从头到尾在做一次大的渐强渐弱。
CYCLE_GAIN = [0.52, 0.74, 0.85, 0.93, 0.98, 1.00, 0.95, 0.88, 0.76, 0.58]
BELL = [False, True, False, False, True, False, False, False, False, True]


# ------------------------------------------------------------------ 混响
def make_ir(length=4.6, pre=0.026, seed=7):
    """合成厅堂脉冲响应：**分频段**生成，高频衰减快、低频绕得久。

    这一版是重写的。上一版有两个致命错：

    ① `bright = np.diff(bright)` —— 我本以为那是"粗糙高通"，实际上 `np.diff`
       是**微分器**，频率响应是 +6 dB/倍频程。结果混响的高频被一路抬到 20 kHz，
       实测 IR 的谱质心高达 **14800 Hz**：那根本不是"空间"，是一片嘶声。
       用户听到的"沙沙"就是它 —— 而它在整曲里全程存在，所有乐器都被盖上一层。
    ② 只靠"亮/暗两条噪声"区分频段，低频完全没有独立控制，做不出厅堂那种
       "低频绕得久、高频先死"的真实感。

    现在的做法：按 6 个倍频程段分别生成噪声，每段给一个衰减时间
    （63 Hz 用 2.6 s，8 kHz 只用 0.6 s），再叠加。这样 IR 的谱形天然是
    "低频厚、高频薄"，而且衰减随频率单调变快 —— 这是真实厅堂的基本特征。
    """
    r = np.random.default_rng(seed)
    n = int(length * SR)
    t = np.arange(n, dtype=np.float32) / SR

    # (中心频率, 衰减时间常数, 权重) —— 权重随频率下降，避免高频过亮
    bands = [
        (63.0, 2.60, 1.00),
        (125.0, 2.10, 0.92),
        (250.0, 1.70, 0.78),
        (500.0, 1.35, 0.60),
        (1000.0, 1.05, 0.44),
        (2000.0, 0.82, 0.30),
        (4000.0, 0.66, 0.18),
        (8000.0, 0.55, 0.09),
    ]
    ir = np.zeros(n, np.float32)
    for fc, tau, w in bands:
        noise = r.normal(0, 1, n).astype(np.float32)
        # 用二阶带通（FFT）把这个倍频程挑出来，中心在 fc
        N = 1 << int(np.ceil(np.log2(n)))
        F = np.fft.rfft(noise, N)
        f = np.fft.rfftfreq(N, 1.0 / SR)
        lo, hi = fc / 1.42, fc * 1.42
        shape = np.exp(-((np.log2(np.maximum(f, 1.0) / fc)) / 0.50) ** 2)
        band_noise = np.fft.irfft(F * shape, N)[:n].astype(np.float32)
        band_noise *= np.exp(-t / tau).astype(np.float32)
        ir += band_noise * w

    # 四条早期反射（墙面），给空间一个边界
    for dt, g in ((0.011, 0.30), (0.019, -0.22), (0.031, 0.16), (0.047, -0.11)):
        i = int(dt * SR)
        if i < n:
            ir[i] += g
    # 收尾用一条与频段无关的慢衰减，保证尾巴干净断掉
    ir *= np.exp(-t / 1.9).astype(np.float32)
    p = int(pre * SR)
    ir = np.concatenate([np.zeros(p, np.float32), ir])
    return ir / max(float(np.abs(ir).max()), 1e-9)


def convolve_ola(x, ir, block=1 << 20):
    """分块 FFT 卷积。整段做要 268 MB 的复数数组，分块只要 20 MB。"""
    n_fft = 1
    while n_fft < block + len(ir) - 1:
        n_fft <<= 1
    H = np.fft.rfft(ir, n_fft)
    out = np.zeros(len(x) + len(ir) - 1, np.float32)
    for i in range(0, len(x), block):
        seg = x[i:i + block]
        y = np.fft.irfft(np.fft.rfft(seg, n_fft) * H, n_fft)[:len(seg) + len(ir) - 1]
        out[i:i + len(y)] += y.astype(np.float32)
    return out[:len(x)]


def _highpass(st, fc):
    """4 阶 Butterworth 高通，频域一次做完（省得写 biquad 状态）。"""
    n = len(st)
    F = np.fft.rfft(st, axis=0)
    f = np.fft.rfftfreq(n, 1.0 / SR)[:, None]
    r = (f / fc) ** 4
    return np.fft.irfft(F * (r / (1.0 + r)), n, axis=0).astype(np.float32)


def _bell(st, fc, gain, width_oct=1.0):
    """频域钟形均衡（参数均衡的一个带）。fc 中心频率，gain 倍率，width 以八度计。

    为什么需要它：配器层面的音量已经调到底了 —— 总线是按 RMS 归一化的，
    把钢琴低音降 30%，归一化又把它拉回来，测出来 110–600 Hz 仍是 49.7%。
    这不是配器问题，是**频谱问题**：这首的基频与低次谐波全挤在 600 Hz 以下，
    而 A 计权下这一段的能量占比到了 49.7%，参考曲目是 13%。所以直接在频域
    做一次均衡，比继续改配器有效得多。
    """
    n = len(st)
    F = np.fft.rfft(st, axis=0)
    f = np.fft.rfftfreq(n, 1.0 / SR)[:, None]
    octs = np.log2(np.maximum(f, 1.0) / fc) / width_oct
    H = 1.0 + (gain - 1.0) * np.exp(-octs ** 2)
    return np.fft.irfft(F * H, n, axis=0).astype(np.float32)


def _shelf(st, fc, gain):
    """高频搁架，gain 是**倍率**（1.26 = +2 dB）。"""
    n = len(st)
    F = np.fft.rfft(st, axis=0)
    f = np.fft.rfftfreq(n, 1.0 / SR)[:, None]
    s = np.clip(np.log2(np.maximum(f, 1.0) / fc) / 2.0, 0, 1)
    return np.fft.irfft(F * (1.0 + (gain - 1.0) * s), n, axis=0).astype(np.float32)


# ------------------------------------------------------------------ 编曲
def build():
    n = int(DUR * SR)
    # 五条总线：钢琴 / 笛 / 胡 / 打 / 环境。分开是为了能独立调平衡。
    bus = {k: (np.zeros(n, np.float32), np.zeros(n, np.float32))
           for k in ('pno', 'dizi', 'erhu', 'perc', 'amb')}

    def add(name, sig, t, pan=0.0, gain=1.0):
        L, R = bus[name]
        i0 = int(t * SR)
        if i0 >= n or i0 + len(sig) <= 0:
            return
        s = sig * gain
        m = min(len(s), n - i0)
        th = (pan + 1) * np.pi / 4
        L[i0:i0 + m] += s[:m] * np.cos(th)
        R[i0:i0 + m] += s[:m] * np.sin(th)

    # ---- 钢琴低音：全曲一条 A，靠反复轻击延音续住
    print('  钢琴低音……')
    add('amb', V.piano_pedal_low([hz(33), hz(45)], DUR + 2.0, amp=0.20, step=3.75),
        0.0, pan=0.0)

    for c in range(N_CYCLE):
        t0 = c * CYCLE_SEC
        gcyc = CYCLE_GAIN[c]
        dens = DENSITY[c]
        mel = MEL.get(ARRANGE[c])
        erhu_part = ERHU.get(ARRANGE[c]) if dens >= 3 else None
        chords = CHORDS_PEAK if c == 5 else CHORDS
        print(f'  第 {c + 1:2d} 轮  t={t0:3.0f}s  厚度={dens}  '
              f'旋律={ARRANGE[c]}  二胡={"有" if erhu_part else "无"}  力度={gcyc:.2f}')

        def cadd(name, sig, t, pan=0.0, gain=1.0, _g=gcyc):
            add(name, sig, t, pan=pan, gain=gain * _g)

        for k, ch in enumerate(chords):
            ct = t0 + k * CHORD_SEC

            # ---- 钢琴：**留白**是这首曲子的核心，不是加花。
            #
            # 第一版每拍一个分解音，频谱图上就是一排竖条纹 —— 那正是"折神"的
            # 忙碌感，与"悠扬/悠远"相反。哀歌需要的不是更多音，是音与音之间的空。
            #
            # 所以每个和弦（7.5 秒）只放 2–3 个音：根音在第 1 拍，一个中音在第
            # 5 拍，最厚的两轮再加一个第 7 拍的装饰。其余时间交给延音和混响。
            if dens >= 1:
                cadd('pno', V.piano(hz(ch['bass']), 6.0, amp=0.26, velocity=0.55,
                                   release=2.2), ct, pan=-0.14)
                v = ch['voices']
                # 中音：第 5 拍（和弦的后半），换一个和弦音色，像"应"了一声
                cadd('pno', V.piano(hz(v[1] if k % 2 == 0 else v[0]), 5.0,
                                   amp=0.20, velocity=0.38, release=1.8),
                    ct + 4 * BEAT, pan=0.22)
                if dens >= 3:
                    # 最厚的时候才加第三音，且落在弱拍上，像是"忍不住"多按一下
                    cadd('pno', V.piano(hz(v[2] + 12), 3.6, amp=0.115, velocity=0.30,
                                       release=1.2),
                        ct + 6 * BEAT, pan=-0.24)

        # ---- 笛子：主旋律
        # 有旋律就唱。原来的 `dens >= 2` 把第一句压到了第 60 秒，
        # 于是前 60 秒没有旋律 —— 那正是"不悠扬"的原因。
        if mel:
            for (b, m, d) in mel:
                dur = max(d * BEAT * 1.10, 0.7)
                cadd('dizi', V.dizi(hz(m), dur, amp=0.185, membrane=0.13, breath=0.05),
                    t0 + b * BEAT, pan=0.10)
                # 钢琴在高八度轻点同一个音：弦乐与笛子的"合奏感"
                if dens >= 3:
                    cadd('pno', V.piano(hz(m + 12), min(dur, 2.5), amp=0.075,
                                       velocity=0.30, release=0.6),
                        t0 + b * BEAT + 0.01, pan=0.22)

        # ---- 二胡：对位
        if erhu_part:
            for (b, m, d) in erhu_part:
                dur = max(d * BEAT * 1.25, 0.9)
                cadd('erhu', V.erhu(hz(m), dur, amp=0.165, glide=0.07),
                    t0 + b * BEAT, pan=-0.16)

        # 低鼓：**不用**。
        # 试过在最厚的两轮加极轻的低鼓，频谱上立刻变成"史诗"的脉冲感 ——
        # 而这首要的是"哀而不壮"。心跳般的低频交给钢琴低音的反复轻击就够了。

        # ---- 钟：每轮开头一枚，极轻
        if BELL[c]:
            root = chords[0]['bass'] + 36
            cadd('perc', V.bell(hz(root), 7.0, amp=0.085, tau=2.8), t0 + 0.06, pan=0.26)

    # ---- 收尾钟
    # 必须乘上第 10 轮的周期音量（0.58）。第一版这里直接调 add()，绕过了 cadd()
    # 的 CYCLE_GAIN，结果这枚钟是全曲第 6 响的时刻 —— 比美洲那一章（−90%，
    # RMS 0.184）还响（0.171），在片尾"炸"了一下，把前面所有的收束都冲掉了。
    # 钟本身也降一档：它该是远处的一声，不是近处的敲击。
    add('perc', V.bell(hz(45), 10.0, amp=0.026, tau=3.6),
        DUR - 13.0, pan=0.0, gain=CYCLE_GAIN[-1])

    # ---- 平衡
    def rms(a):
        return float(np.sqrt((a ** 2).mean())) or 1e-9

    gains = {}
    ref = rms(bus['pno'][0])
    for k, target in (('pno', 1.00), ('dizi', 0.88), ('erhu', 0.66),
                      ('perc', 0.30), ('amb', 0.22)):
        # 按 RMS 比值把每条总线归到"相对钢琴的目标比例"
        g = target / max(rms(bus[k][0]) / ref, 1e-9)
        gains[k] = float(np.clip(g, 0.05, 8.0))
        print(f'  {k:5s} rms={rms(bus[k][0]):.4f}  gain={gains[k]:.2f}  '
              f'→ {rms(bus[k][0]) * gains[k]:.4f}')

    L = np.zeros(n, np.float32)
    R = np.zeros(n, np.float32)
    send = np.zeros(n, np.float32)
    for k in ('pno', 'dizi', 'erhu', 'perc', 'amb'):
        L += bus[k][0] * gains[k]
        R += bus[k][1] * gains[k]
        send += (bus[k][0] + bus[k][1]) * 0.5 * gains[k]

    print('  混响……')
    # 湿声从 0.86 降到 0.42、IR 从 5.6s 收到 3.2s。
    #
    # 为什么：0.86 意味着混响几乎和干声一样响，而这条 IR 有 5.6 秒 ——
    # 每个音符后面都拖着一条 4-5 秒的噪声状尾巴（实测尾巴平坦度 0.043、
    # 质心 569 Hz）。单看数据它是"合格的厅堂"，但连起来听就是一层持续的"沙"。
    # 真实录音的干湿比通常在 70/30 左右；这里取 0.42，让混响回到"空间"的位置。
    ir_l = make_ir(length=3.2, seed=7)
    ir_r = make_ir(length=3.5, seed=31)
    L += convolve_ola(send, ir_l) * 0.42
    R += convolve_ola(send, ir_r) * 0.42

    print('  母带……')
    st = np.stack([L, R], axis=1).astype(np.float32)
    st -= st.mean(axis=0, keepdims=True)
    st = _highpass(st, 38.0)          # 去掉听不见却吃掉余量的次低频
    # 三段均衡，目标是把 A 计权下的频谱拉向"不闷但也不亮"：
    #   低音区（250 Hz）压掉 4.4 dB —— 它占了 49.7%，把整首压成了一团
    #   中高区（1.8 kHz）抬 2.5 dB —— 旋律的"实体"在这里
    #   高音区（3.5 kHz）抬 4.8 dB —— 笛膜降噪之后，这里需要靠乐音补
    st = _bell(st, 250.0, 0.55, 1.1)
    st = _bell(st, 1800.0, 1.33, 1.0)
    st = _bell(st, 3500.0, 2.10, 0.9)
    st = _bell(st, 5600.0, 2.60, 0.85)
    st = _shelf(st, 7000.0, 1.45)     # 空气感

    fi = int(2.8 * SR)
    st[:fi] *= np.linspace(0, 1, fi)[:, None] ** 1.4
    fo = int(9.0 * SR)
    st[-fo:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo)))[:, None]

    peak = float(np.abs(st).max()) or 1.0
    st = np.tanh(st / peak * 1.35) * 0.87
    # 留 -2.5 dBFS 余量而不是 -1.5：AAC 编码在瞬态上会过冲，
    # 上一版归一化到 -1.5 dB，解码回来实测有 15 个样本冲到 1.043（已经削平）。
    st = st / max(float(np.abs(st).max()), 1e-9) * 10 ** (-2.5 / 20)
    return st


def write_beats(out_path, onset_strength=None):
    """按**乐谱网格**写出 beats json，不用检测。

    为什么不用 music.py 去猜：这首是严格网格作曲（64 BPM，每拍 0.9375 s），
    但音乐本身很"空"—— 一个和弦只有两三个音，起音稀疏，检测器会漂（实测
    最大残差 364 ms，最后两个拍点偏了 198 ms）。而排期器要求边界精确落在拍上，
    所以这里直接给出真实网格。

    格式与 music.analyze() 的输出一致，排期器不需要区分来源。
    """
    n_beats = int(DUR / BEAT)
    beats = [round(i * BEAT, 6) for i in range(n_beats + 1)]
    # 强度：用"这一拍附近有没有音"做一个近似的强弱，供 accent 逻辑使用
    if onset_strength is None:
        strength = [0.55 + 0.45 * (1.0 if i % 4 == 0 else 0.0) for i in range(n_beats + 1)]
    else:
        strength = onset_strength
    payload = dict(
        path=out_path, duration=DUR, bpm=BPM,
        beats=beats, strength=list(map(float, strength)),
        accent_threshold=0.9,
        energy=[1.0] * int(DUR),
        peak_db=-2.5, rms=0.12, grid='score',
    )
    p = out_path + '.beats.json'
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False)
    print('wrote', p, f'{len(beats)} beats @ {BPM:.0f} BPM')


def write_wav(st, path):
    pcm = (np.clip(st, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument('--out', default=os.path.join(here, '../my-songs/无碑.m4a'))
    ap.add_argument('--wav', default=None)
    args = ap.parse_args()

    print(f'合成 {DUR:.0f}s @ {BPM:.0f} BPM（{int(DUR / BEAT)} 拍）')
    st = build()
    wav = args.wav or (os.path.splitext(args.out)[0] + '.wav')
    write_wav(st, wav)
    print('wrote', wav, f'{os.path.getsize(wav) / 1e6:.1f} MB')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-c:a', 'aac',
                    '-b:a', '192k', args.out], check=True)
    print('wrote', args.out, f'{os.path.getsize(args.out) / 1e6:.1f} MB')

    # 拍点用乐谱网格写，不用检测（见 write_beats 的说明）
    write_beats(args.out)


if __name__ == '__main__':
    main()
