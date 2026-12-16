"""排期：把章节与事件钉到音乐拍点上。

和 65-历代疆域演变 同一套思路（整数拍步分配，边界由构造保证落在拍点上），
但多了一层结构：

  片头 → [章节卡 → 本章的若干事件] × 9 → 片尾

每个"单元"占整数个拍步，边界直接取 grid[cum]。年份读数只在事件单元内部推进
（year0 → year1），章节卡上保持不动 —— 这样年份全程单调，而"换章"是一个
可以放慢的顿点。

为什么章节卡要单独占一拍而不是叠在第一章上：观众需要一次呼吸才知道
"现在跳到另一个世纪了"。这个顿点如果被事件盖住，整片就变成一串光点在闪。
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

START_PAD = 2.6      # 片头留白（秒）
END_PAD = 5.0        # 片尾留白，给"总数"和结束语

# 最短停留用**秒**定义，再换算成拍数。
# 为什么不能直接写"每个事件至少 9 拍"：拍数是个相对量，66 BPM 的歌 9 拍是
# 8.2 秒，136 BPM 的歌 9 拍只有 4 秒。同一份数据配不同的曲子，可读性会差一倍，
# 而且慢歌会直接装不下（47 个单元 × 9 拍 = 423 拍 > 整首 283 拍）。
# 用秒定义就与曲子无关：观众需要的是"看清一行中文"的时间，不是"数够几拍"。
MIN_EVENT_SEC = 4.6
MIN_CHAPTER_SEC = 3.2
MIN_BOOK_SEC = 4.0


def accent_beats(analysis, top_frac=0.55):
    s = np.array(analysis['strength'], np.float32)
    b = np.array(analysis['beats'], np.float32)
    if s.size == 0:
        return np.array([])
    th = np.quantile(s, top_frac)
    return b[s >= th]


def build_units(d):
    """单元序列。weight 决定理想时长；下限在这里只给"秒"，拍数在 build 里换算。"""
    units = [dict(kind='intro', key='intro', weight=1.5, min_sec=MIN_BOOK_SEC)]

    by_chapter = {}
    for e in d['events']:
        by_chapter.setdefault(e['chapter'], []).append(e)

    for ch in d['chapters']:
        evs = sorted(by_chapter.get(ch['id'], []), key=lambda e: e['year0'])
        if not evs:
            continue
        units.append(dict(kind='chapter', key=ch['id'], chapter=ch,
                          weight=0.85, min_sec=MIN_CHAPTER_SEC))
        for k, e in enumerate(evs):
            # 大事件多给时间：log 而不是线性，否则黑死病会独占半分钟
            w = 1.0 + 0.42 * math.log10(max(float(e.get('deaths_lo') or 100), 100) / 1000.0)
            # **读数不许回退**：同一章里的事件会重叠（1896–1930 的印度鼠疫后面
            # 紧跟 1910 的东北鼠疫），如果照 y0→y1 播，计数器就会从 1930 跳回 1910。
            # 所以长事件的读数只走到"下一个事件开始的那一年"为止 ——
            # 这既保住了单调，也没有改事件的真实起讫（卡片上仍写原区间）。
            y1 = float(e['year1'])
            if k + 1 < len(evs):
                y1 = min(y1, float(evs[k + 1]['year0']))
            y1 = max(y1, float(e['year0']))
            units.append(dict(kind='event', key=e['id'], chapter=ch, event=e,
                              y_display=(float(e['year0']), y1),
                              weight=max(w, 0.8), min_sec=MIN_EVENT_SEC))

    units.append(dict(kind='outro', key='outro', weight=1.6, min_sec=MIN_BOOK_SEC))
    return units


def build(analysis, d, total=None, verbose=False):
    beats = np.array(analysis['beats'], np.float64)
    accents = accent_beats(analysis)
    dur = float(total or analysis['duration'])
    t_begin, t_end = START_PAD, dur - END_PAD
    if len(beats) < 12:
        raise SystemExit('拍点太少，换一首节奏清楚的曲子')

    beat_dt = float(np.median(np.diff(beats)))
    grid = beats[(beats >= t_begin) & (beats <= t_end)]
    if len(grid) < 40:
        grid = np.arange(t_begin, t_end, beat_dt)
    n_step = len(grid) - 1

    units = build_units(d)
    need = sum(u['min_sec'] for u in units)
    avail = max(t_end - t_begin, 1.0)
    # 装不下就按比例压缩下限，但报告出来 —— 静默截断会让最后几章变成闪烁。
    # 压到 55% 还装不下就换曲子：那时每场疫只剩 2.5 秒，读不完一行中文。
    scale = 1.0
    if need > avail * 0.92:
        scale = max(0.0, avail * 0.92 / need)
        print(f'  〔提示〕{len(units)} 个单元的下限共 {need:.0f}s，可用 {avail:.0f}s；'
              f'下限压到 {scale * 100:.0f}%')
        if scale < 0.55:
            raise SystemExit(
                f'这首曲子太短：{len(units)} 个单元至少需要 {need * 0.55:.0f}s，'
                f'可用 {avail:.0f}s。换更长的曲子，或减少事件。')
    min_beats = np.array([max(1.0, u['min_sec'] * scale / beat_dt) for u in units])

    # 理想步数按 weight 分配，再把低于下限的抬到下限（水注法）。
    # 必须迭代：把 n 个单元抬到下限之后，剩余的那些分到的份额会变大，
    # 原本勉强过线的单元可能又跌回线下 —— 只算一轮是不够的。
    w = np.array([u['weight'] for u in units], np.float64)
    ideal = np.zeros(len(units))
    frozen = np.zeros(len(units), bool)
    for _ in range(len(units) + 2):
        free = ~frozen
        rest = n_step - float(min_beats[frozen].sum())
        if rest <= 0:
            raise SystemExit('片长装不下这么多单元：换更长的曲子，或减少事件')
        ideal[free] = w[free] / w[free].sum() * rest
        ideal[frozen] = min_beats[frozen]
        short = free & (ideal < min_beats)
        if not short.any():
            break
        frozen |= short
    else:
        raise SystemExit('水注法不收敛')

    steps = np.floor(ideal).astype(int)
    steps = np.maximum(steps, min_beats.astype(int))
    spare = n_step - int(steps.sum())
    if spare > 0:
        frac = ideal - np.floor(ideal)
        order = np.argsort(-frac)
        for j in range(spare):
            steps[order[j % len(order)]] += 1
    elif spare < 0:
        room = steps - min_beats.astype(int)
        order = np.argsort(-room)
        j = 0
        while spare < 0 and room.sum() > 0:
            k = order[j % len(order)]
            if room[k] > 0:
                steps[k] -= 1
                room[k] -= 1
                spare += 1
            j += 1

    cum = np.concatenate([[0], np.cumsum(steps)])
    cum = np.clip(cum, 0, n_step)

    sched = []
    for i, u in enumerate(units):
        a, b = int(cum[i]), int(cum[i + 1])
        if b <= a:
            continue
        t0, t1 = float(grid[a]), float(grid[b])
        s = dict(kind=u['kind'], key=u['key'], t0=t0, t1=t1, chapter=u.get('chapter'))
        # 章节卡不再单独"吸重音拍"：边界本来就由 grid[cum] 构造，已经落在拍点上；
        # 原先那版用 `cand in accents` 做精确浮点比较，几乎永远为假（等于没生效），
        # 而真生效时会改 t1 却不改下一段的 t0，反而制造缝隙。
        # 重音只在"分配拍数"时起作用 —— 大事件给的拍多，自然覆盖到重音拍上。
        if u['kind'] == 'event':
            e = u['event']
            s['event'] = e
            s['y0'], s['y1'] = u['y_display']
        elif u['kind'] in ('chapter',):
            ch = u['chapter']
            s['y0'] = s['y1'] = float(ch['from'])
        elif u['kind'] == 'intro':
            first = d['chapters'][0]
            s['y0'] = s['y1'] = float(first['from'])
        else:
            last = d['chapters'][-1]
            s['y0'] = s['y1'] = float(last['to'])
        sched.append(s)

    # 章节卡吸收重音拍后可能和下一段重叠，按顺序修一次
    for i in range(len(sched) - 1):
        if sched[i]['t1'] > sched[i + 1]['t0']:
            sched[i]['t1'] = sched[i + 1]['t0']

    # **年份全局单调**：章节的 from 年常常早于上一章最后一个事件的结束
    # （第四章到 1500，第五章从 1493 起），直接播会让计数器往回跳。
    # 这里只改"读数"，不改任何卡片上的真实起讫年份。
    cursor = -1e9
    for s in sched:
        s['y0'] = max(float(s['y0']), cursor)
        s['y1'] = max(float(s['y1']), s['y0'])
        cursor = s['y1']

    durs = [s['t1'] - s['t0'] for s in sched]
    meta = dict(bpm=analysis['bpm'], beat_dt=beat_dt, n_units=len(sched),
                n_events=sum(1 for s in sched if s['kind'] == 'event'),
                music=os.path.basename(analysis['path']), duration=dur,
                min_dur=float(min(durs)), max_dur=float(max(durs)),
                n_beats_used=n_step, grid_n=len(grid))
    if verbose:
        print(f'  {len(sched)} units / {meta["n_events"]} events  '
              f'{meta["bpm"]:.1f} BPM  beat={beat_dt:.3f}s  '
              f'unit {meta["min_dur"]:.2f}–{meta["max_dur"]:.1f}s')
    return sched, meta


# ------------------------------------------------------------------ 查询
def at(sched, t):
    """二分找当前单元下标。"""
    lo, hi = 0, len(sched) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if sched[mid]['t0'] <= t:
            lo = mid
        else:
            hi = mid - 1
    return lo


def year_at(sched, t):
    i = at(sched, t)
    s = sched[i]
    if s['t1'] <= s['t0']:
        return float(s['y0'])
    f = min(max((t - s['t0']) / (s['t1'] - s['t0']), 0.0), 1.0)
    return float(s['y0'] + (s['y1'] - s['y0']) * f)


def seen_events(sched, t):
    """已经出场过的事件（含当前），按时间顺序 —— 用来画累积的光点。"""
    out = []
    for s in sched:
        if s['kind'] == 'event' and s['t0'] <= t:
            out.append(s['event'])
    return out


def write(sched, meta, path):
    payload = dict(meta=meta, schedule=[
        dict(kind=s['kind'], key=s['key'], t0=round(s['t0'], 4), t1=round(s['t1'], 4),
             y0=s['y0'], y1=s['y1'],
             chapter=s['chapter']['id'] if s.get('chapter') else None,
             event=s.get('event', {}).get('id') if s.get('event') else None)
        for s in sched])
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    return path


def load_sched(path, d):
    """读回 schedule，并把 event / chapter 对象复原（渲染器要用完整字段）。"""
    with open(path, encoding='utf-8') as fh:
        payload = json.load(fh)
    ev = {e['id']: e for e in d['events']}
    ch = {c['id']: c for c in d['chapters']}
    sched = []
    for s in payload['schedule']:
        s['chapter'] = ch.get(s.get('chapter'))
        if s.get('event'):
            s['event'] = ev[s['event']]
        sched.append(s)
    return sched, payload['meta']


def main():
    music = sys.argv[1]
    total = float(sys.argv[2]) if len(sys.argv) > 2 else None
    ana = json.load(open(music + '.beats.json', encoding='utf-8'))
    d = DT.load()
    sched, meta = build(ana, d, total=total, verbose=True)
    out = write(sched, meta, os.path.join(HERE, 'out/schedule.json'))
    print('->', out)


if __name__ == '__main__':
    main()
