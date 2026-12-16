"""核对朗读稿：每节字数是否装得进它的时间码，并把实测数字写回稿头。

为什么要有这个脚本：朗读稿的"预算 / 实际字数"如果靠手写，改一句台词就会失真 ——
第一版我按估算标了「预算 73 字 / 实 71 字」，实测是 75 字，六节超时。
所以数字统一由这个脚本算，并**直接写回 Markdown 的稿头**，两边不可能再漂。

规则：
  · 时间码从 `out/schedule.json` 读，不从稿子里抄 —— 排期一变，稿子跟着变。
  · 字数只数汉字与阿拉伯数字，不数标点、空格、Markdown 记号。
  · 预算 = 该节时长 × 4.2 字/秒（中文旁白的舒适上限）。
    为什么不是 7：那是**读字幕**的速度。旁白要留气口，快了就变成播报。

用法：
  python src/check_script.py          # 只检查
  python src/check_script.py --write  # 检查并把实测数字写回稿头
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import schedule as SC  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(HERE, '朗读稿.md')

CPS = 4.2          # 旁白舒适速度（字/秒）
CN_NUM = '[\u4e00-\u9fff0-9]'


def section_times(headings):
    """节号 → (起, 止)。

    映射不能按"第几节 = 第几章"硬算：稿子里第九章把「全球同步 + 当代 + 尾声」
    合并成了一节（因为当代只有 43 秒，单独立节太碎）。硬算会让第九节只拿到
    全球同步的时长（37.5 秒），把 306 字判成 8.16 字/秒 —— 那是个假警报。

    所以按**章名是否出现在节标题里**来匹配：一节可以覆盖多章，取最早起、最晚止。
    """
    d = DT.load()
    sched, meta = SC.load_sched(os.path.join(HERE, 'out/schedule.json'), d)
    out = {}
    for num, title in headings:
        if num == '01':
            out[num] = (sched[0]['t0'], sched[0]['t1'])
            continue
        spans = []
        for ch in d['chapters']:
            if ch['name'] in title:
                evs = [s for s in sched if s['kind'] == 'event' and s['chapter']['id'] == ch['id']]
                if evs:
                    spans.append((evs[0]['t0'], evs[-1]['t1']))
        if not spans:
            continue
        t0 = min(s[0] for s in spans)
        t1 = max(s[1] for s in spans)
        # 最后一节把尾声接上
        if num == headings[-1][0]:
            t1 = sched[-1]['t1']
        out[num] = (t0, t1)
    return out


def parse(doc):
    """切出每节的编号、标题与正文（引用行）。"""
    parts = re.split(r'\n## 第 ', doc)
    out = []
    for p in parts[1:]:
        num = p[:2]
        title = p.splitlines()[0]
        out.append((num, title, p))
    return out


def body_of(block):
    body = re.split(r'\n---', block)[0]
    return ''.join(l[2:].strip() for l in body.splitlines() if l.startswith('> '))


def fmt_ts(t):
    return f'{int(t // 60)}:{t % 60:04.1f}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()

    doc = open(DOC, encoding='utf-8').read()
    headings = [(num, title) for num, title, _ in parse(doc)]
    times = section_times(headings)
    rows, over = [], []
    for num, title, block in parse(doc):
        text = body_of(block)
        n = len(re.findall(CN_NUM, text))
        if num not in times:
            print(f'  〔跳过〕第 {num} 节找不到对应章节：{title}')
            continue
        t0, t1 = times[num]
        dur = t1 - t0
        budget = int(dur * CPS)
        rows.append((num, t0, t1, dur, budget, n))
        if n > budget:
            over.append((num, n, budget))

    print(f'{"节":4s} {"时间码":>15s} {"时长":>7s} {"预算":>5s} {"实际":>5s} {"字/秒":>6s}')
    for num, t0, t1, dur, budget, n in rows:
        print(f'{num:4s} {fmt_ts(t0)}–{fmt_ts(t1):>6s} {dur:6.1f}s {budget:5d} {n:5d} '
              f'{n / dur:6.2f}  {"OK" if n <= budget else "OVER"}')
    total = sum(r[5] for r in rows)
    print(f'\n合计 {total} 字 / 300 秒 = {total / 300:.2f} 字/秒（上限 {CPS}）')

    if over:
        print(f'〔超预算〕{len(over)} 节：' + ', '.join(f'{k}({n}>{b})' for k, n, b in over))
        print('  删句子，不要提语速 —— 语速一快，哀歌就成了播报。')

    if args.write:
        new = doc
        for num, t0, t1, dur, budget, n in rows:
            pat = re.compile(
                r'(\*\*时间码\*\* `)' + re.escape(fmt_ts(t0)) + r'( — )' +
                re.escape(fmt_ts(t1)) + r'(`（[0-9.]+ 秒）　\*\*预算 \d+ 字 / 实 \d+ 字\*\*)')
            rep = (rf'\g<1>{fmt_ts(t0)}\g<2>{fmt_ts(t1)}'
                   f'`（{dur:.1f} 秒）　**预算 {budget} 字 / 实 {n} 字**')
            new, k = pat.subn(rep, new, count=1)
            if k == 0:
                print(f'  〔未写回〕第 {num} 节稿头格式不匹配')
        if new != doc:
            open(DOC, 'w', encoding='utf-8').write(new)
            print('已把实测数字写回', os.path.basename(DOC))

    return 1 if over else 0


if __name__ == '__main__':
    sys.exit(main())
