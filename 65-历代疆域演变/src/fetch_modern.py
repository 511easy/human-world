"""取当代中国疆界，做成常驻参照层。

为什么需要它：历史疆域图如果没有"今天的边界"作对照，观众只能看到一块颜色在变，
说不出"这跟现在比是多还是少"。参考视频缺的就是这一层。

数据口径很重要，这是给中国观众看的图：
  · 必须包含台湾、香港、澳门；
  · 必须包含南海诸岛与九段线。
所以用阿里 DataV 的行政区边界（民政部口径，含 710000 台湾省、810000 香港、
820000 澳门，以及 adcode=100000_JD 的九段线），而不是 Natural Earth —— 后者
按国际通用口径把台湾画成独立实体、且没有九段线，直接用会出问题。

关键一步是**只留国界、去掉省界**。省级多边形之间共享完全相同的顶点（实测河北与
山西共享 168 个顶点），所以用"边出现次数"判定：一条边被两个省共用就是内部省界，
只被一个省用到的才是国界线。这样不需要做几何布尔运算，也不会引入缓冲区误差。

九段线的几何是 10 个狭长多边形（每条"段"本身是细长闭合形），不是线串，
所以也按描边处理。
"""
import json
import os
import subprocess
import urllib.request
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, 'data/modern_cn.json')
SRC = 'https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json'

JD_ADCODE = '100000_JD'
ND = 6          # 顶点量化到 1e-6 度，用于精确匹配共享边


def simplify_ring(ring, tol):
    """Douglas-Peucker。先简化再提取国界会破坏共享顶点，所以顺序是：
    先提取（用原始精度），再对结果折线简化。"""
    if len(ring) < 3:
        return ring
    keep = np.zeros(len(ring), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(ring) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = ring[i], ring[j]
        seg = b - a
        rel = ring[i + 1:j] - a
        L = float(np.hypot(seg[0], seg[1]))
        if L < 1e-12:
            d = np.hypot(rel[:, 0], rel[:, 1])
        else:
            d = np.abs(seg[0] * rel[:, 1] - seg[1] * rel[:, 0]) / L
        k = int(np.argmax(d))
        if d[k] > tol:
            m = i + 1 + k
            keep[m] = True
            stack += [(i, m), (m, j)]
    return ring[keep]


def outer_rings(geom):
    t, c = geom['type'], geom['coordinates']
    polys = [c] if t == 'Polygon' else c
    return [np.asarray(p[0], float) for p in polys]


def key_of(p):
    return (round(float(p[0]), ND), round(float(p[1]), ND))


def trace_boundaries(edges, start_pts):
    """把"只出现一次"的边串回折线。

    edges: {(k1,k2), ...}  无序边集合
    返回若干条折线（每条的端点度数为 1，或闭合成环）。
    """
    adj = defaultdict(set)
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)

    unused = set(edges)
    lines = []

    def walk(start, nxt):
        path = [start, nxt]
        unused.discard(frozenset((start, nxt)))
        cur, prev = nxt, start
        while True:
            cands = [n for n in adj[cur] if frozenset((cur, n)) in unused]
            if not cands:
                break
            n = cands[0]
            unused.discard(frozenset((cur, n)))
            path.append(n)
            prev, cur = cur, n
            if cur == start:      # 闭合
                break
        return path

    # 先从端点（度数 != 2）出发，能把开放折线走完整
    ends = [k for k, v in adj.items() if len(v) != 2]
    for s in ends:
        while True:
            nxts = [n for n in adj[s] if frozenset((s, n)) in unused]
            if not nxts:
                break
            lines.append(walk(s, nxts[0]))
    # 剩下的都是闭合环
    while unused:
        a, b = next(iter(unused))
        lines.append(walk(a, b))
    return lines


def fetch(url, cache_path):
    """下载 JSON。

    优先 curl：这台机器上 Python 的 SSL 证书链有问题
    （`Basic Constraints of CA cert not marked critical`），urllib 会直接失败，
    而 curl 用的是系统证书库，正常。urllib 作为回退，保证脚本在别处也能跑。
    """
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    try:
        subprocess.run(['curl', '-sSL', '--max-time', '120', '-o', cache_path, url],
                       check=True, capture_output=True)
        with open(cache_path, encoding='utf-8') as fh:
            return json.load(fh)
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    req = urllib.request.Request(url, headers={'User-Agent': 'curl/8'})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
    with open(cache_path, 'wb') as fh:
        fh.write(raw)
    return json.loads(raw.decode('utf-8'))


def main():
    print('downloading', SRC)
    src = fetch(SRC, os.path.join(HERE, 'data/raw/cn_100000_full.json'))

    provinces, jd_rings, names = [], [], []
    for f in src['features']:
        p = f['properties']
        ad = str(p.get('adcode') or '')
        ge = f.get('geometry')
        if not ge:
            continue
        if ad == JD_ADCODE:
            for r in outer_rings(ge):
                jd_rings.append(r)
        else:
            names.append(p.get('name'))
            provinces += outer_rings(ge)

    # ---- 用"边出现次数"提取国界
    counter = Counter()
    for ring in provinces:
        ks = [key_of(q) for q in ring]
        if ks[0] != ks[-1]:
            ks.append(ks[0])
        for i in range(len(ks) - 1):
            a, b = ks[i], ks[i + 1]
            if a != b:
                counter[frozenset((a, b))] += 1
    border_edges = {e for e, n in counter.items() if n == 1}
    print(f'  省界边(共用, 丢弃) {sum(1 for n in counter.values() if n > 1)}, '
          f'国界边(保留) {len(border_edges)}')

    lines = trace_boundaries(border_edges, None)
    print(f'  串成 {len(lines)} 条国界折线')

    # ---- 简化 + 落盘
    def dump(path):
        arr = np.asarray(path, float)
        s = simplify_ring(arr, 0.004)
        return [[round(float(x), 4), round(float(y), 4)] for x, y in s]

    border = [dump(l) for l in lines if len(l) >= 2]
    jd = [dump(r) for r in jd_rings]

    allpts = np.vstack(provinces + jd_rings)
    bbox = [float(allpts[:, 0].min()), float(allpts[:, 1].min()),
            float(allpts[:, 0].max()), float(allpts[:, 1].max())]

    payload = {
        'note': '当代中国疆界（含台湾、港澳、南海诸岛及九段线）。'
                '国界线由省级政区共享顶点去重提取，九段线按段保留。'
                '几何简化至约 0.004°，仅作视觉参照，不作测绘依据。',
        'source': SRC,
        'source_license': '阿里 DataV.GeoAtlas 行政区边界',
        'bbox': bbox,
        'provinces': names,
        'border': border,
        'nine_dash': jd,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False)
    print(f'wrote {OUT}')
    print(f'  国界 {len(border)} 条 / {sum(len(l) for l in border)} 点,'
          f' 九段线 {len(jd)} 段 / {sum(len(l) for l in jd)} 点')
    print(f'  bbox lon {bbox[0]:.2f}–{bbox[2]:.2f}  lat {bbox[1]:.2f}–{bbox[3]:.2f}')


if __name__ == '__main__':
    main()
