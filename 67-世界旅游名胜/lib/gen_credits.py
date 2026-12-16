#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐 images/credits.json:对已下载的图,重新查一次元数据(不重下图)。

下载脚本被中断时 credits 可能不全,这个脚本只补账,不动图。

用法:
    source ../.venv/bin/activate
    python lib/gen_credits.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch_images import IMGS, PICK, info  # noqa: E402


def main():
    p = IMGS / "credits.json"
    cred = json.loads(p.read_text()) if p.exists() else {}

    # ① 先给所有已下载的图补 px / kb(不联网)
    from PIL import Image
    for key in list(cred):
        f = IMGS / f"{key}.jpg"
        if not f.exists():
            continue
        with Image.open(f) as im:
            cred[key]["px"] = f"{im.width}x{im.height}"
        cred[key]["kb"] = f.stat().st_size // 1024

    # ② 再给缺元数据的补作者与许可(联网,只在缺时)
    for key, title in PICK.items():
        f = IMGS / f"{key}.jpg"
        if not f.exists():
            print(f"{key:15s} 无图,跳过")
            continue
        if key in cred and cred[key].get("file"):
            continue
        try:
            m = info(title)
        except Exception as e:  # noqa: BLE001
            print(f"{key:15s} FAIL {e}")
            continue
        m.update({"key": key, "local": f.name, "kb": f.stat().st_size // 1024})
        with Image.open(f) as im:
            m["px"] = f"{im.width}x{im.height}"
        cred[key] = m
        print(f"{key:15s} {m['lic']:<14} {m['artist'][:40]}")
    p.write_text(json.dumps(cred, ensure_ascii=False, indent=1))
    print(f"\n{len(cred)} 条写入 {p}")


if __name__ == "__main__":
    main()
