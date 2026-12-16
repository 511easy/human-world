"""《破晓征途》—— d 小调 · ♩=72 · 4/4 · 90 小节 · 300.000 秒。

这份文件是**全曲唯一的内容源**（和 `69-全球历朝历代便签/src/cards.py` 一样的地位）：
音高、时值、力度、配器全在下面写成数据，MIDI 与音频都由它生成。

为什么能精确到样本：72 BPM 的 4/4，一小节 = 4×60/72 = **3.3333… 秒**。
用户给出的五个段落边界 70 / 140 / 210 / 250 / 300 秒，**全部落在小节线上**：

    70 s  = 21 小节
    140 s = 42 小节
    210 s = 63 小节
    250 s = 75 小节
    300 s = 90 小节

这不是巧合，是 70/3.3333 恰好整除。所以整曲按 90 小节写成，
段落切换不需要"切在第 139.8 秒"那种近似。

旋律取自用户给的简谱（1=F 的 d 小调记法，6=D）：
    主题      6 7 1 2 | 3 — 2 1 | 6 7 1 3 | 2 — — —
              6 7 1 2 | 3 5 3 2 | 1 7 6 3 | 6 — — —
    高潮      3 5 6 5 | 3 — 2 3 | 5 6 1' 6 | 5 — — —
              3 5 6 5 | 3 5 2 3 | 1 7 6 3 | 6 — — —
下面的 THEME / CLIMAX 就是这两段逐字的 MIDI 化，一个音都没改。
"""
import os
import sys
import zlib

import numpy as np
from mido import Message, MidiFile, MidiTrack, MetaMessage

# ============================================================ 时间网格
BPM = 72.0
BEAT = 60.0 / BPM                 # 0.833333 s
BAR = 4 * BEAT                    # 3.333333 s
N_BARS = 101
# 101 小节 = 336.6667 s，再加 0.3333 s 的收尾余韵 = **337.000 s = 5:37**
# 视频也是 337.000 s（10110 帧 @30fps），两边逐帧对齐。
MUSIC_END = N_BARS * BAR          # 336.6667
TAIL = 337.0 - MUSIC_END          # 0.3333
TOTAL = MUSIC_END + TAIL          # 337.0000
TPB = 480                         # 每拍的 tick
T_BAR = TPB * 4                   # 1920

assert abs(TOTAL - 337.0) < 1e-9, TOTAL

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, '.build')


# ============================================================ 音名
_PC = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def m(name):
    """'Bb2' / 'F#4' -> MIDI。"""
    pc = _PC[name[0]]
    i = 1
    while i < len(name) and name[i] in '#b':
        pc += 1 if name[i] == '#' else -1
        i += 1
    return 12 * (int(name[i:]) + 1) + pc


# ============================================================ 段落
# 总长从 5:00 改到 5:37，各段按时长等比展开（比例 337/300 = 1.123）。
#
# 这里改成**段落相对小节**（每段用 S0/S1 表示自己的首末小节），不再硬编码
# 绝对小节号。原来的写法把 43、51、59 直接写在函数里，一旦总长变化，
# 所有段落边界和 `sec_C()` 里的调用全部要手工对齐 —— 那是错误的来源。
SECTIONS = [
    ('A',  1, 23, '铺垫 · 安静蓄力'),
    ('B',  24, 31, '主题第一遍 · 圆号'),
    ('B2', 32, 39, '主题第二遍 · 小提琴叠加'),
    ('T',  40, 45, '过渡 · 抬升'),
    ('C',  46, 53, '高潮一 · 合唱与铜管齐鸣'),
    ('C2', 54, 61, '高潮二 · 声部加厚'),
    ('C3', 62, 66, '高潮收束 · 骤然收住'),
    ('D',  67, 76, '回落 · 独奏小提琴变奏'),
    ('D2', 77, 80, '再蓄力'),
    ('E',  81, 89, '终段 · 主题全奏'),
    ('E2', 90, 94, '终段顶峰'),
    ('E3', 95, 101, '终止 · 低音 6 长音收束'),
]

SEC = {code: (b0, b1) for code, b0, b1, _d in SECTIONS}
assert SECTIONS[-1][2] == N_BARS, SECTIONS[-1][2]

SECTION_OF = {}
for _s in SECTIONS:
    for b in range(_s[1], _s[2] + 1):
        SECTION_OF[b] = _s[0]

# 力度曲线：(段, 首小节力度, 末小节力度)。段内线性。
# 这是全曲的"呼吸"—— 报告的"结构"一节直接引用这张表。
#
# 这张表改过一版。第一版 A 段收到 0.56、B 段只到 0.63，实测出来
# **B 段（主题第一遍）比 A 段还轻 0.9 dB** —— 主题进来了反而更小声，
# 和"旋律浮现，慢慢抬升"正好相反。原因不是配器：A 段末尾有 4 小节定音鼓
# 滚奏，把 A 的 RMS 顶上去了，而 B 只有圆号一条旋律线。
# 现在把 A 的末端压低（0.50），B 从 0.62 起，B2 推到 0.90，
# 各段之间留出**听得出来**的台阶。
DYNAMICS = {
    'A':  (0.24, 0.50),
    'B':  (0.62, 0.72),
    'B2': (0.78, 0.90),
    'T':  (0.90, 1.00),
    'C':  (1.00, 1.00),
    'C2': (1.00, 1.00),
    'C3': (1.00, 0.94),
    'D':  (0.34, 0.42),
    'D2': (0.42, 0.84),
    'E':  (0.90, 0.96),
    'E2': (1.00, 1.00),
    'E3': (0.96, 0.26),
}


def intensity(bar):
    """第 bar 小节（1 起，可为小数）的整体力度 0..1。"""
    bar = max(1, min(N_BARS, int(bar)))
    code = SECTION_OF[bar]
    b0, b1 = [(s[1], s[2]) for s in SECTIONS if s[0] == code][0]
    a, z = DYNAMICS[code]
    if b1 == b0:
        return z
    return a + (z - a) * (bar - b0) / (b1 - b0)


# ============================================================ 和声
# 每个和弦给出五个音区的**具体音高**，不让代码去猜声部位置。
# bass 走 MIDI 34—45（44—110 Hz），再低就是听不见而只会糊掉的那一带。
CH = {
    'Dm': dict(bass=38, low=[50, 57], mid=[62, 65, 69], high=[74, 77], top=81),
    'Bb': dict(bass=34, low=[46, 53], mid=[58, 62, 65], high=[70, 74], top=77),
    'F':  dict(bass=41, low=[48, 53], mid=[53, 57, 60], high=[65, 69], top=72),
    'C':  dict(bass=36, low=[48, 55], mid=[60, 64, 67], high=[72, 76], top=79),
    'Gm': dict(bass=43, low=[50, 55], mid=[55, 58, 62], high=[67, 70], top=74),
    'A':  dict(bass=45, low=[52, 57], mid=[57, 61, 64], high=[69, 73], top=76),
    'A5': dict(bass=45, low=[52, 57], mid=[57, 64], high=[69, 76], top=81),
    'D5': dict(bass=38, low=[50, 57], mid=[62, 69], high=[74, 81], top=86),
}

# 101 小节逐小节的和弦（1 起），与 SECTIONS 的分段严格对齐。
_BARS = (
    # A 1–23 铺垫（末两小节留白，为圆号让路）
    ['Dm'] * 4 + ['Dm', 'F', 'Bb', 'C']
    + ['Dm', 'Dm', 'Bb', 'A']
    + ['Dm', 'Bb', 'F', 'C']
    + ['Dm', 'Bb', 'Gm', 'A']
    + ['D5', 'Dm', 'Dm']
    # B 24–31 主题第一遍
    + ['Dm', 'Dm', 'Bb', 'C', 'Dm', 'F', 'Gm', 'A5']
    # B2 32–39 主题第二遍
    + ['Dm', 'Dm', 'Bb', 'C', 'Dm', 'F', 'Gm', 'A5']
    # T 40–45 过渡（44 全奏重击落在 Bb，45 上行扫进高潮）
    + ['Dm', 'Bb', 'C', 'Dm', 'Bb', 'D5']
    # C 46–53 高潮一
    + ['Dm', 'F', 'Bb', 'C'] * 2
    # C2 54–61 高潮二
    + ['Dm', 'F', 'Gm', 'A'] * 2
    # C3 62–66 高潮收束（66 一击后停）
    + ['Dm', 'F', 'Bb', 'C', 'Dm']
    # D 67–76 回落
    + ['Dm', 'Dm', 'Bb', 'C', 'Dm', 'F', 'Gm', 'A', 'Dm', 'Bb']
    # D2 77–80 再蓄力
    + ['Dm', 'Bb', 'Gm', 'A']
    # E 81–89 终段全奏
    + ['Dm', 'Dm', 'Bb', 'C', 'Dm', 'F', 'Gm', 'A', 'D5']
    # E2 90–94 顶峰
    + ['Dm', 'F', 'Bb', 'C', 'Dm']
    # E3 95–101 收束
    + ['Dm'] * 7
)
CHORDS = {i + 1: c for i, c in enumerate(_BARS)}
assert len(_BARS) == N_BARS, len(_BARS)


# ============================================================ 旋律（用户简谱逐字）
# (时值拍, 音名)。每 4 个时值凑一小节。
THEME = [
    (1.5, 'D4'), (0.5, 'E4'), (1, 'F4'), (1, 'G4'),        # 6·7 1 2
    (2, 'A4'), (1, 'G4'), (1, 'F4'),                       # 3 — 2 1
    (1.5, 'D4'), (0.5, 'E4'), (1, 'F4'), (1, 'A4'),        # 6·7 1 3
    (4, 'G4'),                                             # 2 — — —
    (1.5, 'D4'), (0.5, 'E4'), (1, 'F4'), (1, 'G4'),        # 6·7 1 2
    (1, 'A4'), (1, 'C5'), (1, 'A4'), (1, 'G4'),            # 3 5 3 2
    (1, 'F4'), (1, 'E4'), (1, 'D4'), (1, 'A3'),            # 1 7 6 3
    (4, 'D4'),                                             # 6 — — —
]

CLIMAX = [
    (1, 'A4'), (1, 'C5'), (1, 'D5'), (1, 'C5'),            # 3 5 6 5
    (2, 'A4'), (1, 'G4'), (1, 'A4'),                       # 3 — 2 3
    (1, 'C5'), (1, 'D5'), (1, 'F5'), (1, 'D5'),            # 5 6 1' 6
    (4, 'C5'),                                             # 5 — — —
    (1, 'A4'), (1, 'C5'), (1, 'D5'), (1, 'C5'),            # 3 5 6 5
    (1, 'A4'), (1, 'C5'), (1, 'G4'), (1, 'A4'),            # 3 5 2 3
    (1, 'F4'), (1, 'E4'), (1, 'D4'), (1, 'A3'),            # 1 7 6 3
    (4, 'D4'),                                             # 6 — — —
]


def bars_of(phrase):
    """把 (时值拍, 音名) 序列切成小节：返回 [[(拍偏移, 时值, midi)] * k] * 4]。"""
    out, cur, acc = [], [], 0.0
    for dur, name in phrase:
        if acc >= 4.0 - 1e-9:
            out.append(cur)
            cur, acc = [], 0.0
        cur.append((acc, dur, name))
        acc += dur
    if cur:
        out.append(cur)
    return out


THEME_BARS = bars_of(THEME)
CLIMAX_BARS = bars_of(CLIMAX)
assert len(THEME_BARS) == 8 and len(CLIMAX_BARS) == 8


# ============================================================ 声部
# gm：仅供导出 MIDI 时标注音色；stem：渲染分轨；pan：0–127（64 居中）
#
# 这一版按**真实乐器**拆声部。第一版有 `brs`（GM 的"铜管齐奏"）这个虚拟声部，
# 音域要求 41–72，20 个半音 —— 真实铜管没有任何一件能这样奏，真采样上等于
# 让它变调 19 个半音。GM 的"万能齐奏"是合成器幻觉，采样库里不存在。
PARTS = {
    'cb':   dict(gm=43, stem='strings', pan=58,  vol=104, name='低音大提琴'),
    'vc':   dict(gm=42, stem='strings', pan=52,  vol=100, name='大提琴'),
    'vla':  dict(gm=41, stem='strings', pan=44,  vol=92,  name='中提琴'),
    'vln2': dict(gm=48, stem='strings', pan=80,  vol=88,  name='小提琴 II'),
    'vln1': dict(gm=48, stem='strings', pan=96,  vol=96,  name='小提琴 I'),
    'trem': dict(gm=44, stem='strings', pan=88,  vol=80,  name='弦乐震音'),
    'svln': dict(gm=40, stem='strings', pan=104, vol=100, name='独奏小提琴'),
    'hn':   dict(gm=60, stem='horn',    pan=74,  vol=100, name='圆号'),
    'tpt':  dict(gm=56, stem='brass',   pan=90,  vol=92,  name='小号'),
    'tbn':  dict(gm=57, stem='brass',   pan=58,  vol=98,  name='长号'),
    'tba':  dict(gm=58, stem='brass',   pan=48,  vol=96,  name='大号'),
    'chA':  dict(gm=52, stem='choir',   pan=70,  vol=104, name='合唱 Aah'),
    'chO':  dict(gm=53, stem='choir',   pan=48,  vol=88,  name='合唱 Ooh'),
    'brs':  dict(gm=61, stem='brass',   pan=80,  vol=78,  name='铜管齐奏（逻辑声部）'),
    'timp': dict(gm=47, stem='perc',    pan=64,  vol=104, name='定音鼓'),
    'drum': dict(gm=0,  stem='drums',   pan=64,  vol=104, name='大鼓与吊镲', drum=True),
    'harp': dict(gm=46, stem='color',   pan=38,  vol=88,  name='竖琴'),
    'pad':  dict(gm=89, stem='color',   pan=64,  vol=52,  name='氛围垫'),
    'glk':  dict(gm=9,  stem='color',   pan=100, vol=72,  name='钟琴'),
}

# 每个 stem 单独渲染成一个音频，所以每个 stem 内部各声部从 0 号通道顺序排；
# 鼓固定 9 号（General MIDI 的鼓通道）。
_CH_OF = {}
for _stem in sorted({p['stem'] for p in PARTS.values()}):
    _n = 0
    for _k, _p in PARTS.items():
        if _p['stem'] != _stem:
            continue
        if _p.get('drum'):
            _CH_OF[_k] = 9
        else:
            _CH_OF[_k] = _n
            _n += 1
    assert _n <= 9, (_stem, _n)

# 鼓组音高（General MIDI Drum）。现在只作为**语义标记**用：
# 打击乐由 `perc.py` 从 VSCO 的真实采样里取，不再交给 MIDI 鼓通道。
D_BD1, D_BD2 = 36, 35      # Bass Drum
D_TOMLOW = 41
D_CRASH1, D_CRASH2 = 49, 57
D_CHINA = 52
D_SUSP = 55


# ============================================================ 音域约束
# 每个声部**实测**的可奏音域。注意：这是**真实音高**，不是文件名里的数字。
#
# 这里踩过一个大坑，必须记下来：
# 第一版这张表是从文件名抄的（`VlnEns_susVib_A3.wav` → 以为最高到 D5），
# 于是把圆号"修"到 33–65、长号"修"到 22–53，还自以为在按乐器实际音域配器。
# 用 `calibrate.py` 量了基频才发现：**VSCO 的文件名比实际音高低一个八度**
# （标 A3 的采样实测 440 Hz = A4）。真实音域是：
#
#     圆号 A1–F5（33–77）    小号 F3–C6（53–84）
#     长号 A#1–F4（34–65）   大提琴 C2–F5（36–77）
#     中提琴 C3–D6（48–86）  小提琴 G3–D6（55–86）
#     低音提琴 F#1–B3（30–59）
#
# 也就是说：**用户给的谱子原来的音域基本是对的**，是我那张错表把它改坏了。
# 教训与 `check_melody` 那次一样 —— 从"看起来像真"的来源抄数，比没有数更危险。
LIB_RANGE = {
    'cb':   (30, 59),    # Solo Contrabass   F#1–B3
    'vc':   (36, 77),    # Cello Section     C2–F5
    'vla':  (48, 86),    # Viola Section     C3–D6
    'vln2': (55, 86),    # Violin Section    G3–D6
    'vln1': (55, 86),
    'trem': (55, 86),
    'svln': (55, 96),    # Solo Violin       G3–C7（这批录音命名是准的）
    'hn':   (33, 77),    # F Horn sus        A1–F5
    'tpt':  (53, 84),    # Trumpet sus       F3–C6
    'tbn':  (34, 65),    # Tenor Trombone    A#1–F4
    'tba':  (29, 62),    # Tuba sus          F1–D4
    'brs':  (33, 84),    # 铜管齐奏是逻辑声部，渲染时按音高分给圆号/小号/长号
    'chA':  (56, 80),    # 女声 ah：S C4–F#5 ∪ A A#3–E5（含 2 半音余量）
    'chO':  (56, 80),
    'timp': (0, 127),
    'drum': (0, 127),
    'harp': (0, 127),
    'pad':  (0, 127),
    'glk':  (0, 127),
}


def fit_events(max_repitch=3):
    """把写出的事件按乐器音域整段归位，并返回报告。

    规则（按优先级）：

      1. 段内所有音都落在音域内 → 不动；
      2. 只差 **≤3 个半音** → 不动，交给采样器变调（真乐器在这个范围内
         也是"把位往上挪一点"，音色可接受）；
      3. 差得更多 → 整段移八度，直到落进去。

    粒度是**声部 × 段落**，不是单个音。逐音归位会让旋律在句中跳八度，
    那比越界更难听。这也是真实编曲的做法：一个乐句在一个把位上奏完。
    """
    reports = []
    by = {}
    for e in EV:
        sec = SECTION_OF[e['tick'] // T_BAR + 1]
        by.setdefault((e['part'], sec), []).append(e)
    for (part, sec), evs in by.items():
        lo, hi = LIB_RANGE.get(part, (0, 127))
        notes = [e['note'] for e in evs]
        nlo, nhi = min(notes), max(notes)
        if nlo >= lo - max_repitch and nhi <= hi + max_repitch:
            reports.append((part, sec, 0, nlo, nhi, 'ok'))
            continue
        best_k, bestcost = 0, 10 ** 9
        for k in (0, -1, 1, -2, 2, -3, 3):
            a, b = nlo + 12 * k, nhi + 12 * k
            if a >= lo - max_repitch and b <= hi + max_repitch:
                if abs(k) < bestcost:
                    best_k, bestcost = 12 * k, abs(k)
        if bestcost < 10 ** 9:
            for e in evs:
                e['note'] += best_k
            reports.append((part, sec, best_k, nlo + best_k, nhi + best_k, 'shift'))
        else:
            # 段内跨度本身就超过乐器音域：只能压到最近的边界，照实报告
            for e in evs:
                e['note'] = min(max(e['note'], lo), hi)
            reports.append((part, sec, 0, nlo, nhi, 'clip!'))
    return reports



# ============================================================ 事件表
EV = []      # 音符
CC = []      # (part, tick, controller, value)


def shift_for(part, notes):
    """（保留的工具函数）给一组音找共同的八度位移。现已不用在写谱阶段 ——
    归位统一由 `fit_events` 按"声部 × 段落"做，见那里的说明。"""
    lo, hi = LIB_RANGE.get(part, (0, 127))
    notes = [m(x) if isinstance(x, str) else x for x in notes]
    if all(lo <= n <= hi for n in notes):
        return 0
    best, bestcost = 0, 10 ** 9
    for k in (0, -1, 1, -2, 2, -3, 3):
        cand = [n + 12 * k for n in notes]
        if all(lo <= c <= hi for c in cand):
            cost = abs(k)
            if cost < bestcost:
                best, bestcost = 12 * k, cost
    return best


def N(part, bar, beat, dur, note, vel=None, acc=1.0, shift=0):
    """写一个**单音**。写的音高就是谱面音高，不做音域归位（交给 fit_events）。"""
    p = PARTS[part]
    v = (p['vol'] if vel is None else vel) * acc
    mi = (m(note) if isinstance(note, str) else note) + shift
    EV.append(dict(part=part, tick=int(round((bar - 1) * T_BAR + beat * TPB)),
                   dur=max(1, int(round(dur * TPB))),
                   note=int(mi),
                   vel=max(1, min(127, int(round(v))))))


def NCH(part, bar, beat, dur, notes, vel=None, acc=1.0):
    """写一个**和弦**。原样写入，不做音域归位。"""
    p = PARTS[part]
    v = (p['vol'] if vel is None else vel) * acc
    for x in notes:
        mi = m(x) if isinstance(x, str) else x
        EV.append(dict(part=part, tick=int(round((bar - 1) * T_BAR + beat * TPB)),
                       dur=max(1, int(round(dur * TPB))),
                       note=int(mi),
                       vel=max(1, min(127, int(round(v))))))


def MEL(part, bar, phrase_bars, from_bar=0, vel=None, acc=1.0, shift=0):
    """把整段旋律摆到 bar 起。phrase_bars 是 bars_of() 的结果。"""
    for i, bnotes in enumerate(phrase_bars):
        for beat, dur, name in bnotes:
            N(part, bar + i, beat, dur, m(name) + shift, vel=vel, acc=acc)


def MEL_PART(part, bar, phrase_bars, idx, vel=None, acc=1.0, shift=0):
    """只摆 phrase_bars 里的第 idx 小节。"""
    for beat, dur, name in phrase_bars[idx]:
        N(part, bar, beat, dur, m(name) + shift, vel=vel, acc=acc)


def HELD(part, b0, b1, key, vel=None, acc=1.0, beat=0.0, dur=None):
    """从 b0 到 b1 按住 key(bar) 返回的若干音；相同音高自动连成一条长音。"""
    run, prev, start = [], None, None
    for bar in range(b0, b1 + 1):
        notes = tuple(sorted(key(bar)))
        if notes != prev:
            if prev is not None:
                d = (dur if dur is not None else (bar - start) * 4)
                for x in prev:
                    N(part, start, beat, d, x, vel=vel, acc=acc)
            prev, start = notes, bar
    if prev is not None:
        d = (dur if dur is not None else (b1 + 1 - start) * 4)
        for x in prev:
            N(part, start, beat, d, x, vel=vel, acc=acc)


def OSTIN(part, b0, b1, lo_fn, hi_fn, vel=None, div=4, accent_first=True, avoid=None):
    """固定音型（史诗弦乐的推进织体）。

    **div 从 8 改成 4**，这是修"机枪"的关键。
    实测：八分音符在 72 BPM 下是 0.417 s，而 VSCO 的 spiccato 采样有 1.208 s。
    我的采样器拿 1.208 s 的采样去凑 0.417 s —— 自然衰减被硬切，每小节同一个
    音高重复 8 次，就是"哒哒哒哒"的机关枪。改成四分音符（0.833 s）后，
    采样自己的衰减来得及走完，重复率也降一半。

    `avoid`：{小节 -> 旋律音 MIDI 集合}，与旋律相差 ≤1 半音的伴奏音换成同和弦的
    另一个音。这是编曲规则：旋律唱 E4 时伴奏停在 F4，两个半音打架，旋律就没了。
    """
    step = 4.0 / div
    for bar in range(b0, b1 + 1):
        ch = CH[CHORDS[bar]]
        pool = sorted(set(ch['mid'] + ch['high'] + [ch['bass'] + 12]))
        mel = avoid.get(bar, set()) if avoid else set()
        for i in range(div):
            x = lo_fn(bar) if i % 2 == 0 else hi_fn(bar)
            if mel and any(abs(x - mm) <= 1 for mm in mel):
                cand = [y for y in pool if not any(abs(y - mm) <= 1 for mm in mel)]
                if cand:
                    x = min(cand, key=lambda y: abs(y - x))
            a = 1.0 if (i == 0 or not accent_first) else 0.88
            # dur 给足 0.98 个时值，让采样自然衰减走完，不做硬切
            N(part, bar, i * step, step * 0.98, x, vel=vel, acc=a)


def nudge(x, mel, pool, max_move=7):
    """把一个和声音推到不和旋律撞半音的位置（只在 `pool` 里找）。

    编曲上的规矩：旋律是**前景**，和声与固定音型是**背景**。背景音与前景音
    相差小二度时，前景会被"打颤"掩掉。人耳对 200–800 Hz 的小二度最敏感，
    而这一段正好是弦乐与圆号的主区。
    """
    if not mel:
        return x
    if not any(abs(x - mm) <= 1 for mm in mel):
        return x
    cand = [y for y in pool
            if not any(abs(y - mm) <= 1 for mm in mel) and abs(y - x) <= max_move]
    if not cand:
        cand = [y for y in pool if not any(abs(y - mm) <= 1 for mm in mel)]
    return min(cand, key=lambda y: abs(y - x)) if cand else x


def melody_map_span(phrase_bars, b0, b1=None, bars_idx=None):
    """把旋律展开成 {绝对小节 -> {MIDI}}，供 OSTIN 避让。

    `bars_idx`：这一段实际用的是 phrase_bars 的哪几小节（默认全用）。
    必须传：`climax_phrase(51, [4,5,6,7])` 里第 51 小节唱的是
    CLIMAX_BARS[4]，不是 CLIMAX_BARS[0] —— 少了这个参数，避让会对着
    错误的旋律去躲，等于没躲。
    """
    idx = bars_idx if bars_idx is not None else list(range(len(phrase_bars)))
    out = {}
    for pos, bi in enumerate(idx):
        bnotes = phrase_bars[bi]
        for beat, dur, name in bnotes:
            bar = b0 + pos
            midi = m(name)
            t1 = beat + dur
            out.setdefault(bar, set()).add(midi)
            for extra in range(1, int(np.ceil(t1 / 4.0 - 1e-9))):
                out.setdefault(bar + extra, set()).add(midi)
    return out


def ROLL(part, b0, beat0, b1, beat1, note, div=16, v0=40, v1=110):
    """定音鼓滚奏：从 (b0,beat0) 滚到 (b1,beat1)，力度线性上升。"""
    step = 4.0 / div
    t0 = (b0 - 1) * 4 + beat0
    t1 = (b1 - 1) * 4 + beat1
    n = max(1, int((t1 - t0) / step))
    for i in range(n):
        t = t0 + i * step
        bar = int(t // 4) + 1
        beat = t - (bar - 1) * 4
        v = v0 + (v1 - v0) * (i / max(1, n - 1))
        N(part, bar, beat, step * 0.9, note, vel=v)


def CHORD_HIT(bar, beat, dur, key, parts, vel):
    """一组声部同时打一个和弦。"""
    ch = CH[key]
    for p, notes in parts.items():
        for x in notes:
            N(p, bar, beat, dur, x, vel=vel)


def SWELL(b0, b1, v0=40, v1=104, step=1.0):
    """镲滚（cymbal swell）：每拍一下柔击吊镲，力度线性上升。

    为什么需要它：史诗配乐里几乎所有"段落接缝"都有一个镲滚，它不是装饰，
    是把观众从一个力度带到下一个力度的桥。这里也是整曲 8 kHz 以上能量的主要来源
    —— 弦乐与铜管的采样在 8 kHz 以上本来就是空的（实测 0.006%），
    而合成吊镲有 22%，正好互补。
    """
    t = (b0 - 1) * 4.0
    end = (b1 - 1) * 4.0 + 4.0
    n = max(1, int((end - t) / step))
    for i in range(n):
        tt = t + i * step
        bar = int(tt // 4) + 1
        beat = tt - (bar - 1) * 4
        v = v0 + (v1 - v0) * (i / max(1, n - 1))
        N('drum', bar, beat, step * 1.2, D_SUSP, vel=v)


# ============================================================ A 段：铺垫
def sec_A():
    """A 段：铺垫。全段无旋律，只有持续音与渐强。"""
    a0, a1 = SEC['A']                     # 1–23
    HELD('cb', a0, a1, lambda b: [CH[CHORDS[b]]['bass']], vel=78)
    HELD('vc', a0, a1, lambda b: CH[CHORDS[b]]['low'], vel=44)
    HELD('pad', a0, a1, lambda b: CH[CHORDS[b]]['mid'][1:], vel=34)
    HELD('vla', a0 + 8, a1, lambda b: CH[CHORDS[b]]['mid'][1:], vel=42)
    HELD('vln2', a0 + 12, a1 - 1, lambda b: [CH[CHORDS[b]]['high'][0]], vel=40)
    HELD('trem', a0 + 16, a1, lambda b: CH[CHORDS[b]]['high'], vel=46)

    # 定音鼓：每 4 小节一下极轻的，第 17 小节起滚奏
    for bar in range(a0, a0 + 17, 4):
        N('timp', bar, 0, 2.0, CH[CHORDS[bar]]['bass'] + 12, vel=52)
    ROLL('timp', a0 + 16, 2.0, a1, 3.6, CH['Dm']['bass'] + 12, div=16, v0=34, v1=78)
    # 镲滚：把 0:00 的静带到主题进来
    SWELL(a0 + 16, a1, v0=16, v1=64, step=1.0)

    # 独奏小提琴：下行长音，只做"预告"，不奏主题
    for off, note, dur, beat in ((12, 'A4', 4, 0), (13, 'G4', 2, 2),
                                 (14, 'F4', 4, 0), (15, 'F4', 2, 2),
                                 (16, 'E4', 4, 0), (18, 'D4', 4, 0)):
        N('svln', a0 + off, beat, dur, note, vel=62)

    # 钟琴：两下极轻的点，给"空灵"
    N('glk', a0, 0, 6, 'D6', vel=34)
    N('glk', a0 + 12, 0, 6, 'A5', vel=30)


# ============================================================ B 段：主题
def sec_B(b0, with_vln1):
    """主题 8 小节。第一遍只有圆号，第二遍加小提琴与推进。"""
    MEL('hn', b0, THEME_BARS, vel=88 if not with_vln1 else 92)
    if with_vln1:
        MEL('vln1', b0, THEME_BARS, vel=76)
        MEL('vla', b0, THEME_BARS, vel=52, shift=-12)
    HELD('cb', b0, b0 + 7, lambda b: [CH[CHORDS[b]]['bass']],
         vel=68 if not with_vln1 else 76)
    HELD('vc', b0, b0 + 7, lambda b: CH[CHORDS[b]]['low'],
         vel=52 if not with_vln1 else 62)
    HELD('vla', b0, b0 + 7, lambda b: CH[CHORDS[b]]['mid'][:2],
         vel=46 if not with_vln1 else 56)
    HELD('vln2', b0, b0 + 7, lambda b: CH[CHORDS[b]]['high'],
         vel=42 if not with_vln1 else 52)
    HELD('pad', b0, b0 + 7, lambda b: CH[CHORDS[b]]['mid'][1:], vel=34)
    if with_vln1:
        HELD('chO', b0 + 2, b0 + 7, lambda b: CH[CHORDS[b]]['mid'][:2], vel=50)
        for bar in range(b0, b0 + 6, 2):
            N('timp', bar, 0, 2.0, CH[CHORDS[bar]]['bass'] + 12, vel=62)
        ROLL('timp', b0 + 6, 0, b0 + 7, 3.5, CH['Dm']['bass'] + 12,
             div=16, v0=40, v1=90)
        OSTIN('vc', b0 + 4, b0 + 7,
              lambda b: CH[CHORDS[b]]['bass'] + 12,
              lambda b: CH[CHORDS[b]]['low'][1], vel=54)
    else:
        for bar in (b0, b0 + 4):
            N('timp', bar, 0, 2.0, CH[CHORDS[bar]]['bass'] + 12, vel=48)
        ROLL('timp', b0 + 7, 2.0, b0 + 7, 3.9, CH['Dm']['bass'] + 12,
             div=16, v0=34, v1=62)


# ============================================================ T 段：抬升
def sec_T():
    """过渡：铜管上行模进，把力度从 0.9 推到 1.0。"""
    t0, t1 = SEC['T']                     # 40–45
    asc = [
        ['D4', 'F4', 'G4', 'F4'],
        ['F4', 'A4', 'Bb4', 'A4'],
        ['G4', 'A4', 'C5', 'A4'],
        ['A4', 'C5', 'D5', 'C5'],
    ]
    for i, bar in enumerate(range(t0, t0 + 4)):
        for j, note in enumerate(asc[i]):
            N('tpt', bar, j, 1.0, note, vel=86)
            N('hn', bar, j, 1.0, m(note) - 12, vel=84)

    # 全奏重击：接高潮
    CHORD_HIT(t0 + 4, 0, 4.0, 'Bb', {
        'tpt': [74, 77, 81], 'hn': [62, 65, 69], 'tbn': [50, 57], 'tba': [38],
        'chA': [62, 69, 74], 'vln1': [74, 81],
        'vln2': [74, 77], 'vla': [62, 65, 69], 'vc': [50, 57], 'cb': [38],
    }, vel=104)

    OSTIN('vla', t0, t0 + 3, lambda b: CH[CHORDS[b]]['mid'][0],
          lambda b: CH[CHORDS[b]]['mid'][-1], vel=64)
    OSTIN('vln2', t0, t0 + 3, lambda b: CH[CHORDS[b]]['high'][0],
          lambda b: CH[CHORDS[b]]['high'][1], vel=62)
    HELD('vc', t0, t0 + 3, lambda b: CH[CHORDS[b]]['low'], vel=68)
    HELD('cb', t0, t0 + 3, lambda b: [CH[CHORDS[b]]['bass']], vel=86)
    HELD('pad', t0, t0 + 4, lambda b: CH[CHORDS[b]]['mid'][1:], vel=40)
    ROLL('timp', t0 + 1, 0, t0 + 4, 4.0, CH['Dm']['bass'] + 12, div=16, v0=38, v1=112)
    SWELL(t0, t0 + 4, v0=26, v1=96, step=1.0)
    N('chO', t0 + 2, 0, 8, 62, vel=52)
    N('chO', t0 + 2, 0, 8, 69, vel=50)
    N('chA', t0 + 3, 0, 4, 69, vel=64)
    N('chA', t0 + 3, 0, 4, 74, vel=62)
    N('drum', t0 + 4, 0, 2, D_CRASH1, vel=100)
    N('drum', t0 + 4, 0, 2, D_BD1, vel=106)
    # 最后一小节留一个上行扫，把气口交给高潮
    for j, note in enumerate(('D4', 'F4', 'A4', 'D5')):
        N('vln1', t1, j, 1.0, note, vel=70 + j * 6)


# ============================================================ C 段：高潮
def climax_phrase(b0, bars_idx, force, extra=False):
    """把 CLIMAX 的指定小节摆到 b0，全套乐器。

    声部分工按真实管弦乐来，不是"所有乐器都奏同一个音"：

      · **圆号奏原八度** —— 旋律主体，圆号最舒服的音区正好在这里。
      · **小号上八度** —— 用户要求"小号呐喊"，高八度才是呐喊。
      · **小提琴 I 叠原八度** —— 把旋律拉亮。
      · 加厚时才让 vln2 上八度、钟琴上两个八度做闪光。
    """
    av = melody_map_span(CLIMAX_BARS, b0, bars_idx=bars_idx)
    for i, bi in enumerate(bars_idx):
        bar = b0 + i
        MEL_PART('tpt', bar, CLIMAX_BARS, bi, vel=int(100 * force), shift=12)
        MEL_PART('hn', bar, CLIMAX_BARS, bi, vel=int(104 * force))
        for beat, dur, name in CLIMAX_BARS[bi]:
            N('chA', bar, beat, dur, name, vel=int(94 * force))
            N('vln1', bar, beat, dur, name, vel=int(92 * force))
            if extra:
                N('vln2', bar, beat, dur, m(name) + 12, vel=int(80 * force))
                N('glk', bar, beat, dur, m(name) + 24, vel=int(46 * force))
        ch = CH[CHORDS[bar]]
        for x in (ch['mid'][0], ch['mid'][-1]):
            N('tbn', bar, 0, 4, x, vel=int(96 * force))
        N('tba', bar, 0, 4, ch['bass'], vel=int(96 * force))
        N('chO', bar, 0, 4, ch['mid'][0], vel=int(70 * force))
        N('chO', bar, 0, 4, ch['high'][0], vel=int(64 * force))
        OSTIN('vla', bar, bar, lambda b: CH[CHORDS[b]]['mid'][0],
              lambda b: CH[CHORDS[b]]['mid'][1], vel=int(78 * force), avoid=av)
        OSTIN('vc', bar, bar, lambda b: CH[CHORDS[b]]['bass'] + 12,
              lambda b: CH[CHORDS[b]]['low'][1], vel=int(82 * force), avoid=av)
        HELD('vln2', bar, bar, lambda b: CH[CHORDS[b]]['high'], vel=int(62 * force))
        HELD('cb', bar, bar, lambda b: [CH[CHORDS[b]]['bass']], vel=int(92 * force))
        N('timp', bar, 0, 1.6, ch['bass'] + 12, vel=int(104 * force))
        N('timp', bar, 2, 1.4, ch['low'][1], vel=int(88 * force))
        N('drum', bar, 0, 1.0, D_BD1, vel=int(104 * force))
        N('drum', bar, 2, 1.0, D_BD1 if bar % 2 else D_BD2, vel=int(92 * force))
    return b0 + len(bars_idx)


def sec_C():
    """高潮：C（8）+ C2（8）+ C3（5）。"""
    c0, c1 = SEC['C']                     # 46–53
    d0, d1 = SEC['C2']                    # 54–61
    e0, e1 = SEC['C3']                    # 62–66

    climax_phrase(c0, [0, 1, 2, 3], force=0.94)
    climax_phrase(c0 + 4, [0, 1, 2, 3], force=0.98)
    climax_phrase(d0, [4, 5, 6, 7], force=1.0, extra=True)
    climax_phrase(d0 + 4, [4, 5, 6, 7], force=1.0, extra=True)
    climax_phrase(e0, [0, 1, 2, 3], force=0.98)

    for bar in (c0, c0 + 4, d0, d0 + 4, e0):
        N('drum', bar, 0, 3.0, D_CRASH1, vel=96)
    for bar in (c0 + 2, c0 + 6, d0 + 2, d0 + 6):
        N('drum', bar, 0, 2.0, D_SUSP, vel=54)
    for bar in (c0 + 3, c0 + 7, d0 + 3):
        ROLL('timp', bar, 2.0, bar + 1, 0.9, CH['Dm']['bass'] + 12,
             div=16, v0=54, v1=104)

    # 戛然而止：一击之后只剩混响
    CHORD_HIT(e1, 0, 1.6, 'Dm', {
        'tpt': [74, 77, 81], 'hn': [62, 69, 74], 'tbn': [50, 57], 'tba': [38],
        'chA': [62, 69, 74], 'vln1': [74, 81],
        'vla': [62, 65], 'vc': [50, 57], 'cb': [38],
    }, vel=110)
    N('timp', e1, 0, 1.4, CH['Dm']['bass'] + 12, vel=112)
    N('drum', e1, 0, 2.4, D_CRASH2, vel=104)
    N('drum', e1, 0, 1.4, D_BD1, vel=110)


# ============================================================ D 段：回落
def sec_D():
    """回落：独奏小提琴变奏 + 竖琴。打击乐几乎撤空。"""
    d0, d1 = SEC['D']                     # 67–76
    n = d1 - d0 + 1
    # 变奏旋律（相对小节偏移）
    line = [
        (0, 0, 4, 'D5'), (1, 0, 2, 'C5'), (1, 2, 2, 'A4'),
        (2, 0, 3, 'Bb4'), (2, 3, 1, 'A4'), (3, 0, 4, 'G4'),
        (4, 0, 2, 'F4'), (4, 2, 2, 'A4'), (5, 0, 4, 'D5'),
        (6, 0, 2, 'C5'), (6, 2, 2, 'Bb4'), (7, 0, 4, 'A4'),
        (8, 0, 4, 'G4'), (9, 0, 4, 'D4'),
    ]
    for off, beat, dur, note in line:
        if off < n:
            N('svln', d0 + off, beat, dur, note, vel=80)

    for bar in range(d0, d1 + 1):
        ch = CH[CHORDS[bar]]
        tones = [ch['bass'] + 12, ch['mid'][0], ch['mid'][1], ch['high'][0]]
        for i, x in enumerate(tones):
            N('harp', bar, i * 1.0, 1.4, x + 12 if i == 3 else x, vel=54)

    HELD('vc', d0, d1, lambda b: CH[CHORDS[b]]['low'], vel=52)
    HELD('vla', d0, d1, lambda b: CH[CHORDS[b]]['mid'][:2], vel=42)
    HELD('cb', d0, d1, lambda b: [CH[CHORDS[b]]['bass']], vel=62)
    HELD('pad', d0, d1, lambda b: CH[CHORDS[b]]['mid'], vel=38)
    HELD('chO', d0 + 4, d1, lambda b: CH[CHORDS[b]]['mid'][:2], vel=44)
    HELD('vln2', d0 + 4, d1, lambda b: [CH[CHORDS[b]]['high'][0]], vel=38)
    for bar in (d0, d0 + 4):
        N('timp', bar, 0, 3.0, CH[CHORDS[bar]]['bass'] + 12, vel=44)


def sec_D2():
    """再蓄力：大提琴固定音型 + 定音鼓滚奏 + 圆号短动机上行。"""
    d0, d1 = SEC['D2']                    # 77–80
    OSTIN('vc', d0, d1, lambda b: CH[CHORDS[b]]['bass'] + 12,
          lambda b: CH[CHORDS[b]]['low'][1], vel=70)
    OSTIN('vla', d0 + 1, d1, lambda b: CH[CHORDS[b]]['mid'][0],
          lambda b: CH[CHORDS[b]]['mid'][1], vel=58)
    HELD('cb', d0, d1, lambda b: [CH[CHORDS[b]]['bass']], vel=84)
    HELD('vln2', d0, d1, lambda b: CH[CHORDS[b]]['high'], vel=50)
    HELD('pad', d0, d1, lambda b: CH[CHORDS[b]]['mid'], vel=40)
    HELD('chO', d0, d1, lambda b: CH[CHORDS[b]]['mid'][:2], vel=56)
    ROLL('timp', d0, 0, d1, 4.0, CH['Dm']['bass'] + 12, div=16, v0=40, v1=104)
    motif = [(0, 0, 2, 'A4'), (0, 2, 2, 'C5'), (1, 0, 4, 'D5'),
             (2, 0, 2, 'F5'), (2, 2, 2, 'D5'), (3, 0, 4, 'A5')]
    for off, beat, dur, note in motif:
        N('hn', d0 + off, beat, dur, note, vel=72 + off * 4)
    N('chA', d1, 0, 4, 'A4', vel=70)
    N('chA', d1, 0, 4, 'D5', vel=70)


# ============================================================ E 段：终段
def sec_E():
    """终段：E（9）主题全奏 + E2（5）顶峰 + E3（7）收束。"""
    e0, e1 = SEC['E']                     # 81–89
    f0, f1 = SEC['E2']                    # 90–94
    g0, g1 = SEC['E3']                    # 95–101

    # 81–88：主题全奏
    MEL('tpt', e0, THEME_BARS, vel=98)
    MEL('hn', e0, THEME_BARS, vel=94, shift=-12)
    MEL('vln1', e0, THEME_BARS, vel=86)
    MEL('chA', e0, THEME_BARS, vel=88)

    for bar in range(e0, e0 + 8):
        ch = CH[CHORDS[bar]]
        for x in (ch['mid'][0], ch['mid'][-1]):
            N('tbn', bar, 0, 4, x, vel=94)
        N('tba', bar, 0, 4, ch['bass'], vel=94)
        N('chO', bar, 0, 4, ch['mid'][0], vel=66)
        N('chO', bar, 0, 4, ch['high'][0], vel=60)
        OSTIN('vla', bar, bar, lambda b: CH[CHORDS[b]]['mid'][0],
              lambda b: CH[CHORDS[b]]['mid'][1], vel=74)
        OSTIN('vln2', bar, bar, lambda b: CH[CHORDS[b]]['high'][0],
              lambda b: CH[CHORDS[b]]['high'][1], vel=66)
        OSTIN('vc', bar, bar, lambda b: CH[CHORDS[b]]['bass'] + 12,
              lambda b: CH[CHORDS[b]]['low'][1], vel=80)
        HELD('cb', bar, bar, lambda b: [CH[CHORDS[b]]['bass']], vel=90)
        HELD('pad', bar, bar, lambda b: CH[CHORDS[b]]['mid'], vel=42)
        N('timp', bar, 0, 1.6, ch['bass'] + 12, vel=100)
        N('timp', bar, 2, 1.3, ch['low'][1], vel=82)
        N('drum', bar, 0, 1.0, D_BD1, vel=102)
        N('drum', bar, 2, 1.0, D_BD2, vel=88)
    for bar in (e0, e0 + 4):
        N('drum', bar, 0, 3.0, D_CRASH1, vel=94)
    for bar in (e0 + 2, e0 + 6):
        ROLL('timp', bar, 2.0, bar + 1, 0.9, CH['Dm']['bass'] + 12,
             div=16, v0=56, v1=104)
    # 89：把气口交给顶峰
    for j, note in enumerate(('D4', 'F4', 'A4', 'D5')):
        N('vln1', e1, j, 1.0, note, vel=74 + j * 6)
    N('chA', e1, 0, 4, 'D5', vel=76)
    ROLL('timp', e1, 0, e1, 3.6, CH['Dm']['bass'] + 12, div=16, v0=60, v1=110)

    # 90–93：顶峰
    climax_phrase(f0, [0, 1, 2, 3], force=1.0, extra=True)
    N('drum', f0, 0, 3.0, D_CRASH1, vel=102)
    N('drum', f0 + 2, 0, 2.4, D_CRASH2, vel=88)
    # 94：最后一个满和弦的余韵
    HELD('chO', f1, f1, lambda b: CH[CHORDS[b]]['mid'][:2], vel=58)
    HELD('pad', f1, f1, lambda b: CH[CHORDS[b]]['mid'], vel=44)

    # 95：顶点（D 上不给大三度，保持 d 小调"没唱完"）
    CHORD_HIT(g0, 0, 4.0, 'Dm', {
        'tpt': [74, 77, 81], 'hn': [62, 69, 74], 'tbn': [50, 57], 'tba': [38],
        'chA': [62, 69, 74], 'chO': [50, 62],
        'vln1': [74, 81], 'vln2': [74, 77], 'vla': [62, 65],
        'vc': [50, 57], 'cb': [38],
    }, vel=108)
    N('timp', g0, 0, 3.0, CH['Dm']['bass'] + 12, vel=110)
    N('drum', g0, 0, 3.0, D_CRASH1, vel=104)

    # 96：终止重击（全曲最后一个"响"）
    CHORD_HIT(g0 + 1, 0, 2.0, 'Dm', {
        'tpt': [62, 69, 74], 'hn': [50, 57, 62], 'tbn': [38, 45], 'tba': [26],
        'chA': [50, 57, 62],
        'vln1': [62, 69], 'vla': [50, 57], 'vc': [38, 45], 'cb': [26],
    }, vel=112)
    N('timp', g0 + 1, 0, 4.0, 26, vel=114)
    N('drum', g0 + 1, 0, 4.0, D_BD1, vel=112)
    N('drum', g0 + 1, 0, 4.0, D_CRASH2, vel=96)

    # 97–101：只剩低音 6（D）与一点点弦乐，缓缓收
    N('cb', g0 + 2, 0, 4.0 * (g1 - g0 - 1), 26, vel=70)
    N('vc', g0 + 2, 0, 4.0 * (g1 - g0 - 1), 38, vel=56)
    N('vc', g0 + 2, 0, 4.0 * (g1 - g0 - 1), 45, vel=52)
    N('vla', g0 + 2, 0, 4.0 * (g1 - g0 - 1), 50, vel=44)
    N('pad', g0 + 2, 0, 4.0 * (g1 - g0 - 1), 50, vel=40)
    N('chO', g0 + 2, 0, 4.0 * (g1 - g0 - 1), 50, vel=40)


# ============================================================ 总装
def build():
    """按 SECTIONS 的顺序装配。段落边界一律从 `SEC` 读，不写死小节号。"""
    sec_A()
    sec_B(SEC['B'][0], with_vln1=False)
    sec_B(SEC['B2'][0], with_vln1=True)
    sec_T()
    sec_C()
    sec_D()
    sec_D2()
    sec_E()
    return EV



# ============================================================ 力度自动化
def dynamics():
    """逐小节写 CC11（表情）。音符力度只管重音，整体起伏靠这个。

    为什么要两条：MIDI 的 velocity 在采样音源上同时改**音色**，
    大幅用它做渐强会让弱的地方变"薄"；而 CC11 只改音量，音色稳定。
    真实乐团做渐强也是这样 —— 弓速变、气息变，不是换一根弦。
    """
    out = []
    for part in PARTS:
        ch = _CH_OF[part]
        for bar in range(1, N_BARS + 1):
            v = intensity(bar)
            # 段内再多给两个点，渐强听得出来是"推"上去的
            for frac in (0.0, 0.33, 0.66):
                b = bar + frac
                val = int(round(32 + 95 * intensity(b + 0.5)))
                out.append((part, int(round((b - 1) * T_BAR)), 11,
                            max(6, min(127, val))))
    # 最后两小节收掉
    for part in PARTS:
        out.append((part, int(round((N_BARS - 2) * T_BAR)), 11, 60))
        out.append((part, int(round((N_BARS - 1) * T_BAR)), 11, 34))
        out.append((part, int(round((90 - 1) * T_BAR + 3 * TPB)), 11, 12))
    return out


# ============================================================ 写 MIDI
def write_stem(stem, path):
    mid = MidiFile(ticks_per_beat=TPB, type=1)
    cond = MidiTrack()
    mid.tracks.append(cond)
    cond.append(MetaMessage('set_tempo', tempo=int(round(60_000_000 / BPM)), time=0))
    cond.append(MetaMessage('time_signature', numerator=4, denominator=4, time=0))
    cond.append(MetaMessage('track_name', name=f'PoXiaoZhengTu / {stem}', time=0))

    body = MidiTrack()
    mid.tracks.append(body)

    ev = []
    # 初始化：bank、程序、声像、通道音量
    for part, p in PARTS.items():
        if p['stem'] != stem:
            continue
        ch = _CH_OF[part]
        ev.append((0, 0, Message('control_change', channel=ch, control=0, value=0)))
        ev.append((0, 0, Message('program_change', channel=ch, program=p['gm'])))
        ev.append((0, 0, Message('control_change', channel=ch, control=10, value=p['pan'])))
        ev.append((0, 0, Message('control_change', channel=ch, control=7, value=100)))
        ev.append((0, 0, Message('control_change', channel=ch, control=91, value=0)))
        ev.append((0, 0, Message('control_change', channel=ch, control=93, value=0)))

    for (part, tick, ctrl, val) in dynamics():
        if PARTS[part]['stem'] != stem:
            continue
        ev.append((tick, 1, Message('control_change', channel=_CH_OF[part],
                                    control=ctrl, value=val)))

    # 起音人性化：每个音错开 0–11 tick（0–19 ms），力度 ±6。
    #
    # 为什么必须做：和弦里十几个声部写在**同一个 tick** 上，渲染出来是一根
    # 完全对齐的瞬态尖顶 —— 实测峰均比 18.7 dB，限制器被它锁死，全曲只能到
    # −17 LUFS（史诗片要 −14 上下）。真实乐团不可能毫秒级对齐，起音本来就是
    # 一簇。错开之后峰值下降、RMS 不变，等于白赚 2–4 dB 的响度余量，
    # 而且听起来像"人在演奏"而不是"MIDI 一起按下去"。
    #
    # 用固定种子的 rng：同一份乐谱每次渲染出**完全相同**的 MIDI，
    # 否则"重跑一次结果不一样"会让后面的检查失去意义。
    # 注意不能用内置 hash() —— Python 对字符串的 hash 每个进程都不同。
    rng = np.random.default_rng(zlib.crc32(stem.encode()))
    for e in EV:
        part = e['part']
        if PARTS[part]['stem'] != stem:
            continue
        ch = _CH_OF[part]
        jit = 0 if part in ('drum', 'timp') else int(rng.integers(0, 12))
        vel = e['vel'] + (0 if part in ('drum', 'timp') else int(rng.integers(-6, 7)))
        vel = max(1, min(127, vel))
        t0 = e['tick'] + jit
        ev.append((t0, 2, Message('note_on', channel=ch,
                                  note=e['note'], velocity=vel)))
        ev.append((t0 + e['dur'], 3, Message('note_off', channel=ch,
                                             note=e['note'], velocity=0)))

    # 同一 tick 上：控制器 → note_off → note_on，避免同音重触发被吃掉
    ev.sort(key=lambda x: (x[0], x[1]))
    last = 0
    for tick, _prio, msg in ev:
        msg.time = max(0, tick - last)
        last = tick
        body.append(msg)

    # 补齐到 90 小节，保证每条分轨等长
    end = N_BARS * T_BAR
    if last < end:
        body.append(MetaMessage('end_of_track', time=end - last))
    else:
        body.append(MetaMessage('end_of_track', time=0))
    mid.save(path)
    return path


def main():
    EV.clear()
    build()
    os.makedirs(BUILD, exist_ok=True)
    stems = sorted({p['stem'] for p in PARTS.values()})
    for s in stems:
        p = write_stem(s, os.path.join(BUILD, f'stem-{s}.mid'))
        print(f'{p}  {os.path.getsize(p) / 1024:.1f} KB')
    print(f'音符 {len(EV)} 条 · {N_BARS} 小节 · {TOTAL:.3f}s')


if __name__ == '__main__':
    main()
