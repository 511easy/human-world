"""数据层：事件、章节、世界人口曲线、权重与格式化。

一条原则贯穿全文件：**数字带着它的可靠性一起出场**。
所以每个事件都有 grade（A/B/C/D）与 doubt（病原未定），渲染时一律显示 ——
把"〔争议〕"标出来，比多给一个整数更有信息量。
"""
import json
import math
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, 'data/plagues.json')

FAMILY = {
    'plague':   dict(cn='鼠疫', rgb=(226, 74, 58)),
    'smallpox': dict(cn='天花', rgb=(226, 168, 60)),
    'cholera':  dict(cn='霍乱', rgb=(70, 152, 208)),
    'flu':      dict(cn='流感', rgb=(126, 186, 168)),
    'modern':   dict(cn='现代', rgb=(176, 130, 226)),
    'other':    dict(cn='其他', rgb=(178, 172, 160)),
}

# 世界人口（量级估计）：McEvedy & Jones《Atlas of World Population History》
# 到 1900；1950 起用 UN。**这是模型，不是测量** —— 曲线的形状比数值可靠。
# 插值在 log(人口) 上做，因为人口增长是乘性的。
WORLD_POP = [
    (-500, 100e6), (-400, 115e6), (-200, 150e6), (1, 200e6), (200, 205e6),
    (500, 200e6), (541, 205e6), (600, 208e6), (750, 225e6), (1000, 265e6),
    (1200, 360e6), (1300, 420e6), (1340, 443e6), (1400, 375e6), (1450, 400e6),
    (1500, 425e6), (1600, 500e6), (1650, 510e6), (1700, 610e6), (1750, 720e6),
    (1800, 980e6), (1850, 1262e6), (1900, 1650e6), (1918, 1800e6), (1930, 2070e6),
    (1950, 2500e6), (1960, 3000e6), (1970, 3700e6), (1980, 4450e6), (1990, 5320e6),
    (2000, 6140e6), (2010, 6950e6), (2020, 7790e6), (2023, 8040e6),
]


def world_pop(year):
    ys = [p[0] for p in WORLD_POP]
    ps = [math.log(p[1]) for p in WORLD_POP]
    lg = float(__import__('numpy').interp(year, ys, ps))
    return math.exp(lg)


def load(path=DATA):
    with open(path, encoding='utf-8') as fh:
        d = json.load(fh)
    for e in d['events']:
        e['family_cn'] = FAMILY.get(e.get('family', 'other'), FAMILY['other'])['cn']
        e['rgb'] = FAMILY.get(e.get('family', 'other'), FAMILY['other'])['rgb']
        # 点的视觉权重：按死亡数的对数。取对数是因为 774 与 1.2 亿差 5 个数量级，
        # 线性映射会让除黑死病之外的所有点都缩成一个像素。
        e['weight'] = 0.85 + 0.52 * math.log10(max(float(e.get('deaths_lo') or 100), 100) / 100.0)
        e['radius'] = 5.0 + 3.9 * math.log10(max(float(e.get('deaths_lo') or 100), 100) / 100.0)
    return d


def num_cn(v, digits=None):
    """把绝对数写成中文读者的读法：亿 / 万 / 千 / 原数。

    digits 是"至少要显示几位有效小数"。为什么需要它：世界人口的 78 亿 →
    77.85 亿是个 −0.2% 的变化，两位都用整数精度会写成「78 亿 → 78 亿」，
    看起来像"毫无影响"。这类"读数把变化四舍五入抹掉"的错误比数字错更糟，
    因为它悄悄改变结论。所以调用方可以要求足够的小数位。
    """
    if v is None:
        return '—'
    v = float(v)
    if v >= 1e8:
        x = v / 1e8
        unit = ' 亿'
    elif v >= 1e4:
        x = v / 1e4
        unit = ' 万'
    elif v >= 1e3:
        x = v / 1e3
        unit = ' 千'
    else:
        return f'{int(round(v)):,}'
    d = 0 if digits is None else int(digits)
    if digits is None:
        # 默认规矩：10 以下两位小数、其余整数，都去掉尾零
        s = f'{x:.2f}' if x < 10 else f'{x:.0f}'
        s = s.rstrip('0').rstrip('.') if '.' in s else s
    else:
        # 指定精度时必须**保留**那些零 —— pair_cn 正是靠"两位不同"来判断
        # 该用几位小数；在这里把 78.00 剥成 78 会让它误判为"还没区分开"。
        s = f'{x:.{d}f}'
    return s + unit


def pair_cn(before, after):
    """人口前后：自动选到"两数看得见差别"的精度。

    做法是先试 0 位小数，不够就逐位加，直到两数的字符串不同（最多 3 位）。
    """
    for d in (None, 1, 2, 3):
        a, b = num_cn(before, d), num_cn(after, d)
        if a != b:
            return a, b
    return num_cn(before), num_cn(after)


def year_cn(y):
    """年份读数：返回 (前缀, 数字字符串)。"""
    y = int(round(y))
    if y <= 0:
        return '公元前', str(-y if y < 0 else 0)
    return '公元', str(y)


def grade_note(e):
    """证据等级的一句话解释 —— 让观众知道"A"和"B"差在哪。"""
    return {
        'A': '系统记录',
        'B': '可靠代理',
        'C': '合理推断',
        'D': '假说',
    }.get(e.get('grade', 'C'), '')


def event_key_span(e):
    """事件在时间轴上占的年份宽度，用来画"事件持续多久"。"""
    return max(int(e['year1']) - int(e['year0']), 1)
