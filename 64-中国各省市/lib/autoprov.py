#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全国批量生成器:从一个 adcode 自动建出 <省>/config.py 与 <省>/data.py。

设计原则:
  · config.py 里一切可算的都算:经纬度框、视野、高程分带、区域聚类、剖面线
  · data.py 里面积由边界积分算,人口取七普(城市级与县级同源,口径统一)
  · 省份差异(最高点、地貌构成)必须手填,不能猜 —— 未填的留 None,页面上标「待补」

用法:
    python lib/autoprov.py <adcode> <中文名> <slug>
    例:python lib/autoprov.py 130000 河北 hebei
"""
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

R = 6371008.8

PROV = {
    # adcode: (名称, 简称, slug, 高程分带, 平原口径低档)
    "130000": ("河北", "冀", "hebei"),
    "140000": ("山西", "晋", "shanxi"),
    "150000": ("内蒙古", "内蒙古", "neimenggu"),
    "210000": ("辽宁", "辽", "liaoning"),
    "220000": ("吉林", "吉", "jilin"),
    "230000": ("黑龙江", "黑", "heilongjiang"),
    "350000": ("福建", "闽", "fujian"),
    "360000": ("江西", "赣", "jiangxi"),
    "410000": ("河南", "豫", "henan"),
    "420000": ("湖北", "鄂", "hubei"),
    "430000": ("湖南", "湘", "hunan"),
    "440000": ("广东", "粤", "guangdong"),
    "450000": ("广西", "桂", "guangxi"),
    "460000": ("海南", "琼", "hainan"),
    "510000": ("四川", "川", "sichuan"),
    "520000": ("贵州", "黔", "guizhou"),
    "530000": ("云南", "滇", "yunnan"),
    "540000": ("西藏", "藏", "xizang"),
    "610000": ("陕西", "陕", "shaanxi"),
    "620000": ("甘肃", "甘", "gansu"),
    "630000": ("青海", "青", "qinghai"),
    "640000": ("宁夏", "宁", "ningxia"),
    "650000": ("新疆", "新", "xinjiang"),
}

# 各省级单位的官方/方志最高点(必填,不能猜)
HIGHEST = {
    "130000": ("小五台山", 2882.0),
    "140000": ("五台山北台叶斗峰", 3061.1),
    "150000": ("贺兰山主峰(内蒙古侧)/ 呼和巴什格", 2364.0),
    "210000": ("老秃顶子山", 1367.3),
    "220000": ("长白山白云峰", 2691.0),
    "230000": ("大秃顶子山", 1690.0),
    "350000": ("黄岗山", 2160.8),
    "360000": ("黄岗山(赣闽界)", 2160.8),
    "410000": ("老鸦岔垴", 2413.8),
    "420000": ("神农顶", 3106.2),
    "430000": ("神农峰(酃峰)", 2115.2),
    "440000": ("石坑崆", 1902.0),
    "450000": ("猫儿山", 2141.5),
    "460000": ("五指山二峰", 1867.1),
    "510000": ("贡嘎山", 7508.9),
    "520000": ("韭菜坪", 2900.6),
    "530000": ("卡瓦格博峰", 6740.0),
    "540000": ("珠穆朗玛峰", 8848.86),
    "610000": ("太白山拔仙台", 3771.2),
    "620000": ("祁连山团结峰(疏勒南山)", 5826.8),
    "630000": ("布喀达坂峰", 6860.0),
    "640000": ("贺兰山主峰", 3556.0),
    "650000": ("乔戈里峰", 8611.0),
}


def ring_area(ring):
    if len(ring) < 3:
        return 0.0
    a = 0.0
    for i in range(len(ring) - 1):
        lon1, lat1 = np.radians(ring[i][0]), np.radians(ring[i][1])
        lon2, lat2 = np.radians(ring[i + 1][0]), np.radians(ring[i + 1][1])
        a += (lon2 - lon1) * (2 + np.sin(lat1) + np.sin(lat2))
    return abs(a) * R * R / 2.0


def geom_area(geom):
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    tot = 0.0
    for rings in polys:
        if not rings:
            continue
        tot += ring_area(rings[0])
        for hole in rings[1:]:
            tot -= ring_area(hole)
    return tot / 1e6


def bbox(geom):
    t = geom["type"]
    polys = geom["coordinates"] if t == "MultiPolygon" else [geom["coordinates"]]
    xs, ys = [], []
    for rings in polys:
        for ring in rings:
            for c in ring:
                if isinstance(c[0], (int, float)):
                    xs.append(c[0])
                    ys.append(c[1])
    return min(xs), min(ys), max(xs), max(ys)


def kmeans3(pts):
    """极简 k-means(k=3)。返回每个点的簇号。"""
    P = np.array(pts, dtype=float)
    if len(P) <= 3:
        return list(range(len(P)))
    # 用经纬度范围归一化,避免经度权重大
    span = P.max(axis=0) - P.min(axis=0)
    span[span == 0] = 1
    Q = (P - P.min(axis=0)) / span
    # 初始中心:取 lon 最小的、lon 最大的、以及距这两者最远的
    c = [Q[np.argmin(Q[:, 0])], Q[np.argmax(Q[:, 0])]]
    d = np.min([np.linalg.norm(Q - x, axis=1) for x in c], axis=0)
    c.append(Q[np.argmax(d)])
    C = np.array(c)
    for _ in range(60):
        lab = np.argmin(np.linalg.norm(Q[:, None, :] - C[None, :, :], axis=2), axis=1)
        for k in range(3):
            if (lab == k).any():
                C[k] = Q[lab == k].mean(axis=0)
    return lab.tolist()


def region_names(P, lab, prov_name):
    """按簇中心相对整体的方位命名。

    先判断这三簇主要在哪个轴上分开(经向 / 纬向),
    再在主导轴上按位置排序命名,避免出现「第3片」这类回退。
    """
    P = np.array(P, dtype=float)
    cen = P.mean(axis=0)
    coslat = math.cos(math.radians(cen[1]))
    ks = sorted({k for k in lab})
    stats = {}
    for k in ks:
        idx = [i for i, x in enumerate(lab) if x == k]
        if idx:
            m = P[idx].mean(axis=0)
            stats[k] = ((m[0] - cen[0]) * coslat, m[1] - cen[1], len(idx))
    if len(stats) < 2:
        return {k: prov_name for k in stats}

    dxs = [v[0] for v in stats.values()]
    dys = [v[1] for v in stats.values()]
    lon_dom = (max(dxs) - min(dxs)) >= (max(dys) - min(dys))

    order = sorted(stats, key=lambda k: stats[k][0] if lon_dom else stats[k][1])
    # 两簇用「东/西」或「南/北」;三簇用「东/中/西」或「北/中/南」
    if lon_dom:
        names = ["西部", "东部"] if len(order) == 2 else ["西部", "中部", "东部"]
    else:
        names = ["南部", "北部"] if len(order) == 2 else ["南部", "中部", "北部"]
    out = {}
    for i, k in enumerate(order):
        if len(order) == 2:
            out[k] = names[i]
        else:
            out[k] = names[i] if len(order) == 3 else names[min(i, len(names) - 1)]
    # 若不足三簇,用主导轴的两端命名
    if len(order) == 2:
        pass
    return out


def is_bogus_sub(name):
    """数据源里的伪子项。

    citypopulation 的省级表里会出现三类不该当「下级区划」的条目:
      · 「东莞 市辖区」—— 不设区的地级市,源把市辖区当成一个子项
      · 「湖北省省直辖县级行政区划」—— 省直辖县级单位的汇总行
      · 「海南省省直辖县级行政区划」—— 同上
    它们不是真实的下级行政区,混进来会让「市的下一级是它自己」或凭空多一级。
    """
    if not name:
        return True
    if " " in name:
        return True
    if "市辖区" in name:
        return True
    if "省直辖" in name:
        return True
    return False


def main(adcode, name, slug):
    prov_dir = ROOT / name
    geo = prov_dir / "geojson"
    if not (geo / f"{adcode}_full.json").exists():
        raise SystemExit(f"缺 {geo}/{adcode}_full.json")

    provj = json.loads((geo / f"{adcode}_full.json").read_text("utf-8"))
    feats = provj["features"]

    # ---- 面积、人口
    pops = json.loads(pathlib.Path(f"/tmp/cn/rows_{slug}.json").read_text("utf-8"))
    pops = [r for r in pops if r[1] != "省"]
    citynames = {f["properties"]["name"] for f in feats}

    groups, cur = {}, None
    for r in pops:
        nm, typ = r[0], r[1]
        p7 = int(r[5].replace(",", ""))
        if nm in citynames:
            cur = nm
            groups[cur] = {"self": p7, "subs": {}}
        elif cur and not is_bogus_sub(nm):
            groups[cur]["subs"][nm] = p7

    CITY, COUNTY = [], {}
    for f in feats:
        p = f["properties"]
        nm, code = p["name"], p["adcode"]
        g = groups.get(nm, {"self": 0, "subs": {}})
        CITY.append((str(code), nm, nm.replace("市", "").replace("地区", "")
                     .replace("自治州", "").replace("盟", ""), "", round(geom_area(f["geometry"])),
                     round(g["self"] / 1e4, 2), 0.0))
        # 不设区的市(东莞、中山、儋州、嘉峪关等)没有下级区划:
        # 此时 subs 即便非空也是数据源误判,一律清空,由页面标注「不设区」
        if not p.get("childrenNum"):
            COUNTY[nm] = {}
        else:
            COUNTY[nm] = dict(g["subs"])

    # ---- 经纬度框
    lons, lats = [], []
    for f in feats:
        x0, y0, x1, y1 = bbox(f["geometry"])
        lons += [x0, x1]
        lats += [y0, y1]
    LON0, LON1 = min(lons) - 0.12, max(lons) + 0.12
    LAT0, LAT1 = min(lats) - 0.10, max(lats) + 0.10
    vLON0, vLON1 = min(lons) - 0.06, max(lons) + 0.06
    vLAT0, vLAT1 = min(lats) - 0.05, max(lats) + 0.05
    spanx = vLON1 - vLON0
    midlat = (vLAT0 + vLAT1) / 2
    aspect = 1.0 / max(0.25, math.cos(math.radians(midlat)))

    # ---- 区域聚类(按市中心)
    ctrs = [(f["properties"]["center"][0], f["properties"]["center"][1]) for f in feats]
    lab = kmeans3(ctrs)
    rn = region_names(ctrs, lab, name)
    REGION = {}
    for i, f in enumerate(feats):
        REGION.setdefault(rn[lab[i]], []).append(f["properties"]["name"])

    # ---- 高程分带:留给 compute 之后自适应;这里给一个宽覆盖的初值
    BANDS = [0, 200, 500, 1000, 1500, 2000, 3000, 4000, 5000, 9000]
    BANDS_LOW = [0, 10, 50, 100]

    # ---- 三条剖面:东西 / 南北 / 斜线
    prof = []

    def snap(pts):
        return [(round(min(max(x, vLON0 + 0.02), vLON1 - 0.02), 3),
                 round(min(max(y, vLAT0 + 0.02), vLAT1 - 0.02), 3)) for x, y in pts]

    my = (vLAT0 + vLAT1) / 2
    mx = (vLON0 + vLON1) / 2
    prof.append(("A", "A 西—东:全省东西向",
                 snap([(vLON0 + 0.03, my + (vLAT1 - vLAT0) * 0.05),
                       (mx, my), (vLON1 - 0.03, my - (vLAT1 - vLAT0) * 0.05)]), []))
    prof.append(("B", "B 北—南:全省南北向",
                 snap([(mx + (vLON1 - vLON0) * 0.05, vLAT1 - 0.03),
                       (mx, my), (mx - (vLON1 - vLON0) * 0.05, vLAT0 + 0.03)]), []))
    prof.append(("C", "C 西北—东南:斜穿",
                 snap([(vLON0 + 0.04, vLAT1 - 0.04), (mx, my),
                       (vLON1 - 0.04, vLAT0 + 0.04)]), []))

    hn, hv = HIGHEST[adcode]
    cfg = f'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""{name}:省册配置(由 lib/autoprov.py 自动生成)。

坐标框、视野、区域聚类、剖面线都是从 geojson 自动算的;
HIGHEST 与 GEO_* 事实需人工复核,已在 text.py 里标「待复核」。
"""

NAME = "{name}"
SHORT = "{PROV[adcode][1]}"
ADCODE = {adcode}

POP_LABEL = "七普 2020-11-01"      # 本批人口为七普,不是年度常住

DEM_Z = 9
DEM_DIR = "/tmp/{slug}dem"
DEM_DIR9 = "/tmp/{slug}dem8"

LON0, LON1 = {LON0:.3f}, {LON1:.3f}
LAT0, LAT1 = {LAT0:.3f}, {LAT1:.3f}

VIEW = ({vLON0:.3f}, {vLON1:.3f}, {vLAT0:.3f}, {vLAT1:.3f})
ASPECT = {aspect:.3f}
VERT_EXAG = 12

BANDS = {BANDS}
BANDS_LOW = {BANDS_LOW}

REGION = {json.dumps(REGION, ensure_ascii=False, indent=4)}

PROFILES = {json.dumps(prof, ensure_ascii=False, indent=4)}

SPOTS = []
WATERS = []

HIGHEST = ("{hn}", {hv})

HEADLINE = "{name}:待填一句话"
SUBTITLE = "{name} · 数据口径见 README"
FACTS = []
CONCLUSION = "待填。"

PROFILE_SEGS = {{"A": [], "B": [], "C": []}}
PROFILE_LEAD = "三条线各走一遍。"
'''
    (prov_dir / "config.py").write_text(cfg, encoding="utf-8")

    lines = ['#!/usr/bin/env python3', '# -*- coding: utf-8 -*-',
             f'"""{name}:市/县级基础数据(由 lib/autoprov.py 自动生成)。', '',
             '人口:第七次全国人口普查(2020-11-01),市、县同源,口径统一。',
             '面积:由 DataV 边界按球面积分计算(非年鉴值)。',
             'GDP:本批未采集,留 0,页面显示为「—」。',
             '最高点:见 HIGHEST,需人工复核。',
             '"""', '',
             '# 代码, 名称, 简称, 驻地, 面积km², 七普常住万人, GDP亿元',
             'CITY = [']
    for c in CITY:
        lines.append(f'    ("{c[0]}", "{c[1]}", "{c[2]}", "{c[3]}", {c[4]}, {c[5]}, 0.0),')
    lines += [']', '', 'HIGHEST = {']
    for c in CITY:
        lines.append(f'    "{c[1]}": ("待复核", None),')
    lines += ['}', '', '# 县级:市 → {县级名: 七普人口}', 'COUNTY = {']
    for c in CITY:
        sub = COUNTY.get(c[1], {})
        if not sub:
            continue
        lines.append(f'    "{c[1]}": {{')
        items = list(sub.items())
        for i in range(0, len(items), 3):
            lines.append('        ' + ' '.join(f'"{k}": {v},' for k, v in items[i:i + 3]))
        lines.append('    },')
    lines += ['}', '']
    (prov_dir / "data.py").write_text('\n'.join(lines), encoding="utf-8")

    # 省级最高点单独写进 config,供 text 使用
    print(f"{name}: {len(CITY)} 市 / {sum(len(v) for v in COUNTY.values())} 县级 "
          f"| 最高 {hn} {hv} | 区域 {list(REGION)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
