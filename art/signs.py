"""Sets text in raised letters with the glyph meshes of glyphs.py."""
from pathlib import Path

import numpy as np

_G = dict(np.load(Path(__file__).resolve().parent / "build/glyphs.npz"))


def measure(text, font):
    return sum(float(_G[f"{font}_space"] if c == " " else _G[f"{font}_{ord(c)}_w"]) for c in text)


def letters(k, text, x, y, z, width, height, color, font=0, glow=0, depth=0.14, flat=False):
    """Text centred on (x, y), as large as fits width x height. `flat` leaves the letters' sides out."""
    caps = _G[f"{font}_{ord('H')}_p"]
    low, high = caps[:, 1].min(), caps[:, 1].max()
    s = min(width / measure(text, font), height / (high - low))
    pen = x - measure(text, font) * s / 2
    for c in text:
        if c == " ":
            pen += float(_G[f"{font}_space"]) * s
            continue
        key = f"{font}_{ord(c)}"
        p, n, t = _G[key + "_p"], _G[key + "_n"], _G[key + "_t"]
        if flat:
            t = t[n[t[:, 0]][:, 2] > 0.5]
        q = p * [s, s, depth] + [pen, y - (high + low) / 2 * s, z]
        k.add(q, n, q[:, :2], t, color, "paint", glow)
        pen += float(_G[key + "_w"]) * s
