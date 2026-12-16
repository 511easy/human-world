"""71 第三版：修掉两处实测确认的错误。

## 这一版只做两件事

### 一、朝代名与年份对不上（用户指出：「时间已经回到唐代，画面还是在隋朝」）

实测根因有两层，第二层在上游数据里：

1. **只有 31 个快照，年份就近取整。** 900 秒逐秒统计「显示的年份」与
   「实际用的快照年份」之差：中位数 28 年、平均 39 年、最大 248 年；
   81.4% 的时长滞后超过 10 年。
2. **上游 `historical-basemaps` 本身把 700 年标成 `Sui Empire`。**
   实测 600→Sui Empire、700→Sui Empire、800→Tang Empire。
   唐 618–907 共 289 年，只有 800/900 两个快照写着「唐」。
   字幕在 461.1s 已进入唐，画面到 532.5s 才切到唐 ——
   **中间 71.5 秒（全片 7.9%）画面标着「隋」**，正是用户看到的那一段。

   另有一处同类错误在 `table.py`：把 907–960（五代十国）映射成 `Sui Empire`。

**修法**：不再相信快照里的中国块名字，按**当年真实朝代**重贴标签
（`DYNASTY` 表）。快照的多边形照旧用 —— 边界本来就是示意，
但「这一年是哪个朝代」不能再写错。

只重贴**一个**：在快照里属于「正统序列」的中国块中取面积最大者。
不这么做的话，400 年那张有 Jin / Northern Liang / Sixteen Kingdoms 三块，
会被同时改成「南北朝」，出现三个同名标签。

### 二、欧洲各国没标出来（用户指出：「板块小，但一点都没体现」）

实测 1500 年欧洲有 18 个政权，译名 17/18 都有（只缺 Pskov），
真正拦住它们的是**面积阈值**：`min_area = 画幅 × 0.09% = 2095 px²`。

| 政权 | 面积 | 旧阈值 | 结果 |
|---|---:|---|---|
| 神圣罗马 | 3702 | ✓ | 被重叠挤掉 |
| 法兰西 | 1882 | ✗ 90% | 不标 |
| 卡斯蒂利亚 | 1360 | ✗ 65% | 不标 |
| 英格兰 | 629 | ✗ 30% | 不标 |
| 葡萄牙 | 364 | ✗ 17% | 不标 |

实测**只标出 3 个**。而欧洲只占画布 2.07%（305×170 px）。

**修法**：面积阈值降到 50 px²；字号按面积分四档（19/16/13/11）；
放不下时在八方向按字号距离微移再试。
实测同样这批国家，能标出 **16/17**（含法兰西、英格兰、葡萄牙、
苏格兰、教宗国、瑞士、纳瓦拉）。

### 三、补 12 个上游快照

`fetch_extra.py` 已把 `-1 1492 1530 1715 1783 1815 1871 1872 1873 1878
1879 1880` 下到 `data-extra/`（与 69 的 `data/raw/` 分开，不改 69）。
滞后 >50 年的时长从 149s 降到 127s。

**注意**：这批快照里的名字有变体，`Ming Empire` ≠ `Ming Chinese Empire`。
`EXTRA_CN` 补了这些变体与欧洲 67 个缺译名的政权。

## 输出

    python src/film_cn3.py --still 700      # 单帧验证
    python src/film_cn3.py --mode short
    python src/film_cn3.py --mode long --total 900

成片写到 `out/`，文件名带 `v3`，不覆盖前两版。
"""
import argparse
import colorsys
import json
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HERE)
S69 = os.path.join(REPO, '69-全球历朝历代便签')
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(S69, 'src'))

import worldfilm as WF   # noqa: E402  69 的渲染核心
import mapdraw as MW     # noqa: E402
import proj as PJ        # noqa: E402

# ---------------------------------------------------------------- 字体
# 两个需求，都在运行时注入 `WF._FONTS`，**不改 kit.py / worldfilm.py**
# （69 也在用那两个文件，改了会连带影响它的成片）。
#
# 1. 年份用 Times 风格。机器上原本没有 Times New Roman，
#    装了 `fonts-liberation`：Liberation Serif 是 Times 的**等度量克隆**，
#    字宽、字高、笔画位置与 Times New Roman 一致，只是字形版权不同。
#    所以版面不会因为换字体而错位。
#
# 2. 朝代名（明 / 清 / 唐 / 宋 …）不用宋体，用**楷体**。
#    宋体是印刷体，方硬、横细竖粗；楷体是手写体骨架，出现在地图上
#    才有"古地名"的味道。装了 `fonts-arphic-ukai`（AR PL UKai，文鼎楷体）。
#
# UKai 的 ttc 里 CN 是 index 0。写死序号而不按名字查，是因为 PIL 的
# truetype() 只吃序号，不吃 family 名。
WF._FONTS['times'] = [
    ('/System/Library/Fonts/Supplemental/Times New Roman.ttf', 0),
    ('/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf', 0),
    ('/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf', 0),
]
WF._FONTS['kai'] = [
    ('/System/Library/Fonts/Supplemental/Kaiti.ttc', 0),
    ('/usr/share/fonts/truetype/arphic/ukai.ttc', 0),
    ('/usr/share/fonts/truetype/arphic-gkai00mp/gkai00mp.ttf', 0),
    ('/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc', 2),
]


def F_times(size):
    """年份用的西文衬线（Times 度量）。"""
    return WF.F('times', size)


def F_kai(size):
    """朝代名用的楷体。"""
    return WF.F('kai', size)

W, H = 1920, 1080
FPS = 30
OUT = os.path.join(HERE, 'out')
RAW69 = os.path.join(S69, 'data', 'raw')
RAWX = os.path.join(HERE, 'data-extra')

# 纬度取全世界，纵向铺满（69 用 -58…79，只占 74%）
LAT_S, LAT_N = -85.0, 90.0

CAPTION = {
    -3000: '文字出现之后', -2000: '河谷与草原', -1500: '青铜世界的边缘',
    -1000: '铁器尚未到来', -700: '帝国之前', -500: '轴心时代',
    -400: '波斯与希腊', -300: '亚历山大之后', -200: '秦与罗马',
    -100: '丝路开通', -1: '两汉之间',
    100: '两大帝国', 200: '三国与罗马危机',
    300: '迁徙与分裂', 400: '西罗马崩解', 500: '新的宗教帝国',
    600: '隋与伊斯兰前夜', 700: '唐与倭马亚', 800: '查理曼与阿拔斯',
    900: '分裂的哈里发', 1000: '宋与塞尔柱', 1100: '十字军',
    1200: '蒙古之前', 1279: '蒙古极盛', 1300: '四个汗国',
    1400: '帖木儿与明', 1492: '大洋航路', 1500: '大洋航路',
    1530: '宗教改革', 1600: '白银与火器',
    1650: '威斯特伐利亚', 1700: '财政与常备军', 1715: '旧秩序的黄昏',
    1783: '革命的年代', 1800: '工业前夜', 1815: '维也纳体系',
    1871: '统一与帝国', 1878: '列强的棋局', 1880: '瓜分的开端',
    1900: '帝国主义的顶点',
}


# ---------------------------------------------------------------- 快照清单
def years():
    """两个目录合并后的快照年份，**按数值升序**。

    为什么要合并：69 的 `data/raw/` 是原来的 31 个，`data-extra/` 是本轮
    补的 12 个。分开放是为了不改 69 —— 它自己的 `years()` 扫的是
    `data/raw/`，多出来的年份会改变 69 的成片，那是另一件事。
    """
    out = set()
    for d in (RAW69, RAWX):
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if not (fn.startswith('world_') and fn.endswith('.geojson')):
                continue
            s = fn[len('world_'):-len('.geojson')]
            try:
                out.add(-int(s[2:]) if s.startswith('bc') else int(s))
            except ValueError:
                continue
    return sorted(out)


_SNAP = None


def snap_list():
    global _SNAP
    if _SNAP is None:
        _SNAP = years()
    return _SNAP


def snap_year(year):
    """最近的快照年份。**不能沿用 WF.snap_year** —— 它只看 69 的 31 个。"""
    S = snap_list()
    return min(S, key=lambda y: (abs(y - year), -y))


def snap_path(snap):
    fn = (f'world_bc{-snap}.geojson' if snap < 0 else f'world_{snap}.geojson')
    for d in (RAW69, RAWX):
        p = os.path.join(d, fn)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(fn)


_FEAT = {}


def features(snap):
    """该快照的 feature 列表，缓存。"""
    if snap not in _FEAT:
        with open(snap_path(snap), encoding='utf-8') as fh:
            _FEAT[snap] = json.load(fh)['features']
    return _FEAT[snap]


# `WF.snapshot` 把路径硬编码成 69 的 `data/raw/`，读不到 `data-extra/` 里的
# 12 个新快照（1492 会直接 FileNotFoundError）。`WF.polity_layers` 内部调它，
# 所以必须在渲染前替换掉。
_ORIG_SNAPSHOT = WF.snapshot


def snapshot(year):
    """最接近的世界快照（两个目录都能读）。签名与 `WF.snapshot` 一致。"""
    return {'features': features(year)}


def patch_worldfilm():
    WF.snapshot = snapshot


# 模块加载即生效：本文件所有渲染都走 data-extra + data/raw 两个目录。
patch_worldfilm()


# ---------------------------------------------------------------- 朝代名
DYNASTY = [
    (-1600, -1046, '商'),
    (-1046, -771, '西周'),
    (-771, -256, '东周'),
    (-256, -206, '秦'),
    (-206, 220, '汉'),
    (220, 280, '三国'),
    (280, 420, '晋'),
    (420, 589, '南北朝'),
    (589, 618, '隋'),
    (618, 907, '唐'),
    (907, 960, '五代十国'),
    (960, 1279, '宋'),
    (1279, 1368, '元'),
    (1368, 1644, '明'),
    (1644, 1912, '清'),
    (1912, 1928, '民国'),
    (1928, 1949, '民国'),
    (1949, 2013, '中国'),
]


def dynasty_of(year):
    """这一年中国的朝代名。表外年份返回 None（不改标签）。"""
    for a, b, name in DYNASTY:
        if a <= year < b:
            return name
    return None


# 快照里属于「正统序列」的名字。只在这些里选一个重贴，其余（辽、西夏、
# 北凉、十六国…）保留原名 —— 否则 400 年那张会出现三个「南北朝」。
#
# 现代快照的中国块叫 `China` / `Chinese Warlords` / `Manchuria`，
# 也要认出来，否则 1912 年之后那块红色会没有名字。
SUCCESSION = {
    'sinic', 'zhou states', 'qin', 'han empire', 'han', 'jin', 'jin empire',
    'sui empire', 'tang empire', 'song empire', 'great khanate',
    'ming chinese empire', 'ming empire', 'manchu empire', 'qing empire',
    'china', 'chinese warlords', 'manchuria',
}


# ---------------------------------------------------------------- 补译名
# 为什么不加进 69 的 names.py：那份表被 69 的 check.py 断言「只收 31 个快照里
# 真的出现过的名字」，加新快照的名字会让它断言失败。所以放这里。
EXTRA_CN = {
    # 中国块的名字变体（1492 用的是 Ming Empire，不是 Ming Chinese Empire）
    'Ming Empire': '明', 'Han Zhao': '汉赵',

    # 欧洲 —— 67 个在快照里出现但 69 没有译名的
    'Luxembourg': '卢森堡', 'Oldenburg': '奥尔登堡', 'Thuringia': '图林根',
    'Sardinia': '撒丁', 'Sardinia-Piedmont': '撒丁-皮埃蒙特', 'Parma': '帕尔马',
    'Pontremoli': '蓬特雷莫利', 'Fivizzano': '菲维扎诺', 'Lucca': '卢卡',
    'Modena': '摩德纳', 'Massa': '马萨', 'Brunswick': '不伦瑞克',
    'Anhalt': '安哈尔特', 'Genoa': '热那亚', 'Milan': '米兰',
    'Milano (Austria)': '米兰（奥属）', 'Hanover': '汉诺威', 'Baden': '巴登',
    'Dutch Republic': '尼德兰联省', 'Republic of the Seven Zenden': '七州共和',
    'Finnmark': '芬马克', 'Hohenzollern': '霍亨索伦', 'Bremen': '不来梅',
    'Hamburg': '汉堡', 'Lübeck': '吕贝克', 'Württemberg': '符腾堡',
    'Switzerland': '瑞士', 'Swiss Confederation': '瑞士',
    'Cyprus': '塞浦路斯', 'Georgia': '格鲁吉亚', 'Geneva': '日内瓦',
    'Austrian Netherlands': '奥属尼德兰', 'Habsburg Netherlands': '哈布斯堡尼德兰',
    'Montenegro': '黑山', 'Kingdom of Ireland': '爱尔兰王国',
    'Waldeck': '瓦尔德克', 'Lippe-Detmold': '利珀-代特莫尔德',
    'Cuxhaven': '库克斯港', 'Holstein': '荷尔斯泰因',
    'Schaumburg-Lippe': '绍姆堡-利珀', 'Venetia': '威尼西亚',
    'Mecklenburg-Strelitz': '梅克伦堡-施特雷利茨',
    'Mecklenburg-Schwerin': '梅克伦堡-什未林',
    'Grand Duchy of Hesse': '黑森大公国', 'Iceland': '冰岛',
    'Bosnia-Herzegovina': '波斯尼亚-黑塞哥维那', 'Malta': '马耳他',
    'Pskov': '普斯科夫', 'Florence': '佛罗伦萨', 'Savoy': '萨伏依',
    'Franche-Comté': '弗朗什-孔泰', 'Palatinate': '普法尔茨',
    'Corsica': '科西嘉', 'Brandenburg': '勃兰登堡', 'Swabia': '士瓦本',
    'Nassau': '拿骚', 'Beylik of Aydin': '艾登贝伊国',
    'Novgorod-Seversky': '诺夫哥罗德-谢韦尔斯基',
    'Astrakhan Khanate': '阿斯特拉罕汗国', 'Nogai Horde': '诺盖汗国',

    # 其他名字变体
    'Kazan Khanate': '喀山汗国', 'Bukara Khanate': '布哈拉汗国',
    'Bokhara Khanate': '布哈拉汗国', 'Chalukya Empire': '遮娄其',
    'Ainu': '阿伊努', 'Ceylon': '锡兰', 'Sardinia': '撒丁',
    'Portugal': '葡萄牙', 'England': '英格兰', 'Scotland': '苏格兰',
    'France': '法兰西', 'Castille': '卡斯蒂利亚', 'Aragón': '阿拉贡',
    'Navarre': '纳瓦拉', 'Britany': '布列塔尼', 'Venice': '威尼斯',
    'Papal States': '教宗国', 'Teutonic Knights': '条顿骑士团',
    'Imperial Hungary': '匈牙利', 'Kalmar Union': '卡尔马联盟',
    'Poland-Lithuania': '波兰-立陶宛', 'Holy Roman Empire': '神圣罗马',
    'Ottoman Empire': '奥斯曼',

    # ---------------- 近代与现代（1914–2012）----------------
    # 这批全在 `2026-12-16` 补：用户要求把片子延续到现代。
    # 数据来自 data-extra/world_{1914..2012}.geojson，实测缺 229 个译名。
    'China': '中国', 'Chinese Warlords': '军阀割据',
    'Chinese warlords': '军阀割据', 'Manchuria': '满洲',
    'Xinjiang': '新疆', 'Mongolia': '蒙古', 'Tibet': '吐蕃',
    'Empire of Japan': '大日本帝国', 'Korea (USA)': '朝鲜半岛（美占）',
    'Korea (USSR)': '朝鲜半岛（苏占）',
    "Korea, Democratic People's Republic of": '朝鲜',
    'Korea, Republic of': '韩国', 'Japan (USA)': '日本（美占）',
    'Siam': '暹罗', 'Thailand': '泰国', 'Burma': '缅甸',
    'Vietnam': '越南', 'Tonkin': '东京', 'Cochin China': '交趾支那',
    'French Indo-China': '法属印度支那', 'Cambodia': '柬埔寨',
    'Malaya': '马来亚', 'Malaysia': '马来西亚', 'Brunei': '文莱',
    'Indonesia': '印度尼西亚', 'Philippines': '菲律宾',
    'British Raj': '英属印度', 'India': '印度', 'Pakistan': '巴基斯坦',
    'Bangladesh': '孟加拉国', 'Sri Lanka': '斯里兰卡', 'Ceylon': '锡兰',
    'Nepal': '尼泊尔', 'Bhutan': '不丹', 'Afghanistan': '阿富汗',
    'Iran': '伊朗', 'Persia': '波斯', 'Iraq': '伊拉克',
    'Mesopotamia (GB)': '美索不达米亚（英属）', 'Syria': '叙利亚',
    'Syria (France)': '叙利亚（法属）', 'Lebanon': '黎巴嫩',
    'Jordan': '约旦', 'Israel': '以色列',
    'Mandatory Palestine (GB)': '巴勒斯坦托管地',
    'Saudi Arabia': '沙特阿拉伯', 'Arabia (Nejd)': '内志',
    'Kuwait': '科威特', 'Muscat and Oman': '马斯喀特-阿曼',
    'Oman (British Raj)': '阿曼（英属印度）', 'Yemen (UK)': '亚丁（英属）',
    'United Arab Emirates': '阿联酋',
    'Emirate of Bin Shal\'an': '本沙兰酋长国',
    'Republic of Turkey': '土耳其', 'Turkey': '土耳其',
    'Ottoman Sultanate': '奥斯曼苏丹国',
    'USSR': '苏联', 'Russia': '俄罗斯', 'South Russia': '南俄',
    'Far Eastern SSR': '远东苏维埃', 'White Russia': '白俄罗斯',
    'Byelarus': '白俄罗斯', 'Ukraine': '乌克兰',
    'Kazakhstan': '哈萨克斯坦', 'Uzbekistan': '乌兹别克斯坦',
    'Turkmenistan': '土库曼斯坦', 'Tajikistan': '塔吉克斯坦',
    'Kyrgyzstan': '吉尔吉斯斯坦', 'Azerbaijan': '阿塞拜疆',
    'Georgia': '格鲁吉亚', 'Armenia': '亚美尼亚',
    'Sakhalin (RU)': '萨哈林（俄）', 'Hail': '海尔',

    'German Empire': '德意志帝国', 'Austro-Hungarian Empire': '奥匈帝国',
    'Kingdom of Italy': '意大利王国', 'Austria': '奥地利',
    'Czechoslovakia': '捷克斯洛伐克', 'Czech Republic': '捷克',
    'Slovakia': '斯洛伐克', 'Slovenia': '斯洛文尼亚',
    'Yugoslavia': '南斯拉夫', 'Macedonia': '马其顿',
    'Bosnia and Herzegovina': '波黑', 'Albania': '阿尔巴尼亚',
    'East Germany': '东德', 'West Germany': '西德',
    'Germany (France)': '德国（法占）', 'Germany (Soviet)': '德国（苏占）',
    'Germany (UK)': '德国（英占）', 'Germany (USA)': '德国（美占）',
    'Danzig': '但泽', 'East Prussia': '东普鲁士',
    'Saar Protectorate': '萨尔保护领',
    'Finland': '芬兰', 'Grand Duchy of Finland': '芬兰大公国',
    'Estonia': '爱沙尼亚', 'Latvia': '拉脱维亚', 'Lithuania': '立陶宛',
    'Ireland': '爱尔兰', 'Liechtenstein': '列支敦士登',
    'Andorra': '安道尔', 'Luxembourg': '卢森堡',
    'Dodecanese Islands': '佐泽卡尼索斯群岛',
    'Turkish Cypriot-administered area': '北塞浦路斯',
    'Malta': '马耳他',

    'Belgian Congo': '比属刚果', 'Zaire': '扎伊尔',
    'Zaire (Belgium)': '扎伊尔（比属）',
    'Anglo-Egyptian Sudan': '英埃苏丹', 'Sudan': '苏丹',
    'South Sudan': '南苏丹', 'Ethiopia': '埃塞俄比亚',
    'Abyssinia': '阿比西尼亚', 'Ethiopia (Italy)': '埃塞俄比亚（意属）',
    'Eritrea': '厄立特里亚', 'Eritrea (Italy)': '厄立特里亚（意属）',
    'Djibouti': '吉布提', 'French Somaliland': '法属索马里兰',
    'British Somaliland': '英属索马里兰',
    'Italian Somaliland': '意属索马里兰', 'Somalia': '索马里',
    'Libya': '利比亚', 'Libya (IT)': '利比亚（意属）',
    'Cyraneica (UK Lybia)': '昔兰尼加',
    'Tripolitana (UK Lybia)': '的黎波里塔尼亚',
    'Fezzan (Frech Lybia)': '费赞',
    'Tunisia': '突尼斯', 'Algeria': '阿尔及利亚',
    'Algeria (France)': '阿尔及利亚（法属）',
    'Morocco (France)': '摩洛哥（法属）',
    'Spanish Morocco': '西属摩洛哥', 'Western Sahara': '西撒哈拉',
    'Spanish Sahara': '西属撒哈拉', 'Rio De Oro': '里奥德奥罗',
    'Mauritania': '毛里塔尼亚', 'Senegal': '塞内加尔',
    'Gambia, The': '冈比亚', 'Guinea-Bissau': '几内亚比绍',
    'Guinea-Bissau (Portugal)': '几内亚比绍（葡属）',
    'Portuguese Guinea': '葡属几内亚', 'Guinea': '几内亚',
    'Sierra Leone': '塞拉利昂', 'Liberia': '利比里亚',
    'Ivory Coast': '科特迪瓦', 'Gold Coast': '黄金海岸',
    'Togo': '多哥', 'Togoland': '多哥兰', 'Benin': '贝宁',
    'Nigeria': '尼日利亚', 'Niger': '尼日尔', 'Chad': '乍得',
    'Cameroon': '喀麦隆', 'Kamerun': '喀麦隆（德属）',
    'French Cameroons': '法属喀麦隆',
    'Southern Cameroon': '南喀麦隆',
    'Central African Republic': '中非', 'Gabon': '加蓬',
    'Congo (France)': '刚果（法属）',
    'French Equatorial Africa': '法属赤道非洲',
    'French West Africa': '法属西非',
    'Angola': '安哥拉', 'Angola (Portugal)': '安哥拉（葡属）',
    'Mozambique': '莫桑比克', 'Mozambique (Portugal)': '莫桑比克（葡属）',
    'Zambia': '赞比亚', 'Northern Rhodesia': '北罗得西亚',
    'Zimbabwe': '津巴布韦', 'Southern Rhodesia': '南罗得西亚',
    'Rhodesia': '罗得西亚', 'Malawi': '马拉维', 'Nyasaland': '尼亚萨兰',
    'Tanzania, United Republic of': '坦桑尼亚',
    'German E. Africa (Tanganyika)': '德属东非',
    'British East Africa': '英属东非', 'Kenya': '肯尼亚',
    'Uganda': '乌干达', 'Rwanda': '卢旺达',
    'Rwanda (Belgium)': '卢旺达（比属）', 'Burundi': '布隆迪',
    'Madagascar (France)': '马达加斯加（法属）',
    'South Africa': '南非', 'Union of South Africa': '南非联邦',
    'Namibia': '纳米比亚', 'German South-West Africa': '德属西南非洲',
    'Botswana': '博茨瓦纳', 'Lesotho': '莱索托', 'Swaziland': '斯威士兰',
    'Walbis Bay': '沃尔维斯湾', 'Spanish Guinea': '西属几内亚',
    'Equatorial Guinea': '赤道几内亚', 'Dutch Guinea': '荷属几内亚',

    'United States': '美国', 'Canada': '加拿大',
    'Dominion of Newfoundland': '纽芬兰自治领', 'Mexico': '墨西哥',
    'Guatemala': '危地马拉', 'Belize': '伯利兹', 'Honduras': '洪都拉斯',
    'El Salvador': '萨尔瓦多', 'Nicaragua': '尼加拉瓜',
    'Costa Rica': '哥斯达黎加', 'Panama': '巴拿马',
    'Bahamas': '巴哈马', 'Cuba': '古巴', 'Jamaica (UK)': '牙买加（英属）',
    'Haiti': '海地', 'Dominican Republic': '多米尼加',
    'Puerto Rico': '波多黎各', 'United States Virgin Islands': '美属维尔京群岛',
    'Anguilla': '安圭拉', 'Montserrat': '蒙特塞拉特',
    'Antigua and Barbuda': '安提瓜和巴布达', 'Dominica': '多米尼克',
    'Saint Lucia': '圣卢西亚',
    'Saint Vincent and the Grenadines': '圣文森特和格林纳丁斯',
    'Grenada': '格林纳达', 'Barbados': '巴巴多斯',
    'Trinidad': '特立尼达', 'Turks and Caicos Islands': '特克斯和凯科斯',
    'British Protectorate': '英国保护地',
    'Netherlands Antilles': '荷属安的列斯',
    'Saint Barthelemy': '圣巴泰勒米', 'Saint Martin': '圣马丁',
    'Saint Kitts and Nevis': '圣基茨和尼维斯',
    'Guadeloupe': '瓜德罗普', 'Martinique': '马提尼克',
    'Martinique (France)': '马提尼克（法属）',
    'French Guiana': '法属圭亚那', 'Suriname': '苏里南',
    'Guyana': '圭亚那', 'Venezuela': '委内瑞拉', 'Colombia': '哥伦比亚',
    'Ecuador': '厄瓜多尔', 'Peru': '秘鲁', 'Brazil': '巴西',
    'Bolivia': '玻利维亚', 'Paraguay': '巴拉圭', 'Uruguay': '乌拉圭',
    'Argentina': '阿根廷', 'Chile': '智利',

    'American Samoa': '美属萨摩亚', 'Samoa': '萨摩亚',
    'Saipan': '塞班', 'Guam': '关岛',
    'Gilbert and Ellice Islands': '吉尔伯特-埃利斯群岛',
    'New Zealand': '新西兰', 'Fiji': '斐济', 'Tonga': '汤加',
    'Niue': '纽埃', 'Rapa Nui': '拉帕努伊',
    'New Caledonia': '新喀里多尼亚', 'New Hebrides': '新赫布里底',
    'Wallis and Futuna Islands': '瓦利斯和富图纳',
}


def cn_of(name):
    """中文名。先查 69 的表，再查本文件的补充表。"""
    v = WF.NM.NAME_CN.get(name)
    if v:
        return v
    return EXTRA_CN.get(name)


# ---------------------------------------------------------------- 中国块判定
# `WF.CN_NAMES` 是 69 的集合，缺 `Ming Empire`（1492 那张快照用的拼写）。
# 不补的话 1492 那一帧的中国**不会被填红**，红块会消失一帧 —— 观众看到的
# 是主角突然不见。这里补成自己的集合，并在渲染时替换 WF.CN_NAMES。
CN_CN = set(WF.CN_NAMES) | {'ming empire', 'han zhao'}


# ---------------------------------------------------------------- 配色
# **用 69 的 `polity_color`，不自己另创一套。**
#
# 上一版我把「不要花里胡哨」理解成了「非中国政权全部同色相」，
# 于是把 1543 个名字全压在石青 199–215°（跨度 15°），只靠明度分档。
# 结果 1500 年那一帧 93 个政权只拿到 71 种颜色，全在 R58–151 的蓝灰带里，
# 吐蕃与察合台色值完全相同、bbox 相距 0px —— 就是用户说的
# 「所有国家都成了一种颜色」。
#
# 实测 69 的原版 `polity_color` 在这批数据上：1500 年 93 个政权 →
# **93 种不同颜色，相邻撞色 0 对**；1700 年 79 个 → 77 色，相邻撞色 2 对。
# 它已经够用，我不需要再加一层。
#
# 用户说的「花里胡哨」指的是**我自作主张加的白色高亮描边**（已删），
# 不是颜色本身。
def unified_color(name):
    """转发到 69 的原版配色。保留这个名字只为兼容旧调用。"""
    return WF.polity_color(str(name).strip())


# ---------------------------------------------------------------- 底板几何
_ORIG_CROP = (MW.CROP_TOP, MW.CROP_BOT, MW.CROP_H)


def _set_lat(lo, hi):
    _, ys = PJ.project(np.array([0.0]), np.array([lo]))
    _, yn = PJ.project(np.array([0.0]), np.array([hi]))
    MW.CROP_TOP = float(yn[0])
    MW.CROP_BOT = float(ys[0])
    MW.CROP_H = MW.CROP_BOT - MW.CROP_TOP


def _clear():
    MW._land_cache.clear()
    WF._land = None


# ---------------------------------------------------------------- 标注
# 字号按面积分档。**用户要求再放大 50%**。
#
# 演进：19/16/13/11 → 32/27/23/20 → 现在 48/40/34/30。
# 11px 的中文在 1080p 全屏下笔画已经糊在一起，所以一路往上抬。
# 代价是能放下的名字变少 —— 小国的名字改走引线（见 `_draw_labels`），
# 不再挤在领地里互相压。
FONT_TIERS = [(8000, 48), (3000, 40), (1000, 34), (0, 30)]

# 中国块单独再放大：它是全片主角，不能和邻国同字号。
CN_FONT_BONUS = 1.30

# 面积阈值只用来滤掉"几乎看不见的碎块"。
# 原先设 200 是为了"把版图空间让给字号"，但现在小国走的是**图例**，
# 不进版图，不再占任何人的位置 —— 于是降到 40，
# 让教宗国(175)、瑞士(109)、纳瓦拉(55)、布列塔尼(93)、普斯科夫(145)
# 这些真正的小邦也能出现在图例里。
MIN_AREA = 40.0


def font_size_for(area, is_cn=False):
    size = FONT_TIERS[-1][1]
    for thr, s in FONT_TIERS:
        if area >= thr:
            size = s
            break
    if is_cn:
        size = int(round(size * CN_FONT_BONUS))
    return size


def _labels(snap, cn_override=None):
    """标注候选：(x, y, 内切半径, 中文名, 是否中国, 面积, 英文名)。

    **关键改动**：返回每个政权的「内切半径」，字号由它决定。
    上一版按 bbox 面积分档，导致阿拉贡（bbox 含撒丁岛，116×42）拿到 31 号字，
    文字直接写到意大利头上。内切半径才反映"这块地真正能放多大字"。

    其余沿用 69 的做法：取最大块多边形（Manchu 那种横跨万里的政权，
    整体重心在西伯利亚无人区），只是把"境内找点"换成
    `_pole_of_inaccessibility`（腐蚀到最远点）。
    """
    from mapdraw import _iter_rings

    F = _frame()
    out = []
    tmp = []

    for feat in features(snap):
        name = str(feat['properties'].get('NAME') or '').strip()
        if not name:
            continue
        cn = cn_of(name)
        if not cn:
            continue

        best = None
        for ring in _iter_rings(feat['geometry']):
            if len(ring) < 6:
                continue
            pts = np.asarray(F.ring(ring), float)
            if len(pts) < 6:
                continue
            xs, ys = pts[:, 0], pts[:, 1]
            area = abs(float(np.dot(xs, np.roll(ys, 1)) -
                             np.dot(ys, np.roll(xs, 1)))) / 2.0
            if best is None or area > best[0]:
                best = (area, pts)

        if not best or best[0] < MIN_AREA:
            continue

        pole = _pole_of_inaccessibility(best[1], None, None)
        if pole is None:
            continue
        lx, ly, r = pole

        is_cn = name.lower() in CN_CN
        tmp.append([lx, ly, r, cn, is_cn, float(best[0]),
                    name.lower() in SUCCESSION, name])

    # 找正统序列里面积最大的那个，改写它的标签
    if cn_override:
        cand = [(t[5], i) for i, t in enumerate(tmp) if t[4] and t[6]]
        if cand:
            cand.sort(reverse=True)
            tmp[cand[0][1]][3] = cn_override

    for lx, ly, r, cn, is_cn, area, _s, nm in tmp:
        out.append((lx, ly, r, cn, is_cn, area, nm))

    return out


# ---------------------------------------------------------------- 归属图
_OWNER = {}


def owner_map(snap):
    """逐像素的政权归属图：0 = 海/无主，n = 第 n 个政权的序号。

    为什么必须做这个：光靠 bbox 判断不了"这个字有没有压在别的国家上"。
    欧洲的 bbox 互相重叠严重（神圣罗马包着几十个小邦），bbox 不重叠
    不代表文字不压人。只有逐像素知道每个位置归谁，才能做到
    **名字要么在自己的领地里，要么在海面上（配引线）**。

    实现用 PIL 的 'I' 模式（32 位整数），直接把政权序号当颜色画进去，
    比逐点多边形判断快几个数量级。
    """
    if snap in _OWNER:
        return _OWNER[snap]

    from mapdraw import _iter_rings
    need = _need_width()
    F = _frame()

    canvas = Image.new('I', (need, H), 0)
    d = ImageDraw.Draw(canvas)
    idx = {}                      # 序号 -> 英文名
    n = 0
    for feat in features(snap):
        name = str(feat['properties'].get('NAME') or '').strip()
        if not name:
            continue
        n += 1
        idx[n] = name
        for ring in _iter_rings(feat['geometry']):
            if len(ring) < 3:
                continue
            pts = F.ring(ring)
            if len(pts) < 3:
                continue
            d.polygon(pts, fill=n)

    arr = np.asarray(canvas, dtype=np.int32)
    # 只保留"画布可见区"，但索引保持全画布坐标，方便直接切片
    _OWNER[snap] = (arr, idx)
    return _OWNER[snap]


def _box_owners(owner, box):
    """一个矩形里出现了哪些政权序号。"""
    arr, _idx = owner
    x0 = max(0, int(box[0]))
    x1 = min(arr.shape[1], int(box[2]) + 1)
    y0 = max(0, int(box[1]))
    y1 = min(arr.shape[0], int(box[3]) + 1)
    if x1 <= x0 or y1 <= y0:
        return set()
    sub = arr[y0:y1, x0:x1]
    return set(np.unique(sub).tolist())


def _frame():
    """满幅几何下的 Frame。**自包含**：不依赖调用方是否已经改过 CROP_*。

    为什么不复用 `plate()` 里的全局设置：`_labels()` 也会被单帧调试直接调用，
    那时全局量还是 69 的旧裁切（-58…79），算出来的坐标会整体偏 —— 实测
    400 年的标注数会从 43 掉到十几，看起来像"阈值调坏了"，其实是几何错。

    注意顺序：`Frame.__init__` 读的就是模块级的 CROP_*，所以**必须**在
    CROP 设好的状态下构造，构造完再恢复。
    """
    o = _ORIG_CROP
    try:
        _set_lat(LAT_S, LAT_N)
        need = max(W, int(round(H * (MW.WORLD_W / MW.CROP_H))))
        F = MW.Frame(need, H)
    finally:
        MW.CROP_TOP, MW.CROP_BOT, MW.CROP_H = o
    F.oy += (H - max(8, min(F.crop_h, H))) // 2
    return F


def _bbox_center(pts):
    xs, ys = pts[:, 0], pts[:, 1]
    return float((xs.min() + xs.max()) / 2.0), float((ys.min() + ys.max()) / 2.0)


def _in_poly(pts, x, y):
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < xin:
                inside = not inside
    return inside


def _pole_of_inaccessibility(pts, w=None, h=None, grid=26, cap_pts=600):
    """多边形内部的最大内切圆：(x, y, r)。

    为什么需要 r：名字框（矩形）必须整个落在自家多边形内，才不会
    写到邻国头上。用 bbox 面积分档判断不了这件事 —— 阿拉贡的 bbox
    含撒丁与西西里，116×42，但本体只有一小块。

    **为什么不用栅格腐蚀**（上一版就是这么崩的）：腐蚀要对每个政权
    建一份 bbox 大小的掩膜，再迭代上百次。横跨欧亚的游牧区 bbox 接近
    全画布 2155×1080 ≈ 2.3M 像素，迭代时每步都 copy 一份，几轮就把
    内存吃光（8 GB 机器实测 MemoryError）。

    这里改成**向量化的网格搜索**，内存有明确上界：

      · 在 bbox 内取 grid×grid 个候选点（默认 26×26 = 676 个）；
      · 每个点算「到多边形所有边的最短距离」（numpy 一次算完）；
      · 用射线法保留落在多边形内部的点，取距离最大者。

    内存 = grid² × 顶点数 × 8 字节。顶点数超过 `cap_pts` 时先等距抽稀
    （内切圆的精度用不到每个顶点），于是峰值固定在
    676 × 600 × 8 ≈ 3.2 MB / 每份临时数组。

    返回 (x, y, r)，失败返回 None。
    """
    pts = np.asarray(pts, float)
    if len(pts) < 3:
        return None

    # 顶点抽稀：只影响内切圆精度，不影响"是否在本国境内"的判断
    if len(pts) > cap_pts:
        step = int(np.ceil(len(pts) / float(cap_pts)))
        pts = pts[::step]
        if len(pts) < 3:
            return None

    xs, ys = pts[:, 0], pts[:, 1]
    x0, x1 = float(xs.min()), float(xs.max())
    y0, y1 = float(ys.min()), float(ys.max())
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None

    gx = np.linspace(x0, x1, grid)
    gy = np.linspace(y0, y1, grid)
    GX, GY = np.meshgrid(gx, gy)
    px = GX.ravel()
    py = GY.ravel()

    # ---- 每个候选点到每条边的最短距离
    ax = pts[:, 0][None, :]
    ay = pts[:, 1][None, :]
    bx = np.roll(pts[:, 0], -1)[None, :]
    by = np.roll(pts[:, 1], -1)[None, :]
    vx = bx - ax
    vy = by - ay
    l2 = vx * vx + vy * vy
    l2 = np.where(l2 < 1e-12, 1e-12, l2)
    wx = px[:, None] - ax
    wy = py[:, None] - ay
    t = np.clip((wx * vx + wy * vy) / l2, 0.0, 1.0)
    dx = wx - t * vx
    dy = wy - t * vy
    dist = np.hypot(dx, dy).min(axis=1)

    # ---- 射线法：哪些候选点在多边形内
    inside = np.zeros(px.shape, bool)
    for i in range(len(pts)):
        xa, ya = pts[i]
        xb, yb = pts[(i + 1) % len(pts)]
        cond = (ya > py) != (yb > py)
        xint = (xb - xa) * (py - ya) / (yb - ya + 1e-12) + xa
        inside ^= cond & (px < xint)

    dist = np.where(inside, dist, -1.0)
    k = int(np.argmax(dist))
    if dist[k] <= 0:
        return None
    return float(px[k]), float(py[k]), float(dist[k])


def _draw_labels(ov, labels, Wc, snap=None):
    """把名字画上去：**放得下的写在版图里，放不下的编号列在边上**。

    这是用户提的方案，也是地图集处理密集区的标准做法：
    不把十几个国名硬塞进 305×170 px 的欧洲，而是

      · 大国（明、察合台、帖木儿、金帐汗国…）名字直接写在自家版图里；
      · 小国在版图上画一个编号圆点，名字列在左侧列表里。

    为什么必须这样：实测 1500 年欧洲 18 国，只有 6 个的领地面宽能
    容下自己的名字；全部名字按 20 号字排开要 33,473 px²，而欧洲总
    领地只有 60,869 px² —— 占用率 55%，任何"挤一挤"的算法都会重叠。

    字号仍由**内切半径**反算（见 `_pole_of_inaccessibility`）：
    文字矩形的半对角线 ≤ r，则整个矩形必然在自家多边形内，
    从几何上保证不会压到邻国。

    左侧留一块面板：实测那里只有 4.1% 是陆地（太平洋），
    是全图最空的位置；面板固定预留，不让任何地图文字侵入。
    """
    d = ImageDraw.Draw(ov)
    placed = []

    x0 = max(0, (Wc - W) // 2)
    vis_l, vis_r = x0 + 6, Wc - x0 - 6
    safe = (WF.SAFE_TL[0] + x0, WF.SAFE_TL[1],
            WF.SAFE_TL[2] + x0, WF.SAFE_TL[3])
    panel = _panel_rect(Wc)

    def box_ok(box):
        if box[0] < vis_l or box[2] > vis_r or box[1] < 6 or box[3] > H - 6:
            return False
        if (box[0] < safe[2] and box[2] > safe[0] and
                box[1] < safe[3] and box[3] > safe[1]):
            return False
        # 面板区域整块保留
        if (box[0] < panel[2] and box[2] > panel[0] and
                box[1] < panel[3] and box[3] > panel[1]):
            return False
        for b in placed:
            if not (box[2] < b[0] or b[2] < box[0] or
                    box[3] < b[1] or b[3] < box[1]):
                return False
        return True

    # 中国优先，其次按内切半径降序（= 可读性）
    order = sorted(labels, key=lambda t: (0 if t[4] else 1, -t[2]))
    n_drawn = 0
    deferred = []          # (area, lx, ly, txt, is_cn)

    for lx, ly, r, txt, is_cn, area, _en in order:
        n = max(len(txt), 1)
        k = float(np.hypot(n / 2.0, 0.61))
        fs = int(r * 0.95 / max(k, 1e-6))
        fs = min(fs, 52)
        if is_cn:
            fs = min(int(fs * 1.25), 64)

        if fs < LIST_MIN_FS:
            deferred.append((area, lx, ly, txt, is_cn))
            continue

        font = F_kai(fs)
        tw = float(d.textlength(txt, font=font))
        th = fs * 1.22
        # 实测字宽复核（中文≈字号，但「波兰-立陶宛」含连字符会偏窄）
        if float(np.hypot(tw / 2.0, th / 2.0)) > r * 1.02:
            fs2 = int(fs * (r * 0.95) / float(np.hypot(tw / 2.0, th / 2.0)))
            if fs2 < LIST_MIN_FS:
                deferred.append((area, lx, ly, txt, is_cn))
                continue
            fs = fs2
            font = F_kai(fs)
            tw = float(d.textlength(txt, font=font))
            th = fs * 1.22

        hw, hh = tw / 2 + 2, th / 2 + 1
        box = (lx - hw, ly - hh, lx + hw, ly + hh)
        if not box_ok(box):
            deferred.append((area, lx, ly, txt, is_cn))
            continue

        placed.append(box)
        col = (255, 210, 196, 250) if is_cn else (214, 230, 241, 220)
        d.text((lx, ly), txt, font=font, fill=col, anchor='mm',
               stroke_width=2, stroke_fill=(10, 9, 8, 235))
        n_drawn += 1

    # ---- 列表：**只收政权**，生业群体不进列表
    #
    # 为什么：上一版图例 18 行被「西伯利亚诸族」「亚马孙狩猎采集者」
    # 「平原野牛猎人」这些占满，欧洲国家一个都排不进 —— 用户说
    # 「欧洲一点都没有体现」的直接原因就在这里。
    #
    # 这不是我临时找的规则：69 的 names.py 开篇自己写着
    # 「只收能上图的政权（城邦、帝国、王国）；游牧/采集群体不收，
    #  它们在图上是一大片底色，标上名字反而误导」。
    # 我上一版按面积排序，面积最大的恰好是这些一大片底色，于是全被它们占了。
    pol = [t for t in deferred if not _is_subsistence(t[3])]
    pol.sort(key=lambda t: -t[0])

    cap = _panel_capacity()
    n_drop = max(0, len(pol) - cap)
    pol = pol[:cap]

    if pol:
        _draw_legend(d, pol, _panel_rect(Wc, len(pol)))

    return n_drawn, len(pol), n_drop


# 生业/族群名称特征。命中其一就不进图例 —— 它们在图上是一大片底色，
# 属于背景，不属于"这一年有哪些政权"。
# 注意不含「诸国」：缅人诸国、泰人诸国是政权。
_SUBSIST = ('狩猎', '采集', '农人', '游牧', '诸族', '诸部', '猎人',
            '渔猎', '牧民', '文化', '部落', '群体')


def _is_subsistence(txt):
    return any(w in txt for w in _SUBSIST)


# 版图内字号低于此值就不硬写，改列到边上
LIST_MIN_FS = 15

# 左侧面板。**三列**：
#   只收政权之后，1500 年有 61 个要列（欧洲 9 个 + 亚非 40 余个），
#   一列只能放 18 行，两列 36 行，都不够；三列 × 22 行 = 66 行刚好。
#   实测这块区域（太平洋 + 北美西岸）陆地占比 12–16%，是全图最空的位置。
_PANEL_X = 10
_PANEL_TOP = 306
_PANEL_BOTTOM = 890
_PANEL_COLS = 3
_COL_W = 170
_LIST_FS = 19
_LIST_LINE_H = 25


def _panel_rect(Wc, n_items=0):
    cols = _PANEL_COLS
    w = cols * _COL_W
    x0 = max(0, (Wc - W) // 2)
    return (x0 + _PANEL_X, _PANEL_TOP, x0 + _PANEL_X + w, _PANEL_BOTTOM)


def _panel_capacity():
    """面板能放几行（减去标题一行），乘列数。"""
    h = _PANEL_BOTTOM - _PANEL_TOP - 36
    rows = max(0, int(h // _LIST_LINE_H))
    return rows * _PANEL_COLS


def _draw_legend(d, items, panel):
    """画编号列表（三列）。

    不加框、不加底色 —— 左边就是太平洋，本来一片黑，再加框反而更乱。
    列与列之间留 6px，靠行高对齐；编号圆点在左，名字在右。
    """
    px0, py0, px1, py1 = panel
    f_title = WF.F('hei', 22)
    f_item = F_kai(_LIST_FS)
    f_num = WF.F('hei', 14)

    d.text((px0 + 4, py0), '图  例', font=f_title, fill=WF.DIM)

    rows = max(1, int((_PANEL_BOTTOM - _PANEL_TOP - 36) // _LIST_LINE_H))
    for i, (_area, lx, ly, txt, is_cn) in enumerate(items, 1):
        col = (i - 1) // rows
        row = (i - 1) % rows
        cx0 = px0 + col * _COL_W
        y = py0 + 36 + row * _LIST_LINE_H

        d.ellipse([cx0 + 2, y - 7, cx0 + 16, y + 7],
                  fill=(22, 21, 19, 235), outline=(150, 143, 130, 200))
        d.text((cx0 + 9, y), str(i), font=f_num,
               fill=(226, 226, 220, 240), anchor='mm')

        colr = (255, 210, 196, 245) if is_cn else (214, 230, 241, 225)
        d.text((cx0 + 22, y), txt, font=f_item, fill=colr, anchor='lm')

        # 地图上的对应编号点
        d.ellipse([lx - 8, ly - 8, lx + 8, ly + 8],
                  fill=(22, 21, 19, 240), outline=(186, 172, 148, 225),
                  width=1)
        d.text((lx, ly), str(i), font=f_num,
               fill=(240, 236, 226, 245), anchor='mm')


MAX_LEAD = 260.0        # 引线最长像素。字号放大后要跟着放长。


def _box_edge_point(box, anchor):
    """从框中心指向 anchor 的射线与框边的交点。"""
    cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
    dx, dy = anchor[0] - cx, anchor[1] - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return cx, cy
    hw, hh = (box[2] - box[0]) / 2.0, (box[3] - box[1]) / 2.0
    tx = hw / abs(dx) if abs(dx) > 1e-9 else 1e9
    ty = hh / abs(dy) if abs(dy) > 1e-9 else 1e9
    t = min(tx, ty)
    return cx + dx * t, cy + dy * t


def _seg_hits_box(p, q, box, step=3.0):
    """线段 pq 是否穿过矩形 box。按步长采样，够用且简单。"""
    import math
    L = math.hypot(q[0] - p[0], q[1] - p[1])
    n = max(2, int(L / step))
    for i in range(n + 1):
        t = i / float(n)
        x = p[0] + (q[0] - p[0]) * t
        y = p[1] + (q[1] - p[1]) * t
        if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
            return True
    return False


def _find_callout(lx, ly, hw, hh, Wc, geom_ok, fits_owner, seg_clear):
    """为放不下的名字找一个带引线的位置。

    候选位置必须同时满足：
      · 几何上放得下（可见区内、不压别的名字、不被引线穿过）
      · **不压别的政权**（`fits_owner`：框里只能有海和自己）
      · 引线本身不穿过别的名字框

    搜索：半径从 1.2 倍框高起，每轮 ×1.18，24 个方向。
    方向偏好「远离画布中心」——中心是欧亚腹地，越往外越可能是海。

    返回 (cx, cy, box, anchor) 或 None。
    """
    import math
    cx_map, cy_map = Wc / 2.0, H / 2.0
    base = math.atan2(ly - cy_map, lx - cx_map)
    angs = [base + k * math.pi / 12 for k in range(-12, 12)]
    angs.sort(key=lambda a: abs(a - base))

    r = max(hh * 1.2, 24.0)
    while r <= MAX_LEAD:
        for a in angs:
            cx = lx + math.cos(a) * r
            cy = ly + math.sin(a) * r
            box = (cx - hw, cy - hh, cx + hw, cy + hh)
            if not geom_ok(box):
                continue
            if not fits_owner(box):
                continue
            if not seg_clear((lx, ly), (cx, cy)):
                continue
            return cx, cy, box, (lx, ly)
        r *= 1.18
    return None


# ---------------------------------------------------------------- 底板
_NEED = None


def _need_width():
    """满幅需要的画布宽度：按高度反算，比 1920 更宽，居中裁。"""
    global _NEED
    if _NEED is None:
        o = _ORIG_CROP
        try:
            _set_lat(LAT_S, LAT_N)
            _NEED = max(W, int(round(H * (MW.WORLD_W / MW.CROP_H))))
        finally:
            MW.CROP_TOP, MW.CROP_BOT, MW.CROP_H = o
    return _NEED


_PLATES = {}


def plate(snap, cn_override=None):
    """某快照 + 某朝代名的满幅底板。缓存。

    为什么要带 `cn_override`：同一个快照（比如 700 年那张）在
    618–700 标「唐」、在 589–618 标「隋」，两段都要用到。
    缓存键必须包含它，否则前后会串。
    """
    key = (snap, cn_override)
    if key in _PLATES:
        return _PLATES[key]

    need = _need_width()
    oW, oH = WF.W, WF.H
    o = _ORIG_CROP
    o_cn = WF.CN_NAMES
    try:
        _set_lat(LAT_S, LAT_N)
        # **不替换 `WF.polity_color`** —— 直接用 69 的原版配色。
        # 上一版这里替换成自定义调色板，把 93 个政权压成同色系，
        # 就是「所有国家都成了一种颜色」的直接原因。
        # 只补中国集合（1492 那张叫 `Ming Empire`，69 的表里没有）。
        WF.CN_NAMES = CN_CN
        WF.W, WF.H = need, H
        _clear()

        labels = _labels(snap, cn_override)

        plate_im = Image.new('RGB', (need, H), WF.BG)
        cn_l, rest_l, _ = WF.polity_layers(snap, (need, H))
        im = Image.alpha_composite(plate_im.convert('RGBA'), WF.land_base())
        im = Image.alpha_composite(im, rest_l)
        im = Image.alpha_composite(im, cn_l)

        ov = Image.new('RGBA', (need, H), (0, 0, 0, 0))
        _draw_labels(ov, labels, need, snap)
        im = Image.alpha_composite(im, ov).convert('RGB')

        a = np.asarray(im).astype(np.float32) * WF.vignette_mask()
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        if need > W:
            x0 = (need - W) // 2
            im = im.crop((x0, 0, x0 + W, H))
    finally:
        WF.W, WF.H = oW, oH
        WF.CN_NAMES = o_cn
        MW.CROP_TOP, MW.CROP_BOT, MW.CROP_H = o
        _clear()

    _PLATES[key] = im
    return im


# ---------------------------------------------------------------- 一帧
def _hud(im, ytxt, cap, card=None):
    d = ImageDraw.Draw(im)
    # 年份用 Times 度量的西文衬线（Liberation Serif）
    d.text((64, 44), ytxt, font=F_times(104), fill=WF.PAPER)
    if cap:
        d.text((68, 172), cap, font=WF.F('song', 34), fill=WF.DIM)
    return im


def frame_short(year):
    snap = snap_year(year)
    im = plate(snap, dynasty_of(year)).copy()
    return _hud(im, WF.fmt_year(year), CAPTION.get(snap))


def frame_long(year, card, snap):
    im = plate(snap, dynasty_of(year)).copy()
    ytxt = WF.fmt_year(year)
    d = ImageDraw.Draw(im)
    fs = 96
    # 年份用 Times 度量的西文衬线
    while fs > 40 and d.textlength(ytxt, font=F_times(fs)) > 560:
        fs -= 4
    d.text((64, 44), ytxt, font=F_times(fs), fill=WF.PAPER)
    cap = CAPTION.get(snap)
    if cap:
        d.text((68, 172), cap, font=WF.F('song', 34), fill=WF.DIM)

    yb = H - 96
    d.text((72, yb - 74), '中 国', font=WF.F('hei', 22), fill=WF.RED)
    d.text((162, yb - 78), _plain(card['china'])[:50], font=WF.F('song', 30),
           fill=WF.PAPER)
    d.text((72, yb - 24), '全 球', font=WF.F('hei', 22), fill=WF.BLUE_EDGE)
    d.text((162, yb - 28), _plain(card['world'])[:54], font=WF.F('song', 30),
           fill=WF.PAPER)

    n = len(WF.CHAPTERS)
    gap = 8
    bw = (W - 144 - gap * (n - 1)) / n
    cur = 0
    for i, (_nm, a, b) in enumerate(WF.CHAPTERS):
        if a <= year < b:
            cur = i
    for i in range(n):
        x0 = 72 + i * (bw + gap)
        col = WF.GOLD if i == cur else (WF.RED if i < cur else (46, 44, 41))
        d.rectangle([x0, H - 44, x0 + bw, H - 40], fill=col)
    return im


def _plain(s):
    """卡片文字去掉 markdown 记号。table.plain 做同样的事，这里避免再引一个依赖。"""
    import re
    return re.sub(r'[*`_\[\]]', '', str(s)).strip()


# ---------------------------------------------------------------- 出片
def encode(frames, out_path, crf=19):
    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
           '-r', str(FPS), '-i', '-', '-an',
           '-c:v', 'libx264', '-preset', 'slow', '-tune', 'stillimage',
           '-crf', str(crf), '-pix_fmt', 'yuv420p', '-g', str(FPS * 5),
           '-movflags', '+faststart', out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = 0
    for im in frames:
        proc.stdin.write(im.convert('RGB').tobytes())
        n += 1
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit('编码失败')
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['short', 'long'], default='short')
    ap.add_argument('--out', default=None)
    ap.add_argument('--total', type=float, default=900.0)
    ap.add_argument('--crf', type=int, default=19)
    ap.add_argument('--still', default=None, help='只出一张静帧，如 700')
    ap.add_argument('--no-audio', action='store_true', help='不混配乐')
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()

    if args.still:
        year = int(args.still)
        snap = snap_year(year)
        frame_short(year).save(os.path.join(OUT, f'静帧v3-{year}.png'),
                               compress_level=1)
        print(f'{os.path.join(OUT, f"静帧v3-{year}.png")}')
        print(f'  年份 {year} -> 快照 {snap} -> 中国块标 {dynasty_of(year)}')
        return

    if args.mode == 'short':
        ys = years()
        hold = int(4.0 * FPS)
        need_keys = sorted({(snap_year(y), dynasty_of(y)) for y in ys})
        print(f'短版 {len(ys)} 个快照 × 4s = {len(ys)*hold} 帧，'
              f'{len(need_keys)} 张底板')
        print('  预渲染底板...', flush=True)
        for k in need_keys:
            plate(*k)
        print(f'  底板齐（{time.time()-t0:.0f}s）')

        def gen():
            for y in ys:
                im = frame_short(y)
                for _ in range(hold):
                    yield im

        out = args.out or os.path.join(OUT, '全球疆域演变-16x9-v3短版.mp4')
        n = encode(gen(), out, args.crf)
    else:
        segs, total = WF.build_schedule(args.total)
        nf = int(round(total * FPS))
        print(f'长版 {len(segs)} 节点 {nf} 帧 {total:.0f}s')

        # 逐段采样出需要哪些底板
        need_keys = set()
        for t in range(0, nf, FPS):        # 每秒采一次，够密
            tt = t / float(FPS)
            seg = segs[-1]
            for sg in segs:
                if sg[0] <= tt < sg[1]:
                    seg = sg
                    break
            yr = seg[2] + (seg[3] - seg[2]) * ((tt - seg[0]) /
                                               max(seg[1] - seg[0], 1e-9))
            need_keys.add((snap_year(int(round(yr))), dynasty_of(int(round(yr)))))
        print(f'  需要 {len(need_keys)} 张底板，预渲染...', flush=True)
        for k in sorted(need_keys):
            plate(*k)
        print(f'  底板齐（{time.time()-t0:.0f}s）')

        def gen2():
            for fi in range(nf):
                t = fi / float(FPS)
                seg = segs[-1]
                for sg in segs:
                    if sg[0] <= t < sg[1]:
                        seg = sg
                        break
                yr = seg[2] + (seg[3] - seg[2]) * ((t - seg[0]) /
                                                   max(seg[1] - seg[0], 1e-9))
                y = int(round(yr))
                yield frame_long(y, seg[4], snap_year(y))

        out = args.out or os.path.join(OUT, '全球疆域演变-16x9-v3长版.mp4')
        n = encode(gen2(), out, args.crf)

    print(f'\n视频轨完成：{out}')
    print(f'  {os.path.getsize(out)/1e6:.1f} MB  {n} 帧 = {n/FPS:.2f}s')

    # ---- 配乐
    # 前几版成片全是 `-an` 编码、根本没有音轨，用户指出「视频怎么没声音」。
    # 这里把 70 册的 MIDI 渲染成循环音轨并混进去。视频流 `copy`，不重编码。
    if not args.no_audio:
        import audio as AU
        final = out.replace('.mp4', '-有声.mp4')
        print(f'  混入配乐 → {os.path.basename(final)}', flush=True)
        AU.mux(out, final, n / FPS)
        print(f'\n成片：{final}')
        print(f'  {os.path.getsize(final)/1e6:.1f} MB')
        out = final

    print(f'（共 {time.time()-t0:.0f}s）')


if __name__ == '__main__':
    main()
