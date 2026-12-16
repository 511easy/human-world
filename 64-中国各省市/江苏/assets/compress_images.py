#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 images/ 下的 PNG 压成 256 色调色板图。

这些图是大面积色块 + 文字,256 色几乎无损,体积能降 60%:
    50.0 MB → 19.4 MB

用法:
    source .venv/bin/activate
    python 64-中国各省市/江苏/assets/compress_images.py
"""
import pathlib

from PIL import Image

IMGS = pathlib.Path(__file__).resolve().parent.parent / "images"


def main():
    t0 = t1 = 0
    for p in sorted(IMGS.glob("*.png")):
        b0 = p.stat().st_size
        im = Image.open(p)
        if im.mode != "RGB":
            im = im.convert("RGB")
        im.quantize(colors=256, method=Image.MEDIANCUT,
                    dither=Image.NONE).save(p, optimize=True)
        b1 = p.stat().st_size
        t0 += b0
        t1 += b1
        print(f"{p.name:28s} {b0 / 1e6:5.2f} → {b1 / 1e6:5.2f} MB")
    print(f"合计 {t0 / 1e6:.1f} → {t1 / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
