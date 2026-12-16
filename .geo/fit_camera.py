"""Recover the camera of the source illustration's globe.

The drawing is an oblique satellite view of the western hemisphere. To letter
labels onto the correct continents we need its projection: centre longitude and
latitude, globe radius, in-plane rotation and pixel offset. We search for the
camera whose inverse-mapped orthographic render of Natural Earth land best
matches the drawing's own land pixels (max IoU over the visible disk).
"""
import json
import numpy as np
import cv2
from PIL import Image, ImageDraw

SRC = 'media/West and East_ A Civilizational Atlas.png'
LAND = '.geo/ne_110m_land.geojson'

img = cv2.imread(SRC)
H, W = img.shape[:2]

# ------------------------------------------------------------- target mask
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
hh, ss, vv = (hsv[..., i].astype(int) for i in range(3))
ocean = (hh > 92) & (hh < 145) & (ss > 60) & (vv > 20)
target = ~ocean
target[:, 900:] = False
target[:, :55] = False
target[245:350, 115:300] = False      # "The West" lockup
target[550:670, 310:460] = False      # the misplaced "Americas"
cv2.imwrite('/tmp/fit_target.png', target.astype(np.uint8) * 255)

# ----------------------------------------------------- land mask in lon/lat
MW, MH = 2048, 1024
mask = Image.new('L', (MW, MH), 0)
md = ImageDraw.Draw(mask)
with open(LAND) as fh:
    gj = json.load(fh)
for feat in gj['features']:
    g = feat['geometry']
    polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
    for poly in polys:
        r = np.array(poly[0], dtype=float)
        px = (r[:, 0] + 180.0) / 360.0 * MW
        py = (90.0 - r[:, 1]) / 180.0 * MH
        md.polygon(list(zip(px, py)), fill=255)
LAND_LL = np.asarray(mask) > 127
print('land mask ready', flush=True)

yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)


def render(lon0, lat0, R, theta, cx, cy):
    dx = xx - cx
    dy = yy - cy
    ct, st = np.cos(theta), np.sin(theta)
    x = dx * ct + dy * st          # undo rotation
    y = -dx * st + dy * ct
    rho = np.hypot(x, y)
    inside = rho <= R
    out = np.zeros((H, W), bool)
    safe = np.where(inside, rho, 1.0)
    c = np.arcsin(np.clip(safe / R, 0, 1))
    sinc, cosc = np.sin(c), np.cos(c)
    la0, lo0 = np.radians(lat0), np.radians(lon0)
    lat = np.arcsin(np.clip(cosc * np.sin(la0) + y * sinc * np.cos(la0) / safe, -1, 1))
    lon = lo0 + np.arctan2(x * sinc, safe * np.cos(la0) * cosc - y * sinc * np.sin(la0))
    sx = np.clip(((np.degrees(lon) + 180.0) / 360.0 * MW).astype(np.int32), 0, MW - 1)
    sy = np.clip(((90.0 - np.degrees(lat)) / 180.0 * MH).astype(np.int32), 0, MH - 1)
    out[inside] = LAND_LL[sy[inside], sx[inside]]
    return out


def score(lon0, lat0, R, theta, cx, cy):
    m = render(lon0, lat0, R, theta, cx, cy)
    inter = np.logical_and(m, target).sum()
    uni = np.logical_or(m, target).sum()
    return inter / max(uni, 1)


params = (float,)
best = (-1.0, -60.0, 10.0, 420.0, 0.0, 330.0, 470.0)
for lon0 in range(-90, -19, 15):
    for lat0 in range(-30, 41, 15):
        for R in (330, 400, 470, 540):
            s = score(lon0, lat0, R, 0.0, 330.0, 470.0)
            if s > best[0]:
                best = (s, float(lon0), float(lat0), float(R), 0.0, 330.0, 470.0)
print('coarse', best, flush=True)

s0, lon0, lat0, R, th, cx, cy = best
STEPS = [2.0, 14.0, 0.03, 12.0, 12.0]
while STEPS[0] >= 0.25:
    for i in range(5):
        for sign in (1, -1):
            cand = [lon0, lat0, R, th, cx, cy]
            cand[i] += sign * STEPS[i]
            s = score(*cand)
            if s > s0 + 2e-4:
                s0 = s
                lon0, lat0, R, th, cx, cy = cand
    STEPS = [d / 2 for d in STEPS]
    print(f'  iou={s0:.4f} lon0={lon0:.2f} lat0={lat0:.2f} R={R:.1f} '
          f'theta={th:.4f} c=({cx:.1f},{cy:.1f}) step={STEPS[0]:.3f}', flush=True)

cam = dict(iou=float(s0), lon0=lon0, lat0=lat0, R=R, theta=th, cx=cx, cy=cy)
with open('.geo/camera.json', 'w') as fh:
    json.dump(cam, fh, indent=2)
print('CAMERA', cam)

cv2.imwrite('/tmp/fit_render.png', render(lon0, lat0, R, th, cx, cy).astype(np.uint8) * 255)
