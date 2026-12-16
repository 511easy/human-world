"""Albers 等积圆锥投影 + 相机 + GeoJSON 读取。

为什么用 Albers：中国地图出版物的标准投影，东亚变形小、面积守恒（版图对比才有意义），
而且正反算都有闭式解 —— 反算能把屏幕像素还原成经纬度，地形底图才能精确对齐矢量。

坐标系约定：
    project(lon, lat) -> (x, y) 单位是"世界像素"，y 向下增长。
    Camera 给出 世界像素 -> 屏幕像素 的缩放与平移。
"""
import json
import math

import numpy as np

# ---------------------------------------------------------------- 投影常数
PHI1, PHI2, PHI0, LAM0 = 27.0, 47.0, 36.0, 105.0
R = 6371.0  # km，只用作比例尺

_p1, _p2, _p0, _l0 = map(math.radians, (PHI1, PHI2, PHI0, LAM0))
N = (math.sin(_p1) + math.sin(_p2)) / 2.0
C = math.cos(_p1) ** 2 + 2.0 * N * math.sin(_p1)
RHO0 = R * math.sqrt(C - 2.0 * N * math.sin(_p0)) / N
PX_PER_KM = 1.0 / 6.0  # 世界像素：1 px = 6 km


def project(lon, lat):
    """经纬度（度，可为数组）-> 世界像素 (x, y，y 向下增长 = 向南增长)。

    Albers 的原始公式里 rho 随纬度升高而减小，所以 RHO0 - rho*cos(theta)
    这个量是"越往北越大"；而屏幕坐标要求 y 向南增大，因此这里取负号。
    漏掉这个负号会让西伯利亚画在画面底部 —— 因为地形底图走的是同一个投影，
    两边一致，肉眼极难发现，但地理上完全是颠倒的。
    """
    lon = np.asarray(lon, dtype=np.float64)
    lat = np.asarray(lat, dtype=np.float64)
    lam = np.radians(lon)
    phi = np.radians(lat)
    rho = R * np.sqrt(np.maximum(C - 2.0 * N * np.sin(phi), 0.0)) / N
    theta = N * (lam - _l0)
    x = rho * np.sin(theta)
    y = rho * np.cos(theta) - RHO0
    return x * PX_PER_KM, y * PX_PER_KM


def unproject(x, y):
    """世界像素 (x, y) -> 经纬度 (lon, lat)。"""
    x = np.asarray(x, dtype=np.float64) / PX_PER_KM
    y = np.asarray(y, dtype=np.float64) / PX_PER_KM
    dy = y + RHO0
    rho = np.hypot(x, dy)
    rho = np.where(np.sign(N) * rho == 0.0, 1e-9, rho) * np.sign(N)
    theta = np.arctan2(np.sign(N) * x, np.sign(N) * dy)
    phi = np.arcsin(np.clip((C - (rho * N / R) ** 2) / (2.0 * N), -1.0, 1.0))
    lam = _l0 + theta / N
    return np.degrees(lam), np.degrees(phi)


class Camera:
    """世界像素空间里的一个视口：中心 (wx, wy) + 缩放 + 输出尺寸。

    为什么用世界坐标而不是经纬度做中心：做镜头推近/裁切时要能在世界像素上
    直接算偏移，用经纬度会引入投影非线性，和底图像素对不齐。
    """

    def __init__(self, wx, wy, scale, w, h):
        self.wx, self.wy, self.scale, self.w, self.h = wx, wy, scale, w, h

    @classmethod
    def at_lonlat(cls, lon, lat, scale, w, h):
        wx, wy = project(lon, lat)
        return cls(float(wx), float(wy), scale, w, h)

    def world_center(self):
        return self.wx, self.wy

    @property
    def lon(self):
        return float(unproject(self.wx, self.wy)[0])

    @property
    def lat(self):
        return float(unproject(self.wx, self.wy)[1])

    def to_screen(self, x, y):
        return (np.asarray(x) - self.wx) * self.scale + self.w / 2.0, \
               (np.asarray(y) - self.wy) * self.scale + self.h / 2.0

    def to_world(self, sx, sy):
        return (np.asarray(sx) - self.w / 2.0) / self.scale + self.wx, \
               (np.asarray(sy) - self.h / 2.0) / self.scale + self.wy

    def lerp(self, other, t):
        """尺度按对数插值，视觉上匀速。"""
        s = math.exp(math.log(self.scale) + (math.log(other.scale) - math.log(self.scale)) * t)
        return Camera(self.wx + (other.wx - self.wx) * t,
                      self.wy + (other.wy - self.wy) * t, s, self.w, self.h)

    def fit_box(self, lon0, lon1, lat0, lat1, pad=0.0):
        """算出把经纬度矩形装满画面所需的 scale，并设为中心。"""
        xs, ys = project(np.array([lon0, lon1, lon1, lon0]), np.array([lat0, lat0, lat1, lat1]))
        sw = max(xs.max() - xs.min(), 1e-6)
        sh = max(ys.max() - ys.min(), 1e-6)
        self.scale = min(self.w * (1 - pad) / sw, self.h * (1 - pad) / sh)
        self.wx = float((xs.min() + xs.max()) / 2.0)
        self.wy = float((ys.min() + ys.max()) / 2.0)
        return self

    def align_edges(self, lon0, lon1, lat_bottom, margin=0.0):
        """在不动 scale 的前提下平移，使指定纬线正好落在画面底边（可留 margin）。

        为什么需要它：fit_box 是"居中装满"，当宽高比和视窗不一致时，上下会各裁掉
        一截。对这幅图来说，裁掉北边无所谓（西伯利亚空着），裁掉南边是硬伤 ——
        南海和曾母暗沙不能出画。所以先用 fit_box 定尺度，再按南界对齐。
        """
        xs, _ = project(np.array([lon0, lon1]), np.array([lat_bottom, lat_bottom]))
        cx = float((xs.min() + xs.max()) / 2.0)
        _, y_b = project(np.array([cx]), np.array([lat_bottom]))
        y_b = float(y_b[0])
        self.wx = cx
        # 让 y_b 落在屏幕 y = h*(1-margin) 处
        self.wy = y_b - (self.h * (1.0 - margin) - self.h / 2.0) / self.scale
        return self

    def fit_geo_to_rect(self, lon0, lat0, lon1, lat1, rect, n=257):
        """把经纬度范围装进屏幕上的矩形 rect=(x0,y0,x1,y1)。

        关键陷阱：**不能只用四个角点算包围盒**。Albers 投影的平行圈是弧线而不是
        水平线，所以"经纬度矩形的四角"在投影后并不构成真实范围的包围盒。
        实测：四角算出的南界是 y=1274，而九段线真实南端在 y=1387 —— 低估了 113px，
        正好把南海诸岛推进底部的 HUD 区。

        正确做法：沿矩形四条边密集采样，取所有投影点的真实包围盒。
        """
        x0, y0, x1, y1 = rect
        t = np.linspace(0.0, 1.0, n)
        # 四条边都采：上下边（纬度固定、经度变化）在 Albers 下是弧线，
        # 左右边（经度固定、纬度变化）是直线，但一起采更省心。
        lo = np.concatenate([
            lon0 + (lon1 - lon0) * t,
            lon0 + (lon1 - lon0) * t,
            np.full(n, lon0),
            np.full(n, lon1),
        ])
        la = np.concatenate([
            np.full(n, lat0),
            np.full(n, lat1),
            lat0 + (lat1 - lat0) * t,
            lat0 + (lat1 - lat0) * t,
        ])
        xs, ys = project(lo, la)
        sw = max(xs.max() - xs.min(), 1e-9)
        sh = max(ys.max() - ys.min(), 1e-9)
        self.scale = min((x1 - x0) / sw, (y1 - y0) / sh)
        gx = float((xs.min() + xs.max()) / 2.0)
        gy = float((ys.min() + ys.max()) / 2.0)
        self.wx = gx + (self.w / 2.0 - (x0 + x1) / 2.0) / self.scale
        self.wy = gy + (self.h / 2.0 - (y0 + y1) / 2.0) / self.scale
        return self


def camera_for_crop(base_cam, src_w, src_h, out_w, out_h, zoom,
                    pan_x=0.0, pan_y=0.0):
    """给定底图相机与推近倍数，算出对应的输出相机。

    底图是用 base_cam 渲染成 src_w × src_h 的；现在要从中裁一块
    (zoom 倍推近，可再偏移 pan) 缩放到 out_w × out_h。
    """
    cw, ch = src_w / zoom, src_h / zoom
    # 裁切框中心（底图像素），pan 是相对可移动余量的比例 [-1, 1]
    max_dx = (src_w - cw) / 2.0
    max_dy = (src_h - ch) / 2.0
    ccx = src_w / 2.0 + pan_x * max_dx
    ccy = src_h / 2.0 + pan_y * max_dy
    # 底图像素 -> 世界像素
    wx = base_cam.wx + (ccx - src_w / 2.0) / base_cam.scale
    wy = base_cam.wy + (ccy - src_h / 2.0) / base_cam.scale
    return Camera(wx, wy, base_cam.scale * (out_w / cw), out_w, out_h)


# ---------------------------------------------------------------- 取景与版式
# 构图不再依赖"经纬度矩形"——这是一个踩过的坑：
# 用 (73.5, 3.4)-(135.1, 53.56) 这种"极值拼出来的矩形"去装箱，在 Albers 下会虚胖
# 1.57 倍。因为经度极值取自新疆到东北（约 40°N），纬度极值取自南海最南端（3.4°N），
# 两者不在同一条纬度上；而 Albers 的平行圈是弧线，低纬度弧特别长，把包围盒撑大了。
# 结果：按这个矩形取景，中国大陆只占画面 34.6%，白白浪费横向空间。
#
# 现在的做法（也是中国标准地图的通行做法）：**南海诸岛用附图**。
#   · 主图：73.5–135.1°E、15–53.6°N，覆盖大陆、海南、台湾，可以画得足够大；
#   · 附图：右下角一个小框，单独呈现南海诸岛与九段线，保证完整、合规。
# 这样既满足"框必须完整"，又不会让主体缩成一条。
SAFE_RECT_FRAC = (0.030, 0.135, 0.970, 0.880)   # 主图可用的地理区（占画幅比例）

# 主图范围（不含南海诸岛）
MAIN_BBOX = (73.50, 15.00, 135.10, 53.56)
# 附图范围（南海诸岛 + 九段线）
INSET_BBOX = (105.00, 2.80, 123.00, 23.50)

# 附图的定位不再写死矩形 —— 写死会犯和主图一样的错：
# 我第一版给的是 0.700–0.945 × 0.615–0.868（屏幕 627×364，宽高比 1.72），
# 而附图数据的宽高比是 0.960（纵向）。按那个框去裁，九段线的南北两端会被切掉两成。
# 改成"给定高度 + 右下角锚点，宽度由数据宽高比推出"，永远不会变形、不会裁切。
INSET_H_FRAC = 0.360        # 附图高度占画幅
INSET_MARGIN = (0.026, 0.092)   # (右边距, 下边距) 占画幅；下边距要留够，让附图
#                                  底边落在朝代条之上（实测 0.092 时恰好留 8px 余量）


def _bbox_aspect(bb, n=129):
    """经纬度范围在 Albers 下的真实宽高比（沿四边密集采样，不能用四角）。"""
    lon0, lat0, lon1, lat1 = bb
    t = np.linspace(0.0, 1.0, n)
    lo = np.concatenate([lon0 + (lon1 - lon0) * t, lon0 + (lon1 - lon0) * t,
                         np.full(n, lon0), np.full(n, lon1)])
    la = np.concatenate([np.full(n, lat0), np.full(n, lat1),
                         lat0 + (lat1 - lat0) * t, lat0 + (lat1 - lat0) * t])
    xs, ys = project(lo, la)
    return max(xs.max() - xs.min(), 1e-9) / max(ys.max() - ys.min(), 1e-9)


def safe_rect(w, h):
    l, t, r, b = SAFE_RECT_FRAC
    return (l * w, t * h, r * w, b * h)


def inset_rect(w, h):
    """附图矩形：右下角锚定，宽度由数据宽高比推出。"""
    ih = INSET_H_FRAC * h
    iw = ih * _bbox_aspect(INSET_BBOX)
    mx = INSET_MARGIN[0] * w
    my = INSET_MARGIN[1] * h
    x1, y1 = w - mx, h - my
    return (x1 - iw, y1 - ih, x1, y1)


# ---------------------------------------------------------------- GeoJSON
def rings_of(geom):
    """返回 [(ring, is_hole), ...]，把 Polygon / MultiPolygon 摊平。"""
    if geom is None:
        return []
    t, c = geom.get('type'), geom.get('coordinates')
    if t == 'Polygon':
        return [(np.asarray(c[0], float), False)] + [(np.asarray(r, float), True) for r in c[1:]]
    if t == 'MultiPolygon':
        out = []
        for poly in c:
            out.append((np.asarray(poly[0], float), False))
            out += [(np.asarray(r, float), True) for r in poly[1:]]
        return out
    if t == 'LineString':
        return [(np.asarray(c, float), False)]
    if t == 'MultiLineString':
        return [(np.asarray(r, float), False) for r in c]
    return []


def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def simplify(ring, tol):
    """Douglas-Peucker：画面上看不见的抖动先删掉，省渲染时间。

    注意闭合环的首尾是同一个点，基线长度为 0，必须退化成"到起点距离"
    否则整条环会被压成两个点。
    """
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
        L = math.hypot(seg[0], seg[1])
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


# ---------------------------------------------------------------- 自检
# 投影的正反算、以及"北在上"这两条一旦错了，图看起来仍然"正常"（因为底图和
# 矢量用同一套投影，一起错），只有对着经纬度检查才发现。所以这里硬断言。
def _selftest():
    for lon, lat in [(105, 35), (120, 45), (80, 25), (135, 20), (75, 48)]:
        a, b = unproject(*project(lon, lat))
        assert abs(float(a) - lon) < 1e-6 and abs(float(b) - lat) < 1e-6, \
            f'roundtrip failed at {lon},{lat}: got {float(a)},{float(b)}'

    _, y_north = project(105.0, 50.0)
    _, y_south = project(105.0, 20.0)
    assert float(y_north) < float(y_south), \
        'y grows downward, so a northern latitude must have a SMALLER y'

    # 纬度越高，纬线圈越短：Albers 下同一经度差在北边跨越的世界像素更少
    n = abs(float(project(125.0, 50.0)[0]) - float(project(115.0, 50.0)[0]))
    s = abs(float(project(125.0, 20.0)[0]) - float(project(115.0, 20.0)[0]))
    assert n < s, f'Albers must compress high latitudes: 50N={n:.2f} 20N={s:.2f}'


_selftest()
