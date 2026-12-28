"""The town's tiling surfaces, computed: one picture per kind, stacked so that a single material can draw everything.

Two stacks of the same layers, each a vertical strip of square tiles (the game loads them as texture arrays):
  detail.webp  rgb = shade multiplied onto the paint (0.5 = as painted), a = unused
  relief.webp  rg = normal, b = roughness

    python3 art/textures.py <folder> [size]
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
# name: metres per tile. The order is the layer number; art/mesh.py and src/render/surfaces.ts read it from here.
LAYERS = {
    "paint": 2.0, "sheet": 1.2, "roof": 2.4, "plaster": 3.0, "concrete": 4.0, "brick": 1.6,
    "wood": 1.6, "glass": 4.0, "shutter": 1.2, "tiles": 2.4, "crop": 2.0, "rubber": 1.0, "leaf": 1.6, "bark": 2.0, "camo": 3.0,
}
N = 512


def grid(n):
    t = (np.arange(n) + 0.5) / n
    return np.meshgrid(t, t)


def tnoise(n, cells, seed, octaves=4, squash=(1, 1)):
    """Tiling value noise, 0..1."""
    rng, out, total = np.random.default_rng(seed), np.zeros((n, n)), 0
    for o in range(octaves):
        cx, cy = max(1, int(cells * 2**o * squash[0])), max(1, int(cells * 2**o * squash[1]))
        if max(cx, cy) > n // 2:
            break
        a = rng.random((cy, cx))
        x, y = np.arange(n) * cx / n, np.arange(n) * cy / n
        xi, yi = x.astype(int), y.astype(int)
        fx, fy = (lambda f: f * f * (3 - 2 * f))(x - xi), (lambda f: f * f * (3 - 2 * f))((y - yi)[:, None])
        g = lambda i, j: a[(yi + j) % cy][:, (xi + i) % cx]
        out += 0.5**o * ((g(0, 0) * (1 - fx) + g(1, 0) * fx) * (1 - fy) + (g(0, 1) * (1 - fx) + g(1, 1) * fx) * fy)
        total += 0.5**o
    return out / total


def blur(a, r):
    k = np.fft.fftfreq(a.shape[0])
    g = np.exp(-2 * (np.pi * r) ** 2 * k**2)
    return np.fft.ifft2(np.fft.fft2(a) * g[:, None] * g[None, :]).real


def finish(height, metres, shade, rough):
    """height in metres; hollows get a soft dark, which is what makes painted relief read as shape."""
    n = height.shape[0]
    d = metres / n
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * d)
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * d)
    l = np.sqrt(gx**2 + gy**2 + 1)
    cavity = np.clip((blur(height, n / 40) - height) / (0.02 * metres), -0.35, 1)
    shade = shade * (1 - 0.32 * np.clip(cavity, -0.3, 1))[..., None] if shade.ndim == 3 else (shade * (1 - 0.32 * cavity))[..., None].repeat(3, -1)
    # Picture rows go down; v goes up. gy is d/d(down), so the up-gradient is its negative.
    return np.clip(shade * 0.5, 0, 1), np.stack([-gx / l * 0.5 + 0.5, gy / l * 0.5 + 0.5, np.broadcast_to(rough, height.shape)], -1)


def tooth(x, flat, slope):
    """Trapezoid wave, 0..1, period 1."""
    x = np.abs((x % 1) - 0.5) * 2
    return np.clip((x - flat) / slope, 0, 1) ** 1 * 1.0


def photo(name, n):
    from PIL import Image

    return np.asarray(Image.open(ROOT / f"src/textures/{name}.jpg").convert("RGB").resize((n, n), Image.LANCZOS), float) / 255


def layer(args):
    name, n = args
    x, y = grid(n)
    m = LAYERS[name]
    fine, soft = tnoise(n, 32, 5), tnoise(n, 3, 9)
    sm = lambda a, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((a - lo) / (hi - lo), 0, 1))
    if name == "paint":
        return finish(0.0006 * tnoise(n, 24, 3), m, 0.97 + 0.06 * soft, 0.42 + 0.1 * soft)
    if name == "sheet":  # corrugated cladding: four rounded ribs to a tile, screws, faint streaks
        rib = blur(tooth(x * 4, 0.34, 0.3), n / 180)
        streak = tnoise(n, 10, 12, 3, (1, 0.12))
        screws = sum(np.exp(-(((x - (i + 0.5) / 4 - 0.0) % 1) ** 2 + ((y - 0.5) * 1.0) ** 2) * (n / 7) ** 2 / 12) for i in range(4))
        return finish(0.032 * rib + 0.004 * screws, m, 0.95 + 0.05 * streak + 0.03 * soft, 0.4 + 0.12 * streak)
    if name == "roof":  # standing seams
        seam = np.exp(-(((x * 4) % 1 - 0.5) / 0.045) ** 2)
        lap = sm(np.abs(y - 0.5), 0.485, 0.5)
        return finish(0.035 * blur(seam, n / 300) - 0.006 * lap, m, 0.93 + 0.09 * tnoise(n, 4, 21, 4, (1, 0.35)), 0.38 + 0.16 * soft)
    if name == "plaster":
        return finish(0.004 * tnoise(n, 12, 31, 5) + 0.002 * fine, m, 0.94 + 0.09 * soft, 0.86)
    if name == "concrete":
        p = photo("concrete", n)
        g = p.mean(-1)
        g = g / blur(g, n / 6)
        return finish(0.004 * blur(g, 1.2), m, (0.35 + 0.65 * g) * (0.95 + 0.08 * soft), 0.82 + 0.1 * soft)
    if name == "brick":
        rows, cols = 16, 6
        r = np.floor(y * rows)
        u = (x * cols + (r % 2) * 0.5) % 1
        v = (y * rows) % 1
        edge = np.minimum(np.minimum(u, 1 - u) * (rows / cols) * 1.9, np.minimum(v, 1 - v))
        body = sm(edge, 0.05, 0.2)
        ids = np.random.default_rng(4).random((rows, cols + 1))
        tone = ids[r.astype(int) % rows, np.floor(x * cols + (r % 2) * 0.5).astype(int) % cols]
        c = np.stack([0.85 + 0.3 * tone, 0.82 + 0.26 * tone, 0.8 + 0.24 * tone], -1) * (0.94 + 0.12 * fine[..., None])
        mortar = np.array([1.12, 1.35, 1.5])
        return finish(0.012 * body + 0.002 * fine, m, c * body[..., None] + mortar * (1 - body[..., None]), 0.85)
    if name == "wood":
        k = 5
        b = np.floor(x * k)
        u = (x * k) % 1
        gap = sm(np.minimum(u, 1 - u), 0.02, 0.07)
        tone = np.random.default_rng(8).random(k)[b.astype(int) % k]
        grain = tnoise(n, 6, 41, 5, (6, 0.4))
        return finish(0.008 * gap + 0.0016 * grain, m, (0.84 + 0.22 * tone) * (0.88 + 0.22 * grain), 0.66)
    if name == "glass":
        return finish(np.zeros((n, n)), m, np.ones((n, n)), 0.06 + 0.03 * soft)
    if name == "shutter":  # roller door slats
        v = (y * 10) % 1
        return finish(0.018 * np.sqrt(np.clip(1 - (2 * v - 1) ** 2, 0, 1)), m, 0.98 + 0.04 * soft, 0.45)
    if name == "tiles":  # coppi, the curved clay ones
        rows, cols = 6, 8
        u, v = (x * cols) % 1, (y * rows) % 1
        r, c = np.floor(y * rows).astype(int), np.floor(x * cols).astype(int)
        arch = np.sqrt(np.clip(1 - (2 * u - 1) ** 2, 0, 1))
        tone = np.random.default_rng(6).random((rows, cols))[r % rows, c % cols]
        return finish(0.05 * arch + 0.03 * v, m, np.stack([0.86 + 0.28 * tone, 0.8 + 0.3 * tone, 0.76 + 0.3 * tone], -1), 0.82)
    if name == "crop":  # ears of wheat, from above and from the side alike
        g = tnoise(n, 22, 51, 3, (1.6, 0.8))
        return finish(0.09 * g, m, 0.7 + 0.6 * g, 0.9)
    if name == "leaf":  # a mat of little pointed leaves, the upper ones over the lower
        rng = np.random.default_rng(77)
        top, tone = np.zeros((n, n)), np.zeros((n, n))
        for i in range(620):
            cx, cy, a, size = rng.random(), rng.random(), rng.uniform(-0.9, 0.9) + np.pi / 2, rng.uniform(0.055, 0.085)
            dx, dy = (x - cx + 0.5) % 1 - 0.5, (y - cy + 0.5) % 1 - 0.5
            u, v = (dx * np.cos(a) + dy * np.sin(a)) / size, (-dx * np.sin(a) + dy * np.cos(a)) / size
            w = 0.46 * np.sqrt(np.clip(1 - u * u, 0, 1)) * (1 - 0.35 * u)
            hit = (np.abs(u) < 1) & (np.abs(v) < w)
            lift = i / 620 * 0.05 + 0.03 * (1 - (v / np.maximum(w, 1e-3)) ** 2) - 0.012 * np.exp(-(v / 0.05) ** 2) + 0.012 * u
            top, tone = np.where(hit, lift, top), np.where(hit, 0.84 + 0.3 * rng.random() + 0.07 * u, np.where(top == 0, 0.6, tone))
        return finish(0.8 * top, m, tone, 0.7)
    if name == "bark":
        g = tnoise(n, 14, 61, 4, (1, 0.16))
        ridge = 1 - np.abs(2 * g - 1)
        return finish(0.05 * blur(ridge**2, 1), m, 0.8 + 0.3 * g, 0.88)
    if name == "camo":  # the plane tree's flaking patches, cream under grey and olive
        a, b = tnoise(n, 5, 62, 2, (1, 0.8)), tnoise(n, 6, 63, 2, (1, 0.8))
        p, q = sm(a, 0.56, 0.575), sm(b, 0.6, 0.615)
        c = np.ones((n, n, 3)) * np.array([1.0, 1.0, 1.0])
        c = c * (1 - p[..., None]) + np.array([0.72, 0.72, 0.7]) * p[..., None]
        c = c * (1 - q[..., None]) + np.array([0.6, 0.66, 0.46]) * q[..., None]
        return finish(-0.012 * (p + q) + 0.003 * fine, m, c, 0.8)
    return finish(0.002 * fine, m, 0.96 + 0.07 * fine, 0.8)  # rubber


if __name__ == "__main__":
    from PIL import Image

    out, n = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else N
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as pool:
        done = list(pool.map(layer, [(k, n) for k in LAYERS]))
    for name, i, q in (("detail", 0, 90), ("relief", 1, 96)):
        a = np.vstack([d[i] for d in done])
        Image.fromarray((a * 255).round().astype(np.uint8)).save(out / f"{name}.webp", quality=q, method=4)
    print(len(LAYERS), "layers of", n)
