"""把 Natural Earth / HydroRIVERS 的矢量水系导出成本项目用的 npz。

为什么不用原始 shapefile：basemap 每渲一次底图都要读，shapefile 解析 140 万条
要素要 20 秒以上；导出成 npz 后是一个对象数组，几秒就能读回来。

三个层：
  · rivers_ea.npz   HydroRIVERS v10 亚洲片，按流量（DIS_AV_CMS）筛选。
                    这条数据是 1:1 级别的，东亚有 140 万段，比 Natural Earth 的
                    303 条河强太多 —— 这就是"能看见河流"的来源。
  · lakes_ea.npz    Natural Earth 1:10m 湖泊（含中国五大湖、青海湖、贝加尔）。
  · glaciers_ea.npz Natural Earth 1:10m 冰川范围。用来替代"海拔超过 X 就刷白"，
                    让雪只出现在真正的冰川和山脊上。

用法（一次性）：
    python src/fetch_water.py --hydrorivers /path/to/HydroRIVERS_v10_as.shp
"""
import os
import sys
import zipfile

import numpy as np
import shapefile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, 'data')

# 画面范围 + 余量。河湖只在画面里画，超出的不入库，省内存也省遍历时间。
LON = (24.0, 184.0)
LAT = (-9.0, 69.0)

# 河流筛选：流量（m3/s）不低于这个值。1.0 时画面内有 41 万段，细到看不见；
# 取 8 让画面里留下约 18 万段 —— 干流、支流都在，季节性小溪不在。
MIN_DIS = 8.0


def in_bbox(bb):
    return not (bb[2] < LON[0] or bb[0] > LON[1] or bb[3] < LAT[0] or bb[1] > LAT[1])


def export_rivers(shp, out):
    r = shapefile.Reader(shp)
    coords, dis = [], []
    for sr in r.iterShapeRecords():
        if not in_bbox(sr.shape.bbox):
            continue
        d = sr.record.as_dict()
        q = float(d.get('DIS_AV_CMS') or 0.0)
        if q < MIN_DIS:
            continue
        pts = np.asarray(sr.shape.points, np.float64)
        if len(pts) < 2:
            continue
        coords.append(pts)
        dis.append(q)
    arr = np.empty(len(coords), object)
    for i, c in enumerate(coords):
        arr[i] = c
    np.savez_compressed(out, coords=arr, dis=np.asarray(dis, np.float64))
    print(f'  rivers: {len(coords)} segments, dis {min(dis):.1f}..{max(dis):.0f} m3/s')


def export_ocean(shp, out):
    """海洋多边形（含里海、黑海等内陆海）。

    为什么要单独导出：海陆界限**不能**用 `h <= 0` 判断。里海水面是 -28 m，而里海
    沿岸低地本身也略低于海平面；拿高程阈值判，这一带的海陆掩膜会在陆/海之间来回
    跳，画面上就是一串阶梯状色块。矢量多边形是权威的海陆界限。

    结构上有个坑：整个海洋是**一个** MultiPolygon，里面混着外层环（大洋）和洞
    （大陆、岛屿、湖中岛）。要正确填充必须用 **even-odd** —— 把所有环叠在一起做
    XOR，嵌套深度为奇数处才是水。这样：
        世界大洋外环（填满） → 大陆环（挖掉） → 里海环（再填上）
    正好是对的。如果按 part 逐个 fill，日本、菲律宾会整片变成海。

    所以这里只负责原样导出所有环 + 所属 feature 编号，even-odd 由 basemap 用
    ImageChops.add 累加再取模 2 来实现（那是 C 速度，6821 个环也不用等）。
    """
    r = shapefile.Reader(shp)
    rings, feats = [], []
    for fi, sr in enumerate(r.iterShapeRecords()):
        if not in_bbox(sr.shape.bbox):
            continue
        pts = np.asarray(sr.shape.points, np.float64)
        parts = list(sr.shape.parts) + [len(pts)]
        for i in range(len(parts) - 1):
            seg = pts[parts[i]:parts[i + 1]]
            if len(seg) < 3:
                continue
            if seg[:, 0].max() - seg[:, 0].min() > 179.0:
                # 跨日界线的环：把经度按连续性展开（±360 累加），否则 Albers 下
                # 会从画面一端拉一条直线到另一端。展开后投影仍然正确。
                lam = seg[:, 0].copy()
                d = np.diff(lam)
                d = (d + 180.0) % 360.0 - 180.0
                seg = seg.copy()
                seg[:, 0] = np.concatenate([[lam[0]], lam[0] + np.cumsum(d)])
                # 把整环平移到画面所在经度带（中心 105°E）
                seg[:, 0] += 360.0 * round((105.0 - float(seg[:, 0].mean())) / 360.0)
            rings.append(seg)
            feats.append(fi)
    arr = np.empty(len(rings), object)
    for i, r_ in enumerate(rings):
        arr[i] = r_
    np.savez_compressed(out, rings=arr, feat=np.asarray(feats, np.int32))
    print(f'  ocean: {len(rings)} rings from {len(set(feats))} features (even-odd)')


def _rings(shp, keep=None):
    """把一个 shapefile 里的多边形摊平成独立的闭合环列表。

    **必须按 part 拆开。** shapefile 的 MultiPolygon 用 `parts` 数组记录每个环的
    起始下标；直接 `np.asarray(shape.points)` 会把所有 part 首尾拼成一条长数组，
    再喂给 `ImageDraw.polygon()` 就会从 part1 的末点拉一条**直线**到 part2 的首点。
    实测贝加尔湖有 2 个 part、跨 6.25°，画面上就是一条横贯湖面的直线；冰川更糟
    （有个 11 part、跨 3.92° 的要素）。这就是"画面上明显有一条直线"的来源。

    洞（islands in lakes）在这里不区分：湖泊内部的岛用同一套环一起栅格化会被填成
    水面，但在这个尺度上湖中岛只有几个像素，不值得引一套 even-odd 填充。
    """
    r = shapefile.Reader(shp)
    rings = []
    for sr in r.iterShapeRecords():
        if not in_bbox(sr.shape.bbox):
            continue
        if keep and not keep(sr.record.as_dict()):
            continue
        pts = np.asarray(sr.shape.points, np.float64)
        parts = list(sr.shape.parts) + [len(pts)]
        for i in range(len(parts) - 1):
            seg = pts[parts[i]:parts[i + 1]]
            if len(seg) < 3:
                continue
            rings.append(seg)
    return rings


def export_lakes(shp, out):
    # scalerank 越小越重要。9 之后是几百个高原小湖，1080p 下只有 1px，删掉
    rings = _rings(shp, keep=lambda d: (d.get('scalerank') or 99) <= 9)
    arr = np.empty(len(rings), object)
    for i, r_ in enumerate(rings):
        arr[i] = r_
    np.savez_compressed(out, rings=arr)
    print(f'  lakes: {len(rings)} polygons')


def export_glaciers(shp, out):
    rings = _rings(shp)
    arr = np.empty(len(rings), object)
    for i, r_ in enumerate(rings):
        arr[i] = r_
    np.savez_compressed(out, rings=arr)
    print(f'  glaciers: {len(rings)} polygons')


def main():
    hr = None
    if '--hydrorivers' in sys.argv:
        hr = sys.argv[sys.argv.index('--hydrorivers') + 1]
    os.makedirs(DATA, exist_ok=True)

    if hr:
        export_rivers(hr, os.path.join(DATA, 'rivers_ea.npz'))
    else:
        print('  (skip rivers: pass --hydrorivers path)')

    lakes = os.path.join(DATA, 'raw/ne_10m_lakes.shp')
    glac = os.path.join(DATA, 'raw/ne_10m_glaciated_areas.shp')
    if os.path.exists(lakes):
        export_lakes(lakes, os.path.join(DATA, 'lakes_ea.npz'))
    if os.path.exists(glac):
        export_glaciers(glac, os.path.join(DATA, 'glaciers_ea.npz'))


if __name__ == '__main__':
    main()
