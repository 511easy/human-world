"""质检：在若干时间点出帧，拼成一张联表（contact sheet）看整体节奏。"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import render as RN  # noqa: E402
from proj import Camera  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(times, out, cols=3, W=1920, H=1080, scale=1.0, total=270.0, thumb_w=640):
    R = RN.Renderer(W, H, scale=scale, total=total)
    tiles = []
    for t in times:
        img = RN.render_frame(R, t).convert('RGB')
        th = int(thumb_w * H / W)
        tiles.append((t, R.year_at(t), img.resize((thumb_w, th), Image.LANCZOS)))
    th = tiles[0][2].height
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * thumb_w, rows * th), (18, 18, 20))
    dr = ImageDraw.Draw(sheet)
    f = ImageFont.truetype(RN.HEI, 20, index=2)
    for i, (t, y, im) in enumerate(tiles):
        x, yy = (i % cols) * thumb_w, (i // cols) * th
        sheet.paste(im, (x, yy))
        dr.rectangle([x, yy, x + thumb_w - 1, yy + th - 1], outline=(70, 70, 76))
        dr.text((x + 10, yy + 8), f't={t:.0f}s  y={y:.0f}', font=f, fill=(255, 220, 120))
    sheet.save(out)
    print('wrote', out, sheet.size)


if __name__ == '__main__':
    ts = [float(a) for a in sys.argv[1].split(',')] if len(sys.argv) > 1 else [10, 40, 80, 120, 170, 220]
    o = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'out/sheet.png')
    main(ts, o)
