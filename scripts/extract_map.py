"""Extract the industrial-zone layout from drafts/zona_industriale_map.png into src/maps/zona/trace.json.

Reads the flat colours of the map render: the hand-drawn red outline (the area we use), building fills
(grey and cream), and water (the stream along the south edge and the pond to the west).
Writes footprints and outlines in metres, in the game's XZ plane (x = east, z = south).

    python3 scripts/extract_map.py      then: bun run art all
"""
import json
import math
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "drafts/zona_industriale_map.png"
OUT = ROOT / "src/maps/zona/trace.json"

SCALE = 1.6  # metres per map pixel
ORIGIN = (900, 380)  # map pixel at world (0, 0)

img = np.asarray(Image.open(SRC).convert("RGB")).astype(int)
H, W, _ = img.shape
R, G, B = img[..., 0], img[..., 1], img[..., 2]


def to_m(x, y):
    return [round((x - ORIGIN[0]) * SCALE, 1), round((y - ORIGIN[1]) * SCALE, 1)]


def near(rgb, tol):
    return (abs(R - rgb[0]) <= tol) & (abs(G - rgb[1]) <= tol) & (abs(B - rgb[2]) <= tol)


def components(mask, min_area):
    """4-connected components of a boolean mask, as lists of (y, x)."""
    seen = np.zeros_like(mask, bool)
    out = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        seen[y0, x0] = True
        q = deque([(y0, x0)])
        pts = []
        while q:
            y, x = q.popleft()
            pts.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < H and 0 <= nx < W and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        if len(pts) >= min_area:
            out.append(np.array(pts))
    return out


def shift_or(m, r):
    o = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            o |= np.roll(np.roll(m, dy, 0), dx, 1)
    return o


def close(m, r):
    dil = shift_or(m, r)
    return ~shift_or(~dil, r)


def simplify(pts, eps):
    """Douglas-Peucker on an open polyline."""
    if len(pts) < 3:
        return pts
    a, b = np.array(pts[0], float), np.array(pts[-1], float)
    ab = b - a
    L = np.hypot(*ab) or 1.0
    d = [abs(ab[0] * (p[1] - a[1]) - ab[1] * (p[0] - a[0])) / L for p in pts]
    i = int(np.argmax(d))
    if d[i] <= eps:
        return [pts[0], pts[-1]]
    return simplify(pts[: i + 1], eps)[:-1] + simplify(pts[i:], eps)


def simplify_closed(pts, eps):
    """Douglas-Peucker on a closed ring: split at the vertex farthest from the first."""
    a = np.array(pts[0], float)
    k = int(np.argmax([np.hypot(p[0] - a[0], p[1] - a[1]) for p in pts]))
    return simplify(pts[: k + 1], eps)[:-1] + simplify(pts[k:] + [pts[0]], eps)[:-1]


# --- Red outline -> region polygon (star-shaped around its centroid). ---
red = (R > 185) & (R - G > 30) & (R - B > 40) & (G < 200)
ry, rx = np.nonzero(red)
cx, cy = rx.mean(), ry.mean()
ang = np.degrees(np.arctan2(ry - cy, rx - cx)) % 360
dist = np.hypot(rx - cx, ry - cy)
region_px = []
for a in range(0, 360, 2):
    sel = (ang >= a) & (ang < a + 2)
    if sel.any():
        r = np.median(dist[sel])
        t = math.radians(a + 1)
        region_px.append((cx + r * math.cos(t), cy + r * math.sin(t)))
inside = Image.new("L", (W, H), 0)
ImageDraw.Draw(inside).polygon(region_px, fill=1)
inside = np.asarray(inside).astype(bool)

# --- Buildings: grey and cream fills inside the outline; fit a minimum-area rectangle to each. ---
buildings = []
for tone, rgb in enumerate([(231, 232, 235), (252, 248, 238)]):
    for pts in components(near(rgb, 3) & inside, 70):
        ys, xs = pts[:, 0] + 0.5, pts[:, 1] + 0.5
        best = None
        for deg in np.arange(0, 90, 0.5):
            t = math.radians(deg)
            u = xs * math.cos(t) + ys * math.sin(t)
            v = -xs * math.sin(t) + ys * math.cos(t)
            area = (np.ptp(u) + 1) * (np.ptp(v) + 1)
            if best is None or area < best[0]:
                best = (area, t, u, v)
        area, t, u, v = best
        fill = len(pts) / area
        if fill < 0.55:
            continue  # not a box (stray label halo, road junction)
        uc, vc = (u.max() + u.min()) / 2, (v.max() + v.min()) / 2
        bx = uc * math.cos(t) - vc * math.sin(t)
        by = uc * math.sin(t) + vc * math.cos(t)
        w, d = (np.ptp(u) + 1) * SCALE, (np.ptp(v) + 1) * SCALE
        x, z = to_m(bx, by)
        # Map +y is world +z, so a rotation t in the image is a yaw of -t about +y.
        buildings.append({"x": x, "z": z, "w": round(w, 1), "d": round(d, 1), "yaw": round(-t, 4), "tone": tone})
buildings.sort(key=lambda b: (b["z"], b["x"]))

# --- Water. ---
water = (B > 200) & (G > 195) & (R < 180) & (B - R > 60)
pond_box = np.zeros_like(water)
pond_box[392:536, 180:300] = True
pond_mask = close(water & pond_box, 3) & pond_box
pond_pts = max(components(pond_mask, 50), key=len)
pm = np.zeros_like(water)
pm[pond_pts[:, 0], pond_pts[:, 1]] = True
# Trace the outline (Moore neighbourhood) clockwise from the top-left pixel.
start = tuple(pond_pts[np.lexsort((pond_pts[:, 1], pond_pts[:, 0]))][0])
nbrs = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
contour = [start]
cur, back = start, 6  # came from the west
while True:
    for k in range(8):
        dy, dx = nbrs[(back + 1 + k) % 8]
        ny, nx = cur[0] + dy, cur[1] + dx
        if 0 <= ny < H and 0 <= nx < W and pm[ny, nx]:
            back = (back + 1 + k + 4) % 8
            cur = (ny, nx)
            break
    if cur == start:
        break
    contour.append(cur)
contour = [(x + 0.5, y + 0.5) for y, x in contour]
contour = simplify_closed(contour, 1.0)
pond = [to_m(x, y) for x, y in contour]

stream_px = []
for x in range(0, W, 6):
    col = water[460:H, x].copy()
    if 180 <= x < 300:
        col[: 536 - 460] = False  # skip the pond
    ys = np.nonzero(col)[0]
    if len(ys) >= 3:
        stream_px.append((x, 460 + ys.mean()))
# Light smoothing (labels and the red line hide some pixels), then simplify.
sm = []
for i in range(len(stream_px)):
    win = stream_px[max(0, i - 2) : i + 3]
    sm.append((stream_px[i][0], sum(p[1] for p in win) / len(win)))
stream = [to_m(x, y) for x, y in simplify(sm, 0.8)]

region = [to_m(x, y) for x, y in simplify_closed(region_px, 1.5)]

# Metres in the XZ plane. Buildings: centre, size along the local X (w) and Z (d), yaw about +Y, tone 1 = cream on the map.
trace = {"scale": SCALE, "origin": list(ORIGIN), "region": region, "buildings": buildings, "pond": pond, "stream": stream}
OUT.write_text(json.dumps(trace))
print(f"{len(buildings)} buildings, region {len(region)} pts, pond {len(pond)} pts, stream {len(stream)} pts -> {OUT}", file=sys.stderr)
