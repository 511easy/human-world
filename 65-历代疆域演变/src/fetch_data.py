"""拉取 jiangshan-map 的疆域快照并导出为标准 GeoJSON。

为什么要有这一步：快照共 63 MB / 228 份，放进 git 太重；它们是从上游仓库
可完全重建的派生物，所以 .gitignore 里排除，需要时跑这个脚本。

用的是 jsdelivr 的 CDN 而非 github raw —— 实测 raw 在这台机器上会卡住，
jsdelivr 稳定。三个 js 文件必须在同一个 vm 上下文里跑（后一个依赖前一个
定义的 window 全局），顺序不能改。

注意：不带 --with-prefectures。郡/州/府层源自 CHGIS V6，许可只允许学术
非商业使用、禁止再分发，导出了也不能提交。

用法：
    python src/fetch_data.py            # 已有就跳过
    python src/fetch_data.py --force    # 强制重下
    python src/fetch_data.py --prefectures   # 加郡州府层（仅限本机学术用途）
"""
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, 'data')
SNAP = os.path.join(DATA, 'snapshots')
BASE = 'https://cdn.jsdelivr.net/gh/DeanChensj/jiangshan-map@main'

# 上游脚本读这四个文件，顺序有意义
JS = ['map_data.js', 'china_geo_data.js', 'atlas_snapshots.js', 'i18n_dict.js']


def get(url, path):
    print(f'  {url}')
    req = urllib.request.Request(url, headers={'User-Agent': 'curl/8'})
    with urllib.request.urlopen(req, timeout=180) as r, open(path, 'wb') as fh:
        fh.write(r.read())


def main():
    force = '--force' in sys.argv
    with_pref = '--prefectures' in sys.argv

    if os.path.exists(os.path.join(DATA, 'jiangshan_index.json')) and \
            len(os.listdir(SNAP)) > 200 and not force:
        print('data/ already populated; use --force to re-download')
        return

    os.makedirs(SNAP, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, 'js'))
        os.makedirs(os.path.join(td, 'scripts'))
        print('downloading upstream js...')
        for f in JS:
            get(f'{BASE}/js/{f}', os.path.join(td, 'js', f))
        get(f'{BASE}/scripts/export_geojson.js', os.path.join(td, 'scripts/export_geojson.js'))

        # 导出脚本按 __dirname/.. 找 js/，所以必须保持这个目录结构
        out = os.path.join(td, 'geojson')
        cmd = ['node', os.path.join(td, 'scripts/export_geojson.js'), out]
        if with_pref:
            cmd.append('--with-prefectures')
        print('exporting geojson...')
        subprocess.run(cmd, check=True)

        # 搬到 data/
        import shutil
        for name in os.listdir(os.path.join(out, 'snapshots')):
            shutil.copy2(os.path.join(out, 'snapshots', name), os.path.join(SNAP, name))
        for name in ('index.json', 'neighbors.geojson', 'corridors.geojson',
                     'settlements.geojson', 'milestones.geojson'):
            src = os.path.join(out, name)
            if os.path.exists(src):
                dst = os.path.join(DATA, 'jiangshan_index.json' if name == 'index.json' else name)
                shutil.copy2(src, dst)

    n = len(os.listdir(SNAP))
    print(f'done: {n} snapshots in data/snapshots/')
    if with_pref:
        print('WARNING: prefecture layer included — CHGIS terms forbid redistribution.')


if __name__ == '__main__':
    main()
