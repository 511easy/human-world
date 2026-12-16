"""解说字幕：写内容、算时间码、导出 SRT、并画出字幕层。

三个判断决定了这份字幕长什么样：

**① 字幕不重复卡片。** 左下角的事件卡已经在说「什么病、在哪、死多少」，
字幕再说一遍就是浪费。所以字幕只讲**卡片上没有的**：为什么重要、和前后
什么关系、这条记录的可靠性意味着什么。

**② 字幕必须避开 HUD。** 事件卡占左下（x 74–980, y 783–1000），人口图占右下
（x 1360–1842），章节带在 y 1034。所以字幕只能放在**地图带的下缘**（y ≈ 700），
那里是南大洋，没有事件点。带一层半透明暗底，任何底图上都读得清。

**③ 时长由内容决定，不是凑满。** 中文阅读速度约 6–8 字/秒。每条字幕都按
「字数 ÷ 8」检查是否超出它所在单元的时长；超了会在生成时报警，然后压句子，
而不是缩小字号 —— 字号一缩，在手机上就看不清了。

用法：
  python src/narration.py            # 打印统计 + 导出 out/解说.srt
  python src/narration.py --check    # 只做时长检查
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import schedule as SC  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 中文阅读速度（字/秒）。字幕行业常用 4–5 字/秒（舒适），这里取 7 是因为
# 本片的字幕是"补充信息"而非"必须读完的正文"，观众可以扫读。
READ_CPS = 7.0

# ------------------------------------------------------------------ 解说词
# 键是单元 key（intro / 章节 id / 事件 id / outro）。
NARRATION = {
    'intro': '只讲记录：不排发源地，不指认谁造成的。',

    # ---- 01 古典
    'c1': '瘟疫第一次被写进史书。写它的不是医生。',
    'ath430': '雅典死了四分之一。修昔底德记下症状，没留下病原。',
    'rome165': '「安东尼瘟疫」打了帝国十五年。它常被当作衰落的起点，但这条因果链从未被证实。',
    'rome249': '连死亡数都没有，证据等级 D。它只能证明「发生过大疫」。',

    # ---- 02 第一次鼠疫大流行
    'c2': '鼠疫第一次沿运粮船走遍地中海。',
    'just541': '君士坦丁堡每日死亡数以千计。此后复发十八轮，拜占庭再没回到六世纪初的规模。',
    'japan737': '同一种病经朝鲜半岛到日本，带走四分之一人口。',

    # ---- 03 中古
    'c3': '记录变少，不等于病没发生。',
    'song1049': '《宋史》记「大疫」：有年份、有地点，没有病原，也没有死亡数。',
    'kaifeng1232': '蒙古围汴京，城内大疫，攻城方也疫。九十余万是虚数，但汴京从此不再是大城市。',

    # ---- 04 第二次鼠疫大流行
    'c4': '同一种菌又回来了，世界变了。',
    'issyk1338': '天山脚下的墓碑写着「瘟疫」。2022 年，研究者从中读出了鼠疫杆菌基因组。',
    'black1346': '卡法围城，热那亚商船带回欧洲。人口用了一百五十年才恢复。',

    # ---- 05 美洲
    'c5': '人类史上死亡比例最大的一场灾难。',
    'americas1493': '哥伦布第二次航行带来了天花。隔绝一万五千年的人群，对这个病毒零免疫。',
    'mexico1520': '西班牙人还没到，天花先到了。皇帝死于其中 —— 帝国在军队抵达之前就崩了。',
    'americas1600': '九成人口消失。不是病菌更毒，是「无免疫 × 社会被打崩 × 没人照顾病人」。',

    # ---- 06 鼠疫余波
    'c6': '鼠疫成了常客，欧洲开始学着数人。',
    'italy1629': '三十年战争的军队把鼠疫带进北意大利。这是欧洲最后一次由战争直接引爆的大疫。',
    'beijing1641': '从山西到北京，走了十一年。鼠疫没有推翻明朝，但把守军和税源同时削掉了。',
    'london1665': '死亡周报留下的不只是数字，还有格朗特的《死亡表观察》。',
    'marseille1720': '马赛失去一半人口。此后西欧的鼠疫只剩零星的港口输入。',
    'moscow1771': '莫斯科人砸烂隔离区、杀死主教。防疫第一次成了国家与贫民的对立。',

    # ---- 07 蒸汽时代
    'c7': '交通每快一次，病就多一条路。',
    'cholera1817': '霍乱从恒河三角洲出海。此后七次大流行，每一次都对应一次航运提速。',
    'snow1854': '斯诺把死者标在地图上，锁定宽街水泵。现代流行病学从这开始。',
    'yunnan1855': '云南的鼠疫在回民起义中扩散。四十年后，它从这里的香港走进了全世界。',
    'flu1889': '第一次「铁路加轮船」全球同步的流感。呼吸道疾病从此几个月就能走遍所有大陆。',
    'hamburg1892': '同城两区，一边沙滤水一边不过滤，死亡率差十倍。',
    'hk1894': '耶尔森分离出鼠疫杆菌。「蚤—鼠—人」从此有了名字。',
    'india1896': '印度死了一千二百万。差别不在医学，在政府愿不愿意把钱花在殖民地穷人身上。',
    'manchuria1910': '伍连德用解剖、口罩、封锁铁路、焚尸，三个月扑灭肺鼠疫。',

    # ---- 08 全球同步
    'c8': '1918：流感跟着运兵船走遍全球。',
    'flu1918': '死的是二十五到三十五岁的人。印度一国，死了一千二百万到两千万。',
    'flu1957': '贵州的病毒一年内走遍全球。中国南方是流感与禽类的交汇带，至今仍是监测重点。',
    'meningitis1967': '三百万人患病，十余万死 —— 全球最大一次流脑流行，却几乎没人讲它。',
    'flu1968': '香港流感，老年人为主。H3N2 至今仍在每年的季节性流感里循环。',
    'smallpox1980': '1977 年最后一例，1980 年宣布消灭。人类第一次删掉一种病。',

    # ---- 09 当代
    'c9': '瘟疫不再是一次暴发，而是一条长尾。',
    'hiv1981': '源头可追到 1920 年代的金沙萨。没有尖峰，只有四十年的长尾 —— 累计四千二百万。',
    'sars2003': '唯一被现代公卫彻底掐断的新发大疫。全球 774 人死。',
    'h1n12009': '1918 毒株的曾孙。它在人群里消失了三十九年，却一直在猪群里循环。',
    'ebola2014': '埃博拉四十年只在乡村暴发。这次它进了城。',
    'covid2019': '官方七百万，超额死亡一千五百万。死者以老年人为主 —— 死亡数相近 1918，冲击完全不同。',
    'today': '2023 年：结核一百二十五万，疟疾六十万，麻疹十余万。它们不制造事件，只制造基线。',

    'outro': '名气最大的病，不是杀人最多的病。',
}


def units_with_text(sched):
    """把字幕挂到单元上，并**允许字幕跨越单元**。

    为什么必须允许跨越：章节卡只有 2.6–3.5 秒（它是排期器按拍数分的，本来
    就没打算让人读长句），而一句「接下来七百年，记录变少了」要 3.7 秒才读得完。
    硬把字幕塞进单张卡里，只能压句子或缩字号 —— 两者都降低可读性。

    所以字幕有自己的时间轴：每条从自己的单元起点开始，占到**读得完为止**，
    后面被它盖住的单元就不再单独出字幕。观感上这是对的 —— 换章时解说还在说
    上一句，正是纪录片里常见的"声画不同步但气口连着"。
    """
    units = []
    for s in sched:
        text = NARRATION.get(s['key'])
        if not text:
            continue
        units.append(dict(key=s['key'], kind=s['kind'], t0=s['t0'], t1=s['t1'],
                          text=text))
    if not units:
        return units

    # 每条字幕的结束时间：至少够读完，最多占到下一条字幕的起点
    for i, u in enumerate(units):
        need = len(u['text']) / READ_CPS + 0.45
        natural = u['t1']
        limit = units[i + 1]['t0'] if i + 1 < len(units) else sched[-1]['t1']
        end = min(max(natural, u['t0'] + need), limit - 0.05)
        # 如果连"到下一句开始"都不够读，就顺延到下一句开始（宁可挤一点也不截断）
        u['end'] = max(end, min(u['t0'] + need, limit - 0.05))
    # 保证不重叠
    for i in range(len(units) - 1):
        if units[i]['end'] > units[i + 1]['t0']:
            units[i]['end'] = units[i + 1]['t0'] - 0.05
    return units


def check(units, verbose=True):
    """时长可行性：每条字幕的**实际显示时长**（t0→end）够不够读完。"""
    bad = []
    for u in units:
        span = u.get('end', u['t1']) - u['t0']
        avail = max(span - 0.25, 0.3)
        need = len(u['text']) / READ_CPS
        if need > avail:
            bad.append((u['key'], len(u['text']), round(avail, 1), round(need, 1)))
    if verbose:
        if bad:
            print(f'〔字幕过长〕{len(bad)} 条仍读不完：')
            for k, n, a, nd in bad:
                print(f'  {k:14s} {n:3d} 字  只有 {a:4.1f}s（需 {nd:4.1f}s）')
        else:
            print(f'字幕时长：OK（{len(units)} 条，全部 < {READ_CPS:.0f} 字/秒）')
        # 平均时长，便于判断整体密度
        sp = [u.get('end', u['t1']) - u['t0'] for u in units]
        ch = [len(u['text']) for u in units]
        print(f'  平均 {sum(sp)/len(sp):.1f}s/条，{sum(ch)/sum(sp):.1f} 字/秒，'
              f'最长 {max(sp):.1f}s，最短 {min(sp):.1f}s')
    return bad


def subtitle_at(units, t):
    """返回 t 时刻该显示的字幕文本与淡入淡出系数，没有则返回 (None, 0)。"""
    for u in units:
        end = u.get('end', u['t1'])
        if u['t0'] <= t < end:
            # 淡入 0.22s、淡出 0.28s；短字幕（<1.2s）按比例缩
            span = max(end - u['t0'], 0.1)
            fin = min(0.22, span * 0.3)
            fout = min(0.28, span * 0.35)
            a = 1.0
            if t < u['t0'] + fin:
                a = (t - u['t0']) / max(fin, 1e-3)
            elif t > end - fout:
                a = (end - t) / max(fout, 1e-3)
            return u['text'], max(0.0, min(1.0, a))
    return None, 0.0


def srt_time(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f'{h:02d}:{m:02d}:{s:06.3f}'.replace('.', ',')


def _split_line(txt, limit=22):
    """把一句字幕断成两行，**优先在标点处断**，避免把词切开。

    第一版是按字数硬切（在 len//2 附近找点），结果「修昔底德记下症状」被切成
    「修昔底」+「德记下症状」—— 把「修昔底德」这个人名劈开了。中文没有空格，
    观众会把断行读成停顿，切在词中间就制造了一个不存在的停顿。

    所以按优先级找断点：
      ① 逗号、句号、分号、顿号（最自然）
      ② 破折号、引号、括号
      ③ 都没有时才按字数硬切，且尽量靠中间
    """
    if len(txt) <= limit:
        return txt
    prefer = '，。、；：！？'
    second = '——「」『』（）·'
    mid = len(txt) / 2
    # 在靠中间的位置附近找标点（±8 字内）
    for pool in (prefer, second):
        cands = [i + 1 for i, ch in enumerate(txt) if ch in pool
                 and 8 <= i + 1 <= len(txt) - 2 and abs(i + 1 - mid) <= 9]
        if cands:
            cut = min(cands, key=lambda k: abs(k - mid))
            return txt[:cut] + '\n' + txt[cut:].lstrip()
    # 退路：硬切，但避开把数字/百分号切开的点
    cut = int(round(mid))
    while cut < len(txt) - 1 and txt[cut] in '0123456789.%':
        cut += 1
    return txt[:cut] + '\n' + txt[cut:]


def write_srt(units, path):
    lines = []
    for i, u in enumerate(units, 1):
        t0 = u['t0'] + 0.10
        t1 = max(u.get('end', u['t1']) - 0.10, t0 + 0.6)
        lines.append(str(i))
        lines.append(f'{srt_time(t0)} --> {srt_time(t1)}')
        lines.append(_split_line(u['text']))
        lines.append('')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines))
    print('wrote', path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()

    d = DT.load()
    sched, meta = SC.load_sched(os.path.join(HERE, 'out/schedule.json'), d)
    units = units_with_text(sched)
    print(f'字幕 {len(units)} 条（片长 {meta["duration"]:.0f}s）')
    check(units)
    if args.check:
        return
    write_srt(units, os.path.join(HERE, 'out/解说.srt'))


if __name__ == '__main__':
    main()
