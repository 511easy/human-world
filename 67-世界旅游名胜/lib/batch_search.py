#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量搜图:多线程打 Commons API,结果落到 images/candidates.json。

用法:
    source .venv/bin/activate
    python lib/batch_search.py            # 全量
    python lib/batch_search.py 长城 富士山 # 指定
"""
import json
import pathlib
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://commons.wikimedia.org/w/api.php"
UA = "my-history/1.0 (personal study; local use)"
OUT = ROOT / "images" / "candidates.json"

# 本机出网走代理,证书链不完整;只是查图片元数据,不做敏感传输。
CTX = ssl._create_unverified_context()

QUERIES = {
    "great-wall": "Mutianyu Great Wall",
    "forbidden-city": "Forbidden City Hall of Supreme Harmony",
    "fuji": "Mount Fuji Kawaguchiko reflection",
    "kinkakuji": "Kinkaku-ji Golden Pavilion Kyoto",
    "angkor": "Angkor Wat reflection pond sunrise",
    "borobudur": "Borobudur stupas sunrise",
    "taj": "Taj Mahal front view",
    "halong": "Ha Long Bay limestone karst",
    "giza": "Great Pyramid of Giza Khufu",
    "petra": "Al Khazneh Petra Treasury",
    "jerusalem": "Dome of the Rock Jerusalem old city",
    "hagia": "Hagia Sophia exterior Istanbul",
    "samarkand": "Registan square Samarkand panorama",
    "colosseum": "Colosseum Rome exterior",
    "acropolis": "Parthenon Acropolis Athens",
    "sagrada": "Sagrada Familia Nativity facade",
    "alhambra": "Court of the Myrtles Alhambra",
    "louvre": "Louvre pyramid Paris",
    "venice": "Venice Grand Canal Rialto",
    "lalibela": "Bete Giyorgis Lalibela church",
    "zimbabwe": "Great Zimbabwe Great Enclosure",
    "kilimanjaro": "Kilimanjaro from Amboseli",
    "machu": "Machu Picchu classic view",
    "chichen": "Chichen Itza El Castillo pyramid",
    "liberty": "Statue of Liberty New York",
    "grand-canyon": "Grand Canyon Mather Point",
    "redeemer": "Cristo Redentor Rio de Janeiro",
    "opera": "Sydney Opera House",
    "reef": "Great Barrier Reef",
    "moai": "Ahu Tongariki Easter Island",
}


def api(params):
    url = API + "?" + urllib.parse.urlencode(dict(params, format="json"))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(6):
        try:
            with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503, 502) or i == 5:
                raise
            time.sleep(8 * (i + 1))     # 429 要退让,不能硬撞
        except Exception:               # noqa: BLE001
            if i == 5:
                raise
            time.sleep(3)
    raise RuntimeError("unreachable")


def clean(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def one(item, limit=8, min_w=1400):
    key, q = item
    try:
        d = api({
            "action": "query", "generator": "search",
            "gsrsearch": f"{q} filetype:bitmap", "gsrnamespace": 6,
            "gsrlimit": limit * 4, "prop": "imageinfo",
            "iiprop": "url|size|extmetadata", "iiurlwidth": 1280,
        })
    except Exception as e:  # noqa: BLE001
        return key, {"query": q, "error": str(e), "cands": []}

    cands = []
    for p in d.get("query", {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        w, h = ii.get("width", 0), ii.get("height", 0)
        if w < min_w or not h:
            continue
        ar = w / h
        if not 0.75 <= ar <= 2.4:
            continue
        em = ii.get("extmetadata", {})
        cands.append({
            "title": p["title"], "w": w, "h": h,
            "lic": clean(em.get("LicenseShortName", {}).get("value", "?")),
            "artist": clean(em.get("Artist", {}).get("value", ""))[:90],
            "page": ii.get("descriptionurl", ""),
        })
    cands.sort(key=lambda c: -min(c["w"], 3000))
    return key, {"query": q, "error": None, "cands": cands[:limit]}


def main():
    keys = sys.argv[1:] or list(QUERIES)
    items = [(k, QUERIES[k]) for k in keys]
    res = {}
    with ThreadPoolExecutor(max_workers=2) as ex:   # Commons 限流很紧,并发别高
        for k, v in ex.map(one, items):
            res[k] = v
            n = len(v["cands"])
            print(f"{k:16s} {n:2d} 候选  {v['error'] or ''}", flush=True)
    old = {}
    if OUT.exists():
        old = json.loads(OUT.read_text())
    old.update(res)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1))
    print(f"\n写入 {OUT}")


if __name__ == "__main__":
    main()
