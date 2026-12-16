"""中国疆域图：用 `65-历代疆域演变` 的 228 份快照 + Albers 投影。

为什么用 Albers 而不是 Robinson：中国地图出版物的标准投影就是 Albers 等积圆锥，
东亚变形小、**面积守恒** —— 版图比较才有意义。世界图用 Robinson 是因为要看全球轮廓。
两种投影各管一件事，不能混。

数据分两段：

* **前 2070 — 前 403**：`65/data/pre403/` 的手绘示意（`schematic=True`，
  渲染时降透明度，明示不是实测边界）；
* **前 403 — 1948**：jiangshan-map 导出的 228 份快照（GPL-3.0，近似边界）。

**相机全片固定**（和世界图同一条判断）：按政权包围盒自动取景会让小政权
被放大到填满画面，"版图在涨缩"这个信息就没了 —— 而那正是这张图唯一的用途。

⚠️ 边界是**示意性近似**，不能当测绘成果引用。卡面下方一直印着这句。
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
SRC65 = os.path.join(ROOT, '65-历代疆域演变')
DATA = os.path.join(SRC65, 'data')

# **不能用 `import proj`** —— 65 与 69 各有一个 proj.py（Albers / Robinson），
# 谁先进 sys.path 谁赢。这里用 importlib 按显式文件名加载，并起唯一的名字。
import importlib.util  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


CN = _load('cn_proj_albers', os.path.join(SRC65, 'src/proj.py'))
_cn_timeline = _load('cn_timeline', os.path.join(SRC65, 'src/timeline.py'))

# 取景范围（经纬度）。中国主体 + 一点呼吸，全片不变。
LON0, LON1 = 72.0, 136.0
LAT0, LAT1 = 16.0, 54.0

# **中国图用朱，世界图用石青。**
#
# 第一版两张图都用了石青蓝（中国 FILL (58,92,122) / 世界 LIT_FILL (74,128,166)），
# 视觉上是同一种颜色、同一套描边 —— 用户连着几次说"两张一样的图"，看到的就是这个。
# 而卡面上的标签本来就已经在用红（中国）/蓝（全球）区分了，地图却和标签不一个色。
# 现在对齐：**红色标签配红色地图，蓝色标签配蓝色地图**。
FILL = (206, 76, 56)           # 朱：本朝
EDGE = (245, 176, 156)         # 亮朱描边
SCHEM_FILL = (150, 58, 46)      # 示意图：暗一档的朱

RIVAL_FILL = (152, 104, 92)     # 对等政权：暗一档的朱
RIVAL_EDGE = (208, 156, 138)
NEIGH_EDGE = (146, 126, 118)    # 邻邦只描边，不填充

_snap_cache = {}
_phase_cache = None
_land_cache = {}


def phases():
    """[(from, to, path, title, schematic)]，按年份升序。"""
    global _phase_cache
    if _phase_cache is not None:
        return _phase_cache
    rows = []

    # 用前面按显式路径加载的模块，不能 `import timeline` —— 65 的 src 不在 sys.path 上
    for a, b, name, title, _span, _cap in _cn_timeline.PRE403:
        rows.append((a, b, os.path.join(DATA, 'pre403', name + '.geojson'),
                     title, True))

    with open(os.path.join(DATA, 'jiangshan_index.json'), encoding='utf-8') as fh:
        idx = json.load(fh)
    for dy in idx['dynasties']:
        for ph in dy['phases']:
            p = os.path.join(DATA, ph['file'].replace('snapshots/', 'snapshots/'))
            rows.append((ph['from'], ph['to'], p, dy['title'], False))
    rows.sort(key=lambda r: r[0])
    _phase_cache = rows
    return rows


def phase_at(year):
    """这个年份落在哪一段。落在所有段之外就取最近的一段。"""
    rows = phases()
    for a, b, p, t, s in rows:
        if a <= year <= b:
            return p, t, s
    return min(rows, key=lambda r: min(abs(r[0] - year), abs(r[1] - year)))[2:]


def load(path):
    if path not in _snap_cache:
        with open(path, encoding='utf-8') as fh:
            _snap_cache[path] = json.load(fh)
    return _snap_cache[path]


def rings_of(geom):
    if not geom:
        return []
    t, c = geom.get('type'), geom.get('coordinates')
    if t == 'Polygon':
        return [np.asarray(r, float) for r in c]
    if t == 'MultiPolygon':
        out = []
        for poly in c:
            out += [np.asarray(r, float) for r in poly]
        return out
    return []


# **取景框固定为中国本土，不是"全片政权并集"。**
#
# 上一版用 `view_bbox()` 求 228 个快照里所有 main/rival 的并集 ——
# 得到 lon 50..130、lat 12..50，**横跨 80 个经度 = 地球的 1/4**。
# 那张"中国图"因此看起来就是一张世界地图，和下面那张当然"一样"。
# 现在钉死在中国本土：72..136E、16..54N（含台湾、海南、朝鲜半岛北端）。
VIEW_LON = (72.0, 136.0)
VIEW_LAT = (16.0, 54.0)


def view_bbox():
    """固定取景框（世界像素）。"""
    xs, ys = [], []
    for lon in VIEW_LON:
        for lat in VIEW_LAT:
            x, y = CN.project(np.array([lon]), np.array([lat]))
            xs.append(float(x[0]))
            ys.append(float(y[0]))
    return (min(xs), min(ys), max(xs), max(ys))


# 自适应取景：框 = 本期疆域 bbox × PAD（外扩留白），且不小于 MIN_SPAN。
# 第一版 MIN_SPAN=300（约 1,800 km），前 1600 年商只占框的 3.5%，看着还是偏空；
# 改成按内容自适应 + 较小下限，让每一期的疆域都填满画框。
PAD = 1.22
MIN_SPAN = 90.0        # 约 540 km：再小就是一座城，不必再缩


class Frame:
    """经纬度 -> 屏幕。**按本期疆域自适应**，等比居中。

    为什么不再全片固定取景：前 1600 年的商只有一个点，固定框覆盖整个东亚，
    实测不透明像素只占 **0.8%** —— 那张图看起来就是空的（用户指出的第一条）。
    改成按本期疆域取景之后，每一期都填满画框。

    代价是"版图大小不能横向比较"。这个损失由**第三张图**补回来：
    那张把中国画在世界尺度上，涨缩一眼可见。所以两张图各答一个问题：
      · 这张答"这一期的疆域长什么样、内部怎么分"；
      · 第三张答"它在世界上占多大"。
    """

    def __init__(self, w, h, rings=None):
        self.w, self.h = int(w), int(h)
        if rings:
            xs, ys = [], []
            for ring in rings:
                if len(ring) < 3:
                    continue
                x, y = CN.project(ring[:, 0], ring[:, 1])
                xs.append(np.asarray(x, float))
                ys.append(np.asarray(y, float))
        else:
            xs = ys = []
        if xs:
            X = np.concatenate(xs)
            Y = np.concatenate(ys)
            x0, x1 = float(X.min()), float(X.max())
            y0, y1 = float(Y.min()), float(Y.max())
        else:
            x0, y0, x1, y1 = view_bbox()
        # 保证最小跨度，并把过小的框扩到 MIN_SPAN（以中心为准）
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        cw = max((x1 - x0) * PAD, MIN_SPAN)
        chh = max((y1 - y0) * PAD, MIN_SPAN)
        x0, x1 = cx - cw / 2.0, cx + cw / 2.0
        y0, y1 = cy - chh / 2.0, cy + chh / 2.0
        self.scale = min(w / cw, h / chh)
        self.ox = w / 2.0 - cx * self.scale
        self.oy = h / 2.0 - cy * self.scale

    def ring(self, ring):
        x, y = CN.project(ring[:, 0], ring[:, 1])
        return [tuple(p) for p in
                np.stack([x * self.scale + self.ox, y * self.scale + self.oy], axis=1)]


def china(year, w, h):
    """该年的中国疆域图层（RGBA，透明底）。返回 (图层, 政权名, 是否示意)。

    **只画 `main` 与 `rival`，不画 `neighbor`。**
    数据里每块政权都带 role：

        main     1 个   本朝（北魏）
        rival    6 个   对等政权（宋、北凉、北燕、吐谷浑、胡夏、西秦）
        neighbor 18 个  邻邦（笈多帝国、萨珊波斯、大和、阿伊努、柔然…）

    第一版把 22 块全画了，于是这张"中国图"从印度一直画到日本 ——
    看上去就是**一张世界地图**，和下面那张世界图几乎一样。
    用户连着几次说"两张一样的图叠在一起"，根因就在这里。

    去掉 neighbor 之后：北起柔然不画、西到波斯不画、东到日本不画，
    只剩中国本土及周边对等政权，一眼就看得出是东亚。
    """
    key = (year, w, h)
    if key in _land_cache:
        return _land_cache[key]

    path, title, schem = phase_at(year)

    feats = [f for f in load(path)['features']
             if (f['properties'].get('layer') or 'polity') == 'polity']
    if not feats:
        feats = load(path)['features']

    def role_of(f):
        r = f['properties'].get('role')
        if r in ('main', 'rival', 'neighbor'):
            return r
        t = str(f['properties'].get('title') or '')
        return 'main' if (t and (t in title or title in t)) else 'rival'

    # 只保留 main / rival。邻居不画 —— 画了它就成了世界地图。
    kept = [f for f in feats if role_of(f) != 'neighbor']
    if not kept:
        kept = feats

    # 取景按**本期实际疆域**自适应，否则早期小政权只占框的 1%（看起来是空的）
    all_rings = [r for f in kept for r in rings_of(f['geometry'])]
    F = Frame(w, h, rings=all_rings)
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # 先画 rival，再画 main（main 压在上面）
    for want in ('rival', 'main'):
        for feat in kept:
            if role_of(feat) != want:
                continue
            for ring in rings_of(feat['geometry']):
                if len(ring) < 3:
                    continue
                pts = F.ring(ring)
                if len(pts) < 3:
                    continue
                if want == 'main':
                    d.polygon(pts, fill=(SCHEM_FILL if schem else FILL) + (215,))
                else:
                    d.polygon(pts, fill=RIVAL_FILL + (140,))

    lw = max(1, int(w / 720))
    for want, col, alpha, wd in (('rival', RIVAL_EDGE, 190, lw),
                                 ('main', EDGE, 240, lw + 1)):
        for feat in kept:
            if role_of(feat) != want:
                continue
            for ring in rings_of(feat['geometry']):
                if len(ring) < 3:
                    continue
                pts = F.ring(ring)
                if len(pts) >= 3:
                    d.line(pts, fill=col + (alpha,), width=wd)

    _land_cache[key] = (im, title, schem, all_rings)
    return im, title, schem, all_rings
