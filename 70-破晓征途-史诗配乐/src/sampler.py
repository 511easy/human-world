"""VSCO-2-CE 采样器：读真实管弦录音，按音高重采样。

为什么必须自己写（而不是用 SFZ 播放器）：

  · VSCO-2-CE 这个仓库**只有 wav，没有 .sfz**（实测 `find -name "*.sfz"` = 0 个）；
  · 本机装不上 sfizz（没有 cmake，上游也不发 Linux 二进制）。

所以走本仓库已有的路子 —— `68-全球瘟疫地图/src/dlsbank.py` 就是自己解析
采样库的。这里解析的是文件名，比 DLS 简单得多：

    VlnEns_susVib_A3_v2.wav     → 音高 A3，力度层 v2，round-robin 1
    ViolaEns_susvib_B2_v1_1.wav → 音高 B2，力度层 v1，round-robin 1
    Timpani1_Hit_v1_rr2_Sum.wav → Timpani 第 1 号，力度 v1，rr2（无音高，固定音）
    cymbal-crash1_ff_rr2.wav    → 力度 ff

三件事决定了"像不像真的乐器"：

  1. **变调走"变速"**（resample），不走相位声码器。采样本身就是长音，
     时长变化无所谓 —— 反正要循环。变速变调对单音采样是标准做法，
     也是唯一能保住瞬态的做法。
  2. **循环点用自相关找**。VSCO 的 susVib 有 9–15 秒，够大多数音；
     但 A 段的持续低音要 60 秒以上，必须循环。`find_loop` 在稳态段里
     找周期性最强的一点，避免每次循环都听到"重新起弓"。
  3. **力度层与 round-robin 都要用**。只用一层的话，同一个音重复出现时
     是"复制粘贴"，一听就是采样器。VSCO 给了 v1/v2/v3 与 rr1/rr2，正好用上。

不做的：不做跨采样交叉淡化（crossfade loop）。VSCO 的长音已经很长，
循环点选在稳态段之后，接缝处几乎听不出。
"""
import glob
import os
import re
import struct
import wave

import numpy as np

ROOT = os.path.expanduser('~/.sam/vsco-tmp')
SR = 44100

_NOTE = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
_PAT = re.compile(r'([A-G][#b]?)(-?\d)')


def midi_of(name):
    m = _PAT.match(name)
    if not m:
        return None
    pc = _NOTE[m.group(1)[0]]
    if len(m.group(1)) > 1:
        pc += 1 if m.group(1)[1] == '#' else -1
    return 12 * (int(m.group(2)) + 1) + pc


# ------------------------------------------------------------------ 读 wav
def read_wav(path):
    """返回 (mono float32, sr)。支持 8/16/24/32-bit PCM 与 float。"""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        raise ValueError(f'{path} 不是 WAV')
    pos = 12
    fmt = None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        sz = struct.unpack('<I', data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + sz]
        if cid == b'fmt ':
            tag, ch, rate, _, _, bits = struct.unpack('<HHIIHH', body[:16])
            fmt = (tag, ch, rate, bits)
        elif cid == b'data':
            tag, ch, rate, bits = fmt
            if tag == 3 and bits == 32:
                a = np.frombuffer(body, '<f4').astype(np.float32)
            elif bits == 16:
                a = np.frombuffer(body, '<i2').astype(np.float32) / 32768.0
            elif bits == 24:
                b = np.frombuffer(body, np.uint8).reshape(-1, 3)
                v = (b[:, 0].astype(np.int32) |
                     (b[:, 1].astype(np.int32) << 8) |
                     (b[:, 2].astype(np.int32) << 16))
                v = np.where(v >= 8388608, v - 16777216, v)
                a = v.astype(np.float32) / 8388608.0
            elif bits == 8:
                a = (np.frombuffer(body, np.uint8).astype(np.float32) - 128.0) / 128.0
            elif bits == 32:
                a = np.frombuffer(body, '<i4').astype(np.float32) / 2147483648.0
            else:
                raise ValueError(f'{path} 位深 {bits} 不支持')
            if ch > 1:
                a = a.reshape(-1, ch).mean(axis=1)
            return a.astype(np.float32), rate
        pos += 8 + sz + (sz & 1)
    raise ValueError(f'{path} 没有 data 块')


# ------------------------------------------------------------------ 库
# ------------------------------------------------------------------ 校准
# 实测出来的"真实音高 − 文件名声明的音高"（半音）。见 `calibrate.py`。
#
# 全部 VSCO-2-CE 的库都是 **+12**：文件名标 A3 的采样，实测基频 440 Hz = A4。
# 只有独奏小提琴（Solo Violin）是 0 —— 它是另一批录音，命名约定不同。
# epic-choir 也是 0。这条差异不处理，整首会高一个八度。
_CAL = {
    'Strings/Violin Section/susVib': 12,
    'Strings/Viola Section/susvib': 12,
    'Strings/Cello Section/susvib': 12,
    'Strings/Solo Contrabass/SusVib': 12,
    'Strings/Solo Violin/Arco Vib': 0,
    'Brass/F Horn/sus': 12,
    'Brass/Trumpet/sus': 12,
    'Brass/Tenor Trombone/sus': 12,
    'Brass/Tuba/sus': 12,
    'Strings/Violin Section/Spic': 12,
    'Strings/Viola Section/spic': 12,
    'Strings/Cello Section/spic': 12,
    'Strings/Solo Contrabass/Spic': 12,
    'Strings/Solo Violin/spic': 0,
    'Strings/Violin Section/Trem': 12,
    'Strings/Viola Section/trem': 12,
    'Strings/Cello Section/trem': 12,
    'Strings/Violin Section/Pizz': 12,
    'Strings/Harp': 0,          # 竖琴文件名是准的（KSHarp_A2 实测确实是 A2）
    'choir': 0,                 # epic-choir 文件名是准的
}


def offset_for(path):
    """按路径找校准值。找不到就按 VSCO 的约定给 +12。"""
    p = path.replace(os.sep, '/')
    for k, v in _CAL.items():
        if k and p.endswith(k):
            return v
    return 12


class Lib:
    """一个目录 = 一种演奏法。按音量层 / round-robin 分组。

    `vowel`：合唱库专用。epic-choir 把五个元音放在同一个 `samples/S/` 里
    （`S_ah_f_C4.wav` / `S_oh_f_C4.wav` …），必须按文件名里的元音筛一次，
    否则会把 ah / oh / oo / ee / eh 混成一个音 —— 那是五个不同的人声。
    """

    def __init__(self, path, pattern='sus', vowel=None, offset=None):
        self.path = path
        # 真实音高 − 文件名音高。默认从校准表读，不信文件名。
        self.offset = offset_for(path) if offset is None else offset
        self.items = {}           # declared midi -> [(vel_layer, rr, path)]
        files = sorted(glob.glob(os.path.join(path, '*.wav')))
        for f in files:
            base = os.path.basename(f)
            if vowel and f'_{vowel}_' not in base:
                continue
            m = _PAT.search(base)
            if not m:
                continue
            mi = midi_of(m.group(1) + m.group(2))
            if mi is None:
                continue
            # 力度层：v1/v2/v3（VSCO）或 p/mf/f（epic-choir）
            vm = re.search(r'_v(\d)', base)
            if vm:
                vel = int(vm.group(1))
            else:
                vm2 = re.search(r'_(pp|p|mp|mf|f|ff|fff)_', base)
                vel = {'pp': 1, 'p': 1, 'mp': 2, 'mf': 2,
                       'f': 3, 'ff': 3, 'fff': 3}.get(vm2.group(1), 2) if vm2 else 2
            rm = re.search(r'rr(\d)', base)
            rr = int(rm.group(1)) if rm else 1
            self.items.setdefault(mi, []).append((vel, rr, f))
        for k in self.items:
            self.items[k].sort()
        self._cache = {}

    def keys(self):
        return sorted(self.items)

    def nearest(self, midi):
        ks = self.keys()
        if not ks:
            return None
        return min(ks, key=lambda k: abs(k - midi))

    def get(self, midi, vel_layer=2, rr=1):
        """取最接近的音高、最接近的力度层、指定 round-robin。

        **音高按校准表换算**，不信文件名。实测 VSCO-2-CE 的文件名比实际音高
        低一个八度（`VlnEns_susVib_A3_v1.wav` 实测基频 440 Hz = A4）；
        epic-choir 的文件名是准的。这条差异如果不处理，整首会高一个八度。
        """
        src = self.nearest(midi)
        if src is None:
            return None
        cand = self.items[src]
        layers = sorted({c[0] for c in cand})
        lay = min(layers, key=lambda x: abs(x - vel_layer))
        pool = [c for c in cand if c[0] == lay]
        pick = pool[(rr - 1) % len(pool)][2]
        if pick not in self._cache:
            a, sr = read_wav(pick)
            self._cache[pick] = (a, sr)
        # 真实音高 = 文件名声明的音高 + 该库的校准偏移
        true_midi = src + self.offset
        return true_midi, self._cache[pick][0], self._cache[pick][1]


# ------------------------------------------------------------------ 循环点
def find_loop(x, sr, min_len=0.6, max_len=2.2):
    """在稳态段里找周期性最强的一段，返回 (start, length)。

    做法与 `dlsbank.find_loop` 同一个思路：
      1. 跳过起音（前 25%）与尾部衰减（后 15%）；
      2. 在中段取若干候选长度，算自相关；
      3. 取相关系数最高且长度落在 [min_len, max_len] 的那个。

    为什么必须找：A 段的持续低音要 60 秒以上，采样只有 9–15 秒。
    随便截断循环，每 10 秒就会听到一次"重新起弓"。
    """
    n = len(x)
    if n < sr * (min_len + 0.3):
        return 0, None
    a = int(n * 0.30)
    b = int(n * 0.85)
    seg = x[a:b].astype(np.float64)
    if len(seg) < sr * min_len:
        return a, None
    # 降采样 4 倍再做自相关，省时间且不影响周期判定
    k = 4
    s = seg[:len(seg) // k * k].reshape(-1, k).mean(axis=1)
    srk = sr / k
    s = s - s.mean()
    nfft = 1 << int(np.ceil(np.log2(len(s) * 2)))
    S = np.fft.rfft(s, nfft)
    ac = np.fft.irfft(S * np.conj(S), nfft)[:len(s)]
    ac = ac / max(ac[0], 1e-12)
    lo = int(srk * min_len)
    hi = min(int(srk * max_len), len(ac) - 1)
    if hi <= lo:
        return a, None
    k_ = int(np.argmax(ac[lo:hi])) + lo
    if ac[k_] < 0.35:          # 周期性太弱，宁可整段播完
        return a, None
    return a, int(k_ * k)


def render_note(lib, target_midi, dur, vel_layer=2, rr=1, sr=SR,
                fade_in=0.010, fade_out=0.09, gain=1.0, loop=True):
    """取一个采样，变调到 target_midi，奏 dur 秒。

    三种情况，处理方式完全不同（第一版全用"截断"，那就是噪音的来源）：

      · **dur ≤ 采样长度**：从头播（保住起音的瞬态），尾部做释放淡化。
        短音（spiccato 0.3–0.5 s）走这一条。
      · **dur > 采样长度**：播完起音段之后**循环**一小段稳态。
        循环区间取在采样 55% 位置往后 1.2 秒，接缝做 60 ms 交叉淡化。
        长音（A 段的持续低音、和弦长音）走这一条。
      · **loop=False**：不循环，播完就静音。给拨弦/竖琴/定音鼓用。

    为什么不循环整段：VSCO 的 susVib 是**有揉弦**的长音，揉弦让包络一直在变，
    整段循环会在接缝处听到"重新起弓"。取一小段稳态循环，淡化够长，听不出来。
    """
    got = lib.get(target_midi, vel_layer, rr)
    if got is None:
        return None
    src_midi, x, src_sr = got
    ratio = 2.0 ** ((target_midi - src_midi) / 12.0)
    if abs(ratio - 1.0) > 1e-6:
        m = int(len(x) / ratio)
        if m < 8:
            return None
        idx = np.arange(m, dtype=np.float64) * ratio
        y = np.interp(idx, np.arange(len(x), dtype=np.float64), x).astype(np.float32)
    else:
        y = x.copy()
    if src_sr != sr:
        m = int(len(y) * sr / src_sr)
        idx = np.arange(m, dtype=np.float64) * (src_sr / sr)
        y = np.interp(idx, np.arange(len(y), dtype=np.float64), y).astype(np.float32)

    need = int(round(dur * sr))
    if need <= 0 or len(y) < 64:
        return None

    if need <= len(y) or not loop:
        out = y[:need].copy()
        if need > len(y):
            out = np.concatenate([out, np.zeros(need - len(out), np.float32)])
        return _finish(out, sr, fade_in, fade_out, gain)

    # 长音：起音段 + 稳态循环
    attack = int(len(y) * 0.55)
    attack = max(attack, int(0.15 * sr))
    attack = min(attack, len(y) - 1)
    loop_len = min(int(1.2 * sr), len(y) - attack)
    if loop_len < int(0.15 * sr):
        out = np.concatenate([y, np.zeros(max(0, need - len(y)), np.float32)])[:need]
        return _finish(out, sr, fade_in, fade_out, gain)

    loopseg = y[attack:attack + loop_len].copy()
    # 接缝交叉淡化：把 loop 开头 60 ms 与它自己接上时的尾部对齐
    xf = min(int(0.060 * sr), loop_len // 3)
    if xf > 16:
        ramp = np.linspace(0, 1, xf, dtype=np.float32)
        head = loopseg[:xf].copy()
        tail = loopseg[-xf:].copy()
        # 让 "loop 末尾" 平滑过渡到 "loop 开头"
        loopseg[:xf] = head * ramp + tail * (1 - ramp)

    out = np.zeros(need, np.float32)
    k = min(attack, need)
    out[:k] = y[:k]
    pos = k
    while pos < need:
        m = min(loop_len, need - pos)
        out[pos:pos + m] += loopseg[:m]
        pos += m
    return _finish(out, sr, fade_in, fade_out, gain)


def _finish(out, sr, fade_in, fade_out, gain):
    n = len(out)
    k = min(int(fade_in * sr), n // 3)
    if k > 4:
        out[:k] *= np.linspace(0, 1, k, dtype=np.float32) ** 0.7
    k = min(int(fade_out * sr), n // 3)
    if k > 4:
        out[-k:] *= np.linspace(1, 0, k, dtype=np.float32) ** 1.2
    return (out * gain).astype(np.float32)


# ------------------------------------------------------------------ 打击乐（无音高）
class HitLib:
    """一击式采样（鼓、镲、定音鼓）。按力度层与 rr 取，不做变调。"""

    def __init__(self, paths, vel_map=None):
        if isinstance(paths, str):
            paths = sorted(glob.glob(paths))
        self.files = list(paths)
        self.items = []
        for f in self.files:
            base = os.path.basename(f)
            vel = 2
            for tag, v in (('_v1', 1), ('_v2', 2), ('_v3', 3), ('_v4', 3), ('_v5', 3),
                           ('_pp', 1), ('_mp', 1), ('_mf', 2), ('_f', 3), ('_ff', 3),
                           ('_fff', 3), ('_ppp', 1)):
                if tag in base:
                    vel = v
                    break
            rm = re.search(r'rr(\d)', base)
            rr = int(rm.group(1)) if rm else 1
            self.items.append((vel, rr, f))
        self.items.sort()
        self._cache = {}

    def get(self, vel_layer=2, rr=1):
        if not self.items:
            return None
        layers = sorted({i[0] for i in self.items})
        lay = min(layers, key=lambda x: abs(x - vel_layer))
        pool = [i for i in self.items if i[0] == lay]
        pick = pool[(rr - 1) % len(pool)][2]
        if pick not in self._cache:
            a, sr = read_wav(pick)
            if sr != SR:
                m = int(len(a) * SR / sr)
                a = np.interp(np.arange(m) * (sr / SR),
                              np.arange(len(a), dtype=np.float64), a).astype(np.float32)
            self._cache[pick] = a
        return self._cache[pick]
