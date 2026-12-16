"""下载 historical-basemaps 的世界疆域快照，并抽出"这张卡要点亮谁"的多边形。

两个问题必须分开：

1. **底图**（陆地轮廓，永远不动）来自 `.geo/ne_110m_land.geojson` —— 那是
   现代海岸线，稳定、干净、不指向任何朝代。
2. **点亮区域**来自 historical-basemaps 的**当年快照** —— 它是"这一年谁占了这块地"。

为什么不用它画底图：它每个年份的陆地形状都不一样（海岸线精度随年份变），
拿它当底图会让"同一台相机"变成空话。

⚠️ **许可是 GPL-3.0，且上游自己说 "work in progress: verify the maps by
comparison to other sources before using in academic work"**。所以：

* `data/raw/` 全部在 .gitignore 里，**不进仓库**，靠这个脚本重建；
* 渲染时点亮区域一律配一行小字 `边界为示意`；
* 它只用来回答"点亮在哪一块"，不用来回答"边界在哪一条线"。

用法：
    python src/fetch_maps.py            # 已有就跳过
    python src/fetch_maps.py --force    # 强制重下
"""
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(HERE, 'data/raw')
BASE = 'https://cdn.jsdelivr.net/gh/aourednik/historical-basemaps@master/geojson'

# cards.py 里每个政权都要在这一年"存在"，这里就是那些年份
YEARS = [-3000, -2000, -1500, -1000, -700, -500, -400, -300, -200, -100,
         100, 200, 300, 400, 500, 600, 700, 800, 900, 1000,
         1100, 1200, 1279, 1300, 1400, 1500, 1600, 1650, 1700, 1800, 1900]


def fname(y):
    return f'world_bc{-y}.geojson' if y < 0 else f'world_{y}.geojson'


def get(url, path):
    req = urllib.request.Request(url, headers={'User-Agent': 'curl/8'})
    with urllib.request.urlopen(req, timeout=180) as r, open(path, 'wb') as fh:
        fh.write(r.read())


def main():
    force = '--force' in sys.argv
    os.makedirs(RAW, exist_ok=True)
    n_new = 0
    for y in YEARS:
        p = os.path.join(RAW, fname(y))
        if os.path.exists(p) and os.path.getsize(p) > 10240 and not force:
            continue
        print(f'  {fname(y)}')
        get(f'{BASE}/{fname(y)}', p)
        n_new += 1

    missing = [y for y in YEARS if not os.path.exists(os.path.join(RAW, fname(y)))]
    print(f'done: {n_new} downloaded, {len(YEARS) - len(missing)}/{len(YEARS)} present')
    if missing:
        print(f'MISSING: {missing}')
        sys.exit(1)

    # 顺手把"每年有哪些政权名"存成一份索引，免得每次渲染都去解析 1 MB 的 geojson
    idx = {}
    for y in YEARS:
        with open(os.path.join(RAW, fname(y)), encoding='utf-8') as fh:
            d = json.load(fh)
        idx[str(y)] = sorted({str(f['properties'].get('NAME')) for f in d['features']})
    out = os.path.join(HERE, 'data/name_index.json')
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(idx, fh, ensure_ascii=False, indent=1)
    print(f'wrote {out}')


if __name__ == '__main__':
    main()
