"""Turns each painted panorama into the light it gives: a small linear picture of the whole sphere, for the bake.

    python3 art/sky.py     writes art/build/sky.npz; prints what each sky gives a level white card

Same mapping as src/render/sky.ts: the painted horizon at elevation 0, the band above it squashed.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
W, H, SQUASH = 512, 256, 0.6


def linear(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def light(mood):
    im = linear(np.asarray(Image.open(ROOT / f"skyboxes/po_valley_{mood['sky']}_minimal.png").convert("RGB").resize((W, 512), Image.LANCZOS), float) / 255)
    el = (np.arange(H) + 0.5) / H * np.pi - np.pi / 2  # bottom row first
    e = el / (np.pi / 2)
    v = np.where(e >= 0, mood["horizonV"] + (1 - mood["horizonV"]) * np.maximum(e, 0) ** SQUASH, mood["horizonV"] * (1 + e))
    c = im[np.clip(((1 - v) * 512).astype(int), 0, 511)]
    grey = (c @ [0.2126, 0.7152, 0.0722])[..., None]
    tint = linear(np.array([int(mood["skyTint"][i:i + 2], 16) for i in (1, 3, 5)]) / 255)
    fill = linear(np.array([int(mood["fill"][i:i + 2], 16) for i in (1, 3, 5)]) / 255)  # the painted blue leans to teal; shade should not
    c = (grey + (c - grey) * mood["skySaturation"]) * tint * fill * mood["skyLight"]
    c[el < 0] = c[el < 0] * 0.0  # the ground is there to be lit, not to light
    card = (c * (np.maximum(np.sin(el), 0) * np.cos(el))[:, None, None]).sum((0, 1)) / (np.cos(el) * np.maximum(np.sin(el), 0)).sum() / W
    return c.astype(np.float32), card


if __name__ == "__main__":
    moods = json.loads((ROOT / "src/render/moods.json").read_text())
    out = {}
    for name in ("day", "night", "fog"):
        out[name], card = light(moods[name])
        s = moods[name]
        sun = linear(np.array([int(s["sun"][i:i + 2], 16) for i in (1, 3, 5)]) / 255) * s["sunLight"] / np.pi * np.sin(np.radians(s["elevation"]))
        print(name, "sky", card.round(3), "sun", sun.round(3))
    np.savez(Path(__file__).resolve().parent / "build/sky.npz", **out)
