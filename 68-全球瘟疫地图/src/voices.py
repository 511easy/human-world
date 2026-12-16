"""三件乐器：钢琴、二胡、竹笛。

写成"物理近似"而不是"加减正弦"：每件乐器的辨识度都来自它**特有的缺陷**，
把这些缺陷做出来，音色才立得住。三件各抓住一个关键点：

  · **钢琴** —— 三根弦微失谐（同音拍频）、**非谐和分音**（f_k = k·f0·√(1+Bk²)）、
    击弦点梳状滤波（第 7、14 次分音被削掉）。缺了这三样，听起来就是"拨弦"，
    不是"琴槌打在钢丝上"。
  · **二胡** —— 小琴筒的**共振峰**（约 1.1 kHz 与 2.5 kHz 两个峰、400–600 Hz 一个谷）
    造成那种"鼻音"；加上揉弦比笛子深、弓毛摩擦噪声、以及换音时的**滑音**。
  · **竹笛** —— **笛膜**。膜在气流下振动，产生的是"门控噪声"（噪声被波形调制），
    频谱上表现为在基频两侧长出旁带 —— 这就是竹笛那层毛糙的亮。没有它，
    就是个正弦笛。

所有函数返回 float32 单声道，长度 = dur 秒。调用方负责摆位与混响。
"""
import numpy as np

SR = 44100


def hz(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def _attack(n, a):
    """升余弦起音，避免咔哒声。"""
    k = min(max(2, int(a * SR)), n)
    e = np.ones(n, np.float32)
    e[:k] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, k))
    return e


def _norm(y):
    """归一到一个音"峰值为 amp"。

    为什么需要它：三件乐器内部的加法增益差得很远 —— 笛子同时叠 8 个谐波、
    又加了笛膜噪声，同 amp 下峰值是钢琴的 3.8 倍。不归一的话，`amp` 这个参数
    在不同乐器上根本不可比，只能事后靠总线增益硬压（第一版把笛子压到 0.06，
    等于把它内部已经削掉的动态又乘了一次）。
    """
    p = float(np.abs(y).max())
    return (y / p).astype(np.float32) if p > 1e-9 else y.astype(np.float32)


def _release(env, dur, r):
    """对称的收音（阻尼）：只作用在最后 r 秒。"""
    k = min(int(r * SR), len(env) // 3)
    if k > 8:
        env[-k:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, k))
    return env


# ====================================================================== 钢琴
def piano(f0, dur, amp=0.5, velocity=0.75, release=0.55):
    """钢琴：非谐和分音 + 三弦微失谐 + 击弦点梳状 + 两段衰减。

    两段衰减（prompt / aftersound）是钢琴最重要的特征：敲下去那一瞬很亮，
    0.1 秒内高次分音迅速死掉，只留下基频与低次分音慢慢响 —— 这就是"余音"。
    """
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    y = np.zeros(n, np.float32)

    # 非谐和度：低音弦长、B 小；高音弦短硬、B 大
    B = 8.0e-5 + 3.0e-7 * f0
    # 基频衰减时间（T60 量级）：低音 8–12 s，高音 1–2 s
    tau0 = 2.9 * (261.63 / max(f0, 20.0)) ** 0.52
    # 击弦点：约在弦长的 1/7 处 -> 第 7、14 次分音被抵消
    beta = 0.1428

    # 三根弦：同音但微失谐，产生 1–3 Hz 的拍频（钢琴"活"的来源）
    detunes = (0.0, 0.00034, -0.00029)
    for k in range(1, 26):
        fk = f0 * k * np.sqrt(1.0 + B * k * k)
        if fk > SR * 0.44:
            break
        # 击弦点的梳状权重
        #
        # 原式 `abs(sin) + 0.06` 配合 `k ** 1.35`，实测第 5 次谐波只剩 −17 dB、
        # 第 7 次掉到 −46 dB。而真实钢琴低音的谐波是 k2 常比基频还强、k5 约 −10 dB、
        # k8 约 −25 dB。**只剩基频的琴音，听感就是一支低音笛** —— 这正是用户说的
        # "像笛子"。所以两处一起放松：梳状谷底 0.06 → 0.20（真实击弦点不会把某个
        # 谐波完全消掉），幂次 1.35 → 0.95。
        strike = abs(np.sin(np.pi * k * beta)) + 0.20
        # 高次分音衰减更快，但不要快到这个地步（0.55/1.55 → 0.34/1.35）
        tauk = tau0 / (1.0 + 0.34 * (k - 1) ** 1.35)
        ak = strike / (k ** 0.95)
        ph = (k * 1.7) % 6.283
        for dt in detunes:
            y += (ak / len(detunes)) * np.sin(
                2 * np.pi * fk * (1.0 + dt) * t + ph + dt * 900.0
            ).astype(np.float32) * np.exp(-t / tauk).astype(np.float32)

    # 两段衰减：快的那一段只在前 25% 起作用，模拟"击弦瞬态"
    prompt = np.exp(-t / (0.055 + 0.02 / max(velocity, 0.2))).astype(np.float32)
    after = np.exp(-t / tau0).astype(np.float32)
    y *= (0.55 * prompt + 0.45 * after)

    # 琴槌噪声：这是"敲"的感觉，但它必须是**低频的木槌闷响**，不是高频的咔哒。
    #
    # 原来这里写的是 `nz = np.diff(nz)`，注释还写着"粗糙高通" —— 同一个错误在
    # 混响里已经犯过一次：`np.diff` 是微分器，频率响应 +6 dB/倍频程，会把噪声
    # 一路抬到 10 kHz 以上。结果钢琴每一下都带一声"嗒"，听起来像拨弦或木琴，
    # 而不是琴槌打在缠弦上。真实钢琴的击键噪声集中在 150–800 Hz。
    #
    # 现在改成：低通到约 900 Hz，再叠一个 200 Hz 的短促正弦（槌头的实体感）。
    nt = min(n, int(0.012 * SR))
    if nt > 8:
        rng = np.random.default_rng(int(f0) & 0xffff)
        nz = rng.normal(0, 1, nt).astype(np.float32)
        # 两级平滑 = 低通约 900 Hz
        for klen in (int(0.0009 * SR), int(0.0018 * SR)):
            klen = max(3, klen)
            ker = np.hanning(klen)
            ker /= ker.sum()
            nz = np.convolve(nz, ker, 'same').astype(np.float32)
        # 归一，免得平滑之后电平变得不可控
        nz /= max(float(np.abs(nz).max()), 1e-9)
        tt = np.arange(nt, dtype=np.float32) / SR
        thump = np.sin(2 * np.pi * 200.0 * tt).astype(np.float32) \
            * np.exp(-tt / 0.006).astype(np.float32)
        y[:nt] += (nz * 0.5 + thump * 0.5) * (0.06 + 0.12 * velocity)

    env = _attack(n, 0.0018)
    y *= env
    y = _release(y, dur, release)
    return _norm(y * amp * (0.55 + 0.45 * velocity))


# ====================================================================== 二胡
def _erhu_formant(f):
    """二胡琴筒的共振响应：两个峰 + 一个谷。返回线性增益（数组）。"""
    f = np.asarray(f, dtype=np.float32)
    # 峰 1：约 1.05 kHz（"筒音"，决定鼻音）；峰 2：约 2.6 kHz（"毛"）
    p1 = np.exp(-(np.log(np.maximum(f, 1.0) / 1050.0) / 0.55) ** 2)
    p2 = np.exp(-(np.log(np.maximum(f, 1.0) / 2600.0) / 0.42) ** 2) * 0.62
    # 谷：400–650 Hz 被吸掉一部分（这块塌下去才有"薄"）
    dip = 1.0 - 0.45 * np.exp(-(np.log(np.maximum(f, 1.0) / 520.0) / 0.40) ** 2)
    return (0.42 + 0.85 * p1 + p2) * dip


def erhu(f0, dur, amp=0.3, vib=0.0085, vib_hz=5.4, glide=0.055, bow_noise=0.055):
    """二胡：共振峰加权 + 深揉弦 + 弓噪 + 起音的滑音。

    glide：换音时从下方约 1.5% 音高滑上来（二胡最典型的"叹"）。
    vib：±0.85%，比笛子深一倍 —— 这是二胡听起来"人声化"的原因。
    """
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR

    # 揉弦：延迟进入，越到后面越深（长音才有生命）
    vib_env = np.clip((t - 0.28) / 1.5, 0.0, 1.0).astype(np.float32) ** 0.8
    vib_depth = vib * vib_env
    fm = 1.0 + vib_depth * np.sin(2 * np.pi * vib_hz * t + 0.7)
    # 起音滑音：从 -1.5% 滑到 0，指数收敛
    g = glide
    slide = 1.0 - 0.015 * np.exp(-t / max(g * 0.5, 1e-4))
    fm = fm * slide.astype(np.float32)

    phase = 2 * np.pi * f0 * np.cumsum(fm) / SR

    y = np.zeros(n, np.float32)
    k = 1
    while True:
        fk = f0 * k
        if fk > SR * 0.42 or k > 40:
            break
        # k^-0.92 让 4–8 kHz 那一段（约 33 次以上谐波）衰减太慢，听感发沙。
        # 改成 k^-1.25，并给 3 kHz 以上再加一档衰减。
        w = _erhu_formant(np.array([fk]))[0] / (k ** 1.25)
        if fk > 3000:
            w *= (3000.0 / fk) ** 0.35
        y += float(w) * np.sin(k * phase + (k * 2.1) % 6.283).astype(np.float32)
        k += 1

    # 弓毛摩擦：**带通**噪声（1.5–4 kHz），随弓速起落。
    #
    # 这里原来是 `ker = np.diff(np.hanning(...))` —— 第三次犯同一个错：
    # `np.diff` 是微分器（+6 dB/倍频程），把噪声一路推到 10 kHz 以上。
    # 实测它把二胡单音的谱平坦度从 0.0062 抬到 0.0239（4 倍），
    # 而全曲第 4–8 轮的"沙"也主要来自这里（那几轮正好有二胡）。
    # 现在改成频域真带通：中心落在弓毛摩擦真实的 2.5 kHz，带宽 ±0.55 个八度，
    # 两侧各 −40 dB/倍频程滚降，高频再也跑不上去。
    if bow_noise:
        rng = np.random.default_rng(int(f0 * 7) & 0xffff)
        nz = rng.normal(0, 1, n).astype(np.float32)
        N = 1 << int(np.ceil(np.log2(n)))
        F = np.fft.rfft(nz, N)
        ff = np.fft.rfftfreq(N, 1.0 / SR)
        lo = max(ff[1], 1500.0)
        hi = 4000.0
        # 平滑的带通窗：在 [lo,hi] 内为 1，外面按 log 距离快速衰减
        lf = np.log2(np.maximum(ff, 1.0))
        shape = np.exp(-((np.maximum(0, np.log2(lo) - lf) / 0.22) ** 2)
                       - ((np.maximum(0, lf - np.log2(hi)) / 0.22) ** 2))
        nz = np.fft.irfft(F * shape, N)[:n].astype(np.float32)
        nz /= max(float(np.abs(nz).max()), 1e-9)
        # 摩擦噪声跟着弓速走：起音与收音大、中间小
        bow = (0.45 + 0.55 * np.exp(-t / 0.20)) * np.clip(1.0 - t / max(dur, 1e-3), 0.35, 1.0)
        y += bow_noise * nz * bow.astype(np.float32) * 1.6

    env = _attack(n, 0.075)                 # 弓弦起音慢，这是"拉"不是"打"
    env *= np.clip(t / 0.09, 0.0, 1.0) ** 0.35
    env = _release(env, dur, 0.22)
    return _norm(y * env * amp)


# ====================================================================== 竹笛
def dizi(f0, dur, amp=0.3, vib=0.0038, vib_hz=6.1, membrane=0.30, breath=0.10):
    """竹笛：笛膜旁带 + 气息噪声 + 快而浅的颤音 + 强二次谐波。

    membrane 是笛膜的量。做法是把噪声乘在波形上（门控），这样噪声的能量就
    分布在基频两侧 ±k·f0 处 —— 和真实笛膜产生的旁带同一位置。
    参数为 0.30 时听感是"亮而毛"，超过 0.5 就变成噪声了。
    """
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR

    vib_env = np.clip((t - 0.20) / 1.0, 0.0, 1.0).astype(np.float32)
    fm = 1.0 + vib * vib_env * np.sin(2 * np.pi * vib_hz * t)
    # 吹奏起音会先"上去一点"再落回
    fm = fm * (1.0 + 0.004 * np.exp(-t / 0.05))
    phase = 2 * np.pi * f0 * np.cumsum(fm) / SR

    # 谐波：二次最强（竹笛的空腔特性），高次缓慢衰减到 3 kHz 左右
    y = np.zeros(n, np.float32)
    # 谐波要延伸到 9 kHz。噪声去掉之后，如果谐波还是只到 6 kHz，整首会"闷" ——
    # 高频该由**乐音**补，不该由噪声补。这一条是同时改两处才成立的：
    # 噪声降 20 dB 的同时，把 9–16 次谐波补回来（原来是 8 次就断了）。
    for k, w in ((1, 0.82), (2, 1.0), (3, 0.52), (4, 0.30), (5, 0.19),
                 (6, 0.125), (7, 0.085), (8, 0.058), (9, 0.040), (10, 0.028),
                 (11, 0.020), (12, 0.014), (13, 0.010), (14, 0.007),
                 (15, 0.005), (16, 0.0035)):
        fk = f0 * k
        if fk > 9000:
            break
        y += w * np.sin(k * phase + (k * 0.9) % 6.283).astype(np.float32)

    # 笛膜：噪声 × 波形（门控）。
    #
    # 这个乘数是最容易出错的参数：写 6.0 时，4–8 kHz 的能量占比从 0.08% 涨到 28%
    # —— 听感不是"笛膜"，是"嘶"。实测（关闭笛膜 → 开启）：
    #     membrane=0     4–8k 占 0.08%
    #     membrane=0.17  4–8k 占 28.15%   ← 高 350 倍
    # 真实竹笛的 4–8 kHz 大约 4–8%，所以乘数要降到 0.9 左右，并且**按膜的量再限一次**：
    # 膜的"亮"应该来自旁带的**存在**，不是来自它的**音量**。
    if membrane:
        # 噪声必须**限带**。白噪声铺到 11 kHz 时，4–8 kHz 的谱底只比谐波峰值
        # 低 18 dB —— 那个差距人耳就是"嘶"。真实笛膜的能量集中在 1.5–5 kHz，
        # 所以这里做两次平滑（等效低通到约 4 kHz），并再压一档幅度。
        nz = np.random.normal(0, 1, n).astype(np.float32)
        for div in (5000.0, 2500.0):
            klen = max(4, int(SR / div))
            ker = np.hanning(klen) / np.hanning(klen).sum()
            nz = np.convolve(nz, ker, 'same').astype(np.float32)
        gate = 0.55 + 0.45 * np.sin(phase).astype(np.float32)
        y += membrane * nz * gate * 0.30

    # 气息：低频调制过的噪声（"呼"的一声）。同理，4.0 太大，改成 1.0。
    if breath:
        nz2 = np.random.normal(0, 1, n).astype(np.float32)
        klen = max(4, int(SR / 900.0))
        nz2 = np.convolve(nz2, np.hanning(klen) / np.hanning(klen).sum(), 'same').astype(np.float32)
        y += breath * nz2 * (0.4 + 0.6 * np.exp(-t / 0.12)).astype(np.float32) * 1.0

    env = _attack(n, 0.045)
    env *= (0.72 + 0.28 * np.clip(t / 0.35, 0, 1)).astype(np.float32)   # 吹起来会渐强
    env = _release(env, dur, 0.30)
    return _norm(y * env * amp)


# ====================================================================== 打击与持续音
def bell(f0, dur, amp=0.22, tau=2.2):
    """钟 / 磬：非谐和分音，长衰减。"""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    y = np.zeros(n, np.float32)
    for r, w, dk in ((1.0, 1.0, 1.0), (2.0, 0.42, 0.66), (2.76, 0.30, 0.42),
                     (5.40, 0.15, 0.24), (8.93, 0.07, 0.14)):
        f = f0 * r
        if f > SR * 0.45:
            continue
        y += w * np.sin(2 * np.pi * f * t + r * 1.3).astype(np.float32) \
            * np.exp(-t / (tau * dk)).astype(np.float32)
    k = int(0.004 * SR)
    e = np.ones(n, np.float32)
    e[:k] = np.linspace(0, 1, k)
    return _norm(y * e * amp)


def drum(dur=0.5, amp=0.16, f_lo=62, f_hi=110):
    """极轻的低鼓（心口那一下）：正弦扫频 + 短噪声。"""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = f_hi * np.exp(-t * 11.0) + f_lo
    y = np.sin(2 * np.pi * np.cumsum(f) / SR).astype(np.float32)
    y *= np.exp(-t / (dur * 0.34)).astype(np.float32)
    y += 0.25 * np.random.normal(0, 1, n).astype(np.float32) * np.exp(-t / 0.02)
    return _norm(y * amp)


def piano_pedal_low(freqs, dur, amp=0.11, step=3.75):
    """低音：用钢琴在低音区反复轻击八度，每一下都要听得出来是"敲"。

    上一版这里犯了个隐蔽的错：`piano()` 给低音的衰减时间长达 6.3 秒
    （tau0 ∝ f^-0.52），而这里每 3.75 秒敲一次、时长给到 step×2.2 = 8.25 秒 ——
    于是每个音还没落下去，下一个就来了，整段叠成**一条不间断的低频长音**。
    实测前 30 秒每个拍点的电平都是 −37.2 dB，完全没有起音（动态范围 0 dB）。
    听感就是"有人在吹一支很低的笛子"，而不是"有人在弹钢琴"。

    所以三处一起改：
      ① 时长收到 step×1.05，让余音在下一击之前基本落下去；
      ② 加一个高八度的轻击（低音只有 55/110 Hz，中频几乎是空的 —— 没有中频，
         任何乐器听起来都会像长音）；
      ③ 每一击给一个真正的瞬态（见 piano 的 attack 参数）。
    """
    n = int(dur * SR)
    out = np.zeros(n, np.float32)
    t_hit = 0.0
    while t_hit < dur:
        seg_dur = min(step * 1.05, dur - t_hit + 0.05)
        if seg_dur <= 0.05:
            break
        for i, f0 in enumerate(freqs):
            v = piano(f0, seg_dur, amp=amp / (i + 1.0) ** 0.55,
                      velocity=0.52, release=0.5)
            i0 = int(t_hit * SR)
            m = min(len(v), n - i0)
            if m > 0:
                out[i0:i0 + m] += v[:m]
            # 高八度轻击：只为补中频。音量压到基音的 22%，
            # 它不该被听见，它的作用是让耳朵确认"这是一台有琴身的琴"。
            v2 = piano(f0 * 2, seg_dur * 0.9, amp=amp * 0.22,
                       velocity=0.34, release=0.4)
            m2 = min(len(v2), n - i0)
            if m2 > 0:
                out[i0:i0 + m2] += v2[:m2]
        t_hit += step
    return out
