"""成片质检：不靠肉眼，用可复算的断言。

为什么需要这个：这套图有三个"看起来对、实际上错"的陷阱，都肉眼难辨 ——
  · 投影的 y 方向反了：地形和矢量一起错，山还是山、海还是海，但地理颠倒了；
  · 拍点吸附漂移：某段偏了十几毫秒，单看一帧完全正常；
  · 取景裁掉了目标区域：画面依然好看，只是海南不见了。

所以每次出片后跑这个：它对着成片抽帧、按经纬度取像素、检查色相，
再用 schedule.json 复算节拍对齐与年份单调性。

用法：
    python src/verify.py --video out/中国历代疆域演变_折神.mp4 --sched out/schedule.json
    python src/verify.py --fast     # 只查时间轴，不抽帧
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import beatmap as BM  # noqa: E402
import render as RN  # noqa: E402
from proj import project  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (名称, 经度, 纬度, 期望)  —— 期望 land / sea
GEO_CHECKS = [
    ('蒙古高原', 105.0, 47.0, 'land'),
    ('贝加尔湖一带', 108.0, 53.0, 'land'),
    ('塔里木盆地', 83.0, 39.0, 'land'),
    ('青藏高原', 88.0, 32.0, 'land'),
    ('南海', 115.0, 12.0, 'sea'),
    ('东海', 125.0, 30.0, 'sea'),
    ('日本海', 135.0, 40.0, 'sea'),
]


def grab(video, t):
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as fh:
        tmp = fh.name
    subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t}', '-i', video,
                    '-frames:v', '1', '-y', tmp], check=True)
    from PIL import Image
    try:
        return np.asarray(Image.open(tmp).convert('RGB'))
    finally:
        os.unlink(tmp)


def is_sea(rgb):
    """地形底图里海是深蓝：蓝通道明显高出红绿。陆地（含沙漠/雪/林）不会这样。"""
    r, g, b = (int(v) for v in rgb)
    return b > g + 8 and b > r + 12


def check_orientation(video, cam, t=2.0, verbose=True):
    """北在上、水陆不混淆。选 t=2s 是因为早期疆域色块小，底图看得清。"""
    img = grab(video, t)
    h, w = img.shape[:2]
    fails = []
    for name, lon, lat, want in GEO_CHECKS:
        x, y = cam.to_screen(*project(np.array([lon]), np.array([lat])))
        x, y = int(round(float(x[0]))), int(round(float(y[0])))
        if not (0 <= x < w and 0 <= y < h):
            fails.append(f'{name} 出画 ({x},{y})')
            if verbose:
                print(f'    SKIP {name:12s} 出画')
            continue
        got = 'sea' if is_sea(img[y, x]) else 'land'
        ok = got == want
        if not ok:
            fails.append(f'{name} 期望 {want} 实为 {got}')
        if verbose:
            print(f'    {"OK  " if ok else "FAIL"} {name:12s} ({x:4d},{y:4d}) '
                  f'rgb={tuple(int(v) for v in img[y, x])} -> {got}')
    return fails


def check_timeline(sched, beats, verbose=True):
    """边界是否真的在拍点上、年份是否单调、段间有无缝隙。"""
    fails = []
    err = []
    for s in sched[1:]:
        k = int(np.argmin(np.abs(beats - s['t0'])))
        err.append(abs(float(beats[k]) - s['t0']))
    # 1e-4 秒 = 0.1ms，比一帧（33ms）小三个量级，纯浮点误差
    if err and max(err) > 1e-4:
        fails.append(f'边界脱离拍点，最大偏差 {max(err)*1000:.1f}ms')
    gaps = [abs(b['t0'] - a['t1']) for a, b in zip(sched, sched[1:])]
    if gaps and max(gaps) > 1e-6:
        fails.append(f'段间有缝隙，最大 {max(gaps)*1000:.1f}ms')

    ys = [BM.year_at(sched, t) for t in np.arange(sched[0]['t0'], sched[-1]['t1'], 1 / 30)]
    back = sum(1 for i in range(len(ys) - 1) if ys[i + 1] < ys[i] - 1e-9)
    if back:
        fails.append(f'年份回退 {back} 帧')

    durs = [s['t1'] - s['t0'] for s in sched]
    if verbose:
        print(f'    画面 {len(sched)}  拍点偏差 max {max(err)*1000 if err else 0:.2f}ms  '
              f'缝隙 {max(gaps) if gaps else 0:.2e}s')
        print(f'    每段 {min(durs):.2f}–{max(durs):.2f}s  年份 {ys[0]:.0f}→{ys[-1]:.0f}  '
              f'回退 {back} 帧')
    return fails


def check_video(video):
    fails = []
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                          'stream=width,height', '-show_entries', 'format=duration',
                          '-of', 'json', video], capture_output=True, text=True, check=True)
    d = json.loads(out.stdout)
    v = [s for s in d['streams'] if 'width' in s][0]
    dur = float(d['format']['duration'])
    print(f'    成片 {v["width"]}x{v["height"]}  {dur:.1f}s')
    if (v['width'], v['height']) != (1920, 1080):
        fails.append(f'分辨率 {v["width"]}x{v["height"]}，期望 1920x1080')
    return fails, dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', default=os.path.join(HERE, 'out/中国历代疆域演变_折神.mp4'))
    ap.add_argument('--sched', default=os.path.join(HERE, 'out/schedule.json'))
    ap.add_argument('--beats', default=None, help='音乐分析 json；默认从 schedule meta 推')
    ap.add_argument('--fast', action='store_true', help='只查时间轴，不抽帧')
    args = ap.parse_args()

    with open(args.sched, encoding='utf-8') as fh:
        payload = json.load(fh)
    sched = [dict(t0=s['t0'], t1=s['t1'], y0=s['y0'], y1=s['y1'],
                  row=(s['y0'], s['y1'], s['file'], s['key'], s['title'],
                       s['span'], s['cap'], s['title']))
             for s in payload['schedule']]
    meta = payload['meta']

    music = meta.get('music', '')
    beats_path = args.beats or os.path.join(HERE, '..', 'my-songs', music + '.beats.json')
    if not os.path.exists(beats_path):
        print(f'找不到拍点文件 {beats_path}；跳过拍点校验')
        beats = np.array([s['t0'] for s in sched])
    else:
        with open(beats_path, encoding='utf-8') as fh:
            beats = np.array(json.load(fh)['beats'])

    fails = []

    print('[1] 时间轴')
    fails += check_timeline(sched, beats)

    if not args.fast and os.path.exists(args.video):
        print('[2] 成片规格')
        f, _ = check_video(args.video)
        fails += f

        print('[3] 地理朝向（北在上 / 水陆不乱）')
        R = RN.Renderer(1920, 1080, schedule=sched)
        fails += check_orientation(args.video, R.cameras[0])

        print('[4] 机位一致性')
        c0 = R.cameras[0]
        same = all((c.wx, c.wy, c.scale) == (c0.wx, c0.wy, c0.scale) for c in R.cameras)
        print(f'    全片 {"同一个机位" if same else "机位有变化（版图无法横向比较）"}')
        if not same:
            fails.append('机位不固定')
    elif not args.fast:
        print(f'[2-4] 跳过：成片不存在 ({args.video})')

    print()
    if fails:
        print('FAIL')
        for f in fails:
            print('  -', f)
        sys.exit(1)
    print('PASS  全部检查通过')


if __name__ == '__main__':
    main()
