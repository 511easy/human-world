#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 PICK 里指定的文件下载配图,并生成 images/credits.json(作者/许可/文件页)。

只挑"能查到明确作者与许可"的照片 —— 配图不是装饰,是可溯源的证据。

用法:
    source ../.venv/bin/activate
    python lib/fetch_images.py            # 下载缺的
    python lib/fetch_images.py --force    # 全部重下
"""
import json
import pathlib
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMGS = ROOT / "images"
API = "https://commons.wikimedia.org/w/api.php"
UA = "my-history/1.0 (personal study; local-only)"
CTX = ssl._create_unverified_context()

WIDTH = 1280          # Commons 只认它自己列出的档位(640/800/960/1280/1920),1280 是安全的一档

PICK = {
    # 东亚
    "great-wall":      "File:67016-The-Great-Wall, Mutianyu.jpg",
    "forbidden-city":  "File:2015-03-15 Hall of Supreme Harmony (Forbidden City).jpg",
    "fuji":            "File:Kawaguchiko, Part II - Kawaguchiko6805.jpg",
    "kinkakuji":       "File:Golden Pavilion, Kinkaku-ji, Kyoto, 20240820 1522 5125.jpg",
    "potala":          "File:Potala Palace and reflection in Lhasa, Tibet.jpg",
    # 东南亚与南亚
    "angkor":          "File:Angkor Wat at sunrise 3.jpg",
    "borobudur":       "File:Borobudur-Temple-Park Indonesia Stupas-of-Borobudur-02.jpg",
    "halong":          "File:Ha Long Bay - Halong1419.jpg",
    "taj":             "File:Front view of Taj Mahal, Agra.jpg",
    "bagan":           "File:Bagan Sunrise 5.jpg",
    # 西亚与中亚
    "giza":            "File:Giza Great Pyramid of Khufu (9793885004).jpg",
    "petra":           "File:Al-Khazneh (The Treasury) 2, Petra, Jordan.jpg",
    "jerusalem":       "File:Dome of the Rock, South Facade (2008) 06.jpg",
    "hagia":           "File:Hagia Sophia, Istanbul (52102385263).jpg",
    "samarkand":       "File:Registan square, Samarkand, Uzbekistan.jpg",
    # 欧洲
    "colosseum":       "File:Colosseum-Rome-May-2009.jpg",
    "acropolis":       "File:Athens Acropolis Parthenon (27827579884).jpg",
    "sagrada":         "File:Barcelona - La Sagrada Família - View North - Passion façade.jpg",
    "alhambra":        "File:Patio de los Arrayanes Alhambra 02 2014.jpg",
    "louvre":          "File:Louvre, Paris - Sept 2023.jpg",
    "venice":          "File:(Venice) - Riva del Vin, 1097-98b.jpg",
    # 非洲
    "lalibela":        "File:Bete Giyorgis-Lalibela (2).jpg",
    "zimbabwe":        "File:Conical Tower - Great Enclosure III (33736918448).jpg",
    "kilimanjaro":     "File:Amboseli National Park and Mt. Kilimanjaro.jpg",
    # 美洲
    "machu":           "File:Machu Picchu, Overlook 1.jpg",
    "chichen":         "File:Chichen Itza 3.jpg",
    "liberty":         "File:Liberty Island photo Don Ramey Logan.jpg",
    "grand-canyon":    "File:Mather Point at Grand Canyon.jpg",
    "redeemer":        "File:Christ the Redeemer - Cristo Redentor - Rio.jpg",
    "tikal":           "File:Tikal Temple I, Funerary Pyramid of Hasaw Chan K'awil (10515371473).jpg",
    # 大洋洲
    "opera":           "File:Sydney (AU), Opera House -- 2019 -- 2130.jpg",
    "reef":            "File:Aerial View of Great Barrier Reef, Queensland (Ank Kumar) 01.jpg",
    "uluru":           "File:Petermann Ranges (AU), Uluru-Kata Tjuta National Park, Uluru -- 2019 -- 3688.jpg",
    "moai":            "File:Ahu Tongariki, Rapa Nui, Easter Island.jpg",
}


def get(url, tries=4, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 503, 502) and i < tries - 1:
                time.sleep(10 * (i + 1))
                continue
            raise
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(5)
    raise RuntimeError("unreachable")


def info(title):
    q = {"action": "query", "titles": title, "prop": "imageinfo",
         "iiprop": "url|size|extmetadata", "iiurlwidth": WIDTH, "format": "json"}
    d = json.loads(get(API + "?" + urllib.parse.urlencode(q)))
    pages = d["query"]["pages"]
    p = next(iter(pages.values()))
    if "imageinfo" not in p:
        raise LookupError(f"文件不存在: {title}")
    ii = p["imageinfo"][0]
    em = ii.get("extmetadata", {})

    def f(k):
        v = em.get(k, {}).get("value", "")
        import re
        return re.sub(r"<[^>]+>", "", v).strip()

    return {
        "file": p["title"],
        "page": ii.get("descriptionurl", ""),
        "thumb": ii.get("thumburl") or ii["url"],
        "w": ii["width"], "h": ii["height"],
        "lic": f("LicenseShortName"),
        "licurl": f("LicenseUrl"),
        "artist": f("Artist") or "（未署名）",
        "credit": f("Credit")[:200],
        "date": f("DateTimeOriginal")[:40],
    }


def one(item, force=False):
    key, title = item
    out = IMGS / f"{key}.jpg"
    meta_p = IMGS / "credits.json"
    if out.exists() and not force:
        return key, None, f"skip {out.stat().st_size // 1024} KB"
    try:
        m = info(title)
        raw = get(m["thumb"])
        im = Image.open(BytesIO(raw))
        im = im.convert("RGB")
        # 长边上限 1400(源图已是 1280 档,通常不触发);q82 在 1:1 观看下看不出损失
        im.thumbnail((1400, 1400), Image.LANCZOS)
        im.save(out, "JPEG", quality=82, optimize=True, progressive=True)
        m.update({"key": key, "local": out.name,
                  "px": f"{im.width}x{im.height}",
                  "kb": out.stat().st_size // 1024})
        return key, m, f"{m['px']} {m['kb']} KB  {m['lic']}"
    except Exception as e:  # noqa: BLE001
        return key, None, f"FAIL {type(e).__name__}: {e}"


def main():
    force = "--force" in sys.argv
    IMGS.mkdir(parents=True, exist_ok=True)
    cred_path = IMGS / "credits.json"
    cred = json.loads(cred_path.read_text()) if cred_path.exists() else {}
    fails = []
    with ThreadPoolExecutor(max_workers=3) as ex:
        for key, m, msg in ex.map(lambda kv: one(kv, force), PICK.items()):
            print(f"{key:15s} {msg}", flush=True)
            if m:
                cred[key] = m
            elif msg.startswith("FAIL"):
                fails.append(key)
    cred_path.write_text(json.dumps(cred, ensure_ascii=False, indent=1))
    total = sum(p.stat().st_size for p in IMGS.glob("*.jpg"))
    print(f"\n{len(list(IMGS.glob('*.jpg')))} 张,合计 {total / 1e6:.1f} MB")
    if fails:
        print("失败:", " ".join(fails))
        sys.exit(1)


if __name__ == "__main__":
    main()
