"""Fix the misplaced "Americas" label on the original illustration.

Diagnosis (verified against the pristine file in git):
  * the drawing carries exactly one label on the New World, "Americas", painted
    at x 339-431 / y 592-608 - i.e. across Brazil and the Amazon, in South
    America;
  * North America carries no label at all, so the picture reads as though the
    "America" being named were the southern continent.
  * the bright bands at y 259 and y 323 on the northern continent are snow and
    ice, not text.

Fix, matching the artwork's own level of detail (it names continents and
civilizations, not countries):
  * erase the misplaced word, filling it from matching rainforest texture;
  * letter "North America" on the northern continent and "South America" where
    the old word sat, in the same white serif with a soft shadow.

Everything else in the painting - palette, coastline glow, icons, other labels,
compass rose - is untouched.
"""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SRC = 'media/West and East_ A Civilizational Atlas.png'
DST = 'media/West and East_ A Civilizational Atlas.png'
SERIF = '/System/Library/Fonts/Supplemental/Times New Roman.ttf'

img = cv2.imread(SRC, cv2.IMREAD_COLOR)
H, W = img.shape[:2]

# ------------------------------------------------------------------ land mask
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
hh, ss, vv = (hsv[..., i].astype(int) for i in range(3))
water = (hh > 92) & (hh < 148) & (ss > 55) & (vv > 18)
land = ~water
land[:, 880:] = False
land[:, :50] = False
land[:120, :] = False
land[880:, :] = False
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))
land_c = cv2.morphologyEx(land.astype(np.uint8), cv2.MORPH_CLOSE, ker).astype(bool)
num, comp, stats, cent = cv2.connectedComponentsWithStats(land_c.astype(np.uint8), 8)

north_id = comp[300, 200]
south_id = comp[640, 400]
assert north_id and south_id and north_id != south_id
print('north continent rows %d-%d' % (stats[north_id, 1],
                                      stats[north_id, 1] + stats[north_id, 3]))
print('south continent rows %d-%d' % (stats[south_id, 1],
                                      stats[south_id, 1] + stats[south_id, 3]))

# ------------------------------------------------------- 1. remove the old word
bx0, by0, bx1, by1 = 328, 579, 447, 623
sub = img[by0:by1, bx0:bx1].astype(int)
mx, mn = sub.max(2), sub.min(2)
glyph = ((mx > 148) & ((mx - mn) < 82)).astype(np.uint8)
glyph = cv2.dilate(glyph, np.ones((5, 5), np.uint8), iterations=2)
print('glyph pixels erased:', int(glyph.sum()))

ring = np.concatenate([
    img[by0 - 26:by0, bx0:bx1].reshape(-1, 3),
    img[by1:by1 + 26, bx0:bx1].reshape(-1, 3),
    img[by0:by1, bx0 - 22:bx0].reshape(-1, 3),
    img[by0:by1, bx1:bx1 + 22].reshape(-1, 3),
]).astype(np.float32)
ring_mean, ring_std = ring.mean(0), float(np.std(ring.mean(1)))

best = None
for dy in list(range(28, 96, 4)) + list(range(-96, -27, 4)):
    for dx in (0, -14, 14, -28, 28):
        py0, py1, px0, px1 = by0 + dy, by1 + dy, bx0 + dx, bx1 + dx
        if py0 < 0 or py1 > H or px0 < 0 or px1 > W:
            continue
        cand = img[py0:py1, px0:px1].astype(np.float32)
        cs = cand.astype(int)
        if ((cs.max(2) > 150) & ((cs.max(2) - cs.min(2)) < 60)).sum() > 40:
            continue                      # patch would bring other text in
        err = np.abs(cand.reshape(-1, 3).mean(0) - ring_mean).sum()
        err += abs(float(cand.mean(2).std()) - ring_std) * 1.2
        if best is None or err < best[0]:
            best = (err, dx, dy)
_, dx, dy = best
patch = img[by0 + dy:by1 + dy, bx0 + dx:bx1 + dx].astype(np.float32)

alpha = np.clip(cv2.GaussianBlur(glyph.astype(np.float32), (0, 0), 2.4) * 1.7, 0, 1)[..., None]
face = img[by0:by1, bx0:bx1].astype(np.float32)
img[by0:by1, bx0:bx1] = (face * (1 - alpha) + patch * alpha).astype(np.uint8)

fill_std = float(img[by0:by1, bx0:bx1].mean(2).std())
if ring_std - fill_std > 0.5:
    rng = np.random.default_rng(11)
    noise = rng.normal(0, ring_std - fill_std,
                       (by1 - by0, bx1 - bx0, 1)).astype(np.float32)
    zone = img[by0:by1, bx0:bx1].astype(np.float32) + noise * alpha
    img[by0:by1, bx0:bx1] = np.clip(zone, 0, 255).astype(np.uint8)

chk = img[by0:by1, bx0:bx1].astype(int)
print('repair check - leftover glyph px:',
      int(((chk.max(2) > 170) & (chk.max(2) - chk.min(2) < 50)).sum()),
      '| texture std', round(float(img[by0:by1, bx0:bx1].mean(2).std()), 1),
      '(surroundings', round(ring_std, 1), ')')
cv2.imwrite('/tmp/step_clean.png', img)

# ------------------------------------------------------------- 2. lettering
base = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).convert('RGBA')
PROBE = ImageDraw.Draw(Image.new('RGB', (8, 8)))


def text_width(text, size, spacing):
    fnt = ImageFont.truetype(SERIF, size)
    return sum(PROBE.textlength(c, font=fnt) for c in text) + spacing * (len(text) - 1)


def runs_in_band(cid, row, half_h, gap=6):
    rows = (comp == cid)[int(row - half_h):int(row + half_h) + 1]
    col = rows.any(0)
    out, start, last = [], None, -10 ** 6
    for x in np.nonzero(col)[0]:
        if start is None:
            start = x
        elif x - last > gap:
            out.append((start, last))
            start = x
        last = x
    if start is not None:
        out.append((start, last))
    return out


def coverage(cid, cx, cy, wd, ht):
    x0, x1 = int(cx - wd / 2), int(cx + wd / 2)
    y0, y1 = int(cy - ht / 2), int(cy + ht / 2)
    box = (comp == cid)[y0:y1, x0:x1]
    return 0.0 if box.size == 0 else float(box.mean())


def draw(centre, text, size, spacing):
    fnt = ImageFont.truetype(SERIF, size)
    layer = Image.new('RGBA', base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    wd = text_width(text, size, spacing)
    x = centre[0] - wd / 2
    for ch in text:
        d.text((x, centre[1]), ch, font=fnt, fill=(255, 255, 255, 255), anchor='lm')
        x += d.textlength(ch, font=fnt) + spacing
    a = layer.split()[3].filter(ImageFilter.GaussianBlur(max(2, int(size * 0.32))))
    sh = Image.new('RGBA', base.size, (0, 0, 0, 0))
    sh.paste(Image.new('RGBA', base.size, (6, 14, 22, 255)), (0, 0), a)
    sh.putalpha(a.point(lambda v: int(v * 0.80)))
    base.alpha_composite(sh)
    base.alpha_composite(layer)
    return wd


def place(cid, text, row, max_size, spacing=1.4, min_cov=0.72):
    for size in range(max_size, 7, -1):
        ht = size * 1.3
        wd = text_width(text, size, spacing)
        for x0, x1 in sorted(runs_in_band(cid, row, ht / 2),
                             key=lambda r: -(r[1] - r[0])):
            if x1 - x0 - 14 < wd:
                continue
            cx = (x0 + x1) / 2
            cov = coverage(cid, cx, row, wd, ht)
            if cov < min_cov:
                continue
            draw((cx, row), text, size, spacing)
            print(f'  {text:14s} row={row:5.1f} size={size:2d} centre x={cx:6.1f} '
                  f'width={wd:6.1f} land-run {x1 - x0}px coverage={cov:.3f}')
            return
    raise SystemExit(f'cannot fit {text}')


print('placing labels:')
# Row calibration from the northern continent's own extent in the drawing: rows
# 155 (arctic coast, ~72N) to 497 (Panama, ~8N) give y = 539.7 - 5.34*lat, so
# 50N (Canada) is y 273, 45N (US/Canada border) is y 299 and 30N (the Gulf) is
# y 380. Sizes match the artwork's existing labels: "Americas" was 92px wide
# with a 16px cap height, so nothing here exceeds a 17px face.
place(north_id, 'North America', 265, 17)
place(north_id, 'United States', 335, 15)
place(south_id, 'South America', 600, 17, spacing=1.2)

base.convert('RGB').save(DST)
print('saved', DST)
