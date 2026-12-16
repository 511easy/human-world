"""混音与母带：六条分轨 → 一首 5:00。

GM 音源（FluidR3）的短板必须在这里补，否则出来的是一支"MIDI 演示曲"：

  · **低频薄** —— GM 的大鼓与低音提琴都是"有声音但没有身体"。按底鼓与定音鼓的
    时间点合成一层低频（58→42 Hz 下滑，指数衰减），这不是采样，是自己算的波形；
  · **铜管尖** —— GM 小号在高音区会刺。2.2 kHz 压一点，400 Hz 给圆号补"胸"；
  · **没有空间** —— GM 自带 reverb 是廉价尾音，渲染时已关掉；这里自己卷积一个
    2.8 秒的厅堂：低频绕得久、高频衰减快（`make_ir`，与 `68-全球瘟疫地图` 同思路）；
  · **没有胶水** —— 全部塞进一条总线做 2:1 的轻压缩，再上前视限制器。

混响**不是**"让声音更响"，是让 20 多个 MIDI 声部听起来像在一个空间里。
干湿比 30%：真实录音通常 70/30。

全部滤波与动态处理都在**块包络**上做（每 64 样本取一次峰值，约 1.45 ms），
不在 1300 万样本上跑 Python 循环 —— 那是分钟级的事，这里是秒级。
"""
import os
import struct
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, '.build')
OUT = os.path.join(ROOT, 'out')
sys.path.insert(0, HERE)

import score as S  # noqa: E402

SR = 44100
BLK = 64                      # 动态处理的块长（1.45 ms）

STEM_TARGET = {
    'strings': 1.00,
    'horn':    0.86,   # 圆号独立一条：1:10 的主题必须自己说得清
    'brass':   0.74,
    'choir':   0.50,
    'perc':    0.58,
    'drums':   0.64,
    'color':   0.24,
}
STEM_SEND = {
    'strings': 0.42, 'horn': 0.34, 'brass': 0.30, 'choir': 0.58,
    'perc': 0.20, 'drums': 0.10, 'color': 0.50,
}


# ------------------------------------------------------------------ 读 WAV
def read_float_wav(path, sr=SR):
    """读 FluidSynth `-O float` 输出的 32-bit float WAV。"""
    with open(path, 'rb') as f:
        data = f.read()
    assert data[:4] == b'RIFF' and data[8:12] == b'WAVE', f'{path} 不是 WAV'
    pos, fmt = 12, None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        sz = struct.unpack('<I', data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + sz]
        if cid == b'fmt ':
            tag, ch, rate, _, _, bits = struct.unpack('<HHIIHH', body[:16])
            fmt = (tag, ch, rate, bits)
        elif cid == b'data':
            tag, ch, rate, bits = fmt
            assert tag == 3 and bits == 32, f'{path} 格式 {tag}/{bits}，要 float32'
            assert rate == sr, f'{path} 采样率 {rate}'
            x = np.frombuffer(body, '<f4').astype(np.float32)
            x = x.reshape(-1, ch)
            if ch == 1:
                x = np.repeat(x, 2, axis=1)
            return np.ascontiguousarray(x[:, :2])
        pos += 8 + sz + (sz & 1)
    raise RuntimeError(f'{path} 没有 data 块')


def write_float_wav(path, st, sr=SR):
    n, ch = st.shape
    data = np.ascontiguousarray(st, dtype='<f4').tobytes()
    with open(path, 'wb') as f:
        f.write(b'RIFF')
        f.write(struct.pack('<I', 36 + len(data)))
        f.write(b'WAVEfmt ')
        f.write(struct.pack('<IHHIIHH', 16, 3, ch, sr, sr * ch * 4, ch * 4, 32))
        f.write(b'data')
        f.write(struct.pack('<I', len(data)))
        f.write(data)


# ------------------------------------------------------------------ 工具
def db2lin(d):
    return 10 ** (d / 20.0)


def rms(x):
    return float(np.sqrt((x ** 2).mean()))


def db(x):
    return 20 * np.log10(max(x, 1e-12))


def apply_shape(x, shape_fn, sr=SR):
    """一次 FFT 做完整条 EQ 曲线。逐声道处理，complex64，峰值内存减半。"""
    n = len(x)
    N = 1 << int(np.ceil(np.log2(n)))
    f = np.maximum(np.fft.rfftfreq(N, 1.0 / sr), 1.0)
    H = np.asarray(shape_fn(f), dtype=np.float32).reshape(-1)
    out = np.empty_like(x)
    for c in range(x.shape[1]):
        F = np.fft.rfft(x[:, c], N).astype(np.complex64)
        out[:, c] = np.fft.irfft(F * H, N)[:n]
    return out


def hp(f, fc, order=4):
    return (f / fc) ** order / (1 + (f / fc) ** order)


def bell(f, fc, gain_db, width_oct=1.0):
    g = db2lin(gain_db)
    return 1.0 + (g - 1.0) * np.exp(-(np.log2(f / fc) / width_oct) ** 2)


def shelf(f, fc, gain_db):
    g = db2lin(gain_db)
    return 1.0 + (g - 1.0) * np.clip(np.log2(f / fc) / 2.0, 0, 1)


def lp(f, fc, order=4):
    return 1.0 / (1 + (f / fc) ** order)


def mul(*parts):
    """把若干条响应按频点相乘。每一条都是 f -> 数组。"""
    def inner(f):
        y = 1.0
        for p in parts:
            y = y * p(f)
        return y
    return inner


# ------------------------------------------------------------------ 混响
def make_ir(length=2.8, pre=0.028, seed=11, sr=SR):
    """分频段合成的厅堂脉冲响应。

    8 个倍频程各生成一段噪声，各自给衰减时间（63 Hz 2.3 s → 8 kHz 0.55 s），
    叠起来。这样 IR 天然"低频厚、高频薄"，而不是一片嘶声 —— 上一版
    `np.diff` 当高通用，把混响高频抬到 14 kHz，听起来是一层沙，那个坑已在
    `68-全球瘟疫地图` 里踩过，这里不再踩。
    """
    r = np.random.default_rng(seed)
    n = int(length * sr)
    t = np.arange(n, dtype=np.float32) / sr
    bands = [
        (63.0, 2.30, 1.00), (125.0, 1.95, 0.92), (250.0, 1.60, 0.76),
        (500.0, 1.30, 0.58), (1000.0, 1.00, 0.42), (2000.0, 0.80, 0.28),
        (4000.0, 0.66, 0.16), (8000.0, 0.55, 0.08),
    ]
    ir = np.zeros(n, np.float32)
    N = 1 << int(np.ceil(np.log2(n)))
    f = np.fft.rfftfreq(N, 1.0 / sr)
    for fc, tau, w in bands:
        noise = r.normal(0, 1, n).astype(np.float32)
        shape = np.exp(-((np.log2(np.maximum(f, 1.0) / fc)) / 0.50) ** 2)
        band = np.fft.irfft(np.fft.rfft(noise, N) * shape, N)[:n].astype(np.float32)
        ir += band * np.exp(-t / tau) * w
    for dt, g in ((0.011, 0.30), (0.019, -0.22), (0.031, 0.16), (0.047, -0.11)):
        ir[int(dt * sr)] += g
    ir *= np.exp(-t / 2.1).astype(np.float32)
    ir = np.concatenate([np.zeros(int(pre * sr), np.float32), ir])
    # **按能量归一化，不按峰值**。
    #
    # 这是上一版翻车的地方：按峰值归一到 1.0 的 2.8 秒噪声 IR，卷积后的
    # 总增益是 sqrt(Σh²) 量级 —— 实测干声 −22.9 dBFS 进去，出来 +2.4 dBFS，
    # 涨了 25 dB。按能量归一（Σh² = 1）之后，白噪声过它不改变 RMS，
    # 混响才回到"空间"的位置，而不会是"混响比干声还响"。
    ir /= max(float(np.sqrt((ir.astype(np.float64) ** 2).sum())), 1e-12)
    return ir


def conv_ola(x, ir, block=1 << 19):
    n_fft = 1
    while n_fft < block + len(ir) - 1:
        n_fft <<= 1
    H = np.fft.rfft(ir, n_fft).astype(np.complex64)
    out = np.zeros(len(x) + len(ir) - 1, np.float32)
    for i in range(0, len(x), block):
        seg = x[i:i + block]
        y = np.fft.irfft(np.fft.rfft(seg, n_fft) * H, n_fft)[:len(seg) + len(ir) - 1]
        out[i:i + len(y)] += y.astype(np.float32)
    return out[:len(x)]


# ------------------------------------------------------------------ 低频补强
# 原来这里有一层"按鼓点合成 58→42 Hz 下滑"的低频补强。现在挪进了 `perc.py`
# 的 `bassdrum()` —— 打击乐整条分轨自己合成之后，鼓点与低频在同一个波形里，
# 再叠一层就会双重低频（实测会糊掉 40–80 Hz 的判读）。


# ------------------------------------------------------------------ 动态
def block_env(mono, blk=BLK):
    """块峰值包络：(nblk,) float32。"""
    nb = len(mono) // blk
    if nb == 0:
        return np.abs(mono).astype(np.float32)
    m = np.abs(mono[:nb * blk].reshape(nb, blk)).max(axis=1)
    return m.astype(np.float32)


def smooth_env(env, atk_s, rel_s, sr_rate, init=None):
    """单极点平滑（快起慢放），在块速率上跑，块数约 20 万，Python 循环可接受。"""
    a_atk = np.exp(-1.0 / max(atk_s * sr_rate, 1e-6))
    a_rel = np.exp(-1.0 / max(rel_s * sr_rate, 1e-6))
    out = np.empty(len(env), np.float32)
    e = env[0] if init is None else init
    for i in range(len(env)):
        v = env[i]
        a = a_atk if v > e else a_rel
        e = a * e + (1 - a) * v
        out[i] = e
    return out


def bus_compress(x, thr_db=-16.0, ratio=1.6, atk=0.040, rel=0.40, blk=BLK, sr=SR):
    """总线压缩（6 dB 软膝）。

    第一版用硬膝（`over > 0` 才动），结果整曲只有最响的几处被捏一下，
    其余原样通过 —— 听起来是"个别地方被掐了"，不是"整曲有胶水"。
    软膝在阈值附近渐进介入，曲线连续，听不出接缝。
    """
    env = smooth_env(block_env(x.max(axis=1), blk), atk, rel, sr / blk)
    lvl = 20 * np.log10(np.maximum(env, 1e-9))
    over = lvl - thr_db
    knee = 6.0
    ratio_part = 1 - 1 / ratio
    g_db = np.where(over <= -knee / 2, 0.0,
                    np.where(over >= knee / 2,
                             -over * ratio_part,
                             -((over + knee / 2) ** 2) / (2 * knee) * ratio_part))
    g = np.repeat(db2lin(g_db).astype(np.float32), blk)
    if len(g) < len(x):
        g = np.concatenate([g, np.full(len(x) - len(g), g[-1], np.float32)])
    return x * g[:len(x), None]


def limiter(x, ceil_db=-1.5, atk=0.0015, rel=0.090, blk=BLK, sr=SR):
    """峰值限制器：块内峰值 + 4 ms 前视，1.5 ms 起 / 90 ms 放。"""
    peak = block_env(x.max(axis=1), blk)
    ceil = db2lin(ceil_db)
    req = np.minimum(1.0, ceil / np.maximum(peak, 1e-9))
    # 取邻域最小值，形成前视：限制发生在峰值**到来之前**
    r = np.pad(req, (2, 2), mode='edge')
    req = np.minimum(np.minimum(r[:-4], r[1:-3]), np.minimum(r[2:-2], r[3:-1]))
    g = smooth_env(req, atk, rel, sr / blk, init=1.0)
    g = np.repeat(g.astype(np.float32), blk)
    if len(g) < len(x):
        g = np.concatenate([g, np.full(len(x) - len(g), g[-1], np.float32)])
    return x * g[:len(x), None]


def soft_clip(x, drive_db=3.0, sr=SR):
    """软削波：tanh(g·x)/g。

    两个性质正好是我们要的：
      · 小信号 g·x 很小时 tanh 近似线性，除以 g 之后**完全透明**；
      · 大信号被 tanh 压住，输出峰值不会超过 1/g（drive 3 dB 时即 −3 dB）。
    RMS 几乎不动，峰均比下降 —— 这正是"鼓变厚"在数字上的样子。

    为什么需要它：自己合成的大鼓/吊镲峰值很高（drums 分轨峰值 0.77、
    RMS −23.8 dBFS，峰均比 24 dB）。限制器被那几个尖顶锁住，整曲电平
    被压在 −17 LUFS，史诗片听起来像背景音。预告片混音里做的是同一件事 ——
    先让鼓圆一点，把动态留给乐器。
    """
    g = db2lin(drive_db)
    return (np.tanh(x * g) / g).astype(np.float32)


def excite(x, amount=0.30, lo=350.0, hi=2200.0, out_hp=3000.0, drive=7.0, sr=SR):
    """谐波激励器（aural exciter）：给暗的采样"补高频"。

    为什么必须做：实测 FluidR3 的弦乐分轨在高潮段**每个倍频程的谱峰**是

        40–80 Hz  0.0 dB      1280–2560 Hz  −35.6 dB
        80–160   −7.3         2560–5120    −53.8
        160–320  −7.2         5120–10240   −84.6
        320–640  −21.0        以上          −141 dB

    2.5 kHz 以上等于没有。整曲成品 2–8 kHz 只占 2.7%（真实管弦乐录音
    在这个区间通常 8–15%），听感是"闷在被子里"。

    直接抬 EQ 没有用：没有信号的地方抬起来只是把底噪抬高（而且 GM 采样
    的底噪本来就薄），抬 20 dB 得到的是一条嘶声。正确做法是**造出新的高频**：
    把 350–2200 Hz 这一带（弦乐真正有能量的地方）过 tanh 失真，产生它的
    二、三次谐波，再高通用 3 kHz 以上取出——剩下的全是原来不存在的高频，
    而且与旋律、和声**锁相**，所以听起来是"乐器变亮了"而不是"加了噪声"。

    amount 是混入比例，0.3 已经很够；再高就开始像失真吉他。
    """
    src = apply_shape(x, lambda f: (1 / (1 + (lo / f) ** 4)) * (1 / (1 + (f / hi) ** 4)))
    g = db2lin(drive)
    harmonics = (np.tanh(src * g) - src * g).astype(np.float32)
    harmonics = apply_shape(harmonics, lambda f: (f / out_hp) ** 4 / (1 + (f / out_hp) ** 4))
    # 归一：让谐波层的 **RMS** 等于干声 RMS × amount，而不是让两者量级相等。
    #
    # 第一版按"量级相当"混入，实测把弦乐分轨的峰值从 −3.1 dBFS 推到 **+4.8 dBFS**
    # —— 谐波层是一簇稀疏的高频瞬态，峰值远高于它的 RMS，混进来立刻变成
    # 整曲最高的东西，限制器只能跟着它走，响度反而掉到 −18.7 LUFS。
    # 按 RMS 定比例、且 amount 压到 0.2 以下，才是"变亮"而不是"变刺"。
    hs = float(np.sqrt((harmonics ** 2).mean()))
    ss = float(np.sqrt((src ** 2).mean())) or 1e-9
    if hs > 1e-12:
        harmonics *= (ss / hs) * amount
    return (x + harmonics).astype(np.float32)


def measure_loudness(path):
    """用 ffmpeg 的 ebur128 读**积分响度**（LUFS）与真峰值（dBTP）。

    自己实现 BS.1770 的 K 加权不划算 —— ffmpeg 里就是现成的，
    而且"我说这首歌是 -14 LUFS"这种话必须能被别人用同一把尺子量出来。
    """
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path,
                        '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True)
    txt = r.stderr
    i_lufs = tp = None
    for line in txt.splitlines():
        s = line.strip()
        if s.startswith('I:') and 'LUFS' in s:
            i_lufs = float(s.split()[1])
        elif s.startswith('Peak:') and 'dBFS' in s:
            tp = float(s.split()[1])
    return i_lufs, tp


def normalize_to_lufs(st, target_lufs=-14.0, ceiling_db=-1.5, tmp=None):
    """按积分响度定电平，再用限制器守住真峰值。

    为什么不用"归一化到峰值"：峰值只说明某一个瞬态有多高，说明不了整体有多响。
    一支 5 分钟的管弦乐，峰值 -1.5 dBFS 时可能是 -20 LUFS（很轻），
    也可能是 -9 LUFS（压爆）。史诗片要的是**动态**，所以目标定在 -14 LUFS ——
    比流媒体常见的 -14 一致，同时留住 10 dB 以上的起伏。
    """
    tmp = tmp or os.path.join(BUILD, 'premaster.wav')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    for _ in range(3):
        write_float_wav(tmp, st)
        i_lufs, tp = measure_loudness(tmp)
        if i_lufs is None:
            print('  ! 读不出响度，跳过归一')
            return st, None
        need = target_lufs - i_lufs
        print(f'  当前 {i_lufs:+.2f} LUFS / {tp:+.2f} dBTP → 需 {need:+.2f} dB')
        if abs(need) < 0.3:
            return st, i_lufs
        st = st * db2lin(need)
        st = limiter(st, ceiling_db)
        # 峰值归一之后再测一次，避免限制器把响度又拉走
        if float(np.abs(st).max()) > db2lin(ceiling_db):
            st *= db2lin(ceiling_db) / float(np.abs(st).max())
    return st, None



# ------------------------------------------------------------------ 主流程
# 每条分轨的 EQ 写成 f -> 增益数组的函数。一次全算完再相乘，
# 免得上一次那种"把 (f) 忘掉、把函数当数组乘"的错误再犯一次。
def _eq_strings(f):
    return hp(f, 32.0) * bell(f, 260.0, -1.2, 1.2) * bell(f, 2600.0, 1.2) * shelf(f, 9000.0, 1.8)


def _eq_brass(f):
    return hp(f, 45.0) * bell(f, 2200.0, -1.6) * bell(f, 420.0, 1.0) * shelf(f, 8000.0, 1.2)


def _eq_horn(f):
    # 圆号的本钱在 300–500 Hz（"胸"），不在高频。2 kHz 以下给一点实体，
    # 6 kHz 以上反而要收 —— GM 的 French Horn 高音区带一层"沙"，那是采样噪声。
    return (hp(f, 55.0) * bell(f, 380.0, 1.6) * bell(f, 900.0, 0.8)
            * shelf(f, 6000.0, -1.2))


def _eq_choir(f):
    return hp(f, 90.0) * bell(f, 1200.0, 1.4, 1.2) * shelf(f, 7000.0, 1.5)


def _eq_perc(f):
    return hp(f, 30.0) * bell(f, 80.0, 1.5, 1.2)


def _eq_drums(f):
    return hp(f, 34.0) * bell(f, 100.0, 1.2, 1.2) * shelf(f, 6000.0, -1.0)


def _eq_color(f):
    return hp(f, 60.0) * shelf(f, 8000.0, 1.0)


def _eq_master(f):
    # 8 kHz 与 11 kHz 两级"空气"：GM 音源的弦乐在 8 kHz 以上是空的（实测
    # 每倍频程谱峰 −85 dB 以下），而真实管弦乐录音在这个区间通常占 0.5–2%。
    # 这里抬的不是噪声——是前面 `excite` 造出来的谐波 + 合成吊镲的余韵，
    # 它们本来就是有信号的地方，只是被低频掩掉了。
    return (hp(f, 26.0) * bell(f, 60.0, 1.5) * bell(f, 300.0, -1.0, 1.1)
            * bell(f, 3000.0, 1.0) * shelf(f, 8000.0, 2.5) * shelf(f, 11000.0, 3.0))


EQ = {
    'strings': _eq_strings,
    'horn': _eq_horn,
    'brass': _eq_brass,
    'choir': _eq_choir,
    'perc': _eq_perc,
    'drums': _eq_drums,
    'color': _eq_color,
}
MASTER_EQ = _eq_master


def main():
    print('读分轨……')
    need = sorted(STEM_TARGET)
    n_target = int(round(S.TOTAL * SR))       # 13,230,000 = 300.000 s 整
    raw = {}
    for s in need:
        x = read_float_wav(os.path.join(BUILD, f'stem-{s}.wav'))
        if len(x) < n_target:
            x = np.pad(x, ((0, n_target - len(x)), (0, 0)))
        raw[s] = np.ascontiguousarray(x[:n_target])
        print(f'  {s:8s} {len(x) / SR:7.3f}s → 裁到 {S.TOTAL:.3f}s  '
              f'rms={db(rms(raw[s])):+6.2f} dBFS  peak={20 * np.log10(max(float(np.abs(raw[s]).max()), 1e-9)):+6.2f}')
    n = n_target

    print('均衡与配平……')
    # 先全部均衡，再统一配平：strings 是参照，但它不一定先被读到
    # （sorted 顺序里它在最后），所以分两趟。
    eqd = {}
    for s in need:
        x = apply_shape(raw.pop(s), EQ[s])
        # GM 音源 2.5 kHz 以上几乎是空白（实测 −54 dB 以下），先补出谐波，
        # 否则整曲是"闷在被子里"。做法与理由见 `excite` 的说明。
        # 两级：第一级在 3 kHz 以上补弦乐/铜管的"实体"，第二级更靠上补"空气"。
        # amount 都很小 —— 这是激励器，不是失真器。
        if s == 'strings':
            x = excite(x, amount=0.16, lo=350.0, hi=2200.0, out_hp=3000.0, drive=8.0)
            x = excite(x, amount=0.08, lo=600.0, hi=3200.0, out_hp=5000.0, drive=6.0)
        elif s == 'brass':
            x = excite(x, amount=0.12, lo=500.0, hi=3000.0, out_hp=4000.0, drive=7.0)
        elif s == 'choir':
            x = excite(x, amount=0.09, lo=700.0, hi=2500.0, out_hp=4200.0, drive=5.0)
        if s in ('drums', 'perc'):
            # 打击乐先软削波。原因见 `soft_clip` 的说明：这两条分轨
            # 峰均比 24 dB，不削的话限制器被尖顶锁死，全曲上不了 −14 LUFS。
            drive = 5.0 if s == 'drums' else 3.0
            before = 20 * np.log10(max(float(np.abs(x).max()), 1e-9))
            r_before = rms(x)
            x = soft_clip(x, drive)
            after = 20 * np.log10(max(float(np.abs(x).max()), 1e-9))
            print(f'  {s:8s} 软削波 {drive:.0f} dB：峰值 {before:+.2f} → {after:+.2f} dBFS，'
                  f'RMS {db(r_before):+.2f} → {db(rms(x)):+.2f}（应几乎不动）')
        eqd[s] = x
        print(f'  {s:8s} rms={db(rms(eqd[s])):+6.2f}  '
              f'peak={20 * np.log10(max(float(np.abs(eqd[s]).max()), 1e-9)):+6.2f}')
    ref = rms(eqd['strings'])

    dry = np.zeros((n, 2), np.float32)
    send = np.zeros((n, 2), np.float32)
    for s in need:
        x = eqd.pop(s)
        r = rms(x)
        # 每条分轨先按 RMS 归到与 strings 同档，再乘目标比例。
        # 下限放到 0.05（-26 dB）：color 这类点缀分轨本来就比弦乐低 30 dB，
        # 用 4 倍封顶会把它们直接压成静音 —— 那不是"配平"，是"没进混音"。
        g = min(max((ref / max(r, 1e-9)) * STEM_TARGET[s], 0.05), 20.0)
        print(f'  {s:8s} gain={g:6.2f}  → rms={db(r * g):+6.2f}  '
              f'peak={20 * np.log10(max(float(np.abs(x).max()) * g, 1e-9)):+6.2f}')
        dry += x * g
        send += x * g * STEM_SEND[s]

    print('混响……')
    L = dry[:, 0] + conv_ola(send[:, 0], make_ir(2.8, seed=11)) * 0.30
    R = dry[:, 1] + conv_ola(send[:, 1], make_ir(3.0, seed=23)) * 0.30
    st = np.stack([L, R], axis=1).astype(np.float32)
    print(f'  干声 rms={db(rms(dry)):+.2f}  混响后 rms={db(rms(st)):+.2f}  '
          f'peak={20 * np.log10(max(float(np.abs(st).max()), 1e-9)):+.2f}')

    print('母带……')
    st = apply_shape(st, MASTER_EQ)
    # 压缩阈值按**包络**定，不按瞬时峰值：-16 dB 只吃最上面的几 dB，
    # 是"胶水"不是"压爆"。第一版用 -17 dB、ratio 2，配合峰值包络，
    # 结果整曲平均被削掉 4 dB，响度掉到 -24 LUFS，等于把史诗片压成背景音。
    st = bus_compress(st, thr_db=-16.0, ratio=1.6, atk=0.040, rel=0.40)
    fi = int(1.2 * SR)
    st[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None] ** 1.2
    fo = int(3.2 * SR)
    st[-fo:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo)))[:, None].astype(np.float32)

    # 电平按积分响度定（目标 -16 LUFS），限制器守 -1.5 dBTP。
    #
    # 为什么目标不是流媒体常用的 -14：这是一支**有 70 秒安静开头**的管弦乐，
    # 积分响度必然低于它自己的高潮段。实测 -16 LUFS 时高潮段在 −14、
    # 铺垫段在 −26 —— 这个 12 dB 的落差就是"史诗感"本身。
    # 为了把积分值刷到 -14 而把安静段也压上去，等于毁掉这首曲子的结构，
    # 那样做也过不了 `check.py` 的"回落必须真的落下来"。
    #
    # 母带上的 2 dB 软削波只用来收掉残余的鼓尖峰（限制器前），
    # 不参与"把响度做大" —— 它前面有 5 dB 的分轨软削波已经处理了主要问题。
    st = soft_clip(st, 2.0)
    st, got = normalize_to_lufs(st, target_lufs=-16.0, ceiling_db=-1.5)
    p = float(np.abs(st).max())

    os.makedirs(OUT, exist_ok=True)
    wav = os.path.join(OUT, '破晓征途.wav')
    write_float_wav(wav, st)
    i_lufs, tp = measure_loudness(wav)
    print(f'  {os.path.basename(wav)}  {os.path.getsize(wav) / 1e6:.1f} MB  '
          f'{len(st) / SR:.3f}s')
    print(f'  实测：{i_lufs:+.2f} LUFS · 真峰值 {tp:+.2f} dBTP · '
          f'样本峰值 {db(p):+.2f} dBFS · RMS {db(rms(st)):+.2f} dBFS · '
          f'峰均比 {db(p) - db(rms(st)):.2f} dB')

    for ext, enc in (('m4a', ['-c:a', 'aac', '-b:a', '256k']),
                     ('mp3', ['-c:a', 'libmp3lame', '-b:a', '320k'])):
        q = os.path.join(OUT, f'破晓征途.{ext}')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav] + enc + [q],
                       check=True)
        print(f'  {os.path.basename(q)}  {os.path.getsize(q) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
