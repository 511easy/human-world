"""Find the best interior spot for a label inside a given land component."""
import numpy as np
import cv2


def components(ground):
    num, lab, stats, cent = cv2.connectedComponentsWithStats(ground.astype(np.uint8), 8)
    return num, lab, stats, cent


def best_rect(mask, comp_id, w, h, prefer=None):
    """Largest-coverage w x h box fully inside the component."""
    m = (mask == comp_id).astype(np.uint8)
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    H, W = m.shape
    ys, xs = np.nonzero(m)
    best = (-1.0, None)
    cy0, cy1 = ys.min() + h // 2, ys.max() - h // 2
    cx0, cx1 = xs.min() + w // 2, xs.max() - w // 2
    for cy in range(int(cy0), int(cy1) + 1, 2):
        for cx in range(int(cx0), int(cx1) + 1, 2):
            box = m[cy - h // 2:cy + h // 2, cx - w // 2:cx + w // 2]
            cov = box.mean()
            if cov < 0.9:
                continue
            depth = dt[cy, cx] / max(w, h)
            sc = cov + min(depth, 1.0) * 0.6
            if prefer is not None:
                sc -= (abs(cx - prefer[0]) + abs(cy - prefer[1])) * 0.002
            if sc > best[0]:
                best = (sc, (cx, cy, cov))
    return best[1]
