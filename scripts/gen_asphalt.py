"""Generate the tileable asphalt textures: src/textures/asphalt.jpg (colour) and asphalt_normal.jpg (relief).

Usage: python3 scripts/gen_asphalt.py   (needs numpy and Pillow; deterministic)

Crushed stones of a few sizes and greys, worn flush, sit in darker bitumen. Every step wraps around the tile, so it is
seamless by construction. There are deliberately no cracks, patches or stains: one that repeats every few metres
gives the tiling away. Large-scale variation belongs to groundMaterial() in src/paint.ts.
"""
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "src" / "textures"
SIZE = 1024
RELIEF = 1.6  # height of the stones, in pixels
rng = np.random.default_rng(7)


def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def noise(wavelength):
    """Periodic gaussian noise, mean 0 and deviation 1, with features about `wavelength` pixels across."""
    f = np.hypot(np.fft.fftfreq(SIZE)[:, None], np.fft.rfftfreq(SIZE)[None])
    n = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((SIZE, SIZE))) * np.exp(-((f * wavelength) ** 2)), s=(SIZE, SIZE))
    return (n - n.mean()) / n.std()


def stones(cells, coverage):
    """Voronoi stones on a jittered grid of `cells`². Returns each pixel's stone mask (rounded, 0..1) and stone grey (-1..1)."""
    jitter = rng.uniform(0.1, 0.9, (cells, cells, 2))
    shade = rng.uniform(-1, 1, (cells, cells))
    present = rng.random((cells, cells)) < coverage
    axis = (np.arange(SIZE) + 0.5) * cells / SIZE
    y, x = np.meshgrid(axis, axis, indexing="ij")
    iy, ix = y.astype(int), x.astype(int)
    d1 = np.full((SIZE, SIZE), 9.0)
    d2 = d1.copy()
    owner = np.zeros((SIZE, SIZE), int)
    for dy in range(-1, 2):
        for dx in range(-1, 2):
            cy, cx = (iy + dy) % cells, (ix + dx) % cells
            d = np.hypot(iy + dy + jitter[cy, cx, 0] - y, ix + dx + jitter[cy, cx, 1] - x)
            nearer = d < d1
            d2 = np.where(nearer, d1, np.minimum(d2, d))
            owner = np.where(nearer, cy * cells + cx, owner)
            d1 = np.where(nearer, d, d1)
    return smooth(0.06, 0.38, d2 - d1) * present.ravel()[owner], shade.ravel()[owner]


bitumen = 0.8 + 0.05 * noise(3)
colour = np.repeat(bitumen[..., None], 3, axis=2)
height = 0.25 + 0.05 * noise(4)
# Fine grit first, larger stones over it.
for cells, coverage, lift in ((300, 0.8, 0.45), (170, 0.55, 0.6), (105, 0.28, 0.7)):
    mask, shade = stones(cells, coverage)
    tone = 1.07 + 0.2 * shade + 0.1 * np.maximum(shade - 0.8, 0) / 0.2  # a few pale limestone chips
    warmth = 0.03 * np.sin(shade * 40)  # some stones brownish, some bluish
    stone = tone[..., None] * (1 + warmth[..., None] * np.array([1, 0.1, -1]))
    colour += (stone - colour) * mask[..., None]
    height += (lift + 0.06 * shade - height) * mask
colour *= (1 + 0.025 * noise(60) + 0.02 * noise(18))[..., None]  # faint mottling

# sRGB mean: sun-bleached neutral grey (the sunlight warms it).
colour *= np.array([96, 96.5, 97]) / colour.mean(axis=(0, 1))
Image.fromarray(np.clip(colour, 0, 255).astype(np.uint8)).save(OUT / "asphalt.jpg", quality=88)

# OpenGL convention: red = right, green = up the image.
slope_x = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / 2 * RELIEF
slope_y = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) / 2 * RELIEF
normal = np.stack([-slope_x, -slope_y, np.ones_like(height)], axis=-1)
normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
Image.fromarray(((normal * 0.5 + 0.5) * 255).round().astype(np.uint8)).save(OUT / "asphalt_normal.jpg", quality=88, subsampling=0)
