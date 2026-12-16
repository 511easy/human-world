"""Rebuild the "West and East: A Civilizational Atlas" illustration.

Coastlines come from Natural Earth; the colour split, every label and every
landmark icon are placed from real longitude / latitude, so nothing can land on
the wrong continent.

Run:  python .geo/build_atlas.py
Out:  media/West-and-East-Atlas-v2.png
"""
import json
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = __file__.rsplit('/', 1)[0]
LAND = HERE + '/ne_110m_land.geojson'
OUT = HERE + '/../media/West-and-East-Atlas-v2.png'

W, H = 2400, 1350
SS = 3                      # equirect supersample factor vs W

# ==========================================================================
# Robinson projection
# ==========================================================================
ROB_X = [1.0000, 0.9986, 0.9954, 0.9900, 0.9822, 0.9730, 0.9600, 0.9427,
         0.9216, 0.8962, 0.8679, 0.8350, 0.7986, 0.7597, 0.7186, 0.6732,
         0.6213, 0.5722, 0.5322]
ROB_Y = [0.0000, 0.0620, 0.1240, 0.1860, 0.2480, 0.3100, 0.3720, 0.4340,
         0.4958, 0.5571, 0.6176, 0.6769, 0.7346, 0.7903, 0.8435, 0.8936,
         0.9394, 0.9761, 1.0000]
_LATS = np.arange(0, 95, 5, dtype=float)
_LAT_FINE = np.linspace(0, 90, 18001)
_Y_FINE = np.interp(_LAT_FINE, _LATS, ROB_Y)
_X_FINE = np.interp(_LAT_FINE, _LATS, ROB_X)


def project(lon, lat):
    """lon/lat degrees -> pixel (x, y) in the output image (Robinson)."""
    a = min(abs(lat), 90.0)
    xi = np.interp(a, _LATS, ROB_X)
    yi = np.interp(a, _LATS, ROB_Y)
    u = xi * lon / 180.0                        # -1 .. 1
    v = yi * (1 if lat >= 0 else -1)            # -1 .. 1
    x = W * 0.5 * (1.0 + u)
    y = H * 0.5 * (1.0 - v)
    return x, y


# ==========================================================================
# 1. land polygons
# ==========================================================================
with open(LAND) as fh:
    gj = json.load(fh)

rings = []
for feat in gj['features']:
    g = feat['geometry']
    polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
    for poly in polys:
        rings.append(np.array(poly[0], dtype=float))

# ==========================================================================
# 2. equirectangular field
# ==========================================================================
TW, TH = W * SS, W * SS // 2

mask = Image.new('L', (TW, TH), 0)
md = ImageDraw.Draw(mask)
for r in rings:
    px = (r[:, 0] + 180.0) / 360.0 * TW
    py = (90.0 - r[:, 1]) / 180.0 * TH
    md.polygon(list(zip(px, py)), fill=255)

land = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.0)), np.float32) / 255.0
land_soft = np.asarray(mask.filter(ImageFilter.GaussianBlur(4.0)), np.float32) / 255.0
land_wide = np.asarray(mask.filter(ImageFilter.GaussianBlur(14.0)), np.float32) / 255.0

yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
lon = xx / TW * 360.0 - 180.0
lat = 90.0 - yy / TH * 180.0
absLat = np.abs(lat)


def noise(shape, cells, seed):
    r = np.random.default_rng(seed)
    small = r.random((cells, cells * 2)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8)).resize((shape[1], shape[0]), Image.BICUBIC)
    im = im.filter(ImageFilter.GaussianBlur(shape[1] / (cells * 6.0)))
    a = np.asarray(im, np.float32)
    a -= a.min()
    return a / max(a.max(), 1e-6)


# fractal relief, smoothed so it reads as terrain not fibre
relief = np.zeros((TH, TW), np.float32)
for cells, amp in [(6, 0.30), (12, 0.25), (24, 0.19), (48, 0.14), (96, 0.08), (192, 0.04)]:
    relief += noise((TH, TW), cells, cells * 37 + 11) * amp
relief = np.clip((relief - 0.35) * 1.9 + 0.45, 0.02, 1.25)

# mountain belts along the great ranges
BELTS = [
    (-72, 8, -70, -38, 1.00), (-110, 48, -106, 26, 0.95),
    (74, 36, 96, 30, 0.95), (44, 39, 62, 33, 0.60),
    (8, 46, 24, 47, 0.55), (37, 12, 40, -6, 0.50),
    (-46, -18, -43, -27, 0.30), (135, 36, 142, 36, 0.35),
]
mount = np.zeros((TH, TW), np.float32)
for lon0, lat0, lon1, lat1, wgt in BELTS:
    if abs(lon1 - lon0) < 1e-6:
        d = np.minimum(np.abs(lon - lon0), np.abs(lon - lon0))
        inside = np.ones_like(lon, bool)
    else:
        k = (lat1 - lat0) / (lon1 - lon0)
        d = np.abs((lat - lat0) - k * (lon - lon0)) / math.sqrt(1 + k * k)
        inside = ((lon - lon0) * (lon0 - lon1) >= 0) & ((lon - lon1) * (lon1 - lon0) >= 0)
    mount += np.exp(-(d / 5.5) ** 2) * inside * wgt
mount = np.asarray(Image.fromarray((np.clip(mount, 0, 1) * 255).astype(np.uint8)).filter(
    ImageFilter.GaussianBlur(9)), np.float32) / 255.0
relief = np.clip(relief + mount * 0.75, 0.02, 1.35)

ice = np.clip((absLat - 63.0) / 13.0, 0, 1) ** 1.25
jungle = np.clip(1.0 - np.abs(absLat - 3.0) / 25.0, 0, 1)
desert = np.exp(-((absLat - 25.0) / 8.5) ** 2).astype(np.float32)
desert += 0.95 * np.exp(-((lon - 45.0) / 17.0) ** 2) * np.exp(-((lat - 24.0) / 9.0) ** 2)
desert += 0.85 * np.exp(-((lon - 133.0) / 15.0) ** 2) * np.exp(-((lat + 25.0) / 9.0) ** 2)
desert += 0.55 * np.exp(-((lon - 78.0) / 14.0) ** 2) * np.exp(-((lat + 24.0) / 10.0) ** 2)
desert = np.clip(desert, 0, 1)


def mix(c0, c1, t):
    t = t[..., None]
    return np.array(c0, np.float32) * (1 - t) + np.array(c1, np.float32) * t


# ---- civilizational split -------------------------------------------------
thresh = np.interp(lat, [-90, -45, -25, -5, 15, 30, 40, 55, 72, 90],
                   [22, 25, 28, 31, 33, 34, 37, 41, 45, 47])
signed = lon - thresh
westness = np.clip(0.5 - signed / 2.6, 0, 1)          # 1 = West, 0 = East

# ---- land palette --------------------------------------------------------
wc = mix((46, 108, 112), (98, 156, 112), np.clip(relief, 0, 1) * 0.9)
wc = mix(wc, (38, 90, 100), jungle)
wc = mix(wc, (182, 172, 128), desert * 0.62)
wc = mix(wc, (234, 242, 250), ice)

ec = mix((172, 122, 58), (232, 182, 96), np.clip(relief, 0, 1) * 0.9)
ec = mix(ec, (140, 106, 54), jungle * 0.8)
ec = mix(ec, (228, 192, 122), desert * 0.66)
ec = mix(ec, (242, 248, 254), ice)

wv = westness[..., None]
land_rgb = wc * wv + ec * (1 - wv)

gy, gx = np.gradient(relief * 16.0)
shade = np.clip(1.0 + (-gx * 0.5 - gy * 0.4), 0.5, 1.55)
land_rgb = land_rgb * shade[..., None]

# ---- ocean ---------------------------------------------------------------
ow = mix((7, 24, 46), (13, 62, 96), np.clip(1 - absLat / 68.0, 0, 1))
oe = mix((22, 32, 46), (48, 70, 88), np.clip(1 - absLat / 68.0, 0, 1))
ocean = ow * wv + oe * (1 - wv)

sun = np.exp(-(((xx - TW * 1.06) / (TW * 0.46)) ** 2 + ((yy + TH * 0.10) / (TH * 0.60)) ** 2))
ocean += sun[..., None] * np.array([96, 60, 18], np.float32)
land_rgb += sun[..., None] * np.array([44, 28, 6], np.float32)

shelf = np.clip(land_soft * 2.4, 0, 1) * (1 - land_soft)
ocean += shelf[..., None] * np.array([16, 74, 92], np.float32)

# soft cloud swirl over open water
cl = noise((TH, TW), 5, 4242) * noise((TH, TW), 11, 777)[::-1, :]
cl = np.asarray(Image.fromarray((cl * 255).astype(np.uint8)).filter(
    ImageFilter.GaussianBlur(TH / 40)), np.float32) / 255.0
cl = np.clip((cl - 0.35) * 2.0, 0, 1) * 0.55
ocean = ocean * (1 - cl[..., None] * 0.5) + np.array([196, 214, 228], np.float32) * cl[..., None] * 0.5

rgb = ocean * (1 - land_soft[..., None]) + land_rgb * land_soft[..., None]

# coast halo
halo = np.clip((land_soft - land_wide) * 3.4, 0, 1)
hcol = np.array([110, 210, 232], np.float32) * wv + np.array([255, 212, 132], np.float32) * (1 - wv)
rgb += halo[..., None] * hcol * 0.40

# glowing golden divide
band = np.exp(-(signed / 1.7) ** 2)
rgb = rgb * (1 - band[..., None] * 0.50) + np.array([255, 198, 104], np.float32) * band[..., None] * 0.50
core = np.exp(-(signed / 0.30) ** 2)
rgb += core[..., None] * np.array([255, 240, 200], np.float32) * 0.45

eq_img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), 'RGB')

# ==========================================================================
# 3. reproject to Robinson
# ==========================================================================
xs = (np.arange(W) + 0.5) / W - 0.5
canvas = np.zeros((H, W, 3), np.uint8)
for j in range(H):
    yv = (0.5 - (j + 0.5) / H) * 2.0
    a = np.interp(abs(yv), _Y_FINE, _LAT_FINE)
    xi = np.interp(a, _LATS, ROB_X)
    lo = xs * 360.0 / xi
    la = a * (1 if yv >= 0 else -1)
    sx = np.clip(((lo + 180.0) / 360.0 * TW).astype(np.int32), 0, TW - 1)
    sy = np.clip(((90.0 - la) / 180.0 * TH).astype(np.int32), 0, TH - 1)
    canvas[j] = np.asarray(eq_img)[sy, sx]

img = Image.fromarray(canvas, 'RGB')

# keep a Robinson-projected land mask for programmatic label fitting
mask_canvas = np.zeros((H, W), np.uint8)
for j in range(H):
    yv = (0.5 - (j + 0.5) / H) * 2.0
    a = np.interp(abs(yv), _Y_FINE, _LAT_FINE)
    xi = np.interp(a, _LATS, ROB_X)
    lo = xs * 360.0 / xi
    la = a * (1 if yv >= 0 else -1)
    sx = np.clip(((lo + 180.0) / 360.0 * TW).astype(np.int32), 0, TW - 1)
    sy = np.clip(((90.0 - la) / 180.0 * TH).astype(np.int32), 0, TH - 1)
    mask_canvas[j] = (np.asarray(mask)[sy, sx] > 127).astype(np.uint8) * 255
land_mask = Image.fromarray(mask_canvas, 'L').save(HERE + '/stage_mask.png')
LAND_ARR = mask_canvas > 127

# gentle vignette so the globe floats on dark water
vy = np.abs((np.arange(H) + 0.5) / H - 0.5) * 2
vig = np.clip(1.08 - (vy ** 7)[:, None] * 0.55 - (np.abs(xs) * 2)[None, :] ** 7 * 0.30, 0, 1)
img = Image.fromarray((np.asarray(img, np.float32) * vig[..., None]).clip(0, 255).astype(np.uint8), 'RGB')

# ==========================================================================
# 4. typography helpers
# ==========================================================================
SERIF = '/System/Library/Fonts/Supplemental/Times New Roman.ttf'
SERIF_B = '/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf'
SERIF_I = '/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf'


def font(path, size):
    return ImageFont.truetype(path, size)


def spaced_text(draw, xy, text, fnt, fill, spacing=1.0, anchor='mm', shadow=True):
    """Draw serif text with extra letter spacing, centred on xy."""
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x, y = xy
    if anchor[0] == 'm':
        x -= total / 2
    for w in widths:
        draw.text((x, y), '', font=fnt, fill=fill)
        x += w + spacing
    return total


def rich_text(base, center, text, fnt, fill=(255, 252, 244), spacing=2.0,
              shadow_blur=7, shadow_alpha=190):
    """Text on its own layer, with a soft dark halo for legibility."""
    box = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(box)
    total = sum(d.textlength(ch, font=fnt) for ch in text) + spacing * (len(text) - 1)
    x = center[0] - total / 2
    for ch in text:
        d.text((x, center[1]), ch, font=fnt, fill=fill, anchor='lm')
        x += d.textlength(ch, font=fnt) + spacing
    if shadow_blur:
        a = box.split()[3].filter(ImageFilter.GaussianBlur(shadow_blur))
        sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        sh.putalpha(a.point(lambda v: int(v * shadow_alpha / 255)))
        base.alpha_composite(sh)
    base.alpha_composite(box)
    return total


def leader(draw, p0, p1, color=(255, 236, 190, 210), width=2):
    draw.line([p0, p1], fill=color, width=width)


# ==========================================================================
# 5. landmark icons (simple luminous line art)
# ==========================================================================
def icon(layer, kind, center, scale, color=(255, 248, 232, 255), glow=(255, 198, 110)):
    """Draw a small architectural silhouette centred on `center`."""
    s = scale
    cx, cy = center
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)

    def P(pts):
        d.polygon([(cx + x * s, cy + y * s) for x, y in pts], fill=color)

    def Ln(pts, w=3):
        d.line([(cx + x * s, cy + y * s) for x, y in pts], fill=color, width=max(2, int(w * s / 26)))

    if kind == 'capitol':
        P([(-1.5, 1.0), (1.5, 1.0), (1.5, 0.55), (-1.5, 0.55)])          # base
        P([(-2.2, 0.55), (2.2, 0.55), (2.2, 0.3), (-2.2, 0.3)])          # wings
        for x in (-2.0, -1.6, 1.6, 2.0):                                  # side columns
            Ln([(x, 0.55), (x, 0.32)], 2)
        P([(-0.6, 0.3), (0.6, 0.3), (0.6, -0.15), (-0.6, -0.15)])        # drum
        d.pieslice([cx - 0.62 * s, cy - 0.85 * s, cx + 0.62 * s, cy + 0.05 * s],
                   180, 360, fill=color)                                  # dome
        Ln([(0.0, -0.80), (0.0, -1.15)], 2)                               # finial
        for x in (-0.4, -0.13, 0.13, 0.4):                                # portico
            Ln([(x, 0.3), (x, -0.05)], 2)

    elif kind == 'pyramid':                                               # Mayan step pyramid
        steps = 4
        for i in range(steps):
            hw = 1.9 - i * 0.33
            y0 = 0.9 - i * 0.34
            P([(-hw, y0), (hw, y0), (hw - 0.12, y0 - 0.34), (-hw + 0.12, y0 - 0.34)])
        P([(-0.42, -0.44), (0.42, -0.44), (0.42, -0.82), (-0.42, -0.82)])  # temple
        Ln([(-0.42, -0.82), (0.42, -0.82)], 3)

    elif kind == 'ziggurat':
        for i in range(3):
            hw = 1.7 - i * 0.45
            y0 = 0.85 - i * 0.42
            P([(-hw, y0), (hw, y0), (hw - 0.16, y0 - 0.42), (-hw + 0.16, y0 - 0.42)])
        P([(-0.45, -0.72), (0.45, -0.72), (0.45, -1.05), (-0.45, -1.05)])

    elif kind == 'temple':                                                # Greek temple
        P([(-1.9, 0.95), (1.9, 0.95), (1.9, 0.78), (-1.9, 0.78)])
        for k in range(3):
            Ln([(-1.75 + k * 0.12, 0.78 - k * 0.06), (1.75 - k * 0.12, 0.78 - k * 0.06)], 2)
        for i in range(6):
            x = -1.45 + i * 0.58
            Ln([(x, 0.55), (x, -0.15)], 3)
        P([(-1.75, -0.18), (1.75, -0.18), (1.75, -0.30), (-1.75, -0.30)])  # architrave
        P([(-1.8, -0.30), (1.8, -0.30), (0.0, -0.95)])                     # pediment

    elif kind == 'colosseum':
        d.arc([cx - 1.9 * s, cy - 1.0 * s, cx + 1.9 * s, cy + 1.15 * s], 180, 360, fill=color, width=4)
        P([(-1.9, 0.1), (1.9, 0.1), (1.9, 0.95), (-1.9, 0.95)])
        for row, yy0 in enumerate([0.25, 0.55]):
            for cx0 in (-1.45, -0.72, 0.0, 0.72, 1.45):
                d.ellipse([cx + (cx0 - 0.22) * s, cy + yy0 * s,
                           cx + (cx0 + 0.22) * s, cy + (yy0 + 0.26) * s],
                          outline=(0, 0, 0, 0), fill=None)
        for x in (-1.3, -0.65, 0.0, 0.65, 1.3):
            Ln([(x, 0.95), (x, 0.2)], 2)

    elif kind == 'mosque':
        P([(-1.9, 0.95), (1.9, 0.95), (1.9, 0.35), (-1.9, 0.35)])          # body
        d.pieslice([cx - 0.95 * s, cy - 0.75 * s, cx + 0.95 * s, cy + 0.75 * s],
                   180, 360, fill=color)                                   # main dome
        Ln([(0.0, -0.75), (0.0, -1.05)], 3)
        for sx0 in (-1.65, 1.65):                                          # minarets
            P([(sx0 - 0.12, 0.95), (sx0 + 0.12, 0.95), (sx0 + 0.12, -0.55), (sx0 - 0.12, -0.55)])
            d.ellipse([cx + (sx0 - 0.18) * s, cy - 0.85 * s,
                       cx + (sx0 + 0.18) * s, cy - 0.48 * s], fill=color)
        for x in (-0.55, 0.0, 0.55):                                       # arches
            d.pieslice([cx + (x - 0.2) * s, cy + 0.4 * s,
                        cx + (x + 0.2) * s, cy + 0.9 * s], 180, 360, fill=color)

    elif kind == 'taj':
        P([(-1.9, 0.95), (1.9, 0.95), (1.9, 0.72), (-1.9, 0.72)])          # plinth
        P([(-1.15, 0.72), (1.15, 0.72), (1.15, 0.1), (-1.15, 0.1)])        # main block
        d.pieslice([cx - 0.62 * s, cy - 0.85 * s, cx + 0.62 * s, cy + 0.35 * s],
                   180, 360, fill=color)
        Ln([(0.0, -0.85), (0.0, -1.15)], 3)
        for sx0 in (-1.55, 1.55):
            P([(sx0 - 0.10, 0.95), (sx0 + 0.10, 0.95), (sx0 + 0.10, -0.35), (sx0 - 0.10, -0.35)])
            d.ellipse([cx + (sx0 - 0.16) * s, cy - 0.60 * s,
                       cx + (sx0 + 0.16) * s, cy - 0.28 * s], fill=color)

    elif kind == 'pagoda':                                                # Japanese pagoda
        P([(-1.75, 0.95), (1.75, 0.95), (1.75, 0.80), (-1.75, 0.80)])
        tiers = 5
        for i in range(tiers):
            hw = 1.45 - i * 0.22
            y = 0.78 - i * 0.34
            # upturned eaves
            d.polygon([(cx - hw * s, cy + y * s),
                       (cx - (hw - 0.35) * s, cy + (y - 0.20) * s),
                       (cx + (hw - 0.35) * s, cy + (y - 0.20) * s),
                       (cx + hw * s, cy + y * s),
                       (cx + (hw - 0.42) * s, cy + (y - 0.06) * s),
                       (cx - (hw - 0.42) * s, cy + (y - 0.06) * s)], fill=color)
            P([(-(hw - 0.45), y - 0.20), ((hw - 0.45), y - 0.20),
               ((hw - 0.45), y - 0.34), (-(hw - 0.45), y - 0.34)])
        Ln([(0.0, -0.95), (0.0, -1.32)], 3)

    elif kind == 'palace':                                                # Chinese palace
        P([(-2.0, 0.95), (2.0, 0.95), (2.0, 0.60), (-2.0, 0.60)])          # terrace
        P([(-1.55, 0.60), (1.55, 0.60), (1.55, 0.12), (-1.55, 0.12)])      # hall
        for x in (-1.1, -0.55, 0.0, 0.55, 1.1):
            Ln([(x, 0.58), (x, 0.14)], 2)
        # lower roof: wide with upturned corners
        d.polygon([(cx - 2.05 * s, cy + 0.06 * s), (cx - 1.35 * s, cy - 0.42 * s),
                   (cx + 1.35 * s, cy - 0.42 * s), (cx + 2.05 * s, cy + 0.06 * s),
                   (cx + 1.7 * s, cy + 0.12 * s), (cx - 1.7 * s, cy + 0.12 * s)], fill=color)
        # upper roof
        d.polygon([(cx - 1.35 * s, cy - 0.44 * s), (cx - 0.85 * s, cy - 0.86 * s),
                   (cx + 0.85 * s, cy - 0.86 * s), (cx + 1.35 * s, cy - 0.44 * s),
                   (cx + 1.05 * s, cy - 0.38 * s), (cx - 1.05 * s, cy - 0.38 * s)], fill=color)
        Ln([(-1.35, -0.42), (-1.35, -0.86)], 3)
        Ln([(1.35, -0.42), (1.35, -0.86)], 3)

    elif kind == 'gate':                                                  # Korean gate
        P([(-1.6, 0.95), (1.6, 0.95), (1.6, 0.80), (-1.6, 0.80)])
        P([(-1.2, 0.80), (-0.75, 0.80), (-0.75, 0.20), (-1.2, 0.20)])
        P([(0.75, 0.80), (1.2, 0.80), (1.2, 0.20), (0.75, 0.20)])
        d.polygon([(cx - 1.8 * s, cy + 0.12 * s), (cx - 1.2 * s, cy - 0.25 * s),
                   (cx + 1.2 * s, cy - 0.25 * s), (cx + 1.8 * s, cy + 0.12 * s),
                   (cx + 1.45 * s, cy + 0.18 * s), (cx - 1.45 * s, cy + 0.18 * s)], fill=color)
        d.polygon([(cx - 1.05 * s, cy - 0.27 * s), (cx - 0.6 * s, cy - 0.62 * s),
                   (cx + 0.6 * s, cy - 0.62 * s), (cx + 1.05 * s, cy - 0.27 * s),
                   (cx + 0.8 * s, cy - 0.21 * s), (cx - 0.8 * s, cy - 0.21 * s)], fill=color)

    # glow pass
    g = L.filter(ImageFilter.GaussianBlur(s * 0.30))
    gs = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    gs.paste(Image.new('RGBA', (W, H), glow + (255,)), (0, 0), g.split()[3])
    gs.putalpha(g.split()[3].point(lambda v: int(v * 0.55)))
    layer.alpha_composite(gs)
    layer.alpha_composite(L)


# ==========================================================================
# 6. compose labels
# ==========================================================================
base = img.convert('RGBA')
deco = Image.new('RGBA', (W, H), (0, 0, 0, 0))
dd = ImageDraw.Draw(deco)

NAVY = (255, 250, 240)

# --- icons first (so text sits above them) --------------------------------
ICONS = [
    ('capitol',   (-77.0, 39.5), 74),
    ('pyramid',   (-89.0, 16.0), 62),
    ('colosseum', (12.8, 42.3),  58),
    ('temple',    (23.2, 37.6),  52),
    ('pyramid',   (31.5, 26.0),  56),
    ('ziggurat',  (43.5, 34.0),  52),
    ('mosque',    (44.5, 23.5),  56),
    ('taj',       (78.0, 24.0),  60),
    ('palace',    (110.0, 34.0), 70),
    ('gate',      (128.0, 37.5), 46),
    ('pagoda',    (139.5, 36.0), 50),
]
for kind, (lo, la), sc in ICONS:
    icon(deco, kind, project(lo, la), sc)
# --- region labels --------------------------------------------------------
LABELS = [
    # lines,                    lon,    lat,   size, spacing, radius
    (['UNITED STATES'],          -99.0,  31.5,  40, 3.4, (150, 90)),
    (['CANADA'],                -104.0,  58.0,  34, 3.2, (170, 80)),
    (['MESOAMERICA'],            -87.0,   9.0,  27, 2.4, (90, 60)),
    (['SOUTH AMERICA'],          -60.0, -17.0,  40, 3.4, (170, 110)),
    (['EUROPE'],                  14.0,  51.0,  33, 3.0, (100, 60)),
    (['MEDITERRANEAN', 'WORLD'],   6.0,  33.0,  22, 2.0, (110, 70)),
    (['ANCIENT EGYPT'],           30.0,  21.5,  25, 2.2, (110, 70)),
    (['MESOPOTAMIA'],             44.5,  38.0,  24, 2.2, (90, 60)),
    (['ISLAMIC', 'WORLD'],        45.0,  15.0,  25, 2.2, (100, 80)),
    (['INDIA'],                   77.0,  16.0,  32, 3.0, (110, 70)),
    (['CHINA'],                  110.0,  27.0,  36, 3.2, (150, 80)),
    (['KOREA'],                  127.6,  33.5,  22, 2.0, (55, 40)),
    (['JAPAN'],                  140.5,  29.0,  25, 2.4, (70, 50)),
]
f_cache = {}
placed_boxes = []


def land_coverage(cx, cy, wd, ht):
    x0, x1 = int(max(0, cx - wd / 2)), int(min(W, cx + wd / 2))
    y0, y1 = int(max(0, cy - ht / 2)), int(min(H, cy + ht / 2))
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return float(LAND_ARR[y0:y1, x0:x1].mean())


def overlap(cx, cy, wd, ht):
    """0..1 amount of this box already occupied by earlier labels."""
    box = (cx - wd / 2, cy - ht / 2, cx + wd / 2, cy + ht / 2)
    worst = 0.0
    for (bx0, by0, bx1, by1) in placed_boxes:
        iw = min(box[2], bx1) - max(box[0], bx0)
        ih = min(box[3], by1) - max(box[1], by0)
        if iw > 0 and ih > 0:
            worst = max(worst, (iw * ih) / (wd * ht))
    return worst


def measure(lines, size, sp):
    fnt = f_cache.setdefault(size, font(SERIF, size))
    dummy = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    wd = max(sum(dummy.textlength(c, font=fnt) for c in ln) + sp * (len(ln) - 1)
             for ln in lines)
    ht = size * 1.28 * len(lines)
    return fnt, wd, ht


def place(lines, lon, lat, size, sp, radius):
    fnt, wd, ht = measure(lines, size, sp)
    bx, by = project(lon, lat)
    rx, ry = radius
    best, bestc = (bx, by), -9e9
    for dy in range(-ry, ry + 1, 6):
        for dx in range(-rx, rx + 1, 6):
            cx, cy = bx + dx, by + dy
            if not (wd / 2 + 8 < cx < W - wd / 2 - 8 and ht < cy < H - ht):
                continue
            cov = land_coverage(cx, cy, wd, ht)
            score = (cov * 1.0
                     - overlap(cx, cy, wd * 1.10, ht * 1.35) * 2.2
                     - (abs(dx) / max(rx, 1) + abs(dy) / max(ry, 1)) * 0.22)
            if score > bestc:
                bestc, best = score, (cx, cy)
    return best, wd, ht, bestc


for lines, lo, la, size, sp, radius in LABELS:
    (x, y), wd, ht, cov = place(lines, lo, la, size, sp, radius)
    for k, ln in enumerate(lines):
        off = (k - (len(lines) - 1) / 2.0) * size * 1.15
        rich_text(deco, (x, y + off), ln, f_cache[size], NAVY, spacing=sp,
                  shadow_blur=max(3, size // 5), shadow_alpha=200)
    placed_boxes.append((x - wd / 2, y - ht / 2, x + wd / 2, y + ht / 2))
    print('  %-22s lat %5.1f px(%6.1f,%6.1f) w=%4.0f land=%.2f' %
          ('/'.join(lines), la, x, y, wd, cov))

# --- titles ---------------------------------------------------------------
fx, fy = project(-38.0, 30.0)
rich_text(deco, (fx, fy - 46), 'The West', font(SERIF, 104), NAVY, spacing=5.5, shadow_blur=13)
sub = 'Mediterranean — Europe — Later the Americas'
rich_text(deco, (fx, fy + 26), sub, font(SERIF_I, 33), NAVY, spacing=0.8, shadow_blur=9)
# rule with diamond
rd = ImageDraw.Draw(deco)
half = 250
rd.line([(fx - half, fy + 62), (fx + half, fy + 62)], fill=(255, 236, 190, 210), width=2)
rd.polygon([(fx, fy + 52), (fx + 9, fy + 62), (fx, fy + 72), (fx - 9, fy + 62)],
           fill=(255, 240, 200, 235))

ex, ey = project(163.0, 12.0)
ex = min(ex, W - 330)
rich_text(deco, (ex, ey - 40), 'The East', font(SERIF, 104), NAVY, spacing=5.5, shadow_blur=13)
sub2 = 'China-Centered, also India, Japan, Korea, Islamic World'
rich_text(deco, (ex, ey + 30), sub2, font(SERIF_I, 30), NAVY, spacing=0.6, shadow_blur=9)
rd.line([(ex - 290, ey + 64), (ex + 290, ey + 64)], fill=(255, 236, 190, 210), width=2)
rd.polygon([(ex, ey + 54), (ex + 9, ey + 64), (ex, ey + 74), (ex - 9, ey + 64)],
           fill=(255, 240, 200, 235))

# --- compass rose ---------------------------------------------------------
ccx, ccy, cr = 258, H - 258, 92
rose = Image.new('RGBA', (W, H), (0, 0, 0, 0))
r = ImageDraw.Draw(rose)
r.ellipse([ccx - cr, ccy - cr, ccx + cr, ccy + cr], outline=(230, 238, 246, 110), width=2)
r.ellipse([ccx - cr * 0.82, ccy - cr * 0.82, ccx + cr * 0.82, ccy + cr * 0.82],
          outline=(230, 238, 246, 70), width=1)
for k in range(8):
    ang = math.radians(k * 45 - 90)
    ln = cr * (0.92 if k % 2 == 0 else 0.55)
    wdt = 9 if k % 2 == 0 else 4
    tip = (ccx + math.cos(ang) * ln, ccy + math.sin(ang) * ln)
    left = (ccx + math.cos(ang + 1.5708) * wdt, ccy + math.sin(ang + 1.5708) * wdt)
    right = (ccx + math.cos(ang - 1.5708) * wdt, ccy + math.sin(ang - 1.5708) * wdt)
    col = (255, 226, 160, 235) if k % 2 == 0 else (198, 226, 236, 190)
    r.polygon([(ccx, ccy), tip, right], fill=col)
    r.polygon([(ccx, ccy), tip, left], fill=col + (0,) if False else col)
r.ellipse([ccx - 7, ccy - 7, ccx + 7, ccy + 7], fill=(255, 246, 226, 240))
fnt = font(SERIF_B, 22)
for lab, (dx, dy) in {'N': (0, -cr - 22), 'E': (cr + 18, 0), 'S': (0, cr + 22), 'W': (-cr - 18, 0)}.items():
    r.text((ccx + dx, ccy + dy), lab, font=fnt, fill=(240, 244, 250, 225), anchor='mm')

deco.alpha_composite(rose)
base.alpha_composite(deco)

base.convert('RGB').save(OUT, optimize=True)
base.convert('RGB').resize((1400, 788), Image.LANCZOS).save('/tmp/preview.png')
print('saved', OUT)
