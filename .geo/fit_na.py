"""Recover the drawing's projection by fitting North America to real geometry.

The western panel is an orthographic-style view. We match the drawing's own
North America blob (x < 300 in the source) against a rendered Natural Earth
North America, searching centre lon/lat, radius, rotation, offset. The fit is
done on a 4x downscaled grid for speed, then verified at full resolution.
"""
import json
import numpy as np
import cv2
from PIL import Image, ImageDraw

SRC = 'media/West and East_ A Civilizational Atlas.png'
LAND = '.geo/ne_110m_land.geojson'
SCALE = 4

img = cv2.imread(SRC)
H, W = img.shape[:2]

# ------------------------------------------------------- drawing's land mask
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
hh, ss, vv = (hsv[..., i].astype(int) for i in range(3))
water = (hh > 92) & (hh < 148) & (ss > 55) & (vv > 18)
land = (~water)
land[:, 300:] = False                 # keep only North America's longitude range
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
land = cv2.morphologyEx(land.astype(np.uint8), cv2.MORPH_CLOSE, ker).astype(bool)
num, comp, stats, cent = cv2.connectedComponentsWithStats(land.astype(np.uint8), 8)
north_id = max(range(1, num), key=lambda i: stats[i, 4])
target = (comp == north_id)
print('North America blob', stats[north_id].tolist())
cv2.imwrite('/tmp/fit_target_na.png', target.astype(np.uint8) * 255)

# ------------------------------------------------------- Natural Earth mask
MW, MH = 4096, 2048
mimg = Image.new('L', (MW, MH), 0)
md = ImageDraw.Draw(mimg)
with open(LAND) as fh:
    gj = json.load(fh)
for feat in gj['features']:
    g = feat['geometry']
    polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
    for poly in polys:
        r = np.array(poly[0], dtype=float)
        md.polygon(list(zip((r[:, 0] + 180.0) / 360.0 * MW,
                            (90.0 - r[:, 1]) / 180.0 * MH)), fill=255)
LL = np.asarray(mimg) > 127

# ------------------------------------------------------- downscaled grid
h4, w4 = H // SCALE, W // SCALE
ys4, xs4 = np.mgrid[0:h4, 0:w4]
tgt4 = np.asarray(
    Image.fromarray(target.astype(np.uint8) * 255).resize((w4, h4), Image.BILINEAR)) > 100
xs4 = xs4.astype(np.float32) * SCALE
ys4 = ys4.astype(np.float32) * SCALE


def render(lon0, lat0, R, theta, cx, cy, xs, ys):
    dx, dy = xs - cx, ys - cy
    ct, st = np.cos(theta), np.sin(theta)
    x = dx * ct + dy * st
    y = -dx * st + dy * ct
    rho = np.hypot(x, y)
    inside = rho <= R
    safe = np.where(inside, rho, R)
    c = np.arcsin(np.clip(safe / R, 0.0, 1.0))
    sinc, cosc = np.sin(c), np.cos(c)
    la0, lo0 = np.radians(lat0), np.radians(lon0)
    lat = np.arcsin(np.clip(cosc * np.sin(la0) + y * sinc * np.cos(la0) / safe, -1, 1))
    lon = lo0 + np.arctan2(x * sinc, safe * np.cos(la0) * cosc - y * sinc * np.sin(la0))
    sx = np.clip(((np.degrees(lon) + 180.0) / 360.0 * MW).astype(np.int32), 0, MW - 1)
    sy = np.clip(((90.0 - np.degrees(lat)) / 180.0 * MH).astype(np.int32), 0, MH - 1)
    out = np.zeros(xs.shape, bool)
    out[inside] = LL[sy[inside], sx[inside]]
    return out


def iou(params, xs=xs4, ys=ys4, tgt=tgt4):
    m = render(*params, xs, ys)
    return np.logical_and(m, tgt).sum() / max(np.logical_or(m, tgt).sum(), 1)


# ------------------------------------------------------- coarse + refine
best = (-1.0, [-80.0, 30.0, 300.0, 0.0, 170.0, 300.0])
for lon0 in range(-110, -59, 10):
    for lat0 in range(0, 51, 10):
        for R in (220, 280, 340, 400):
            for th in (-0.1, 0.0, 0.1):
                p = [float(lon0), float(lat0), float(R), th, 170.0, 320.0]
                s = iou(p)
                if s > best[0]:
                    best = (s, p)
print('coarse iou', round(best[0], 3), [round(v, 2) for v in best[1]], flush=True)

s0, p = best[0], list(best[1])
steps = [6.0, 5.0, 20.0, 0.06, 16.0, 16.0]
while steps[0] >= 0.2:
    moved = True
    while moved:
        moved = False
        for i in range(6):
            for sign in (1, -1):
                cand = list(p)
                cand[i] += sign * steps[i]
                s = iou(cand)
                if s > s0 + 1e-4:
                    s0, p, moved = s, cand, True
    steps = [d / 2 for d in steps]
    print(f'  iou={s0:.4f} lon0={p[0]:.2f} lat0={p[1]:.2f} R={p[2]:.1f} '
          f'theta={p[3]:.4f} c=({p[4]:.1f},{p[5]:.1f})', flush=True)

cam = dict(iou=float(s0), lon0=p[0], lat0=p[1], R=p[2], theta=p[3], cx=p[4], cy=p[5])
with open('.geo/camera.json', 'w') as fh:
    json.dump(cam, fh, indent=2)
print('CAMERA', cam)


def project(lon, lat):
    """lon/lat -> pixel in the source image, plus visibility."""
    la0, lo0 = np.radians(cam['lat0']), np.radians(cam['lon0'])
    lam, phi = np.radians(lon) - lo0, np.radians(lat)
    cosc = np.sin(la0) * np.sin(phi) + np.cos(la0) * np.cos(phi) * np.cos(lam)
    x = cam['R'] * np.cos(phi) * np.sin(lam)
    y = -cam['R'] * (np.cos(la0) * np.sin(phi) - np.sin(la0) * np.cos(phi) * np.cos(lam))
    ct, st = np.cos(cam['theta']), np.sin(cam['theta'])
    return (cam['cx'] + x * ct - y * st, cam['cy'] + x * st + y * ct, float(cosc))


print('\nprojected reference points:')
for name, lo, la in [('Anchorage', -149.9, 61.2), ('Vancouver', -123.1, 49.3),
                     ('Seattle', -122.3, 47.6), ('San Francisco', -122.4, 37.8),
                     ('Los Angeles', -118.2, 34.1), ('Denver', -105.0, 39.7),
                     ('Chicago', -87.6, 41.9), ('New York', -74.0, 40.7),
                     ('Miami', -80.2, 25.8), ('Washington DC', -77.0, 38.9),
                     ('Mexico City', -99.1, 19.4), ('Havana', -82.4, 23.1),
                     ('Panama', -79.5, 9.0), ('Great Lakes', -84.0, 45.0),
                     ('Hudson Bay', -85.0, 60.0)]:
    x, y, c = project(lo, la)
    on = land[int(max(0, min(H - 1, y))), int(max(0, min(W - 1, x)))]
    print(f'  {name:13s} ({lo:7.1f},{la:5.1f}) -> ({x:7.1f},{y:7.1f}) '
          f'visible={c > 0.05} land={bool(on)}')

m = render(cam['lon0'], cam['lat0'], cam['R'], cam['theta'], cam['cx'], cam['cy'],
           ys4, xs4)
vis = np.zeros((H, W, 3), np.uint8)
big = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((W, H), Image.NEAREST)) > 100
over = img.copy()
over[big] = (0.45 * over[big] + 0.55 * np.array([0, 0, 255])).astype(np.uint8)
cv2.imwrite('/tmp/fit_overlay.png', over)
