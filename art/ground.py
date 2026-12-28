"""Paints the zone's ground maps from the plan: signed distances to the tarmac's and the yards' edges, and worn earth.

Distances rather than a painted picture, because an edge taken from a distance stays sharp at any zoom, and the
shader can rough it up. Red: tarmac, green: concrete, both 128 at the edge and 8 m wide; blue: bare earth.

    python3 art/ground.py public/zona/ground.webp
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

import zona as Z

plan = json.loads((Z.MAPS / "plan.json").read_text())
SPAN = 8.0  # metres each way that a byte covers


def noise(shape, cell, seed):
    """Smooth value noise."""
    rng = np.random.default_rng(seed)
    h, w = shape[0] // cell + 2, shape[1] // cell + 2
    im = Image.fromarray(rng.random((h, w), np.float32)).resize((w * cell, h * cell), Image.BICUBIC)
    return np.asarray(im)[: shape[0], : shape[1]]


def main(out):
    g = Z.Raster(2.0, reach=10.0)
    with ThreadPoolExecutor() as pool:
        road = pool.submit(g.road)
        yard = pool.submit(g.boxes, plan["yards"], 10.0, 1.6)
        drive = pool.submit(g.boxes, plan["drives"], 10.0, 0.6)
        bridge = pool.submit(g.boxes, plan["bridges"], 10.0)
        walls = pool.submit(g.boxes, plan["solids"]["boxes"], 10.0)
        road, yard, drive, bridge, walls = (f.result() for f in (road, yard, drive, bridge, walls))
    yard = np.maximum(yard, np.maximum(drive, bridge))
    # Earth where feet and tyres leave the hard ground: along every edge, in patches, and round the trees.
    edge = np.maximum(road, yard)
    patchy = 0.55 * noise(g.shape, 40, 1) + 0.45 * noise(g.shape, 13, 2)
    dirt = np.clip(1 - np.abs(edge + 0.2) / (0.7 + 2.6 * patchy**2), 0, 1) * (0.35 + 0.65 * patchy)
    for kind, x, z, _, s in plan["trees"]:
        r = (2.2 if kind == "plane" else 1.4) * s
        w = g.window((x + 6, z + 6), (x - 6, z - 6))
        d = np.hypot(g.x[w[1]][None, :] - x, g.z[w[0]][:, None] - z)
        np.maximum(dirt[w], 0.85 * np.clip(1.4 - d / r, 0, 1), out=dirt[w])
    a = np.stack([np.clip(road / SPAN, -1, 1) * 127 + 128, np.clip(yard / SPAN, -1, 1) * 127 + 128, np.clip(dirt, 0, 1) * 255], -1)
    # Past the map's border its last texel repeats: make that plain grass.
    for s in (np.s_[:2], np.s_[-2:], np.s_[:, :2], np.s_[:, -2:]):
        a[s] = (1, 1, 0)
    Image.fromarray(a.round().astype(np.uint8)).save(out, lossless=True, method=4)
    print(out, a.shape)


main(sys.argv[1])
