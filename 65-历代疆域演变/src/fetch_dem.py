"""下载 Terrarium 高程瓦片，拼成覆盖整个画面的 DEM。

为什么需要重下：旧的 elev7.npy 只覆盖东经 64.7–154.7、北纬 -2.8–60.2，而画面实际
跨 27.7–181°E / -5.2–65.3°N。**26% 的画面落在 DEM 之外**，采样被 clamp 到边缘像素，
于是角落出现整片对角条纹 —— 那不是"模糊"，是数据缺失后拉伸出来的。

现在按画面真实包围盒（外扩一圈）下 z8：1 px ≈ 0.61 km（赤道），比 z7 密 4 倍。

Terrarium 编码：h = (R*256 + G + B/256) - 32768，单位米。
存 int16（精度 1 m，范围 ±32767 m），体积只有 float32 的一半。

瓦片先落盘缓存（data/raw/tiles/），失败可重跑续传 —— S3 并发高了会限流，
所以并发数保守取 40，失败退避重试。

用法：
    python src/fetch_dem.py                 # 画面 bbox + 3° 余量
    python src/fetch_dem.py --zoom 9
    python src/fetch_dem.py --force         # 丢掉缓存重下
"""
import concurrent.futures as cf
import io
import json
import math
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(HERE, 'data/raw')
URL = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'

# 画面真实范围（由 proj.MAIN_BBOX + safe_rect 反算），外面再留 MAR 度余量：
# Albers 的平行圈是弧，包围盒必须比"四个角"算出来的更宽一点。
FRAME_LON = (27.7, 181.0)
FRAME_LAT = (-5.3, 65.4)
MAR = 3.0
PAR = 40          # 并发数：实测 96 会被 S3 限流（UNEXPECTED_EOF），40 稳定


def _ctx():
    """某些系统的 CA 证书链缺 Basic Constraints critical 标记，Python 会拒收。

    curl 能连通而 urllib 报 CERTIFICATE_VERIFY_FAILED 就是这个原因。只放宽这一条
    严格性检查，证书链本身仍然验证。
    """
    c = ssl.create_default_context()
    try:
        c.verify_flags &= ~ssl.VERIFY_X509_STRICT
    except AttributeError:
        pass
    return c


CTX = _ctx()


def lon2x(lon, z):
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat2y(lat, z):
    lat = max(min(lat, 85.05112878), -85.05112878)
    return (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * (2 ** z)


def decode(buf):
    a = np.asarray(Image.open(io.BytesIO(buf)).convert('RGB'), np.float32)
    return (a[..., 0] * 256.0 + a[..., 1] + a[..., 2] / 256.0 - 32768.0).astype(np.int16)


def is_tile(p):
    """瓦片是否可用。

    不能只看文件大小：纯海洋瓦片 PNG 压完只有 965 字节，用 `> 1000` 判断会把它们
    全判成失败 —— 第一次跑就栽在这上面，8436 块里卡住 1 块，重试 6 次都"失败"。
    正确做法是解码看尺寸。解码失败才算坏。
    """
    try:
        if not os.path.exists(p) or os.path.getsize(p) < 100:
            return False
        with Image.open(p) as im:
            return im.size == (256, 256)
    except Exception:
        return False


def tile_path(cache, z, x, y):
    return os.path.join(cache, str(z), str(x), f'{y}.png')


def fetch_one(args):
    cache, z, x, y = args
    p = tile_path(cache, z, x, y)
    if is_tile(p):
        return None
    u = URL.format(z=z, x=x, y=y)
    last = None
    for attempt in range(6):
        try:
            with urllib.request.urlopen(u, timeout=60, context=CTX) as r:
                b = r.read()
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + f'.{os.getpid()}.tmp'
            with open(tmp, 'wb') as fh:
                fh.write(b)
            os.replace(tmp, p)
            if not is_tile(p):
                os.remove(p)
                raise IOError(f'tile {x}/{y} did not decode')
            return None
        except Exception as e:
            last = f'{x}/{y}: {type(e).__name__} {e}'
            time.sleep(1.2 * (attempt + 1) + 0.3 * (attempt ** 2))
    return last


def main():
    z = 8
    force = '--force' in sys.argv
    if '--zoom' in sys.argv:
        z = int(sys.argv[sys.argv.index('--zoom') + 1])

    lon0, lon1 = FRAME_LON[0] - MAR, FRAME_LON[1] + MAR
    lat0, lat1 = FRAME_LAT[0] - MAR, FRAME_LAT[1] + MAR

    tx0, tx1 = int(lon2x(lon0, z)), int(lon2x(lon1, z))
    ty0, ty1 = int(lat2y(lat1, z)), int(lat2y(lat0, z))
    NT = 2 ** z

    # 经度跨 180° 时分两段：东段 [tx0, NT-1]，西段 [0, tx1-NT]。
    # 画面东端在 181°E，绕过去只有 1° 宽，但少了这一条就是一条竖着的缝。
    segs = [(tx0, min(tx1, NT - 1))]
    if tx1 >= NT:
        segs.append((0, tx1 - NT))

    ny = ty1 - ty0 + 1
    nx = sum(b - a + 1 for a, b in segs)
    print(f'z{z}: {nx} x {ny} = {nx*ny} tiles, '
          f'lon {lon0:.1f}..{lon1:.1f} lat {lat0:.1f}..{lat1:.1f}', flush=True)

    npy_path = os.path.join(RAW, f'dem_wm_z{z}.npy')
    meta_path = os.path.join(RAW, f'dem_wm_z{z}.json')
    if os.path.exists(npy_path) and os.path.exists(meta_path) and not force:
        print('exists; --force to redo')
        return

    cache = os.path.join(RAW, 'tiles')
    if force:
        import shutil
        shutil.rmtree(cache, ignore_errors=True)

    jobs = []
    for a, b in segs:
        for x in range(a, b + 1):
            for y in range(ty0, ty1 + 1):
                jobs.append((cache, z, x, y))
    todo = [j for j in jobs if not is_tile(tile_path(*j))]
    print(f'cached {len(jobs)-len(todo)}/{len(jobs)}, fetching {len(todo)}', flush=True)

    t0 = time.time()
    errs = []
    if todo:
        done = [0]

        def wrapped(j):
            r = fetch_one(j)
            done[0] += 1
            if done[0] % 400 == 0:
                el = time.time() - t0
                rate = done[0] / el
                print(f'  {done[0]}/{len(todo)}  {rate:5.1f}/s  '
                      f'eta {(len(todo)-done[0])/max(rate,1e-6):4.0f}s', flush=True)
            return r

        with cf.ThreadPoolExecutor(PAR) as ex:
            for e in ex.map(wrapped, todo):
                if e:
                    errs.append(e)

    missing = [j for j in jobs if not is_tile(tile_path(*j))]
    if missing:
        print(f'!! {len(missing)} tiles still missing, e.g. {errs[:3]}')
        print('   re-run the same command to resume (cache is kept)')
        raise SystemExit(1)

    # 拼接。列顺序必须与 segs 一致，否则会在地图中间换一截经度
    out = np.zeros((ny * 256, nx * 256), np.int16)
    col = 0
    for a, b in segs:
        for x in range(a, b + 1):
            for y in range(ty0, ty1 + 1):
                a2 = decode(open(tile_path(cache, z, x, y), 'rb').read())
                out[(y - ty0) * 256:(y - ty0 + 1) * 256,
                    col * 256:(col + 1) * 256] = a2
            col += 1

    os.makedirs(RAW, exist_ok=True)
    np.save(npy_path, out)
    seg_meta = []
    c0 = 0
    for a, b in segs:
        seg_meta.append({'x0': a, 'x1': b, 'col0': c0})
        c0 += b - a + 1
    with open(meta_path, 'w') as fh:
        json.dump({'z': z, 'y0': ty0, 'rows': ny, 'cols': nx, 'segs': seg_meta,
                   'lon0': lon0, 'lon1': lon1, 'lat0': lat0, 'lat1': lat1}, fh, indent=1)
    print(f'wrote {npy_path} {out.shape} {out.nbytes/1e6:.0f} MB in {time.time()-t0:.0f}s')
    print(f'      elevation {int(out.min())}..{int(out.max())} m')


if __name__ == '__main__':
    main()
