"""封面图：用成片里"光点最多"的一帧做底，压暗后压标题。

为什么不用片头那一帧：片头是空的（只有底图 + 标题），而这部片子的"内容"
就是那张累积了 36 个光点的地图。封面应该露出内容，而不是重复片头。

用法： python src/poster.py            # 输出 out/封面.png 与 out/封面_1280x720.png
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as DT  # noqa: E402
import render as RN  # noqa: E402
import schedule as SC  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO = os.path.join(HERE, 'out/全球瘟疫与人口_无碑.mp4')
W, H = 1920, 1080


def best_frame_time(sched):
    """挑"出场光点最多 + 又不在片尾黑场里"的那一帧。"""
    best_t, best_n = 0.0, -1
    for s in sched:
        if s['kind'] != 'event':
            continue
        t = s['t1'] - 0.05
        if t > sched[-1]['t1'] - 12:      # 片尾淡出之前
            continue
        n = sum(1 for x in sched if x['kind'] == 'event' and x['t0'] <= t)
        if n > best_n:
            best_t, best_n = t, n
    return best_t, best_n


def main():
    d = DT.load()
    sched, meta = SC.load_sched(os.path.join(HERE, 'out/schedule.json'), d)
    t, n = best_frame_time(sched)
    print(f'取 t={t:.1f}s，此时已出场 {n} 场')

    # **不用成片帧**：成片那一帧上有整套 HUD（章名、年份、事件卡、章节带），
    # 直接压标题会两套字打架。这里从渲染器直接取"底板 + 所有已出场光点"，
    # 自己画一层暗带，得到一张干净的底。
    R = RN.Renderer(W, H, sched=sched, meta=meta, data=d)
    i = SC.at(sched, t)
    img = R._plate(i).convert('RGB')

    # 把当前那一场的脉冲环也画上（不带地名标签，封面不需要）
    s = sched[i]
    if s['kind'] == 'event':
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        e = s['event']
        dr2 = ImageDraw.Draw(layer, 'RGBA')
        x, y = e['sx'], e['sy']
        for mult, alpha in ((4.2, 34), (2.6, 66), (1.35, 150)):
            r = e['radius'] * RN.CORE_MULT * mult
            dr2.ellipse([x - r, y - r, x + r, y + r], outline=e['rgb'] + (alpha,), width=2)
        dr2.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 250, 240, 245))
        img = Image.alpha_composite(img.convert('RGBA'), layer).convert('RGB')

    base = img

    # 压暗：中间留亮，四周压到 0.35，标题落在下方
    yy = np.arange(H, dtype=np.float32)[:, None]
    xx = np.arange(W, dtype=np.float32)[None, :]
    gv = 0.84 - 0.44 * np.clip((yy - H * 0.50) / (H * 0.50), 0, 1) ** 1.25
    gh = 1.0 - 0.28 * np.clip((np.abs(xx - W / 2) / (W / 2) - 0.55) / 0.45, 0, 1) ** 1.5
    gain = (gv * gh)[..., None]
    arr = np.asarray(base, np.float32) * gain
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')

    dr = ImageDraw.Draw(img, 'RGBA')

    # ---- 主标题
    x = 118
    y = H - 300
    dr.text((x, y), '全 球 瘟 疫 与 人 口',
            font=ImageFont.truetype(RN.SONG, 96, index=RN.F_SERIF),
            fill=(248, 240, 222, 255), stroke_width=2, stroke_fill=(10, 10, 8, 120))

    # ---- 副标题：一句话说清"按记录，不按发源地"
    sub = '按史料记录排的 2,400 年　·　不按发源地排，也不指认谁造成的'
    dr.text((x + 4, y + 132), sub, font=ImageFont.truetype(RN.SONG, 34, index=RN.F_SERIF_R),
            fill=(226, 214, 190, 232), stroke_width=1, stroke_fill=(8, 8, 6, 120))

    # ---- 金线
    dr.line([(x + 4, y + 122), (x + 4 + 742, y + 122)], fill=(198, 160, 88, 170), width=2)
    dr.polygon([(x - 6, y + 122), (x + 2, y + 114), (x + 10, y + 122), (x + 2, y + 130)],
               fill=(214, 178, 110, 220))

    # ---- 右下：36 场 / 九章 / 时长
    f_sm = ImageFont.truetype(RN.HEI, 26, index=RN.F_SANS_L)
    right = f'{len(d["events"])} 场大疫　·　{len(d["chapters"])} 章　·　{meta["duration"]:.0f} 秒'
    tw = dr.textlength(right, font=f_sm)
    dr.text((W - 118 - tw, H - 118), right, font=f_sm, fill=(206, 196, 176, 190))

    # ---- 左上角小字（片名重复一次，做水印位）
    dr.text((118, 96), 'GLOBAL PLAGUES AND POPULATION', font=ImageFont.truetype(RN.HEI, 22, index=RN.F_SANS_L),
            fill=(198, 188, 168, 130))

    out = os.path.join(HERE, 'out/封面.png')
    img.convert('RGB').save(out)
    small = os.path.join(HERE, 'out/封面_1280x720.png')
    img.convert('RGB').resize((1280, 720), Image.LANCZOS).save(small)
    big = os.path.join(HERE, '../media/瘟疫地图-封面.png')
    img.convert('RGB').save(big)
    print('wrote', out)
    print('wrote', small)
    print('wrote', big)


if __name__ == '__main__':
    main()
