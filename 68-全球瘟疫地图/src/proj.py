"""Robinson 世界投影 + 相机 + GeoJSON 工具。

为什么用 Robinson：它的用途就是"世界全图"，高纬变形小、整体轮廓是大家认得的
那个椭圆矩形。等积投影（Albers 之类）适合单国，放在世界图上会让非洲缩水、
格陵兰膨胀，观众第一眼就会觉得"不对"。

坐标系约定：
    project(lon, lat) -> 世界像素 (x, y)，y 向下增长（= 向南增大）。
    Camera 负责 世界像素 -> 屏幕像素。

比例尺：S 是世界像素半径（赤道半宽）。取 S=1000 时全世界 2000×1014 px。
"""
import json
import math

import numpy as np

# Robinson 标准表（每 5° 一条，0°–90°）
# X 是经度方向的收缩因子（赤道=1），Y 是纬度方向的累积（极点=1）
ROB_X = [1.0000, 0.9986, 0.9954, 0.9900, 0.9822, 0.9730, 0.9600, 0.9427,
         0.9216, 0.8962, 0.8679, 0.8350, 0.7986, 0.7597, 0.7186, 0.6732,
         0.6213, 0.5722, 0.5322]
ROB_Y = [0.0000, 0.0620, 0.1240, 0.1860, 0.2480, 0.3100, 0.3720, 0.4340,
         0.4958, 0.5571, 0.6176, 0.6769, 0.7346, 0.7903, 0.8435, 0.8936,
         0.9394, 0.9761, 1.0000]
_LATS = np.arange(0, 95, 5, dtype=float)

# 真正的 Robinson 不是 1:1 —— 赤道半宽 0.8487·π·R，极点半高 1.3523·R，
# 全世界宽高比 1.9716。把 Y 乘上这个比值，图才不会左右被压扁。
ASPECT = 1.3523 / (0.8487 * math.pi)

S = 1000.0          # 世界像素半径


def project(lon, lat, s=S):
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    a = np.clip(np.abs(lat), 0.0, 90.0)
    x = np.interp(a, _LATS, ROB_X) * (lon / 180.0) * s
    y = -np.interp(a, _LATS, ROB_Y) * ASPECT * np.sign(lat) * s
    return x, y


def unproject(x, y, s=S):
    """世界像素 -> 经纬度。只有校验脚本和"这个点出画了吗"用到。"""
    x = np.asarray(x, dtype=float) / s
    v = -np.asarray(y, dtype=float) / (ASPECT * s)
    a = np.interp(np.abs(v), ROB_Y, _LATS)          # Y 单调，直接反查
    xf = np.interp(a, _LATS, ROB_X)
    lon = np.clip(x / np.maximum(xf, 1e-9), -1, 1) * 180.0
    lat = a * np.sign(v) if np.ndim(v) == 0 else a * np.where(v < 0, -1.0, 1.0)
    return lon, lat


class Camera:
    """世界像素里的视口：中心 (wx, wy) + 缩放 + 输出尺寸。"""

    def __init__(self, wx, wy, scale, w, h):
        self.wx, self.wy, self.scale, self.w, self.h = float(wx), float(wy), float(scale), int(w), int(h)

    def to_screen(self, x, y):
        return (np.asarray(x) - self.wx) * self.scale + self.w / 2.0, \
               (np.asarray(y) - self.wy) * self.scale + self.h / 2.0

    def to_world(self, sx, sy):
        return (np.asarray(sx) - self.w / 2.0) / self.scale + self.wx, \
               (np.asarray(sy) - self.h / 2.0) / self.scale + self.wy

    def pt(self, lon, lat):
        """经纬度 -> 屏幕浮点 (x, y)。"""
        x, y = project(lon, lat)
        return float(self.to_screen(x, y)[0]), float(self.to_screen(x, y)[1])

    def fit_world(self, width_frac=0.94):
        """固定机位：全世界按 width_frac 装满画面宽度，水平垂直都居中。"""
        self.wx, self.wy = 0.0, 0.0
        self.scale = self.w * width_frac / (2.0 * S)
        return self

    def fit_events(self, events, rect, pads):
        """固定机位：按**事件点**的包围盒取景，"圆 + 余量"全部装进安全矩形。

        这是我改的第三版，前两版都错在同一个地方：先定窗口再放点。定窗口时
        没人知道"莫斯科那个点半径有多大"，结果欧洲的光点正好压在上暗带边缘，
        脉冲环糊进标题。

        现在反过来：每个点带着自己的余量（像素）进场，要求是

            rect_top + pad_i  ≤  y_screen(p_i) - pad_i
            rect_bot - pad_i  ≥  y_screen(p_i) + pad_i

        难点是 pad 是**像素**，换算成世界坐标要除以 scale，而 scale 正是要求的
        未知数。所以这里用不动点迭代：给一个 scale 初值，把每个 pad 换算成世界
        坐标、求包围盒、用包围盒再算出一个新 scale，重复到收敛（实测 6 次内）。

        代价是画面比"铺满全世界"窄 —— 太平洋与极区被裁掉。但那里一场疫也没有。
        """
        x0, y0, x1, y1 = rect
        assert len(pads) == len(events), '每个事件都要给一个余量'
        wxs, wys = [], []
        for e in events:
            wx, wy = project(e['lon'], e['lat'])
            wxs.append(float(wx))
            wys.append(float(wy))
        pad = [float(p) for p in pads]

        s = (x1 - x0) / max(max(wxs) - min(wxs), 1e-6)
        for _ in range(24):
            lo_x = min(w - p / s for w, p in zip(wxs, pad))
            hi_x = max(w + p / s for w, p in zip(wxs, pad))
            lo_y = min(w - p / s for w, p in zip(wys, pad))
            hi_y = max(w + p / s for w, p in zip(wys, pad))
            s_new = min((x1 - x0) / max(hi_x - lo_x, 1e-9),
                        (y1 - y0) / max(hi_y - lo_y, 1e-9))
            if abs(s_new - s) < 1e-9:
                s = s_new
                break
            s = s_new
        self.scale = s
        assert s > 0, f'安全矩形装不下光晕余量: s={s:.4f}'

        # 内容包围盒居中到安全矩形
        cx = (min(w - p / s for w, p in zip(wxs, pad)) + max(w + p / s for w, p in zip(wxs, pad))) / 2
        cy = (min(w - p / s for w, p in zip(wys, pad)) + max(w + p / s for w, p in zip(wys, pad))) / 2
        self.wx = cx - ((x0 + x1) / 2.0 - self.w / 2.0) / s
        self.wy = cy - ((y0 + y1) / 2.0 - self.h / 2.0) / s
        return self

    def rescaled(self, w, h):
        """同一个取景换算到另一个输出尺寸（底图 -> 成片）。"""
        k = w / float(self.w)
        return Camera(self.wx, self.wy, self.scale * k, w, h)

    def dumps(self):
        return dict(wx=self.wx, wy=self.wy, scale=self.scale, w=self.w, h=self.h)

    @classmethod
    def loads(cls, d):
        return cls(d['wx'], d['wy'], d['scale'], d['w'], d['h'])


# ---------------------------------------------------------------- GeoJSON
def rings_of(geom):
    """返回 [(ring, is_hole), ...]，把 Polygon / MultiPolygon 摊平。"""
    if not geom:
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
    return []


def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def simplify(ring, tol):
    """Douglas-Peucker。世界图每像素代表的经度很大，抖动用不着留。"""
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
def _selftest():
    for lon, lat in [(0, 0), (120, 45), (-70, -20), (10, 70), (-170, -60)]:
        a, b = unproject(*project(lon, lat))
        assert abs(float(a) - lon) < 1e-6 and abs(float(b) - lat) < 1e-6, \
            f'roundtrip failed at {lon},{lat}: got {float(a):.3f},{float(b):.3f}'
    # 北在上：北纬的 y 必须更小
    _, yn = project(0.0, 60.0)
    _, ys = project(0.0, -60.0)
    assert float(yn) < float(ys), 'y grows south, so north must have smaller y'
    # 世界宽高比 1.97
    w = float(project(180.0, 0.0)[0]) * 2
    h = float(project(0.0, 90.0)[1]) * 2
    assert 1.9 < abs(w / h) < 2.05, f'Robinson aspect should be ~1.97, got {abs(w/h):.2f}'


_selftest()
