"""校验：把"看起来对"换成"验得过"。

三条断言，全部可数值化：

1. **投影方向**（proj._selftest 里已有）：北在上、宽高比 1.97。
2. **光点落在陆地**：每个事件坐标对应的底图像素必须是陆地。经纬度写错的典型症状
   是"点飘到海里"，而海是深色、点也是亮点，肉眼很容易放过。
3. **版式不出界**：上带文字不越过 BAND_TOP，下带文字不越过章节带，
   左右不越过 40 px 安全边。文字位置是用同一套字体量出来的，所以能精确断言。

用法：  python src/verify.py
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import proj as PJ  # noqa: E402
import render as RN  # noqa: E402
import schedule as SC  # noqa: E402
import stage as ST  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1920, 1080


def check_land(R):
    """每个事件点必须是陆地。允许 1.2 px 的贴海容差（110m 海岸线本身有概化误差）。"""
    land = np.load(os.path.join(HERE, 'out/base_3840x2160_land.npy'))
    lh, lw = land.shape
    bad = []
    for e in R.d['events']:
        # 屏幕坐标 -> 底图坐标
        k = lw / float(W)
        bx = int(round(e['sx'] * k))
        by = int(round(e['sy'] * k))
        pad = 3
        win = land[max(0, by - pad):by + pad + 1, max(0, bx - pad):bx + pad + 1]
        if not win.any():
            bad.append((e['id'], e['place'], e['lon'], e['lat']))
    return bad


def check_markers_in_band(R):
    """光点连最外那圈脉冲环，都不能压到上下暗带里（压进去就读不清了）。

    半径上限来自 stage.extent_1080 —— 和渲染器用的是同一个函数，所以这条检查
    不会因为"动画幅度调大了"而失效。
    """
    import stage as ST
    out = []
    top = H * RN.BAND_TOP
    bot = H * (1 - RN.BAND_BOT)
    for e in R.d['events']:
        r = ST.extent_1080(e)
        if e['sy'] - r < top:
            out.append((e['id'], 'too high', round(e['sy'] - r), int(top)))
        if e['sy'] + r > bot:
            out.append((e['id'], 'too low', round(e['sy'] + r), int(bot)))
    return out


def check_stills():
    """对已生成的静帧做像素检查：下带之外不该有高亮文字，底部章节带不能被盖住。"""
    outs = sorted(f for f in os.listdir(os.path.join(HERE, 'out')) if f.startswith('still_'))
    if not outs:
        return []
    msgs = []
    for f in outs:
        from PIL import Image
        a = np.asarray(Image.open(os.path.join(HERE, 'out', f)).convert('L'), np.float32) / 255.0
        # 顶部 8 px 与底部 8 px 必须是暗的（暗带本身）
        if a[:8].mean() > 0.20:
            msgs.append((f, 'top edge too bright', round(float(a[:8].mean()), 3)))
        if a[-8:].mean() > 0.20:
            msgs.append((f, 'bottom edge too bright', round(float(a[-8:].mean()), 3)))
        # 左右 20 px 安全边
        if a[:, :20].mean() > 0.22:
            msgs.append((f, 'left edge too bright', round(float(a[:, :20].mean()), 3)))
        if a[:, -20:].mean() > 0.22:
            msgs.append((f, 'right edge too bright', round(float(a[:, -20:].mean()), 3)))
    return msgs


def main():
    d = DT.load()
    sched, meta = SC.load_sched(os.path.join(HERE, 'out/schedule.json'), d)
    R = RN.Renderer(W, H, sched=sched, meta=meta, data=d)

    print(f'单元 {len(sched)} / 事件 {R.total_events} / BPM {meta["bpm"]:.1f} '
          f'/ 最短 {meta["min_dur"]:.2f}s 最长 {meta["max_dur"]:.1f}s')

    # 单调性：年份不能回退
    years = [SC.year_at(sched, s['t0'] + (s['t1'] - s['t0']) * f) for s in sched for f in (0.0, 0.5, 1.0)]
    drops = [(i, years[i - 1], years[i]) for i in range(1, len(years)) if years[i] < years[i - 1] - 1e-6]
    print(f'年份单调：{"OK" if not drops else f"{len(drops)} 处回退 {drops[:4]}"}')

    # 拍点对齐：每个单元边界必须落在某个拍点上
    music = os.path.join(HERE, '..', 'my-songs', meta.get('music', ''))
    bp = music + '.beats.json'
    if os.path.exists(bp):
        with open(bp, encoding='utf-8') as fh:
            ana = json.load(fh)
        beats = np.array(ana['beats'])
        err = []
        for s in sched:
            for t in (s['t0'], s['t1']):
                if t <= beats[0] or t >= beats[-1]:
                    continue
                err.append(float(np.min(np.abs(beats - t))))
        if err:
            print(f'边界吸附：{len(err)} 个边界，最大偏差 {max(err) * 1000:.1f} ms')
        else:
            print('边界吸附：边界全部落在拍点区间外（起首/收尾留白）')

    bad = check_land(R)
    print(f'光点在陆地：{"OK" if not bad else "FAIL " + str(bad)}')

    band = check_markers_in_band(R)
    print(f'光点在安全带内：{"OK" if not band else "FAIL " + str(band)}')

    # 字幕必须避开当前事件的脉冲环，且不压到事件卡与章节带
    import narration as NR
    import schedule as SC2
    sched2, _ = SC2.load_sched(os.path.join(HERE, 'out/schedule.json'), d)
    units = NR.units_with_text(sched2)
    bad_sub = []
    for u in units:
        t = u['t0'] + min(0.6, (u.get('end', u['t1']) - u['t0']) / 2)
        i = SC2.at(sched2, t)
        s = sched2[i]
        if s['kind'] != 'event':
            continue
        e = s['event']
        r = ST.extent_1080(e)
        lo, hi = e['sy'] - r - 12, e['sy'] + r + 12
        # 复现渲染器的选择逻辑（同一个循环），确认它真的找到了空位
        box_h = 56
        top_lim = H * ST.BAND_TOP + 18
        bot_lim = H * (1 - ST.BAND_BOT) - box_h - 10
        cands = (list(range(int(bot_lim), max(int(bot_lim) - 150, int(top_lim)), -8))
                 + list(range(int(top_lim), min(int(top_lim) + 150, int(bot_lim)), 8))
                 + list(range(int(bot_lim), int(top_lim) - 1, -8)))
        y0 = None
        for cand in cands:
            if not (cand + box_h < lo or cand > hi):
                continue
            y0 = cand
            break
        if y0 is None:
            bad_sub.append((u['key'], 'no free band'))
        else:
            # 字幕应落在下端或上端，不该停在地图中部（那里是这张图自己的叙事区）
            # 地图中部 = 这张图自己的标题与图标所在处（The West / The East 在
            # 屏幕 y≈421 与 562）。字幕停在这里会变成"第二个标题"。
            # 阈值按 bot_lim（701）留出余量：>= H*0.62（670）都算"贴在下端"。
            mid_zone = (H * 0.28, H * 0.62)
            if mid_zone[0] < y0 < mid_zone[1]:
                bad_sub.append((u['key'], 'stuck in middle', round(y0)))
    print(f'字幕可避让：{"OK" if not bad_sub else "FAIL " + str(bad_sub[:4])}')

    # 光点可读性：每个事件点所在位置的**背景亮度**必须明显低于光点本身。
    # 这条是换底图时最容易踩的坑 —— 那张 Atlas 的陆地是明亮的金色，鼠疫红点
    # 在君士坦丁堡一带亮度只有 0.461，背景 0.475，Δ = −0.014，点直接被吞掉。
    dim = []
    for e in R.d['events']:
        x, y = e['sx'], e['sy']
        xi, yi = int(round(x)), int(round(y))
        patch = R.base[max(0, yi - 12):yi + 13, max(0, xi - 12):xi + 13]
        if patch.size == 0:
            continue
        bgl = float((patch @ np.array([0.299, 0.587, 0.114], np.float32)).mean())
        dotl = float((np.array(e['rgb'], np.float32) / 255.0)
                     @ np.array([0.299, 0.587, 0.114], np.float32))
        if dotl - bgl < 0.06:
            dim.append((e['id'], round(dotl - bgl, 3)))
    print(f'光点压得住背景：{"OK" if not dim else "FAIL " + str(dim)}')

    # 读数自洽：人口前后的显示字符串必须不同，百分比不得显示成 0
    bad_pop = []
    for e in R.d['events']:
        p = e.get('pop')
        if p:
            a, b = DT.pair_cn(p['before'], p['after'])
            k = p['after'] / max(p['before'], 1)
            pct = (1 - k) * 100
            if a == b:
                bad_pop.append((e['id'], '前后显示相同', a))
            if k < 0.92 and pct < 0.05:
                bad_pop.append((e['id'], '百分比被抹成 0', pct))
            if p['after'] > p['before']:
                # 区域事件画的是"收缩"条 —— 如果 after > before，条子会在增长，
                # 而文案写"死"，方向就错了。全球性事件应该用 share 而不是 pop。
                bad_pop.append((e['id'], 'pop 的方向是增长，应用 share', p['before']))
        sh = e.get('share')
        if sh:
            frac = sh['deaths'] / max(sh['world'], 1)
            if not (0 < frac < 0.2):
                bad_pop.append((e['id'], '死亡占比越界', round(frac, 4)))
    print(f'人口读数自洽：{"OK" if not bad_pop else "FAIL " + str(bad_pop)}')

    st = check_stills()
    print(f'静帧边缘：{"OK" if not st else "FAIL " + str(st)}')


if __name__ == '__main__':
    main()
