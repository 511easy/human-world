#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在 Wikimedia Commons 上搜图,只负责"列出候选",不做下载。

用法:
    source .venv/bin/activate
    python lib/search.py 长城 富士山          # 逐条打印候选
    python lib/search.py --all               # 按 sites.py 里的 SEARCH 全跑一遍

设计要点:不猜文件名,只拿到候选后人工挑 —— 文件名写错会 404,
猜对的名称也可能是错的照片(同名不同地),所以候选必须过眼。
"""
import json
import sys
import time
import urllib.parse
import urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = "my-history/1.0 (personal study; contact: local)"


def api(params):
    params = dict(params, format="json")
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if i == 3:
                raise
            time.sleep(2 + 2 * i)


def search(query, limit=6, min_w=1600):
    d = api({
        "action": "query",
        "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": 6,
        "gsrlimit": limit * 3,
        "prop": "imageinfo",
        "iiprop": "url|size|extmetadata",
        "iiurlwidth": 900,
    })
    pages = d.get("query", {}).get("pages", {})
    out = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        w, h = ii.get("width", 0), ii.get("height", 0)
        if w < min_w:
            continue
        ar = w / h if h else 0
        if not 0.6 <= ar <= 2.6:      # 太细长的不适合正文配图
            continue
        em = ii.get("extmetadata", {})
        out.append({
            "title": p["title"],
            "w": w, "h": h,
            "lic": em.get("LicenseShortName", {}).get("value", "?"),
            "artist": em.get("Artist", {}).get("value", ""),
            "thumb": ii.get("thumburl", ""),
            "page": ii.get("descriptionurl", ""),
        })
    return out[:limit]


def show(query, limit=6):
    print(f"\n#### {query}")
    for c in search(query, limit):
        import re
        artist = re.sub(r"<[^>]+>", "", c["artist"])[:60]
        print(f"  {c['w']:>6}x{c['h']:<6} {c['lic']:<18} {c['title']}")
        if artist:
            print(f"         ↳ {artist}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--all":
        sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
        from sites import SITES
        for s in SITES:
            show(s["q"])
    else:
        for q in sys.argv[1:]:
            show(q)
