"""Packs geometry and light into the game's files, small numbers in place of floats.

    python3 art/pack.py [town] [models] [light day|night|fog]...      no arguments: everything

A pack is a gzip of: header length (u32), JSON header, then the arrays, each at a multiple of 4 bytes.
Read by src/render/pack.ts. One vertex is
  p  int16 x4   position, times `scale`, plus `at`
  n  int8  x4   normal
  c  uint8 x4   paint (sRGB), surface layer
  u  int16 x2   metres on the surface, times 160
  l  uint8 x4   baked light, glow     (the town's light comes in a file for each mood)
"""
import gzip
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import zona as Z

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "public/zona"
B = HERE / "build"


class Pack:
    def __init__(self):
        self.head, self.body, self.size = dict(arrays={}), [], 0

    def add(self, name, a, width=1):
        a = np.ascontiguousarray(a)
        raw = a.tobytes()
        self.head["arrays"][name] = [{"int16": "Int16", "int8": "Int8", "uint8": "Uint8", "uint16": "Uint16", "uint32": "Uint32", "float32": "Float32"}[a.dtype.name], self.size, a.size, width]
        self.body.append(raw + b"\0" * (-len(raw) % 4))
        self.size += len(self.body[-1])

    def write(self, path):
        h = json.dumps(self.head, separators=(",", ":")).encode()
        h += b" " * (-(len(h) + 4) % 4)
        data = gzip.compress(len(h).to_bytes(4, "little") + h + b"".join(self.body), 7, mtime=0)
        path.write_bytes(data)
        print(f"{path.name}: {len(data) / 1e6:.2f} MB ({(self.size + len(h)) / 1e6:.1f} unpacked)")


def squeeze(pos, nor, col, layer, uv):
    lo, hi = pos.min(0), pos.max(0)
    at, scale = (lo + hi) / 2, max(float((hi - lo).max()) / 2 / 32760, 1e-6)
    p = np.zeros((len(pos), 4), np.int16)
    p[:, :3] = np.round((pos - at) / scale)
    n = np.zeros((len(pos), 4), np.int8)
    n[:, :3] = np.round(nor / np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9) * 127)
    u = np.round(np.clip(uv * 160, -32760, 32760)).astype(np.int16)
    return at, scale, p, n, np.c_[col, layer].astype(np.uint8), u


def order(tri, n):
    """Vertices in the order the triangles meet them; what no triangle uses is dropped."""
    ids, first = np.unique(tri, return_index=True)
    rank = np.argsort(np.argsort(first))
    new = np.full(n, -1, np.int64)
    new[ids] = rank
    old = ids[np.argsort(first)]
    return new[tri], old


def town_order():
    """Chunk by chunk: which old vertices, in which order, and the triangles, large parts first."""
    a = np.load(B / "town.npz")
    hidden = np.load(B / "light_day.npz")["hidden"]
    tri, chunk, small = a["tri"], a["chunk"], a["small"]
    p = a["pos"][tri]
    long = np.linalg.norm(p - np.roll(p, 1, 1), axis=2).max(1)
    seen = ~(hidden[tri].all(1) & (long < 0.5))  # a large one may show its middle with all its corners tucked away
    tri, chunk, small = tri[seen], chunk[seen], small[seen]
    out = []
    for c in np.unique(chunk):
        m = chunk == c
        t, s = tri[m], small[m]
        t = np.concatenate([t[~s], t[s]])
        new, old = order(t, len(hidden))
        out.append((int(c), old, new, int((~s).sum())))
    return a, out, int((~seen).sum())


def town():
    a, chunks, gone = town_order()
    k = Pack()
    k.head["chunks"] = []
    for i, (c, old, tri, big) in enumerate(chunks):
        at, scale, p, n, col, u = squeeze(a["pos"][old], a["nor"][old], a["col"][old], a["layer"][old], a["uv"][old])
        k.head["chunks"].append(dict(at=np.round(at, 4).tolist(), scale=scale, big=big * 3, half=np.round(np.ptp(a["pos"][old], axis=0) / 2, 2).tolist()))
        for key, v in zip("pncu", (p, n, col, u)):
            k.add(f"{i}/{key}", v, v.shape[1])
        k.add(f"{i}/g", a["glow"][old].astype(np.uint8))
        k.add(f"{i}/i", tri.astype(np.uint16 if len(old) < 65536 else np.uint32).ravel())
    m = np.load(B / "marks.npz")
    k.add("marks/p", m["pos"], 2), k.add("marks/c", np.c_[m["col"], np.full(len(m["col"]), 255)].astype(np.uint8), 4), k.add("marks/i", m["tri"].astype(np.uint32).ravel())
    g = np.load(B / "ground.npz")
    t, old = order(g["tri"], len(g["pos"]))
    k.add("ground/p", g["pos"][old], 3), k.add("ground/n", g["nor"][old], 3), k.add("ground/w", g["wet"][old]), k.add("ground/i", t.astype(np.uint32).ravel())
    k.write(OUT / "town.bin")
    print("  triangles nobody can see, left out:", gone, " vertices", sum(len(o) for _, o, _, _ in chunks), " triangles", sum(len(t) for _, _, t, _ in chunks))


def models():
    k = Pack()
    k.head["models"] = {}
    shade = np.load(B / "light_props.npz")
    for f in ("props", "trees", "car", "protector", "ufo", "clouds"):
        a = np.load(B / f"{f}.npz")
        for name in dict.fromkeys(x.split("/")[0] for x in a.files):
            label = {"low": "car"}.get(name, name) if f == "car" else name
            g = lambda key: a[f"{name}/{key}"]
            s = g("shade") if f"{name}/shade" in a.files else shade[label]
            n0 = len(g("pos"))
            uv = g("uv") if f"{name}/uv" in a.files else np.zeros((n0, 2), np.float32)
            glow = g("glow") if f"{name}/glow" in a.files else np.zeros(n0)
            t, sm = g("tri"), g("small") if f"{name}/small" in a.files else np.zeros(len(g("tri")), bool)
            new, old = order(np.concatenate([t[~sm], t[sm]]), n0)
            at, scale, p, n, c, u = squeeze(g("pos")[old], g("nor")[old], g("col")[old], g("layer")[old], uv[old])
            if f == "car" and name != "low":
                label = "hero_" + name
            elif f in ("protector", "ufo"):
                label = f"{f}_{name}"
            k.head["models"][label] = dict(at=np.round(at, 5).tolist(), scale=scale, big=int((~sm).sum()) * 3)
            for key, v in zip("pncu", (p, n, c, u)):
                k.add(f"{label}/{key}", v, v.shape[1])
            l = np.zeros((len(old), 4), np.uint8)
            l[:, :2] = np.round(np.clip(s[old, :2], 0, 1) * 255)
            l[:, 3] = glow[old]
            k.add(f"{label}/l", l, 4)
            k.add(f"{label}/i", new.astype(np.uint16 if len(old) < 65536 else np.uint32).ravel())
    k.write(OUT / "models.bin")


def garage():
    a = np.load(B / "garage.npz")
    tri, old = order(a["tri"], len(a["pos"]))
    at, scale, p, n, col, u = squeeze(a["pos"][old], a["nor"][old], a["col"][old], a["layer"][old], a["uv"][old])
    k, v = Pack(), a["light"][old]
    top = min(float(np.percentile(v.max(1), 99.5)), 5.0)
    k.head = k.head | dict(at=np.round(at, 4).tolist(), scale=scale, top=top, floor=np.round(a["floor"], 4).tolist())
    for key, x in zip("pncu", (p, n, col, u)):
        k.add(key, x, x.shape[1])
    k.add("l", np.c_[np.round(np.cbrt(np.clip(v / top, 0, 1)) * 255), a["glow"][old]].astype(np.uint8), 4)
    k.add("i", tri.astype(np.uint16 if len(old) < 65536 else np.uint32).ravel())
    k.write(OUT / "garage.bin")


def fill(a, good):
    """Light under the buildings' feet is dark for no reason anyone can see: bring in what lies around, coarse to fine."""
    if min(a.shape[:2]) < 4 or good.all():
        return a
    h, w = (v // 2 * 2 for v in a.shape[:2])
    g = good[:h, :w].astype(np.float32).reshape(h // 2, 2, w // 2, 2)
    s = (a[:h, :w] * good[:h, :w, None]).reshape(h // 2, 2, w // 2, 2, 3).sum((1, 3))
    n = g.sum((1, 3))
    low = fill(s / np.maximum(n, 1)[..., None], n > 0)
    up = np.repeat(np.repeat(low, 2, 0), 2, 1)
    out = a.copy()
    m = ~good[:h, :w]
    out[:h, :w][m] = up[m]
    return out


def soften(a):
    """A light 3x3 blur, twice: the bake's grain goes, contact shadows stay."""
    for _ in range(2):
        for ax in (0, 1):
            a = 0.25 * np.roll(a, 1, ax) + 0.5 * a + 0.25 * np.roll(a, -1, ax)
    return a


def light(mood):
    from PIL import Image

    _, chunks, _ = town_order()
    z = np.load(B / f"light_{mood}.npz")
    v, g = z["town"], z["ground"].astype(np.float32)
    if mood == "night":  # what stands right under a street lamp would burn out
        v, g = (x / (1 + x.max(-1, keepdims=True) / 1.6) for x in (v, g))
    top = min(float(np.percentile(np.concatenate([v[::7].max(1), g[::9, ::9].max(-1).ravel()]), 99.7)) * 1.05, 5.0)
    code = lambda x: np.round(np.cbrt(np.clip(x / top, 0, 1)) * 255).astype(np.uint8)  # cube roots: fine steps in the dark
    k = Pack()
    k.head["top"] = top
    solid = json.loads((Z.MAPS / "plan.json").read_text())["buildings"]
    r = Z.Raster(2.0, reach=4.0)
    walls = r.boxes([[b["x"], b["z"], b["yaw"], b["w"] / 2, b["d"] / 2] for b in solid], 4.0)
    flat = np.median(g.reshape(-1, 3), 0)
    g = soften(fill(g, (walls < -0.35) & (g.max(-1) > flat.max() * 0.02)))
    k.head["open"] = np.median(g.reshape(-1, 3), 0).round(4).tolist()  # what level ground in the clear gets
    for i, (_, old, _, _) in enumerate(chunks):
        k.add(f"{i}/l", code(v[old]), 3)
    k.write(OUT / f"light-{mood}.bin")
    path = OUT / f"light-{mood}.webp"
    Image.fromarray(code(g)).save(path, quality=88, method=5)
    print(f"{path.name}: {path.stat().st_size / 1e6:.2f} MB, brightest {top:.2f}, open ground {k.head['open']}")


if __name__ == "__main__":
    jobs, args = [], sys.argv[1:]
    if not args:
        args = ["town", "models", "garage", "light", "day", "night", "fog"]
    with ProcessPoolExecutor(3) as pool:
        for a in args:
            if a != "light":
                jobs.append(pool.submit({"town": town, "models": models, "garage": garage}[a]) if a in ("town", "models", "garage") else pool.submit(light, a))
        for j in jobs:
            j.result()
