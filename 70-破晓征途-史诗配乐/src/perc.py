"""打击乐：自己合成，不用 GM 的鼓。

**为什么不用音源里的鼓**（这一条是实测撞出来的，不是偏好）：

    fluidsynth -F ... stem-drums.mid   →  peak 0.000000（全零）
    timidity  -Ow 同一条 MIDI          →  peak 0.709   （正常）

同一台机器、同一个 FluidR3_GM.sf2，单独测试 24–89 号键全静音，
换 TimGM6mb 也一样，换 bank-select 四个模式也一样。结论是这套 FluidSynth
构建的**打击乐通道不可用**；而 TiMidity 渲染的鼓又是"薄而散"的 GM 鼓，
史诗片需要的是能听见身体的那种。

所以打击乐改成自己算 —— 和 `06-隋/video/` 里 `voices.py` 是同一个立场：
乐器的辨识度来自它**特有的缺陷**，把这些缺陷做出来，音色才立得住。

  · **大鼓**   62→38 Hz 的张力下滑 + 皮膜的第二个模态（1.59×）+ 槌击噪声。
               纯正弦扫频听起来是"电子 kick"，必须有皮膜模态才是鼓。
  · **定音鼓** 膜振动是**非谐和**的：1 : 1.504 : 1.744 : 2.0 : 2.24。
               每阶衰减不同，高次先死 —— 这就是"咚"之后那截"嗡"。
  · **吊镲**   金属没有整数倍谐波。用 40 个非谐和正弦（频率比是无理数）
               叠出来，加带通噪声；两段衰减：亮度 0.9 s 死，身体 4 s 走。
  · **镲滚**   同一条，但起音 0.6 s —— 滚奏不是"敲很多下"，是一根渐强的线。

全部返回 float32 单声道，长度 = dur 秒，峰值归一到 amp。
"""
import numpy as np

SR = 44100


def _norm(y, amp):
    p = float(np.abs(y).max())
    return (y / p * amp).astype(np.float32) if p > 1e-9 else y.astype(np.float32)


def _env(n, a, d):
    t = np.arange(n, dtype=np.float32) / SR
    atk = 1.0 - np.exp(-t / max(a, 1e-4))
    return (atk * np.exp(-t / max(d, 1e-4))).astype(np.float32)


# ------------------------------------------------------------------ 大鼓
def bassdrum(amp=0.9, dur=1.2, rng=None):
    """史诗大鼓：张力下滑 + 皮膜模态 + 皮响 + 槌击。

    四个成分缺一不可：
      · 下滑正弦（62→38 Hz）—— 给出"低"和"推"；
      · 1.59× 的模态 —— 皮膜不是理想弦，第二个模态在 1.59 倍附近，
        少了这个就是"正弦鼓"，一听就是电子；
      · **皮响 180–500 Hz** —— 这一层最容易被漏掉，但它是"这是鼓"的判据。
        只有低频的鼓听起来是低音炮；人耳辨认鼓的材质靠的正是这一段；
      · **槌击 1–6 kHz，15 ms** —— 原来这一层是 24 点卷积后的"闷响"，
        等于没有。实测整曲 8 kHz 以上只占 0.09%，就是因为低频把高频全掩掉了。
    """
    rng = rng or np.random.default_rng(1)
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    # 下滑：前 70 ms 掉一半，之后贴着 38 Hz
    f = 38.0 + 24.0 * np.exp(-t / 0.07)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph).astype(np.float32)
    body *= _env(n, 0.004, 0.42)
    # 皮膜模态
    mode = np.sin(2 * np.pi * 1.59 * f * t).astype(np.float32) * _env(n, 0.003, 0.16) * 0.34
    # 皮响：中心 300 Hz 的带通噪声，40 ms。这是"皮革被敲"的声音。
    skin = _band_noise(n, 300.0, 0.9, rng)
    skin *= _env(n, 0.002, 0.045) * 0.50
    # 槌击：中心 3 kHz 的带通噪声，18 ms
    nk = int(0.030 * SR)
    click = np.zeros(n, np.float32)
    c = _band_noise(nk, 3000.0, 1.2, rng)
    click[:nk] = c * np.exp(-np.arange(nk) / (0.006 * SR)) * 0.42
    y = body + mode + skin + click
    return _norm(y, amp)


def _band_noise(n, fc, width_oct=1.0, rng=None):
    """带通噪声，归一化到峰值 1。用来做"皮响""槌击"这类无音高的瞬态。"""
    rng = rng or np.random.default_rng(0)
    noise = rng.normal(0, 1, max(n, 2)).astype(np.float32)
    N = 1 << int(np.ceil(np.log2(max(n, 2))))
    F = np.fft.rfft(noise, N)
    f = np.maximum(np.fft.rfftfreq(N, 1.0 / SR), 1.0)
    shape = np.exp(-((np.log2(f / fc)) / width_oct) ** 2)
    y = np.fft.irfft(F * shape, N)[:n].astype(np.float32)
    p = float(np.abs(y).max())
    return y / p if p > 1e-9 else y



# ------------------------------------------------------------------ 定音鼓
def timpani(f0, amp=0.6, dur=3.0, vel=1.0, rng=None):
    """定音鼓：非谐和膜模态 + 柔槌。

    膜振动的前几个模态（相对基频）：1.000 1.504 1.744 2.000 2.240 2.494
    衰减时间随阶数快速下降 —— 高次 0.35 s 就没了，基频 2.8 s 还在。
    """
    rng = rng or np.random.default_rng(int(f0 * 7) % 2 ** 31)
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    ratios = (1.000, 1.504, 1.744, 2.000, 2.240, 2.494, 2.800)
    taus = (2.60, 1.50, 1.05, 0.85, 0.62, 0.46, 0.34)
    amps = (1.00, 0.52, 0.40, 0.30, 0.20, 0.13, 0.08)
    y = np.zeros(n, np.float32)
    for r, tau, a in zip(ratios, taus, amps):
        y += (a * np.sin(2 * np.pi * f0 * r * t) *
              _env(n, 0.002, tau * (0.55 + 0.45 * vel))).astype(np.float32)
    # 柔槌的“布”噪声：低频噪声，20 ms
    nk = int(0.03 * SR)
    k = rng.normal(0, 1, nk).astype(np.float32)
    k = np.convolve(k, np.ones(60, np.float32) / 60, mode='same')
    thump = np.zeros(n, np.float32)
    thump[:nk] = k * np.exp(-np.arange(nk) / (0.008 * SR)) * 0.35
    y += thump
    return _norm(y, amp)


# ------------------------------------------------------------------ 吊镲
def crash(amp=0.45, dur=4.0, soft=False, rng=None):
    """吊镲：非谐和正弦簇 + 带通噪声，两段衰减。

    金属盘没有整数倍谐波，所以频率比用无理数序列
    （√2 的幂次 × 一个随机抖动），避免"合成铃声"的整数和音。
    soft=True 用于镲滚 / 轻击：起音 0.6 s，噪声成分更多。
    """
    rng = rng or np.random.default_rng(7)
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    y = np.zeros(n, np.float32)
    base = 320.0
    for i in range(40):
        ratio = 2.0 ** ((i * 0.37) + rng.normal(0, 0.012))
        f = base * ratio
        if f > SR * 0.45:
            continue
        a = 0.5 / (1 + i * 0.5)
        y += (a * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28))).astype(np.float32)
    # 噪声层：带通 2.5–11 kHz
    noise = rng.normal(0, 1, n).astype(np.float32)
    N = 1 << int(np.ceil(np.log2(n)))
    F = np.fft.rfft(noise, N)
    fr = np.maximum(np.fft.rfftfreq(N, 1 / SR), 1.0)
    shape = (1 / (1 + (2500.0 / fr) ** 3)) * (1 / (1 + (fr / 11000.0) ** 3))
    noise = np.fft.irfft(F * shape, N)[:n].astype(np.float32)
    noisep = float(np.abs(noise).max()) or 1.0
    noise /= noisep

    atk = 0.6 if soft else 0.0015
    bright = _env(n, atk, 0.55 if soft else 0.85)
    body = _env(n, atk, 3.2 if soft else 2.6)
    y = y * bright * 0.6 + noise * bright * 0.9 + noise * body * 0.35
    if soft:
        # 起音太陡会变成"咔"，镲滚要一条平滑的鼓包
        ramp = np.clip(t / max(atk, 1e-3), 0, 1) ** 1.6
        y *= ramp
    return _norm(y, amp)


# ------------------------------------------------------------------ 通通鼓
def tom(f0, amp=0.5, dur=1.2, rng=None):
    rng = rng or np.random.default_rng(int(f0 * 3) % 2 ** 31)
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = f0 * (0.86 + 0.14 * np.exp(-t / 0.09))
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) * _env(n, 0.003, 0.30)
    y += 0.28 * np.sin(2 * np.pi * 1.58 * f0 * t) * _env(n, 0.003, 0.18)
    nk = int(0.018 * SR)
    k = rng.normal(0, 1, nk).astype(np.float32)
    k = np.convolve(k, np.ones(12, np.float32) / 12, mode='same')
    c = np.zeros(n, np.float32)
    c[:nk] = k * np.exp(-np.arange(nk) / (0.003 * SR)) * 0.4
    return _norm(y + c, amp)


def hz(midi):
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)
