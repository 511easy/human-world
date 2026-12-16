"""混音与母带：7 条真实采样分轨 → 一首 5:00。

这一版与上一版的根本区别：**不再给音源补高频**。

上一版走 GM 音源，弦乐在 2.5 kHz 以上几乎是空白（实测每倍频程谱峰 −54 dB），
所以我写了一个谐波激励器去"造"高频。那是补丁 —— 造出来的高频没有乐器的
谐波结构，听起来是"亮"而不是"真"。

现在分轨是真实录音（VSCO-2-CE + 真人合唱），高频本来就在。所以：

  · **不激励**，只在需要的地方做**减法**（削掉采样自带的低频轰鸣与刺耳）；
  · **真正的厅堂**：3.2 秒卷积，左右不同的 IR；
  · **轻微的总线压缩**当胶水，不压动态；
  · 电平按积分响度定，不按峰值。

干湿比 30%、压缩比 2:1、目标 −16 LUFS —— 这三个数字与上一版一致，
是因为那三个判断是对的，不是因为懒得改。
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
BLK = 64

# 分轨在总线上的相对电平。弦乐是基准 1.00。
STEM_TARGET = {
    'strings': 1.00,
    'horn':    0.92,
    'brass':   0.80,
    'choir':   0.62,
    'perc':    0.78,
    'drums':   0.88,
    'color':   0.50,
}
STEM_SEND = {
    'strings': 0.38, 'horn': 0.34, 'brass': 0.30, 'choir': 0.62,
    'perc': 0.24, 'drums': 0.14, 'color': 0.50,
}


# ------------------------------------------------------------------ 读写
def read_float_wav(path, sr=SR):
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


def lp(f, fc, order=4):
    return 1.0 / (1 + (f / fc) ** order)


def bell(f, fc, gain_db, width_oct=1.0):
    g = db2lin(gain_db)
    return 1.0 + (g - 1.0) * np.exp(-(np.log2(f / fc) / width_oct) ** 2)


def shelf(f, fc, gain_db):
    g = db2lin(gain_db)
    return 1.0 + (g - 1.0) * np.clip(np.log2(np.maximum(f, 1.0) / fc) / 2.0, 0, 1)


# ------------------------------------------------------------------ 各分轨 EQ
# 全部是**减法**为主。真实采样的典型毛病：
#   · VSCO 的弦乐低端有一点房间轰鸣（80–160 Hz），要收；
#   · 弦乐合奏在 2.5–3.5 kHz 有一层"毛刺"（弓噪 + 多人合奏的拍频），要收一点；
#   · epic-choir 的近距拾音在 6 kHz 以上偏亮（它的 README 自己也这么说），削 2 dB；
#   · 定音鼓在 60 Hz 以下有话筒的隆隆声，切掉。
def _eq_strings(f):
    return (hp(f, 36.0) * bell(f, 120.0, -1.6, 1.2)
            * bell(f, 3000.0, -1.0, 1.2) * shelf(f, 9000.0, 1.2))


def _eq_horn(f):
    return hp(f, 55.0) * bell(f, 380.0, 1.2, 1.2) * bell(f, 2400.0, -1.2) * shelf(f, 7000.0, 0.8)


def _eq_brass(f):
    return hp(f, 50.0) * bell(f, 2200.0, -1.4) * bell(f, 420.0, 0.8) * shelf(f, 8000.0, 0.6)


def _eq_choir(f):
    # epic-choir 的 README：「gentle treble cut (≈ −2 dB above 6 kHz)」——
    # 这是原作者自己的建议，照做。
    return hp(f, 85.0) * bell(f, 1300.0, 1.0, 1.2) * shelf(f, 6000.0, -2.2)


def _eq_perc(f):
    return hp(f, 32.0) * bell(f, 80.0, 1.0, 1.2) * lp(f, 9000.0)


def _eq_drums(f):
    return hp(f, 30.0) * bell(f, 95.0, 1.2, 1.2) * shelf(f, 7000.0, -0.8)


def _eq_color(f):
    return hp(f, 50.0)


EQ = {
    'strings': _eq_strings, 'horn': _eq_horn, 'brass': _eq_brass,
    'choir': _eq_choir, 'perc': _eq_perc, 'drums': _eq_drums, 'color': _eq_color,
}


# ------------------------------------------------------------------ 混响
def make_ir(length=3.2, pre=0.030, seed=11, sr=SR):
    """分频段合成的厅堂脉冲响应（低频绕得久、高频死得快）。

    按**能量**归一（Σh² = 1），不按峰值 —— 上一版按峰值归一到 1.0，
    卷积后整体涨了 25 dB，混响把干声埋了。
    """
    r = np.random.default_rng(seed)
    n = int(length * sr)
    t = np.arange(n, dtype=np.float32) / sr
    bands = [
        (63.0, 2.60, 1.00), (125.0, 2.20, 0.94), (250.0, 1.80, 0.80),
        (500.0, 1.45, 0.62), (1000.0, 1.15, 0.46), (2000.0, 0.90, 0.30),
        (4000.0, 0.72, 0.18), (8000.0, 0.58, 0.09),
    ]
    ir = np.zeros(n, np.float32)
    N = 1 << int(np.ceil(np.log2(n)))
    f = np.fft.rfftfreq(N, 1.0 / sr)
    for fc, tau, w in bands:
        noise = r.normal(0, 1, n).astype(np.float32)
        shape = np.exp(-((np.log2(np.maximum(f, 1.0) / fc)) / 0.52) ** 2)
        band = np.fft.irfft(np.fft.rfft(noise, N) * shape, N)[:n].astype(np.float32)
        ir += band * np.exp(-t / tau) * w
    for dt, g in ((0.012, 0.30), (0.021, -0.22), (0.034, 0.16), (0.050, -0.11)):
        ir[int(dt * sr)] += g
    ir *= np.exp(-t / 2.4).astype(np.float32)
    ir = np.concatenate([np.zeros(int(pre * sr), np.float32), ir])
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


# ------------------------------------------------------------------ 动态
def block_env(mono, blk=BLK):
    nb = len(mono) // blk
    if nb == 0:
        return np.abs(mono).astype(np.float32)
    return np.abs(mono[:nb * blk].reshape(nb, blk)).max(axis=1).astype(np.float32)


def instant_attack(req, rel_s, rate, init=1.0):
    """限制器增益：**下降立即，恢复缓慢**。

    这是限制器与压缩器的定义区别。上一版两边都做了平滑，
    起音的前 7 ms 里增益仍在 1.0 附近 —— 信号从 0 dBFS 直接冲过去
    （实测样本峰值 +1.07 dBFS，已经在削顶）。写反了就等于没有限制器。
    """
    a_rel = np.exp(-1.0 / max(rel_s * rate, 1e-6))
    out = np.empty(len(req), np.float32)
    e = init
    for i in range(len(req)):
        v = req[i]
        e = v if v < e else a_rel * e + (1 - a_rel) * v
        out[i] = e
    return out


def smooth_env(env, atk_s, rel_s, rate, init=None):
    a_atk = np.exp(-1.0 / max(atk_s * rate, 1e-6))
    a_rel = np.exp(-1.0 / max(rel_s * rate, 1e-6))
    out = np.empty(len(env), np.float32)
    e = env[0] if init is None else init
    for i in range(len(env)):
        v = env[i]
        a = a_atk if v > e else a_rel
        e = a * e + (1 - a) * v
        out[i] = e
    return out


def bus_compress(x, thr_db=-18.0, ratio=2.0, atk=0.045, rel=0.45, blk=BLK, sr=SR):
    """总线压缩，6 dB 软膝。真采样本身的动态已经很好，这里只做"胶水"。"""
    env = smooth_env(block_env(x.max(axis=1), blk), atk, rel, sr / blk)
    lvl = 20 * np.log10(np.maximum(env, 1e-9))
    over = lvl - thr_db
    knee = 6.0
    rp = 1 - 1 / ratio
    g_db = np.where(over <= -knee / 2, 0.0,
                    np.where(over >= knee / 2, -over * rp,
                             -((over + knee / 2) ** 2) / (2 * knee) * rp))
    g = np.repeat(db2lin(g_db).astype(np.float32), blk)
    if len(g) < len(x):
        g = np.concatenate([g, np.full(len(x) - len(g), g[-1], np.float32)])
    return x * g[:len(x), None]


def limiter(x, ceil_db=-1.5, atk=0.0015, rel=0.090, blk=BLK, sr=SR):
    peak = block_env(np.abs(x).max(axis=1), blk)
    ceil = db2lin(ceil_db)
    req = np.minimum(1.0, ceil / np.maximum(peak, 1e-9))
    r = np.pad(req, (2, 2), mode='edge')
    req = np.minimum(np.minimum(r[:-4], r[1:-3]), np.minimum(r[2:-2], r[3:-1]))
    # **瞬时起音**：增益必须立刻降到 req，不能平滑。
    # 平滑起音是上一版的错 —— 起音的前 7 ms 里增益还在 1.0 附近，
    # 于是信号直接从 0 dBFS 冲过去（实测样本峰值 +1.07 dBFS，削顶）。
    # 限制器的规矩是"下降立即、恢复缓慢"，写反了就等于没有。
    g = instant_attack(req, rel, sr / blk)
    g = np.repeat(g.astype(np.float32), blk)
    if len(g) < len(x):
        g = np.concatenate([g, np.full(len(x) - len(g), g[-1], np.float32)])
    return x * g[:len(x), None]


# ------------------------------------------------------------------ 响度
def measure_loudness(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path,
                        '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True)
    i_lufs = tp = None
    for line in r.stderr.splitlines():
        s = line.strip()
        if s.startswith('I:') and 'LUFS' in s:
            i_lufs = float(s.split()[1])
        elif s.startswith('Peak:') and 'dBFS' in s:
            tp = float(s.split()[1])
    return i_lufs, tp


def normalize_to_lufs(st, target_lufs=-16.0, ceiling_db=-2.2, tmp=None):
    """按积分响度定电平，再用限制器守真峰值。

    `ceiling_db` 是**样本**峰值上限，取 −2.2 是为了让**真峰值**（dBTP）
    落在 −1.5 以内：ebur128 的 dBTP 用 4 倍过采样插值算，实测比样本峰值
    高约 0.4–0.7 dB（上一版按样本 −1.5 限，量出来 dBTP 是 +0.70）。

    循环结束后**再限一次**：`abs(need) < 0.3` 那条分支原来直接返回，
    返回的 st 是"已经乘过增益、还没限幅"的那一版 —— 削顶就是这么漏出去的。
    """
    tmp = tmp or os.path.join(BUILD, 'premaster.wav')
    for _ in range(4):
        write_float_wav(tmp, st)
        i_lufs, tp = measure_loudness(tmp)
        if i_lufs is None:
            print('  ! 读不出响度')
            return limiter(st, ceiling_db)
        need = target_lufs - i_lufs
        print(f'  {i_lufs:+.2f} LUFS / {tp:+.2f} dBTP → 需 {need:+.2f} dB')
        if abs(need) < 0.3:
            break
        st = limiter(st * db2lin(need), ceiling_db)
    return limiter(st, ceiling_db)


# ------------------------------------------------------------------ 主流程
def main():
    need = sorted(STEM_TARGET)
    n_target = int(round(S.TOTAL * SR))
    print('读分轨……')
    raw = {}
    for s in need:
        x = read_float_wav(os.path.join(BUILD, f'stem-{s}.wav'))
        if len(x) < n_target:
            x = np.pad(x, ((0, n_target - len(x)), (0, 0)))
        raw[s] = np.ascontiguousarray(x[:n_target])
        print(f'  {s:8s} {len(x) / SR:7.3f}s  rms={db(rms(raw[s])):+6.2f}  '
              f'peak={db(float(np.abs(raw[s]).max())):+6.2f}')
    n = n_target

    print('均衡与配平……')
    eqd = {}
    for s in need:
        eqd[s] = apply_shape(raw.pop(s), EQ[s])
        print(f'  {s:8s} rms={db(rms(eqd[s])):+6.2f}')
    ref = rms(eqd['strings'])

    dry = np.zeros((n, 2), np.float32)
    send = np.zeros((n, 2), np.float32)
    for s in need:
        x = eqd.pop(s)
        r = rms(x)
        g = min(max((ref / max(r, 1e-9)) * STEM_TARGET[s], 0.05), 20.0)
        print(f'  {s:8s} gain={g:6.2f} → rms={db(r * g):+6.2f}')
        dry += x * g
        send += x * g * STEM_SEND[s]

    print('混响……')
    L = dry[:, 0] + conv_ola(send[:, 0], make_ir(3.2, seed=11)) * 0.30
    R = dry[:, 1] + conv_ola(send[:, 1], make_ir(3.6, seed=23)) * 0.30
    st = np.stack([L, R], axis=1).astype(np.float32)
    print(f'  干声 rms={db(rms(dry)):+.2f} → 混响后 {db(rms(st)):+.2f}')

    print('母带……')
    st = apply_shape(st, lambda f: (hp(f, 25.0) * bell(f, 60.0, 1.0)
                                    * bell(f, 300.0, -0.8, 1.1)
                                    * bell(f, 3200.0, 0.8) * shelf(f, 10000.0, 1.2)))
    st = bus_compress(st, thr_db=-18.0, ratio=2.0)
    fi = int(0.9 * SR)
    st[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None] ** 1.2
    fo = int(2.6 * SR)
    st[-fo:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo)))[:, None].astype(np.float32)
    # 母带软削波：7 条分轨叠加后内部可到 +7 dBFS（float 不削，但限制器会被尖顶锁死）。
    # tanh 先把尖顶折圆，限制器只需要做最后 1–2 dB。
    st = (np.tanh(st * 1.4) / 1.4).astype(np.float32)
    st = normalize_to_lufs(st, -16.0, -2.2)
    p = float(np.abs(st).max())

    os.makedirs(OUT, exist_ok=True)
    wav = os.path.join(OUT, '破晓征途-真采样.wav')
    write_float_wav(wav, st)
    i_lufs, tp = measure_loudness(wav)
    print(f'\n{wav}')
    print(f'  {os.path.getsize(wav) / 1e6:.1f} MB · {len(st) / SR:.3f}s')
    print(f'  {i_lufs:+.2f} LUFS · 真峰值 {tp:+.2f} dBTP · '
          f'样本峰值 {db(p):+.2f} dBFS · RMS {db(rms(st)):+.2f} dBFS')

    for ext, enc in (('m4a', ['-c:a', 'aac', '-b:a', '256k']),
                     ('mp3', ['-c:a', 'libmp3lame', '-b:a', '320k'])):
        q = os.path.join(OUT, f'破晓征途-真采样.{ext}')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav] + enc + [q], check=True)
        print(f'  {os.path.basename(q)}  {os.path.getsize(q) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
