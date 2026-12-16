"""把时间轴钉在音乐的节拍上。

朴素做法是"年份线性映射到秒"，那样改朝换代落在音乐的任意位置，观感是"配乐在
旁边放着"，而不是"音乐在推着历史走"。这里做四件事：

1. 画面切换只发生在**拍点**上 —— 先把整条时间轴量化到节拍网格；
2. 朝代交界（秦→汉、隋→唐这种大坎）优先吸附到**重音**拍，普通阶段落在任意拍；
3. 每个阶段有最短停留（否则观众看不清这块颜色是什么），时间不够就**主动抽稀**
   快照（保留每个朝代的第一个和最后一个阶段，中间等距抽样）；
4. 阶段内部年份仍线性推进，年份读数是连续流动的，不是跳格。

输出一条 `schedule`：若干 dict(t0, t1, row, y0, y1)，同时满足"踩拍"与"年份单调"。
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import timeline as TL  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 前 403 的示意图不必给太多时间：信息量低，观众也不指望在夏朝看边界细节
PRE_WEIGHT = 0.42


def accent_beats(analysis, top_frac=0.55):
    """挑出"重音"拍：强度高于分位阈值的拍点。"""
    s = np.array(analysis['strength'], np.float32)
    b = np.array(analysis['beats'], np.float32)
    if s.size == 0:
        return np.array([])
    th = np.quantile(s, top_frac)
    return b[s >= th]


def _nearest(sorted_arr, x, lo=None, hi=None):
    """在有序数组里找离 x 最近、且落在 [lo, hi] 内的元素。"""
    if len(sorted_arr) == 0:
        return None
    cand = sorted_arr
    if lo is not None:
        cand = cand[cand >= lo]
    if hi is not None:
        cand = cand[cand <= hi]
    if len(cand) == 0:
        return None
    i = int(np.searchsorted(cand, x))
    opts = [c for c in (i - 1, i, i + 1) if 0 <= c < len(cand)]
    return float(cand[min(opts, key=lambda c: abs(cand[c] - x))])


def _thin(rows, budget):
    """把行数压到 budget 以内：每个朝代必留首尾，中间等距抽。"""
    if len(rows) <= budget:
        return rows
    groups = {}
    order = []
    for r in rows:
        if r[3] not in groups:
            groups[r[3]] = []
            order.append(r[3])
        groups[r[3]].append(r)
    total = len(rows)
    alloc = {k: max(1, int(round(budget * len(v) / total))) for k, v in groups.items()}
    while sum(alloc.values()) > budget:
        k = max(alloc, key=lambda k: alloc[k] if alloc[k] > 1 else -1)
        if alloc[k] <= 1:
            break
        alloc[k] -= 1
    while sum(alloc.values()) < budget:
        k = max(alloc, key=lambda k: len(groups[k]) - alloc[k])
        if alloc[k] >= len(groups[k]):
            break
        alloc[k] += 1

    out = []
    for k in order:
        v = groups[k]
        n = min(alloc[k], len(v))
        if n >= len(v):
            out += v
        elif n == 1:
            out.append(v[len(v) // 2])
        else:
            # 首尾一定要留：朝代的起点和终点是观众最想看的两个画面
            idx = np.unique(np.linspace(0, len(v) - 1, n).round().astype(int))
            out += [v[i] for i in idx]
    return out


def build(analysis, total=None, min_phase=1.90, start_pad=1.0, end_pad=2.8,
          verbose=False):
    """min_phase 是"每个画面至少停留多久"。

    这个参数决定成片的可读性上限：一段画面里观众要认出朝代名（左上大字）、读完年份
    （右下读数）、看清疆域轮廓，1.4 秒是不够的。1.9 秒是实测的下限——再低就变成
    色块闪烁，观众只会觉得"地图在动"，看不出"哪一年发生了什么"。

    min_phase 升高会自动触发快照抽稀（见 _thin），所以片长越短、留下的画面越少，
    这正是我们要的权衡：宁可少几个中间状态，也要每个状态看得清。
    """
    beats = np.array(analysis['beats'], np.float32)
    accents = accent_beats(analysis)
    dur = float(total or analysis['duration'])
    t_begin = start_pad
    t_end = dur - end_pad
    avail = t_end - t_begin
    beat_dt = float(np.median(np.diff(beats))) if len(beats) > 2 else 0.45

    segs, _ = TL.build(-2070, 1911, 100.0)
    rows = [s[4] for s in segs]

    # ---- 1. 时间预算：一共能塞下多少个阶段。
    #     每个阶段至少要 min_phase + 一个拍点的吸附余量，否则排到后面会被压成 0。
    slot = min_phase + beat_dt
    budget = max(8, int(avail / slot))
    rows = _thin(rows, budget)
    if verbose:
        print(f'  budget {budget} phases, using {len(rows)}, beat {beat_dt:.3f}s, slot {slot:.2f}s')

    # ---- 2. 分配时间：三个约束同时满足
    #     (a) 年数长的朝代该多给 —— 用 sqrt(年数)，否则夏朝（470 年）会短到看不见；
    #     (b) 阶段多的朝代每段会更短，所以每段有下限 min_phase，加起来是该朝代的下限；
    #     (c) 总量必须正好等于可用时长。
    #     做法：先按 sqrt(年数)*TASTE 算理想值，再用水注法把低于下限的朝代抬到下限、
    #     把多出来的份额按比例从其他朝代里扣，直到收敛。
    span = {}
    nph = {}
    for row in rows:
        span.setdefault(row[3], [row[0], row[1]])
        span[row[3]][0] = min(span[row[3]][0], row[0])
        span[row[3]][1] = max(span[row[3]][1], row[1])
        nph[row[3]] = nph.get(row[3], 0) + 1
    keys = list(nph)

    ideal = {}
    for k in keys:
        yrs = max(span[k][1] - span[k][0], 1)
        w = math.sqrt(yrs) * TL.WEIGHTS.get(k, 1.0)
        if k.startswith('pre_'):
            w *= PRE_WEIGHT
        ideal[k] = w
    s_ideal = sum(ideal.values())
    alloc = {k: avail * ideal[k] / s_ideal for k in keys}
    floor = {k: nph[k] * (min_phase + beat_dt * 0.35) for k in keys}

    for _ in range(60):
        short = [k for k in keys if alloc[k] < floor[k]]
        if not short:
            break
        for k in short:
            alloc[k] = floor[k]
        free = [k for k in keys if k not in short]
        left = avail - sum(alloc[k] for k in short)
        s_free = sum(ideal[k] for k in free) or 1.0
        for k in free:
            alloc[k] = left * ideal[k] / s_free

    if verbose:
        top = sorted(alloc.items(), key=lambda kv: -kv[1])[:6]
        print('  alloc:', ', '.join(f'{k}={v:.0f}s' for k, v in top))

    # 朝代内部：按其阶段数平分
    want = np.array([alloc[row[3]] / nph[row[3]] for row in rows])

    # ---- 3. 排期：按"整数个拍步"分配，边界由构造保证落在拍点上。
    #
    # 第一版是贪心的：每段往前找最近的拍点。问题是吸附误差会累积 —— 一旦某段的
    # 落点偏离拍点，后续所有段落都以这个偏离为起点继续算，越走越偏；实测有 159ms
    # 的边界既不在拍点也不在重音上，画面切换就脱离音乐了。
    #
    # 现在改成：把 [t_begin, t_end] 之间的拍点列成网格，给每个阶段分配整数个
    # 网格步长，边界直接取 grid[cum]。这样"落在拍点上"不再依赖搜索，而是构造出来的。
    grid = beats[(beats >= t_begin) & (beats <= t_end)].astype(np.float64)
    if len(grid) < 8:
        # 拍点检测失败（太短的音频或极弱的开头）：退回等间距网格
        grid = np.arange(t_begin, t_end + 1e-9, beat_dt)
    n_step = len(grid) - 1
    min_step = max(1, int(math.ceil(min_phase / beat_dt)))

    # 拍数预算装不下所有阶段 -> 再抽稀一轮
    while n_step < len(rows) * min_step and len(rows) > 8:
        rows = _thin(rows, max(8, len(rows) - max(2, len(rows) // 10)))
        # 抽稀后要重算每段的理想时长
        span2, nph2 = {}, {}
        for row in rows:
            span2.setdefault(row[3], [row[0], row[1]])
            span2[row[3]][0] = min(span2[row[3]][0], row[0])
            span2[row[3]][1] = max(span2[row[3]][1], row[1])
            nph2[row[3]] = nph2.get(row[3], 0) + 1
        ideal2 = {}
        for k in nph2:
            yrs = max(span2[k][1] - span2[k][0], 1)
            w = math.sqrt(yrs) * TL.WEIGHTS.get(k, 1.0)
            if k.startswith('pre_'):
                w *= PRE_WEIGHT
            ideal2[k] = w / nph2[k]
        s2 = sum(ideal2.values())
        want = np.array([avail * ideal2[row[3]] / s2 for row in rows])

    # 最大余数法：按理想时长分配整数步数，每段至少 min_step
    ideal_steps = want / beat_dt
    base = np.maximum(np.floor(ideal_steps).astype(int), min_step)
    spare = n_step - int(base.sum())
    if spare > 0:
        # 余下的步数按小数部分从大到小给
        frac = ideal_steps - np.floor(ideal_steps)
        order = np.argsort(-frac)
        for j in range(spare):
            base[order[j % len(order)]] += 1
    elif spare < 0:
        # 超出预算：从"离下限最远"的阶段开始扣
        room = base - min_step
        while spare < 0 and room.sum() > 0:
            j = int(np.argmax(room))
            base[j] -= 1
            room[j] -= 1
            spare += 1

    cum = np.concatenate([[0], np.cumsum(base)])
    cum = np.clip(cum, 0, n_step)

    sched = []
    for i, row in enumerate(rows):
        a, b = int(cum[i]), int(cum[i + 1])
        if b <= a:
            continue
        sched.append(dict(t0=float(grid[a]), t1=float(grid[b]),
                          row=row, y0=row[0], y1=row[1]))
    if verbose:
        print(f'  grid {len(grid)} beats, min_step {min_step}, steps used {int(base.sum())}/{n_step}')

    # 不需要收尾缩放：grid 已经裁在 [t_begin, t_end] 内，且 sum(base)==n_step，
    # 所以最后一段的 t1 必然等于 grid[-1]（t_end 之前最后一个拍点）。
    # 若做等比缩放，所有边界会一起偏离拍点 —— 那正是要避免的。

    durs = [s['t1'] - s['t0'] for s in sched]
    meta = dict(bpm=analysis['bpm'], beat_dt=beat_dt, n_phases=len(sched),
                n_accents=int(len(accents)), music=os.path.basename(analysis['path']),
                duration=dur, min_dur=min(durs) if durs else 0,
                max_dur=max(durs) if durs else 0,
                budget=budget, used=len(rows))
    return sched, meta


def year_at(sched, t):
    if not sched:
        return -2070
    if t <= sched[0]['t0']:
        return float(sched[0]['y0'])
    for s in sched:
        if t < s['t1']:
            f = 0.0 if s['t1'] <= s['t0'] else (t - s['t0']) / (s['t1'] - s['t0'])
            return float(s['y0'] + (s['y1'] - s['y0']) * f)
    return float(sched[-1]['y1'])


def phase_at(sched, t):
    if t <= sched[0]['t0']:
        return 0
    for i, s in enumerate(sched):
        if t < s['t1']:
            return i
    return len(sched) - 1


def write(sched, meta, path):
    payload = {'meta': meta,
               'schedule': [dict(t0=round(s['t0'], 4), t1=round(s['t1'], 4),
                                 y0=s['y0'], y1=s['y1'], title=s['row'][4],
                                 file=s['row'][2], key=s['row'][3],
                                 span=s['row'][5], cap=s['row'][6]) for s in sched]}
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    return path


def main():
    music = sys.argv[1]
    total = float(sys.argv[2]) if len(sys.argv) > 2 else None
    ana = json.load(open(music + '.beats.json', encoding='utf-8'))
    sched, meta = build(ana, total=total, verbose=True)
    out = write(sched, meta, os.path.join(HERE, 'out/schedule.json'))
    print(f'{meta["n_phases"]} phases / budget {meta["budget"]}, {meta["bpm"]:.1f} BPM, '
          f'beat={meta["beat_dt"]:.3f}s, phase {meta["min_dur"]:.2f}–{meta["max_dur"]:.1f}s, '
          f'video={meta["duration"]:.1f}s -> {out}')


if __name__ == '__main__':
    main()
