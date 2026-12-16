"""编年时间轴：把"年份"和"数据快照"接起来，并把年份映射到视频时间。

两段数据来源：
  · 前 2070 — 前 403：手绘示意图（src/make_pre403.py）
  · 前 403 — 1948：jiangshan-map 导出的 228 个疆域快照（GPL-3.0，近似边界）

年份 -> 秒 的映射默认是线性的（"编年体"的节奏感来自年份读数匀速前进），
但每个朝代可以给一个权重，让秦汉唐宋这类主干多停留一会儿。
"""
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP = os.path.join(HERE, 'data/snapshots')
PRE = os.path.join(HERE, 'data/pre403')

# 前 403 之前的段落。caption 会被画在屏幕左下角。
PRE403 = [
    (-2070, -1961, 's_xia_a', '夏', '约前 2070 — 前 1600', '禹传子启，家天下'),
    (-1960, -1851, 's_xia_b', '夏', '约前 1960 — 前 1850', '太康失国，后羿代夏'),
    (-1850, -1601, 's_xia_c', '夏', '约前 1850 — 前 1600', '少康中兴，九夷来宾'),
    (-1600, -1301, 's_shang_e', '商', '前 1600 — 前 1300', '成汤灭夏，屡迁其都'),
    (-1300, -1047, 's_shang_l', '商', '前 1300 — 前 1046', '盘庚迁殷，武丁中兴'),
    (-1046, -772, 's_zhou_w', '周', '前 1046 — 前 771', '封建亲戚，以藩屏周'),
    (-771, -681, 's_zhou_e1', '周', '前 770 — 前 681', '平王东迁，郑庄小霸'),
    (-680, -601, 's_zhou_e2', '春秋', '前 680 — 前 601', '晋楚争霸，弭兵分伯'),
    (-600, -477, 's_chunqiu', '春秋', '前 600 — 前 477', '吴越代兴，黄池争长'),
    (-476, -404, 's_zhanguo_e', '战国', '前 475 — 前 403', '兼并愈烈，唯存者强'),
]

# 各朝代在成片里的"总时长权重"（不是年数）。一个朝代的所有阶段平分这份权重，
# 所以阶段多的朝代（唐有 31 段）每段更短，阶段少的（秦 6 段）每段更长 —— 这正是
# 编年体该有的节奏：局势变动快的年代画面翻得快，稳定期停得久。
WEIGHTS = {
    'zhanguo': 1.5, 'qin': 1.9, 'xihan': 1.7, 'donghan': 1.5, 'sanguo': 1.7,
    'xijin': 1.1, 'dongjin': 1.2, 'nanbei': 1.3, 'sui': 1.5, 'tang': 2.0,
    'wudai': 1.3, 'beisong': 1.5, 'nansong': 1.3, 'yuan': 1.5, 'ming': 1.5,
    'qing': 1.6,
}


def load_phases():
    """返回按年份升序的 [(from, to, file, dynasty_key, dynasty_title, phase_caption)]。"""
    rows = []
    for a, b, name, title, span, cap in PRE403:
        rows.append((a, b, os.path.join(PRE, name + '.geojson'),
                     'pre_' + name, title, span, cap, title))

    with open(os.path.join(HERE, 'data/jiangshan_index.json'), encoding='utf-8') as fh:
        idx = json.load(fh)
    dyn_names = {}
    for dy in idx['dynasties']:
        dyn_names[dy['key']] = dy['title']
        for ph in dy['phases']:
            rows.append((ph['from'], ph['to'],
                         os.path.join(HERE, ph['file'].replace('snapshots/', 'data/snapshots/')),
                         dy['key'], dy['title'], '', ph.get('overview', ''), dy['title']))
    rows.sort(key=lambda r: r[0])
    return rows


def dynasty_span(rows):
    """每个朝代的起讫年份，用来画底部进度条的分段刻度。"""
    span = {}
    for a, b, *_rest in rows:
        key = _rest[1]
        if key.startswith('pre_'):
            continue
        lo, hi = span.get(key, (10 ** 9, -10 ** 9))
        span[key] = (min(lo, a), max(hi, b))
    return span


def build(y0=-2070, y1=1911, total=270.0):
    """返回 (segments, year_at)。

    segments: [(t0, t1, year0, year1, row)]，按时间升序无缝覆盖 [0, total]。
    """
    rows = [r for r in load_phases() if r[1] >= y0 and r[0] <= y1]
    # 权重：年数 * 朝代权重，把"每秒多少年"归一化
    raw = []
    for a, b, _f, key, *_r in rows:
        a2, b2 = max(a, y0), min(b, y1)
        yrs = max(b2 - a2, 1)
        w = WEIGHTS.get(key, 1.0)
        raw.append(yrs / float(w))
    s = sum(raw)
    segs = []
    t = 0.0
    for (row, r) in zip(rows, raw):
        a, b = max(row[0], y0), min(row[1], y1)
        dur = total * r / s
        segs.append((t, t + dur, a, b, row))
        t += dur
    segs[-1] = (segs[-1][0], total, segs[-1][2], segs[-1][3], segs[-1][4])

    def year_at(t):
        t = min(max(t, 0.0), total)
        # 二分找段
        lo, hi = 0, len(segs) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if segs[mid][1] < t:
                lo = mid + 1
            else:
                hi = mid
        t0, t1, a, b, _ = segs[lo]
        f = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
        return a + (b - a) * f

    return segs, year_at


def phase_index_at(segs, t):
    """当前时间点落在第几段（用于取快照与做淡入淡出）。"""
    for i, (t0, t1, *_r) in enumerate(segs):
        if t < t1:
            return i
    return len(segs) - 1
