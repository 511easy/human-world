#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用:渲染一个省册的全部 Markdown。

产物:
    <省>/README.md
    <省>/01-省域地形与三条剖面.md
    <省>/02-人口与区划.md
    <省>/03-三大区域.md
    <省>/04..NN-<简称>.md

所有数字来自 data.py + stats.json,不手抄。
所有叙述来自 <省>/text.py。

用法:
    python 64-中国各省市/lib/gen_pages.py 64-中国各省市/浙江
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plotkit as K  # noqa: E402


class Ctx:
    def __init__(self, prov_dir):
        self.dir = pathlib.Path(prov_dir).resolve()
        self.cfg = K.load_cfg(self.dir)
        self.data = K.load_data(self.dir)
        import importlib.util
        spec = importlib.util.spec_from_file_location("text", self.dir / "text.py")
        self.txt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.txt)
        self.stats = json.loads((self.dir / "stats.json").read_text("utf-8"))
        self.by = {c[1]: c for c in self.data.CITY}
        self.order = [c[1] for c in sorted(self.data.CITY, key=lambda c: -c[5])]
        # 区域 → 城市列表(按人口降序)
        self.reg = {}
        for reg, names in self.cfg.REGION.items():
            self.reg[reg] = [n for n in self.order if n in names]

    # ---- 汇总
    def tot(self, idx):
        return sum(c[idx] for c in self.data.CITY)

    @property
    def n(self):
        return len(self.data.CITY)

    @property
    def ncounty(self):
        return sum(len(v) for v in self.data.COUNTY.values())

    @property
    def area(self):
        return self.tot(4)

    @property
    def pop(self):
        return self.tot(5)

    @property
    def gdp(self):
        return self.tot(6)

    def low_share(self, nm, cap=50):
        s = self.stats[nm]
        return sum(v for k, v in s["band"].items()
                   if int(k.split("-")[1]) <= cap)

    def province_mean(self):
        w = {n: self.by[n][4] for n in self.stats}
        tw = sum(w.values())
        return sum(self.stats[n]["mean"] * w[n] for n in w) / tw

    def city_by_num(self, nm):
        return 4 + self.order.index(nm)


def f(v, d=0):
    return f"{v:,.{d}f}"


# ------------------------------------------------------------------ README
def readme(c):
    cfg, txt = c.cfg, c.txt
    L = []
    A = L.append
    hl = txt.HEADLINE
    if hl.startswith(cfg.NAME):
        hl = hl[len(cfg.NAME):].lstrip(":：")
    A(f"# {cfg.NAME} · {hl}")
    A("")
    A("> [← 中国各省市](../README.md) · **" + cfg.NAME + "**")
    A(">")
    for line in txt.INTRO.strip().split("\n"):
        A("> " + line)
    A("")
    A("---")
    A("")
    A("## 一、一分钟档案")
    A("")
    A("| 项 | 数据 |")
    A("|---|---|")
    for k, v in txt.FACTS_ROW:
        A(f"| {k} | {v} |")
    A(f"| 面积 | **{f(c.area)} km²** |")
    plab = getattr(cfg, "POP_LABEL", "2024 年末")
    A(f"| 常住人口 | **{f(c.pop, 2)} 万人**({plab}),密度 **{c.pop * 1e4 / c.area:,.0f} 人/km²** |")
    if c.gdp > 0:
        A(f"| GDP | **{f(c.gdp, 2)} 亿元**(2024),人均 **{c.gdp / c.pop:.2f} 万元** |")
    else:
        A("| GDP | — 本批未采集 |")
    A(f"| 地级行政区 | **{c.n} 个** |")
    A(f"| 县级行政区 | **{c.ncounty} 个** |")
    A("")
    A("---")
    A("")
    A(f"## 二、本册的{len(txt.JUDGE)}条判断")
    A("")
    for i, p in enumerate(txt.JUDGE, 1):
        A(f"{i}. {p}")
        A("")
    A("---")
    A("")
    A(f"## 三、{c.n} 个市州总表")
    A("")
    A(f"> 排序:按常住人口降序。密度 = 人口 ÷ 行政区域面积。人口口径:**{plab}**。"
      "均海拔为本册据高程栅格自算,**不是官方统计**。")
    A("")
    A("| # | 市州 | 区域 | 面积<br>km² | 常住人口<br>万人 | 密度<br>人/km² "
      "| GDP<br>亿元 | 人均<br>万元 | 均海拔<br>m |")
    A("|---|---|---|---|---|---|---|---|---|")
    for nm in c.order:
        x = c.by[nm]
        reg = next(k for k, v in c.reg.items() if nm in v)
        num = c.city_by_num(nm)
        A(f"| {c.order.index(nm) + 1} | **[{x[2]}]({num:02d}-{x[2]}.md)** | {reg} | "
          f"{f(x[4])} | **{x[5]:.2f}** | {x[5] * 1e4 / x[4]:,.0f} | "
          f"{f(x[6], 2) if x[6] else '—'} | "
          f"{x[6] / x[5] if x[6] else 0:.2f} | {c.stats[nm]['mean']:.0f} |")
    A(f"| — | **全省** | — | **{f(c.area)}** | **{f(c.pop, 2)}** | "
      f"**{c.pop * 1e4 / c.area:,.0f}** | "
      f"{('**' + f(c.gdp, 2) + '**') if c.gdp else '—'} | "
      f"{c.gdp / c.pop if c.gdp else 0:.2f} | **{c.province_mean():.0f}** |")
    A("")
    A("> 「均海拔」是本册据 Terrarium/Mapzen z10 高程栅格自算的派生量,"
      "**不能当官方统计引用**,只用于横向比较。")
    A("")
    A("### 3.1 区域对照")
    A("")
    A("| 区域 | 市州 | 面积占比 | 人口占比 | GDP 占比 | 人均 GDP |")
    A("|---|---|---|---|---|---|")
    for reg, names in c.reg.items():
        a = sum(c.by[n][4] for n in names)
        p = sum(c.by[n][5] for n in names)
        g = sum(c.by[n][6] for n in names)
        A(f"| **{reg}**({len(names)}) | {' · '.join(c.by[n][2] for n in names)} | "
          f"{a / c.area * 100:.1f}% | {p / c.pop * 100:.1f}% | "
          f"{(g / c.gdp * 100) if c.gdp else 0:.1f}% | "
          f"{(g / p) if g else 0:.2f} 万元 |")
    A("")
    for line in txt.REGION_NOTE.strip().split("\n"):
        A("> " + line)
    A("")
    A("---")
    A("")
    A("## 四、图")
    A("")
    A("| 图 | 说明 |")
    A("|---|---|")
    A(f"| ![省域](images/01-{cfg.NAME}地形与{c.n}市.png) | **省域地形 + {c.n} 个市州人口 + 三条剖面线** |")
    A(f"| ![剖面](images/02-{cfg.NAME}三条剖面.png) | **三条地面剖面** |")
    A(f"| ![分幅](images/03-{c.n}市分幅.png) | **{c.n} 个市州各画一遍**(各自比例尺) |")
    A("")
    A("每个市州各有一幅自己的图(含县界、县名、一条穿过市域的剖面),见各市分册。")
    A("")
    A("---")
    A("")
    A("## 五、分册索引")
    A("")
    A("### 总纲")
    A("")
    A("| # | 篇 | 回答什么 |")
    A("|---|---|---|")
    for i, (t, q) in enumerate(txt.OVERVIEW_IDX, 1):
        A(f"| {i:02d} | [{t}]({i:02d}-{t}.md) | {q} |")
    A("")
    for reg, names in c.reg.items():
        A(f"### {reg} {len(names)} 市")
        A("")
        A("| # | 市 | 一句话 |")
        A("|---|---|---|")
        for nm in names:
            x = c.by[nm]
            A(f"| {c.city_by_num(nm):02d} | [{x[2]}]({c.city_by_num(nm):02d}-{x[2]}.md) | "
              f"{txt.CITY[nm]['title']} |")
        A("")
    A("---")
    A("")
    A("## 六、" + txt.CHAPTER6_TITLE)
    A("")
    for line in txt.CHAPTER6.strip().split("\n"):
        A(line)
    A("")
    A("---")
    A("")
    A("## 七、数据与可复算")
    A("")
    A("本册所有派生数字都能重跑,不手抄。")
    A("")
    A("| 文件 | 内容 |")
    A("|---|---|")
    A("| `config.py` | 省册配置:adcode、经纬度框、高程分带、区域分组、三条剖面线 |")
    A("| `data.py` | 市/县基础数据:面积、2024 常住、2024 GDP、各市最高峰、县级七普人口 |")
    A("| `text.py` | 全部叙述文字(本册的判断、各市标题与地形描述) |")
    A("| `stats.json` | 现算产物:面积、均海拔、分位数、高程分带 |")
    A("| `extremes.json` | 各市低点/高点的栅格位置(只用于画剖面端点) |")
    A("| `geojson/` | 省 + 各市边界(DataV.GeoAtlas) |")
    A("")
    A("```bash")
    A("cd 64-中国各省市")
    A("source ../.venv/bin/activate")
    A(f"python lib/fetch_dem.py {cfg.NAME}/config.py      # 下载高程瓦片到 /tmp(不入库)")
    A(f"python lib/compute_stats.py {cfg.NAME}            # 产出 stats.json / extremes.json")
    A(f"python lib/plot_province.py {cfg.NAME}            # 省域图")
    A(f"python lib/plot_profile.py {cfg.NAME}             # 三条剖面")
    A(f"python lib/plot_grid.py {cfg.NAME}                # {c.n} 市分幅")
    A(f"python lib/plot_city.py {cfg.NAME}                # {c.n} 张单市图")
    A("python lib/compress_images.py " + cfg.NAME + "            # PNG 压成 256 色调色板")
    A(f"python lib/gen_pages.py {cfg.NAME}                # 全部 Markdown")
    A("```")
    A("")
    A("### 7.1 一处必须声明的误差")
    A("")
    for line in txt.ERROR_NOTE.strip().split("\n"):
        A(line)
    A("")
    A("---")
    A("")
    A("## 八、数据来源")
    A("")
    A("| 项 | 来源 |")
    A("|---|---|")
    for k, v in txt.SOURCES:
        A(f"| {k} | {v} |")
    A("")
    A("> **本节的自我限制**:「均海拔」「分带占比」「人口密度」是本册**自行计算**的派生量,")
    A("> 用于横向比较有效,但**不能当官方统计引用**。")
    A("> 各市「最高峰」若未经 2023 年重测,误差可能达数十米 —— 引用时请连同口径一起引。")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ 01 地形
def page01(c):
    cfg, txt = c.cfg, c.txt
    L = []
    A = L.append
    A(f"# 01 · 省域地形与三条剖面")
    A("")
    A("> [← 回" + cfg.NAME + "总览](README.md)")
    A("")
    A("---")
    A("")
    A("## 一、有多高")
    A("")
    A("| 项 | 数据 |")
    A("|---|---|")
    for k, v in txt.GEO_TABLE:
        A(f"| {k} | {v} |")
    A(f"| 本册自算的省域均海拔 | **{c.province_mean():.0f} m** |")
    A("")
    w = {n: c.by[n][4] for n in c.stats}
    tw = sum(w.values())
    bounds = sorted(set(cfg.BANDS) | set(cfg.BANDS_LOW))
    A("### 1.1 高程分带(占省域面积)")
    A("")
    A("| 海拔带 | 占比 |")
    A("|---|---|")
    acc = {}
    for nm, s in c.stats.items():
        for k, v in s["band"].items():
            acc[k] = acc.get(k, 0) + v * w[nm]
    for a, b in zip(bounds[:-1], bounds[1:]):
        pct = acc.get(f"{a}-{b}", 0) / tw
        if pct < 0.05:
            continue
        A(f"| {a}–{b} m" if b < 9999 else f"| > {a} m | {pct:.2f}% |")
    A("")
    A("![](images/01-" + cfg.NAME + f"地形与{c.n}市.png)")
    A("")
    A("---")
    A("")
    A("## 二、地貌分区")
    A("")
    A("| 地貌区 | 大致占比 | 位置与特征 |")
    A("|---|---|---|")
    for row in txt.GEO_PARTS:
        A("| " + " | ".join(row) + " |")
    A("")
    for line in txt.GEO_NOTE.strip().split("\n"):
        A(line)
    A("")
    A("---")
    A("")
    A("## 三、三条剖面")
    A("")
    A("![](images/02-" + cfg.NAME + "三条剖面.png)")
    A("")
    for line in txt.PROFILE_TEXT.strip().split("\n"):
        A(line)
    A("")
    A("| 线 | 起止 | 沿线最高 | 覆盖的地貌 |")
    A("|---|---|---|---|")
    for tag, title, pts, marks in cfg.PROFILES:
        segs = cfg.PROFILE_SEGS.get(tag, [])
        A(f"| **{tag}** | {title.split(':', 1)[-1].strip()} | — | "
          f"{' → '.join(s[2].split(chr(10))[0] for s in segs)} |")
    A("")
    A("---")
    A("")
    for line in txt.PAGE01_TAIL.strip().split("\n"):
        A(line)
    A("")
    A("---")
    A("")
    A(f"[← 回{cfg.NAME}总览](README.md) · [人口与区划 →](02-人口与区划.md)")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ 02 人口
def page02(c):
    cfg, txt = c.cfg, c.txt
    L = []
    A = L.append
    A("# 02 · 人口与区划")
    A("")
    A(f"> [← 回{cfg.NAME}总览](README.md)")
    A("")
    A("---")
    A("")
    A("## 一、人口怎么分布")
    A("")
    A("| # | 市州 | 常住人口<br>万人 | 占全省 | 密度<br>人/km² | 面积<br>km² | 均海拔<br>m |")
    A("|---|---|---|---|---|---|---|")
    for i, nm in enumerate(c.order, 1):
        x = c.by[nm]
        A(f"| {i} | **{x[2]}** | {x[5]:.2f} | {x[5] / c.pop * 100:.1f}% | "
          f"{x[5] * 1e4 / x[4]:,.0f} | {f(x[4])} | {c.stats[nm]['mean']:.0f} |")
    A(f"| — | **全省** | **{c.pop:.2f}** | 100% | **{c.pop * 1e4 / c.area:,.0f}** | "
      f"**{f(c.area)}** | **{c.province_mean():.0f}** |")
    A("")
    for line in txt.POP_NOTE.strip().split("\n"):
        A(line)
    A("")
    A("---")
    A("")
    A(f"## 二、{c.ncounty} 个县级行政区")
    A("")
    for line in txt.COUNTY_INTRO.strip().split("\n"):
        A(line)
    A("")
    nq = sum(1 for v in c.data.COUNTY.values() for _ in v)
    A(f"> 全表按市分组、市内按七普人口降序。共 **{nq} 个县级单元**。"
      "人口为第七次全国人口普查(2020-11-01)常住人口。")
    A("")
    for nm in c.order:
        x = c.by[nm]
        subs = c.stats[nm]["sub"]
        A(f"### {x[2]}({len(subs)} 个)")
        A("")
        A("| # | 县级 | 七普人口 | 面积<br>km² | 密度<br>人/km² | 均海拔<br>m | p95<br>m |")
        A("|---|---|---|---|---|---|---|")
        cnt = c.data.COUNTY.get(nm, {})
        rows = sorted(subs, key=lambda s: -cnt.get(s["name"], 0))
        for i, s in enumerate(rows, 1):
            p7 = cnt.get(s["name"], 0)
            kind = ("区" if s["name"].endswith("区") else
                    "县" if s["name"].endswith("县") or "自治县" in s["name"] else
                    "市")
            A(f"| {i} | {s['name']} | {p7:,}{kind} | {s['area']:,.0f} | "
              f"{p7 / s['area']:,.0f} | {s['mean']:.0f} | {s['p95']:.0f} |")
        A("")
    A("---")
    A("")
    A("## 三、区划的易错点")
    A("")
    for line in txt.COUNTY_PITFALLS.strip().split("\n"):
        A(line)
    A("")
    A("---")
    A("")
    A(f"[← 回{cfg.NAME}总览](README.md) · [← 省域地形](01-省域地形与三条剖面.md) · "
      f"[三大区域 →](03-三大区域.md)")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ 03 区域
def page03(c):
    cfg, txt = c.cfg, c.txt
    L = []
    A = L.append
    A("# 03 · " + txt.CH03_TITLE)
    A("")
    A(f"> [← 回{cfg.NAME}总览](README.md)")
    A("")
    A("---")
    A("")
    A("## 一、三块怎么分")
    A("")
    A("| 区域 | 市州 | 面积<br>km² | 人口<br>万人 | GDP<br>亿元 | 人均<br>万元 | 均海拔<br>m |")
    A("|---|---|---|---|---|---|---|")
    for reg, names in c.reg.items():
        a = sum(c.by[n][4] for n in names)
        p = sum(c.by[n][5] for n in names)
        g = sum(c.by[n][6] for n in names)
        me = sum(c.stats[n]["mean"] * c.by[n][4] for n in names) / a
        A(f"| **{reg}** | {' · '.join(c.by[n][2] for n in names)} | {f(a)} | "
          f"{p:.2f} | {f(g, 2)} | {g / p:.2f} | {me:.0f} |")
    A("")
    for line in txt.REGION_NOTE.strip().split("\n"):
        A("> " + line)
    A("")
    A("---")
    A("")
    for reg, names in c.reg.items():
        A(f"## 二、{reg}" if reg == list(c.reg)[0] else f"## 三、{reg}"
          if reg == list(c.reg)[1] else f"## 四、{reg}")
        A("")
        for line in txt.REGION_TEXT[reg].strip().split("\n"):
            A(line)
        A("")
    A("---")
    A("")
    for line in txt.PAGE03_TAIL.strip().split("\n"):
        A(line)
    A("")
    A("---")
    A("")
    A(f"[← 回{cfg.NAME}总览](README.md) · [← 人口与区划](02-人口与区划.md)")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ 城市册
def city_page(c, nm):
    cfg = c.cfg
    x = c.by[nm]
    st = c.stats[nm]
    t = c.txt.CITY[nm]
    hname, hval = c.data.HIGHEST[nm]
    short, pop, gdp, area = x[2], x[5], x[6], x[4]
    dens = pop * 1e4 / area
    reg = next(k for k, v in c.reg.items() if nm in v)
    cnt = c.data.COUNTY.get(nm, {})
    rows = sorted(st["sub"], key=lambda s: -cnt.get(s["name"], 0))
    top3 = rows[:3]
    bounds = sorted(set(cfg.BANDS) | set(cfg.BANDS_LOW))
    lowcap = max(50, bounds[1])

    L = []
    A = L.append
    A(f"# {short} —— {t['title']}")
    A("")
    A(f"> **一句话**:{t['lead']}")
    A("")
    A(f"> **区域**:{reg}。**地貌**:{t['geo']}")
    A("")
    A("---")
    A("")
    A("## 一、一分钟档案")
    A("")
    A("| 项 | 数据 |")
    A("|---|---|")
    A(f"| 行政代码 | {x[0]} |")
    A(f"| 政府驻地 | {x[3]} |")
    A(f"| 面积 | **{f(area)} km²**(占全省 {area / c.area * 100:.1f}%;"
      f"本册边界积算 {st['area']:,.0f} km²) |")
    A(f"| 常住人口({getattr(cfg, 'POP_LABEL', '2024 年末')}) | "
      f"**{pop:.2f} 万人**(占全省 {pop / c.pop * 100:.1f}%) |")
    A(f"| 人口密度 | **{dens:,.0f} 人/km²** |")
    if gdp > 0:
        A(f"| GDP(2024) | **{f(gdp, 2)} 亿元**(占全省 {gdp / c.gdp * 100:.1f}%) |")
        A(f"| 人均 GDP | **{gdp / pop:.2f} 万元** |")
    else:
        A("| GDP(2024) | — 本批未采集 |")
    A(f"| 县级区划 | **{len(rows)} 个** |")
    A(f"| 市域均海拔 | **{st['mean']:.1f} m**(中位 {st['p50']:.1f} m) |")
    A(f"| 陆地均海拔(剔水面) | **{st.get('land_mean', st['mean']):.1f} m** |")
    A(f"| 水面占比 | **{st['water']:.1f}%** |")
    A(f"| <{lowcap} m 占比 | **{c.low_share(nm, lowcap):.1f}%** |")
    if hval:
        A(f"| 最高点 | **{hname} {hval:g} m** |")
    else:
        A("| 最高点 | 待复核 |")
    if top3 and cnt.get(top3[0]["name"]):
        A(f"| 人口最多的县级 | {top3[0]['name']} "
          f"{cnt[top3[0]['name']] / 1e4:.2f} 万 |")
    else:
        A("| 人口最多的县级 | 待补 |")
    A("")
    A(f"> **口径**:面积为统计年鉴口径(与本册按边界积算的值可差 1–5%);"
      f"人口口径:**{getattr(cfg, 'POP_LABEL', '2024 年末')}**;"
      f"县级人口为七普(2020-11-01)。"
      f"均海拔、分带占比由 Terrarium/Mapzen z{cfg.DEM_Z} 高程栅格自算,"
      "**不是官方统计**。**最高点一律用官方/方志值** —— 栅格会削平山顶。")
    A("")
    A("---")
    A("")
    A("## 二、地形")
    A("")
    for p in t["topo"]:
        A(f"- {p}")
    A("")
    A(f"![{short}地形与剖面](images/city-{short}.png)")
    A("")
    A(f"> 图:{short}县域地形 + 一条从低地穿向高地的剖面。"
      "色阶与全省图一致,所以**浅色不代表「没有起伏」**。")
    A(">")
    A("> **剖面端点取的是「低地」与「高地」,不是实测最高峰** ——"
      "栅格会削平山顶,所以剖面上的峰高普遍低于真实山峰几十米。"
      "**要看最高峰,看上面档案表,不看这张剖面。**")
    A("")
    A("---")
    A("")
    A("## 三、县级全表")
    A("")
    A("> 排序:按七普人口降序。密度 = 七普人口 ÷ 边界积算面积。"
      f"「<{lowcap} m」= 该县级单元内低海拔面积占比。"
      "p95 = 95% 分位高程,**不是最高点**。")
    A("")
    A(f"| # | 县级 | 类型 | 面积<br>km² | 七普人口<br>人 | 密度<br>人/km² "
      f"| 均海拔<br>m | <{lowcap} m<br>% | p95<br>m |")
    A("|---|---|---|---|---|---|---|---|---|")
    for i, s in enumerate(rows, 1):
        p7 = cnt.get(s["name"], 0)
        kind = ("区" if s["name"].endswith("区") else
                "县" if (s["name"].endswith("县") or "自治县" in s["name"]) else "市")
        low = sum(v for k, v in s["band"].items() if int(k.split("-")[1]) <= lowcap)
        ptxt = f"{p7:,}" if p7 else "—"
        A(f"| {i} | **{s['name']}** | {kind} | {s['area']:,.0f} | {ptxt} | "
          f"{(p7 / s['area'] if p7 else 0):,.0f} | {s['mean']:.1f} | {low:.0f} | {s['p95']:.0f} |")
    A("")
    if top3 and sum(cnt.get(r["name"], 0) for r in rows) > 0:
        s3 = sum(cnt.get(r["name"], 0) for r in top3)
        tot7 = sum(cnt.get(r["name"], 0) for r in rows)
        A(f"> **两个反向读法**:")
        A(">")
        A("> ① 人口上," + "、".join(
            f"{r['name']} {cnt.get(r['name'], 0) / 1e4:.1f} 万" for r in top3)
          + f" 三者合计 {s3 / 1e4:.1f} 万,占全市 {s3 / tot7 * 100:.0f}%。")
        lo_hi = sorted(rows, key=lambda r: -sum(
            v for k, v in r["band"].items() if int(k.split("-")[1]) <= lowcap))[:2]
        A("> ② 地势上,低海拔占比最高的两个单元是 "
          + "、".join(f"{r['name']} {sum(v for k, v in r['band'].items() if int(k.split('-')[1]) <= lowcap):.0f}%"
                     for r in lo_hi)
          + "。**把这两组名单对一下,就能看出这个市是「人往高处走」还是「人往低处挤」。**")
        A("")
    A("---")
    A("")
    A(f"## 四、{len(t['judge'])}个判断")
    A("")
    for i, p in enumerate(t["judge"], 1):
        A(f"{i}. {p}")
        A("")
    A("---")
    A("")
    A("## 五、历史与方言")
    A("")
    A(f"**历史**:{t['hist']}")
    A("")
    A(f"**方言**:{t['dialect']}")
    A("")
    A("> " + c.txt.DIALECT_NOTE)
    A("")
    A("---")
    A("")
    A("## 六、和邻省对照一句")
    A("")
    A(f"> {t['vs']}")
    A("")
    A("---")
    A("")
    A("## 七、数据来源")
    A("")
    A("| 项 | 来源 |")
    A("|---|---|")
    for k, v in c.txt.CITY_SOURCES:
        A(f"| {k} | {v} |")
    A("")
    A("---")
    A("")
    A(f"[← 回{cfg.NAME}总览](README.md) · [省域地形](01-省域地形与三条剖面.md) · "
      f"[人口与区划](02-人口与区划.md) · [中国各省市](../README.md)")
    return "\n".join(L) + "\n"


def main(prov_dir):
    c = Ctx(prov_dir)
    out = []
    (c.dir / "README.md").write_text(readme(c), encoding="utf-8")
    out.append("README.md")
    (c.dir / "01-省域地形与三条剖面.md").write_text(page01(c), encoding="utf-8")
    out.append("01")
    (c.dir / "02-人口与区划.md").write_text(page02(c), encoding="utf-8")
    out.append("02")
    (c.dir / f"03-{c.txt.OVERVIEW_IDX[2][0]}.md").write_text(page03(c), encoding="utf-8")
    out.append("03")
    for nm in c.order:
        x = c.by[nm]
        p = c.dir / f"{c.city_by_num(nm):02d}-{x[2]}.md"
        p.write_text(city_page(c, nm), encoding="utf-8")
        out.append(p.name)
    print(f"{c.cfg.NAME}: wrote {len(out)} files")


if __name__ == "__main__":
    main(sys.argv[1])
