"""把 macOS 自带的 Roland GS 音色库（gs_instruments.dls）读成 numpy 采样。

为什么需要它：`voices.py` 原来是用正弦波叠出乐器（详见该文件注释）。那套做法
无论怎么调参数都只是"像乐器的电子音"，不是真乐器 —— 用户听了三轮都说是
"没有乐器声、只有杂音"。真正的解法是用**真实录音**当音源，按音高重采样。

系统里这个 1.9 MB 的 DLS 就是真实采样：495 个波形、235 个乐器，苹果从
Roland GS 音源里带的。网络下载太慢（33 KB/s），本地这个反而更可靠。

DLS 的结构（RIFF）：
    RIFF/DLS
      colh            乐器数量
      LIST lins       乐器列表（每个乐器有若干 region，指出用哪个波形、
                      覆盖哪些键、基频多少、是否循环）
      ptbl            波形池的偏移表
      LIST wvpl       波形池（每个波形是一段 PCM，格式与 WAV 相同）

本模块只做三件事：
    1. 解析出**所有**波形（PCM + 采样率 + 位深）
    2. 解析出每个乐器的 region（键区间 → 波形 + 基音 + 循环点）
    3. 提供一个 Sampler：给 (program, midi_note) 返回该音的真实采样，
       再用线性插值把它变调到目标音高

不依赖任何第三方库，只用 struct + numpy。
"""
import os
import struct

import numpy as np

DLS = '/System/Library/Components/CoreAudio.component/Contents/Resources/gs_instruments.dls'


def _chunks(buf, start, end):
    """遍历 RIFF 子块：yield (id, size, payload_start)。"""
    p = start
    while p + 8 <= end:
        cid = buf[p:p + 4]
        sz = struct.unpack('<I', buf[p + 4:p + 8])[0]
        yield cid, sz, p + 8
        p += 8 + sz + (sz & 1)


def _parse_waves(buf, wvpl_off, wvpl_size):
    """解析 LIST wvpl：返回 {索引: dict(pcm, rate, bits, channels)}。

    DLS 里每个波形是 LIST wave 包着 'fmt ' 与 'data'，和 WAV 一样。
    索引顺序就是 ptbl 的顺序 —— 乐器通过这个索引引用波形。
    """
    waves = {}
    idx = 0
    end = wvpl_off + wvpl_size
    for cid, sz, off in _chunks(buf, wvpl_off + 4, end):
        if cid != b'LIST' or buf[off:off + 4] != b'wave':
            continue
        fmt = data = None
        for c2, s2, o2 in _chunks(buf, off + 4, off + sz):
            if c2 == b'fmt ':
                fmt = o2
            elif c2 == b'data':
                data = (o2, s2)
        if fmt is None or data is None:
            idx += 1
            continue
        tag, ch, rate, _, _, bits = struct.unpack('<HHIIHH', buf[fmt:fmt + 16])
        raw = buf[data[0]:data[0] + data[1]]
        if bits == 16:
            pcm = np.frombuffer(raw, '<i2').astype(np.float32) / 32768.0
        elif bits == 8:
            pcm = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128.0) / 128.0
        elif bits == 24:
            b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
            v = (b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16))
            v = np.where(v & 0x800000, v - 0x1000000, v)
            pcm = v.astype(np.float32) / 8388608.0
        else:
            idx += 1
            continue
        if ch > 1:
            pcm = pcm.reshape(-1, ch).mean(axis=1)
        waves[idx] = dict(pcm=pcm.astype(np.float32), rate=rate, bits=bits, tag=tag)
        idx += 1
    return waves


def _parse_regions(buf, lins_off, lins_size):
    """解析 LIST lins：返回 {乐器索引: [region, ...]}。

    注意 DLS 的实际嵌套比文档多一层：
        LIST ins
          insh
          LIST lrgn        ← 所有 region 的容器
            LIST rgn       ← 单个 region
              rgnh / wsmp / wlnk
          LIST lart
    第一版按 "ins 下面直接是 rgn" 去解析，结果 235 个乐器的 region 全是空的
    （每乐器 region 数 = 0），整个音色库一个音都取不出来。所以这里要递归找。
    """
    def collect_regions(start, end, out):
        for cid, sz, off in _chunks(buf, start, end):
            if cid != b'LIST':
                continue
            t = buf[off:off + 4]
            if t == b'rgn ':
                r = _parse_one_region(buf, off, sz)
                if r:
                    out.append(r)
            elif t in (b'lrgn', b'lar '):
                collect_regions(off + 4, off + sz, out)

    out = {}
    inst_idx = 0
    end = lins_off + lins_size
    for cid, sz, off in _chunks(buf, lins_off + 4, end):
        if cid != b'LIST' or buf[off:off + 4] != b'ins ':
            continue
        regions = []
        collect_regions(off + 4, off + sz, regions)
        out[inst_idx] = regions
        inst_idx += 1
    return out


def _parse_one_region(buf, off, sz):
    """解析单个 LIST rgn。"""
    r = dict(kmul=1, kmin=0, kmax=127, unity=60, fine=0, wl=0,
             loop=0, loop_start=0, loop_len=0, attenu=0)
    for c3, s3, o3 in _chunks(buf, off + 4, off + sz):
        if c3 == b'rgnh':
            kmin, kmax, vmin, vmax = struct.unpack('<HHHH', buf[o3:o3 + 8])
            r['kmin'], r['kmax'] = kmin, kmax
        elif c3 == b'wsmp':
            # DLS 的 wsmp 字段宽度和我第一版假设的不同，必须按规范逐字段读：
            #   ULONG cbSize / USHORT usUnityNote / SHORT sFineTune /
            #   LONG lAttenuation / ULONG fulOptions / ULONG cSampleLoops
            # 第一版写成 '<IIiII'（把 unity 当 u32），于是 unity 读成
            # 0xff8f0024 这种天文数字，循环点也错位到 cbSize 上（loop_len=0）——
            # 结果每个音都失去延音，只会响一下原采样的长度。
            # 20 字节：I(4)+H(2)+h(2)+i(4)+I(4)+I(4)
            # （我上一版写成 '<IHHiIII'，多了一个 I，变成 24 字节 —— 长度对不上）
            cb, unity, fine, atten, opts, nloops = struct.unpack(
                '<IHHiiI', buf[o3:o3 + 20])
            r['unity'] = unity
            r['fine'] = fine
            r['atten'] = atten
            r['loop'] = 1 if nloops else 0
            if nloops and s3 >= 32:
                # 循环块：ULONG cbSize / ULONG ulStart / ULONG ulLength
                _lcb, lstart, llen = struct.unpack('<III', buf[o3 + 20:o3 + 32])
                # 合理性校验：越界的循环点比没有循环更糟（会把起音也循环进去）
                r['loop_start'] = lstart
                r['loop_len'] = llen if llen > 32 else 0
        elif c3 == b'wlnk':
            # wlnk: USHORT fusOptions / USHORT usPhaseGroup /
            #       ULONG ulChannel / ULONG ulTableIndex  —— 共 12 字节。
            # 第一版写成 '<HHHI'（10 字节），把 ulChannel 的低两字节并进了
            # 表索引，读出来的 wl 是 18939904 这种值（0x01210000），远超
            # 495 个波形的范围 —— 于是取不到任何采样。
            _opts, _phase, _chan, wl = struct.unpack('<HHII', buf[o3:o3 + 12])
            r['wl'] = wl
    return r if r['wl'] else None


class SoundBank:
    """DLS 音色库：波形 + 乐器 region。加载一次，之后只读。"""

    def __init__(self, path=DLS):
        self.path = path
        if not os.path.exists(path):
            raise SystemExit(f'找不到音色库：{path}')
        buf = open(path, 'rb').read()
        self.waves, self.regions = {}, {}
        for cid, sz, off in _chunks(buf, 12, len(buf)):
            if cid != b'LIST':
                continue
            t = buf[off:off + 4]
            if t == b'wvpl':
                self.waves = _parse_waves(buf, off, sz)
            elif t == b'lins':
                self.regions = _parse_regions(buf, off, sz)
        print(f'  音色库：{len(self.waves)} 个波形，{len(self.regions)} 个乐器')

    # ------------------------------------------------------------------
    def pick(self, program, note):
        """给 (乐器号, MIDI 音高) 挑一个 region。

        优先挑"键区间包含 note"的；没有就挑基音最接近的（再靠重采样补）。
        """
        regs = self.regions.get(program) or []
        if not regs:
            return None
        inside = [r for r in regs if r['kmin'] <= note <= r['kmax']]
        if inside:
            # 区间内可能有多个（按力度分层），取基音最接近的
            return min(inside, key=lambda r: abs(r['unity'] - note))
        return min(regs, key=lambda r: abs(r['unity'] - note))

    def sample(self, program, note):
        """返回 (pcm_float32, 源采样率, 需要变调的半音数)。"""
        r = self.pick(program, note)
        if r is None:
            return None
        w = self.waves.get(r['wl'])
        if w is None or len(w['pcm']) < 64:
            return None
        # 基音 = unity 键 + fine 音分
        cents = r['fine'] * 0.01 if abs(r['fine']) < 10000 else 0.0
        src_midi = r['unity'] + cents / 100.0
        return w['pcm'], w['rate'], (note - src_midi), r


# ---------------------------------------------------------------- 循环点
def estimate_f0(pcm, rate, lo=55.0, hi=1400.0):
    """自相关估基频。用来知道「一个周期有多少样本」。"""
    x = np.asarray(pcm, np.float32)
    if len(x) < 512:
        return 0.0
    # 取能量最大的中段，避开起音与尾巴
    n = len(x)
    seg = x[n // 6: n // 2 + n // 6]
    seg = seg - seg.mean()
    if len(seg) < 256:
        return 0.0
    c = np.correlate(seg, seg, 'full')[len(seg) - 1:]
    lo_lag = max(2, int(rate / hi))
    hi_lag = min(len(c) - 2, int(rate / lo))
    if hi_lag <= lo_lag:
        return 0.0
    band = c[lo_lag:hi_lag]
    k = int(np.argmax(band))
    lag = lo_lag + k
    if lag <= 0 or c[0] <= 0:
        return 0.0
    # 抛物线插值，让周期更准（周期不准会让循环"走音"）
    if 0 < lag < len(c) - 1:
        a, b, d = c[lag - 1], c[lag], c[lag + 1]
        den = (a - 2 * b + d)
        if abs(den) > 1e-12:
            lag = lag + 0.5 * (a - d) / den
    return float(rate) / lag if lag > 0 else 0.0


def find_loop(pcm, rate, f0=None, periods=12, min_frac=0.40):
    """在采样里找**周期性最强**的一段，当作循环体。

    为什么必须自己找：这个音色库里所有乐器的 loop_start 都是 0 —— 也就是
    "从第一个样本开始循环"。对钢琴来说，那意味着每次回卷都把**起音**重放一遍，
    实测渲染 3 秒后包络在 2–6 Hz 上有 31% 的能量，听感是"哒·哒·哒"的抖动，
    而不是平顺的延音。厂商的 loop 点在这里不可信，只能自己测。

    做法：用自相关估出基频 → 一个周期 = rate/f0 个样本 → 取 N 个周期当循环体
    → 在采样后半段滑动，找"这一块和下一块最像"的位置（归一化互相关最大）。
    这样接缝处波形本身是连续的，交叉淡化只是补掉残差。

    返回 (start, length, score)。score 接近 1 说明这段几乎严格周期。
    """
    x = np.asarray(pcm, np.float32)
    n = len(x)
    if n < 1024:
        return 0, 0, 0.0
    if not f0 or f0 <= 0:
        f0 = estimate_f0(x, rate)
    if not f0 or f0 <= 0:
        return 0, 0, 0.0
    period = max(4, int(round(rate / f0)))
    L = period * periods
    # 循环体不能超过采样的一半，否则没有空间找"下一块"
    while L * 2 > n * 0.9 and periods > 3:
        periods -= 2
        L = period * periods
    start_min = int(n * min_frac)
    start_max = n - 2 * L
    if start_max <= start_min:
        # 采样太短：退化成"从头循环一个周期"
        return 0, min(period * 4, n // 2), 0.0

    best_s, best_r = start_min, -2.0
    step = max(1, period // 4)
    for s in range(start_min, start_max + 1, step):
        a = x[s:s + L]
        b = x[s + L:s + 2 * L]
        na = float(np.linalg.norm(a))
        nb = float(np.linalg.norm(b))
        if na < 1e-9 or nb < 1e-9:
            continue
        r = float(np.dot(a, b) / (na * nb))
        if r > best_r:
            best_r, best_s = r, s
    return best_s, L, best_r


def make_loop_body(pcm, start, length, rate, xfade_ms=8.0):
    """把 [start, start+length) 做成"首尾能接上"的循环体。

    做法：取 length + xfade 的长度，末尾的 xfade 段与开头段交叉淡化 ——
    这样把它首尾相接时，接缝两侧是同一段波形，听不出断点。
    """
    x = np.asarray(pcm, np.float32)
    n = len(x)
    xf = max(16, int(rate * xfade_ms / 1000.0))
    xf = min(xf, length // 3)
    end = min(start + length + xf, n)
    body = x[start:end].copy()
    if len(body) < length + 8:
        return x[start:min(start + length, n)].copy()
    w = np.linspace(0, 1, xf, dtype=np.float32)
    # 末尾 xf 个样本 与 开头的 xf 个样本 融合
    body[length:length + xf] = body[length:length + xf] * (1 - w) + body[:xf] * w
    return body[:length + xf]


# ---------------------------------------------------------------- 变调
def resample(pcm, rate, semitones, out_rate=44100, target_len=None, loop=True,
             loop_start=0, loop_len=0, fade_tail=0.05, max_sec=None):
    """把一段采样重采样到新的音高，并循环延音到 target_len。

    为什么用"循环"而不是"拉伸"：采样乐器（MIDI 音源）的标准做法就是
    —— 起音用原采样的头，之后在循环点上反复，直到需要的时长。
    直接线性拉伸会把音色拉坏（共振峰跟着移动，听起来像变声）。
    循环保持频谱不变，只是"一直响"，这才是乐器的延音。
    """
    if pcm is None or len(pcm) < 64:
        return None
    ratio = 2.0 ** (semitones / 12.0) * (rate / float(out_rate))
    # 需要的输出长度
    if target_len is None:
        target_len = int(len(pcm) / max(ratio, 1e-6))
    if max_sec:
        target_len = min(target_len, int(max_sec * out_rate))
    if target_len <= 1:
        return None

    # 循环：把 [loop_start, loop_start+loop_len) 反复拼到够长
    if loop and loop_len > 32 and loop_start + loop_len <= len(pcm):
        head = pcm[:loop_start + loop_len]
        body = pcm[loop_start:loop_start + loop_len]
        need = int(target_len * ratio) - len(head) + 8
        if need > 0:
            reps = need // loop_len + 1
            ext = np.tile(body, reps)
            # 循环接缝做 4ms 交叉淡化，避免"咔"
            xf = max(16, int(0.004 * rate))
            if len(ext) > xf * 2:
                w = np.linspace(0, 1, xf, dtype=np.float32)
                for i in range(1, reps):
                    j = i * loop_len
                    if j + xf < len(ext):
                        ext[j:j + xf] = ext[j:j + xf] * w + body[:xf] * (1 - w)
            src = np.concatenate([head, ext])
        else:
            src = head
    else:
        src = pcm

    # 线性插值重采样
    n_out = target_len
    pos = np.arange(n_out, dtype=np.float64) * ratio
    valid = pos < len(src) - 1
    if not valid.any():
        return None
    n_ok = int(np.argmax(~valid)) if not valid.all() else n_out
    pos = pos[:n_ok]
    i0 = pos.astype(np.int64)
    fr = (pos - i0).astype(np.float32)
    out = src[i0] * (1 - fr) + src[np.minimum(i0 + 1, len(src) - 1)] * fr
    out = out.astype(np.float32)
    if len(out) < n_out:
        out = np.concatenate([out, np.zeros(n_out - len(out), np.float32)])

    # 尾部软化，避免硬切
    if fade_tail > 0:
        k = min(int(fade_tail * out_rate), len(out) // 3)
        if k > 8:
            out[-k:] *= np.linspace(1, 0, k, dtype=np.float32) ** 0.5
    return out


if __name__ == '__main__':
    sb = SoundBank()
    for prog, name in ((0, '钢琴'), (73, '长笛'), (110, '弦乐'), (14, '马林巴')):
        r = sb.pick(prog, 60)
        if r:
            w = sb.waves.get(r['wl'])
            print(f'  {name}(prog {prog}): 波形 {r["wl"]} 键 {r["kmin"]}-{r["kmax"]} '
                  f'基音 {r["unity"]} 循环 {r["loop"]} '
                  f'样本 {len(w["pcm"]) / w["rate"]:.2f}s @{w["rate"]}Hz')
