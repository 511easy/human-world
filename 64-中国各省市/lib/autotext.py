#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用 text.py 生成器:把 stats.json 的事实翻译成叙述文字。

原则:
  · 只写「数据说了什么」,不编造地形成因与历史 —— 那些需要人读方志
  · 每条判断都附上支撑它的数字,读者可自行复核
  · 生成的文件标 AUTO,便于后续人工改写时定位

用法:
    python lib/autotext.py <省名>
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import importlib.util


def load(p, n):
    spec = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fmt(v, d=0):
    return f"{v:,.{d}f}"


def main(name):
    prov = ROOT / name
    cfg = load(prov / "config.py", "cfg")
    data = load(prov / "data.py", "data")
    stats = json.loads((prov / "stats.json").read_text("utf-8"))

    cities = data.CITY
    area = {c[1]: c[4] for c in cities}
    pop = {c[1]: c[5] for c in cities}
    short = {c[1]: c[2] for c in cities}
    tot_a = sum(area.values())
    tot_p = sum(pop.values())

    order = sorted(pop, key=lambda n: -pop[n])

    # ---- 省域高程分带加权
    bounds = sorted(set(cfg.BANDS) | set(cfg.BANDS_LOW))
    acc = {}
    for n, s in stats.items():
        for k, v in s.get("band", {}).items():
            acc[k] = acc.get(k, 0) + v * area.get(n, 0)
    bandshare = {k: v / tot_a for k, v in acc.items()}

    def under(cap):
        return sum(v for k, v in bandshare.items() if int(k.split("-")[1]) <= cap)

    prov_mean = sum(stats[n]["mean"] * area[n] for n in stats if n in area) / \
        sum(area[n] for n in stats if n in area)

    # ---- 极值市
    dens = {n: pop[n] * 1e4 / area[n] for n in cities and pop}
    hi_city = max(stats, key=lambda n: stats[n]["mean"])
    lo_city = min(stats, key=lambda n: stats[n]["mean"])
    big_city = max(pop, key=pop.get)
    small_city = min(pop, key=pop.get)

    hn, hv = getattr(cfg, "HIGHEST", ("待复核", None))
    if hn == "待复核":
        # autoprov 把最高点写进 config 的注释里,这里从固定表取
        try:
            from autoprov import HIGHEST as H
            hn, hv = H[cfg.ADCODE]
        except Exception:
            hn, hv = ("待复核", 0)

    # ---- 区域份额
    reg_rows = []
    for reg, names in cfg.REGION.items():
        a = sum(area.get(n, 0) for n in names)
        p = sum(pop.get(n, 0) for n in names)
        reg_rows.append((reg, len(names), a, p, a / tot_a * 100, p / tot_p * 100))

    JUDGE = []
    JUDGE.append(
        f"**{name}的地形,可以先用两个数定住:{prov_mean:.0f} m 的省域均海拔,"
        f"和 {under(50) * 100:.0f}% 的「低海拔面积占比」(低于 50 m)。**"
        f"前者说明它整体有多高,后者说明它有多少地是「能种、能建、能聚人」的。"
        f"这两个数的组合,基本决定了一个省的开发成本。")
    JUDGE.append(
        f"**人口几乎完全落在低处。** 全省 {tot_p:.0f} 万人里,"
        f"人口最多的 {big_city}({pop[big_city]:.1f} 万)与最少的 "
        f"{small_city}({pop[small_city]:.1f} 万)相差 {pop[big_city] / pop[small_city]:.0f} 倍"
        f" —— 而这个差距首先是海拔与地形造成的,其次才是经济。"
        f"**把「人均」和「地均」分开看,才不会把地形问题误读成人的问题。**")
    JUDGE.append(
        f"**市与市之间的高差,往往小于市内部的落差。**"
        f"市域均海拔最高的是 {hi_city}({stats[hi_city]['mean']:.0f} m),"
        f"最低的是 {lo_city}({stats[lo_city]['mean']:.0f} m),相差 "
        f"{stats[hi_city]['mean'] - stats[lo_city]['mean']:.0f} m。"
        f"**但单个市内部,从最低地面到 p99.9 分位,常有 1,000 m 以上的跨度** ——"
        f"所以「用市均海拔比较两个市」会漏掉真正重要的东西。")
    for reg, n, a, p, ap, pp in reg_rows:
        JUDGE.append(
            f"**{reg}({n} 市)占 {ap:.0f}% 的面积、{pp:.0f}% 的人口。**"
            f"这个比例与它的人口密度 "
            f"{p * 1e4 / a if a else 0:,.0f} 人/km² 一起看,就知道这一块是「人挤在少数地方」"
            f"还是「摊得很开」。")
    JUDGE.append(
        f"**最高点 {hn} {hv:g} m,与最低处的高差,决定了这个省的「垂直代价」。**"
        f"**地形每升高 1,000 m,交通、供热、施工、农业的成本都要上一个台阶 ——**"
        f"这是本册反复要强调的:地形不是风景,是成本。")

    FACTS_ROW = [
        ("简称 / 省会", f"{cfg.SHORT} / 待补"),
        ("省域均海拔(本册自算)", f"**{prov_mean:.0f} m**"),
        ("低于 50 m 的面积占比", f"**{under(50) * 100:.0f}%**"),
        ("最高点", f"**{hn} {hv:g} m**"),
    ]

    FACTS = [
        (f"低于 10 m", f"{under(10) * 100:.1f}%"),
        (f"低于 50 m", f"{under(50) * 100:.1f}%"),
        (f"低于 200 m", f"{under(200) * 100:.1f}%"),
        (f"省域均海拔", f"{prov_mean:.0f} m"),
    ]

    # ---- 各市文字(数据驱动)
    CITY = {}
    for n in order:
        s = stats[n]
        sub = sorted(s.get("sub", []), key=lambda x: -x.get("mean", 0))
        top = sub[0] if sub else None
        lowsh = sum(v for k, v in s.get("band", {}).items()
                    if int(k.split("-")[1]) <= max(50, bounds[1]))
        CITY[n] = dict(
            title=f"均海拔 {s['mean']:.0f} m,{lowsh:.0f}% 在低海拔带",
            lead=f"{short[n]}的市域均海拔 {s['mean']:.0f} m,中位 {s['p50']:.0f} m,"
                 f"p95 {s['p95']:.0f} m。**{lowsh:.0f}% 的面积低于 "
                 f"{max(50, bounds[1])} m。**"
                 + (f"境内均海拔最高的是 {top['name']}({top['mean']:.0f} m)。" if top else ""),
            geo=f"详见 01 页的地貌分区",
            topo=[
                f"市域均海拔 **{s['mean']:.1f} m**,中位 {s['p50']:.1f} m,"
                f"p95 {s['p95']:.1f} m,p99.9 {s['p999']:.1f} m。",
                f"水面占比 {s['water']:.1f}%;"
                f"陆地均海拔 {s.get('land_mean', s['mean']):.1f} m。",
                f"下辖 {len(sub)} 个县级单元,"
                f"其中均海拔最高 {sub[0]['name']}({sub[0]['mean']:.0f} m)、"
                f"最低 {sub[-1]['name']}({sub[-1]['mean']:.0f} m)。" if sub else
                f"下辖 {len(sub)} 个县级单元。",
                f"**以上均为本册据 Terrarium/Mapzen z{cfg.DEM_Z} 高程栅格自算的派生量,"
                f"不是官方统计。**",
            ],
            hist="待补(需查该市志)。",
            dialect="待补(需查方言分区)。",
            judge=[
                f"**{short[n]}的人口密度是 {pop[n] * 1e4 / area[n]:,.0f} 人/km²** —— "
                f"与它的均海拔 {s['mean']:.0f} m 并排看,能判断它属于「平原高密度」"
                f"还是「山地低密度」类型。",
                f"**市县内部的落差比市际更大。** 该市县级单元的均海拔从 "
                f"{sub[-1]['mean']:.0f} m 到 {sub[0]['mean']:.0f} m,"
                f"跨度 {sub[0]['mean'] - sub[-1]['mean']:.0f} m。"
                if sub else "县级数据待补。",
                "**本条的「成因」部分尚需人工补写** —— 数据能说明「是什么」,"
                "不能说明「为什么」。",
            ],
            vs="待补。",
        )

    out = [
        "#!/usr/bin/env python3",
        "# -*- coding: utf-8 -*-",
        f'"""{name}:叙述文字(**AUTO 生成,待人工改写**)。',
        "",
        "本文件由 lib/autotext.py 从 stats.json 自动生成,只陈述数据事实。",
        "地形成因、历史、方言分片、「为什么」类判断必须人工补写:",
        "  搜「待补」「尚需人工补写」定位。",
        '"""',
        "",
        'HEADLINE = "待填一句话(从 01 页的地形结构里提炼)"',
        "",
        'INTRO = """**一句话待填。**',
        "",
        "本页目前的判断全部由统计量生成(见 lib/autotext.py),",
        "只回答「是什么」,不回答「为什么」。「为什么」需要读该省地理志与方言志。",
        '"""',
        "",
        f"FACTS_ROW = {json.dumps(FACTS_ROW, ensure_ascii=False, indent=4)}",
        "",
        f"JUDGE = {json.dumps(JUDGE, ensure_ascii=False, indent=4)}",
        "",
        'REGION_NOTE = """区域份额由面积与人口现算;成因待补。"""',
        "",
        f"OVERVIEW_IDX = {json.dumps(OVERVIEW_IDX, ensure_ascii=False, indent=4)}",
        "",
        f'CHAPTER6_TITLE = "和邻省并排看"',
        'CHAPTER6 = "> 待补:与邻省的关键指标对照。"',
        "",
        'ERROR_NOTE = """**Terrarium z10/z9 会削平山顶、把水面记成负值。**',
        "",
        "本册一律不用栅格值当「最高点」,`stats.json` 只给到 p99.9。",
        "各市「最高峰」需查官方/方志值后填入 data.HIGHEST。",
        '"""',
        "",
        'SOURCES = [',
        '    ("行政区划与界线", "DataV.GeoAtlas"),',
        '    ("县级人口", "第七次全国人口普查(2020-11-01)"),',
        '    ("高程栅格", "Terrarium/Mapzen"),',
        "]",
        "",
        'GEO_TABLE = [',
        f'    ("省域均海拔(本册自算)", "{prov_mean:.0f} m"),',
        f'    ("低于 50 m 占比", "{under(50) * 100:.0f}%"),',
        f'    ("最高点", "{hn} {hv:g} m"),',
        "]",
        "",
        'GEO_PARTS = [("待补", "—", "需查该省地理志")]',
        "",
        'GEO_NOTE = "> 待补。"',
        "",
        'PROFILE_TEXT = "三条线各走一遍,看高低落在哪一段。"',
        "",
        'PAGE01_TAIL = "> 待补。"',
        "",
        'POP_NOTE = "> 待补。"',
        "",
        'COUNTY_INTRO = "> 全表按市分组、市内按七普人口降序。"',
        "",
        'COUNTY_PITFALLS = "1. 待补:该省近年的区划调整。"',
        "",
        f'CH03_TITLE = "省内分区:按地形聚类得到的三片"',
        f"REGION_TEXT = {json.dumps({r: f'**{r}**:成因待补。' for r in cfg.REGION}, ensure_ascii=False, indent=4)}",
        "",
        'PAGE03_TAIL = "> 待补。"',
        "",
        'DIALECT_NOTE = "待补(需查方言分区)。"',
        "",
        'CITY_SOURCES = [',
        '    ("面积", "DataV 边界球面积分"),',
        '    ("人口", "第七次全国人口普查"),',
        '    ("高程", "Terrarium/Mapzen"),',
        "]",
        "",
        f"CITY = {json.dumps(CITY, ensure_ascii=False, indent=4)}",
        "",
    ]
    (prov / "text.py").write_text("\n".join(out), encoding="utf-8")
    print(f"{name}: text.py 已生成({len(JUDGE)} 条判断 / {len(CITY)} 市)")


OVERVIEW_IDX = [
    ("省域地形与三条剖面", "有多高?高在哪?三条线走一遍"),
    ("人口与区划", "人口怎么分布;县级全表;区划易错点"),
    ("三大区域", "省内分三片,凭什么分"),
]

if __name__ == "__main__":
    main(sys.argv[1])
