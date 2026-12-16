"""舞台：画面分带、光晕尺寸、唯一的那一台相机。

底图和渲染器必须用**同一台相机**，否则光点会飘出大陆。所以取景只在这里算一次：

    camera_for(events, W, H)

底图按 3840×2160 算，渲染器把它换算到 1920×1080（Camera.rescaled），
换算只是等比缩放，不会引入偏移。

分带也是同一件事的一部分：
    0        ─ BAND_TOP      上暗带：片名 / 章节 / 年份读数
    BAND_TOP ─ 1-BAND_BOT    地图：所有光点必须落在这里（这是断言，见 verify.py）
    1-BAND_BOT ─ 1           下暗带：事件卡 / 人口图 / 章节带

光点尺寸的常数也放在这里，因为"取景要留多少余量"和"光点能画多大"是同一个数。
两边分头写死是这类版面 bug 的唯一来源：改了动画幅度忘了改余量，点就压进标题。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proj as PJ  # noqa: E402

BAND_TOP = 0.150
BAND_BOT = 0.290

# 地图可用矩形（占画幅比例），在两条暗带之间再各让 6 px 的呼吸
MAP_RECT = (0.030, BAND_TOP + 0.006, 0.970, 1 - BAND_BOT - 0.006)

CORE_MULT = 1.15         # 光点核心半径 = 数据半径 × 这个
RING_GROWTH = 1.30       # 最外脉冲环 = 核心半径 × (1 + RING_GROWTH)
RING_MAX = CORE_MULT * (1.0 + RING_GROWTH)

LABEL_PAD = 120.0        # 地名标签从圆心算起的最大外扩（1080p）
GLOBAL_GLOW = (7.0, 26.0)  # 全球性光晕：核心半径 × 倍数 + 固定余量


def extent_1080(e):
    """这个事件最远会画到离圆心多少个像素（1080p 基准）。

    只算脉冲环，**不算全球性光晕** —— 那是一层低透明度的柔光，被暗带切掉
    一点也不影响阅读，而它的半径按 continent 尺度算，一旦计入就会把取景
    余量推到画面装不下（avail - 2·pad 变负，scale 变负数）。
    """
    return e['radius'] * RING_MAX


def pads_1080(events):
    """每个事件的取景余量。

    只算**脉冲环**，不算地名宽度 —— 地名在渲染时会被夹回地图矩形内
    （见 render._draw_focus），所以它不会跑出画外；而按最大地名宽度四周留白，
    会把整张地图白白缩小三分之一。

    逐点给余量而不是全局取最大值：黑死病那个点要大余量，SARS 只要小余量。
    """
    return [extent_1080(e) for e in events]


def map_rect(w, h):
    l, t, r, b = MAP_RECT
    return (l * w, t * h, r * w, b * h)


def camera_for(events, w, h):
    """余量按输出尺寸等比缩放：1080p 用 pads_1080，4K 底图下翻倍。

    不这样做的话，底图用 4K 尺寸算出的余量只有 1080p 的一半，底图与成片的
    取景会差几个像素 —— 对光点位置来说这就是"点在海岸线上还是海面上"的差别。
    """
    k = w / 1920.0
    return PJ.Camera(0, 0, 1.0, w, h).fit_events(events, map_rect(w, h),
                                                pads=[p * k for p in pads_1080(events)])
