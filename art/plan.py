"""Decides where everything in the zone stands, and writes src/maps/zona/plan.json.

The game reads it for collisions and for the instanced trees and props; Blender reads it to model the buildings.
So what the car hits is what is drawn. Deterministic: one seed, one town.

    python3 art/plan.py
"""
import json
import math
import os
import random
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import zona as Z

rnd = random.Random(1982)  # the year of the first 45 hp ones

NAMES = [
    "Matite Arcobaleno", "Leghe Leggere", "Gomme Gommosi & Figli", "Bulloneria Padana", "Trafilerie Nebbiolina",
    "Officine Zanzara", "Filtri Fantini", "Frigoriferi Polari", "Tubi Tortelli", "Saldature Scintilla",
    "Vernici Pianura", "Imballaggi Nebbia", "Molle Mollicone", "Plastiche Pozzanghera", "Cuscinetti Bassotti",
    "Ruote Rotonde", "Carpenteria Martelli", "Valvole Valvassori", "Lamiere Lambrusco", "Cartiera Ticinella",
    "Ingranaggi Brambilla", "Sport Sudati", "Bitumi Bertolazzi", "Viti & Bulloni Zucchi", "Acciai Zampone",
]
SMALL_NAMES = ["Bar Sport", "Gommista", "Elettrauto", "Carrozzeria", "Ferramenta", "Autolavaggio", "Panini", "Lattoneria", "Verniciatura", "Officina"]

# Sheet-metal pastels of the loading-screen paintings: a wall colour with the stripes that go with it.
PALETTES = [
    ["#8ecac6", "#a9d9cc", "#f0b7b0", "#f4dfa6"],
    ["#b9dfb4", "#8fcdc0", "#f3e3a8", "#e9b3bd"],
    ["#eeb4b8", "#f5d3c0", "#a8d3da", "#c4b6dd"],
    ["#b8aedb", "#d3c5e6", "#a5d3d8", "#f1c3c2"],
    ["#f3dc9c", "#f7ebc4", "#f0b69c", "#a9d6bd"],
    ["#9cc9e6", "#c0dff0", "#f3d9a4", "#efb5b3"],
    ["#f0a58c", "#f6c9ae", "#f3e2b0", "#93c9c9"],
    ["#f3ead6", "#e5dcc6", "#9fcfd0", "#efb9a8"],
]
ACCENTS = ["#e8392b", "#2f6fdc", "#ffb703", "#24a866", "#ff7b25", "#8e5bd6"]

R = [round(float(v), 3) for v in Z.RECT]
# How far each square metre is from anything nothing may stand on: tarmac, the circuit's barrier line, water, the fence.
grid1 = Z.Raster(1.0)
with ThreadPoolExecutor() as pool:
    jobs = [pool.submit(f, *a) for f, a in (
        (grid1.road, ()), (grid1.dist, (Z.CIRCUIT,)), (grid1.dist, (Z.STREAM_S,)), (grid1.dist, (Z.POND_S, True)),
        (grid1.inside, (Z.POND_S,)), (grid1.inside, (Z.REGION,)), (grid1.dist, (Z.REGION, True)))]
    road, circuit, stream, pond, in_pond, in_region, to_fence = (j.result() for j in jobs)
to_road, to_circuit, to_stream = -road, circuit - Z.WALL, stream - Z.STREAM_HALF - Z.STREAM_BANK
to_pond = np.where(in_pond, -1, pond - Z.POND_BANK)
free = np.minimum.reduce([to_road, to_circuit, to_stream, to_pond])


def look(grid, x, z, default=-1.0):
    i, j = int(z - Z.RECT[1]), int(x - Z.RECT[0])
    return float(grid[i, j]) if 0 <= i < grid.shape[0] and 0 <= j < grid.shape[1] else default


def rect_points(b, x0, z0, x1, z1, step=2.0):
    lx, lz = np.meshgrid(np.linspace(x0, x1, max(2, int((x1 - x0) / step) + 1)), np.linspace(z0, z1, max(2, int((z1 - z0) / step) + 1)))
    return Z.to_world(b, lx.ravel(), lz.ravel())


def rect_min(grid, b, x0, z0, x1, z1):
    x, z = rect_points(b, x0, z0, x1, z1)
    i, j = (z - Z.RECT[1]).astype(int), (x - Z.RECT[0]).astype(int)
    ok = (i >= 0) & (i < grid.shape[0]) & (j >= 0) & (j < grid.shape[1])
    return float(grid[i[ok], j[ok]].min()) if ok.all() else -1.0


yards, buildings, drives = [], [], []


def sub_box(b, x0, z0, x1, z1):
    x, z = Z.to_world(b, (x0 + x1) / 2, (z0 + z1) / 2)
    return dict(x=float(x), z=float(z), yaw=b["yaw"], hw=(x1 - x0) / 2, hd=(z1 - z0) / 2)


def apart(b, x0, z0, x1, z1, gap):
    """Is this yard clear of every other one?"""
    x, z = rect_points(b, x0, z0, x1, z1, 3.0)
    me = sub_box(b, x0, z0, x1, z1)
    for y in yards:
        if math.hypot(y["x"] - me["x"], y["z"] - me["z"]) > math.hypot(y["hw"], y["hd"]) + math.hypot(me["hw"], me["hd"]) + gap:
            continue
        if Z.box_dist(y, x, z).min() < gap:
            return False
        c = [Z.to_world(y, sx * y["hw"], sz * y["hd"]) for sx in (-1, 1) for sz in (-1, 1)]
        if min(float(Z.box_dist(me, a, q)) for a, q in c) < gap:
            return False
    return True


def yard_of(w, d, big):
    side, back, front = (6, 5, 13) if big else (4, 3, 8)
    return -w / 2 - side, -d / 2 - back, w / 2 + side, d / 2 + front


def fits(b, w, d, big):
    y = yard_of(w, d, big)
    return rect_min(free, b, *y) > 1.2 and rect_min(np.where(in_region, to_fence, -1), b, *y) > 4 and apart(b, *y, 1.5)


STREET_LINES = Z.MAIN + Z.SIDE


def facing(x, z, yaw):
    """Turn a footprint by quarters so that its front looks at the nearest street."""
    best = min(((Z.line_dist(np.float32(x), np.float32(z), l)) for l in STREET_LINES), key=lambda r: float(r[0]))
    tx, tz = float(best[1]) - x, float(best[2]) - z
    k = max(range(4), key=lambda k: math.sin(yaw + k * math.pi / 2) * tx + math.cos(yaw + k * math.pi / 2) * tz)
    return yaw + k * math.pi / 2, k % 2 == 1


def add(x, z, yaw, w, d, tone):
    area = w * d
    size = "big" if area > 2200 else "mid" if area > 650 else "small"
    big = size != "small"
    b = dict(x=round(x, 2), z=round(z, 2), yaw=round(yaw, 4), w=round(w, 1), d=round(d, 1), size=size)
    n = len(buildings)
    b["pal"] = (n * 3 + rnd.randrange(3)) % len(PALETTES)
    b["accent"] = rnd.choice(ACCENTS)
    b["seed"] = n * 7919 + 11
    short = min(w, d)
    if size == "small":
        b["kind"], b["h"] = rnd.choice(["gable", "gable", "mono", "gable"]), round(rnd.uniform(4.6, 6.2), 1)
    elif size == "mid":
        b["kind"], b["h"] = rnd.choice(["gable", "gable", "barrel", "mono", "saw"] if short < 34 else ["gable", "saw", "twin"]), round(rnd.uniform(6.5, 8.5), 1)
    else:
        b["kind"], b["h"] = rnd.choice(["saw", "twin", "saw", "flat"]), round(rnd.uniform(8.5, 11.5), 1)
    if tone == 1:
        b["kind"] = "flat"
        b["office"] = True
    b["stripes"] = rnd.random() < (0.75 if size == "small" else 0.55 if size == "mid" else 0.4)
    # Things that stick out and that the car can hit.
    if big and w > 26 and rnd.random() < 0.7:
        aw = round(min(15, w * 0.34), 1)
        side = rnd.choice((-1, 1))
        b["annex"] = dict(x=round(side * (w / 2 - aw / 2 - 1), 2), w=aw, d=6.0, h=round(min(b["h"] - 1.4, 6.6), 1))
    if size == "big" and rnd.random() < 0.45:
        b["chimney"] = dict(x=round(-w / 2 + 5, 2), z=round(-d / 2 - 2.6, 2), r=1.35, h=round(b["h"] + 11, 1))
    if big and rnd.random() < 0.38:
        b["silos"] = dict(side=rnd.choice((-1, 1)), z=round(rnd.uniform(-d / 2 + 6, 0), 1), n=2, r=2.1, h=round(b["h"] + 1.5, 1))
    y = yard_of(w, d, big)
    b["yard"] = [round(v, 2) for v in y]
    buildings.append(b)
    yards.append(sub_box(b, *y))
    return b


# The map's own footprints, biggest first, shrunk until their yard fits.
for f in sorted(Z.trace["buildings"], key=lambda f: -f["w"] * f["d"]):
    yaw, turned = facing(f["x"], f["z"], f["yaw"])
    w0, d0 = (f["d"], f["w"]) if turned else (f["w"], f["d"])
    done = False
    for k in (0.86, 0.78, 0.7, 0.6, 0.5, 0.4):
        w, d = max(9, w0 * k), max(9, d0 * k)
        for back in (0, 4, 8, 14, 20):  # step away from the street if need be
            x, z = f["x"] - math.sin(yaw) * back, f["z"] - math.cos(yaw) * back
            b = dict(x=x, z=z, yaw=yaw)
            if fits(b, w, d, w * d > 650):
                add(x, z, yaw, w, d, f["tone"])
                done = True
                break
        if done:
            break
traced = len(buildings)

# Smaller sheds in the gaps along the streets, with room left for grass and trees.
for line, half in [(l, Z.MAIN_HALF) for l in Z.MAIN] + [(l, Z.SIDE_HALF) for l in Z.SIDE]:
    p = Z.resample(line, 9.0)
    for i in range(1, len(p) - 1):
        t = p[i + 1] - p[i - 1]
        t /= np.hypot(*t)
        for side in (-1, 1):
            if rnd.random() < 0.42:
                continue
            n = np.array([t[1], -t[0]]) * side
            for w, d in rnd.sample([(30, 24), (22, 16), (26, 34), (15, 12), (18, 24)], 4):
                off = half + (9 if half > 6 else 3) + 13 + d / 2 - (0 if w * d > 650 else 5)
                x, z = p[i] + n * off
                yaw = math.atan2(-n[0], -n[1])
                if fits(dict(x=x, z=z, yaw=yaw), w, d, w * d > 650):
                    add(float(x), float(z), yaw, w, d, 0)
                    break

# Names: the big fronts first, then the little trades.
named = [b for b in sorted(buildings, key=lambda b: -b["w"] * b["d"]) if b["size"] != "small" and b["w"] > 17]
for b, name in zip(named, NAMES):
    b["name"] = name
little = [b for b in buildings if b["size"] == "small" and b["w"] >= 12]
rnd.shuffle(little)
for b, name in zip(little, SMALL_NAMES * 2):
    b["name"] = name

# A drive from each yard to its street.
for b in buildings:
    x0, z0, x1, z1 = b["yard"]
    wide = 9 if b["size"] != "small" else 5.5
    for cx in (0, (x0 + x1) / 4, -(x0 + x1) / 4, x0 + wide / 2 + 1, x1 - wide / 2 - 1):
        for reach in np.arange(2, 46, 1.0):
            x, z = Z.to_world(b, cx, z1 + reach)
            if look(to_road, x, z, 1) < -1.5:
                run = sub_box(b, cx - wide / 2, z1 - 1, cx + wide / 2, z1 + reach)
                px_, pz_ = rect_points(b, cx - wide / 2, z1 + 1, cx + wide / 2, z1 + reach)
                if all(Z.box_dist(y, px_, pz_).min() > 0.5 for y in yards if y is not yards[buildings.index(b)] and math.hypot(y["x"] - x, y["z"] - z) < 160):
                    drives.append(run)
                    b["drive"] = round(cx, 2)
                break
        if "drive" in b:
            break

# ---------------------------------------------------------------- things in the yards

props, boxes, posts = [], [], []


def box_solid(b):
    boxes.append([round(b["x"], 2), round(b["z"], 2), round(b["yaw"], 4), round(b["hw"], 2), round(b["hd"], 2)])


HALF = {"container": (3.05, 1.22), "truck": (1.35, 4.6), "van": (1.0, 2.5), "car": (0.8, 1.75), "skip": (1.7, 1.0), "forklift": (0.65, 1.3), "tank": (1.5, 3.0),
        "pallets": (0.6, 0.6), "crates": (0.9, 0.7), "pipes": (0.9, 3.0), "spool": (0.7, 0.7)}
SOLID = {"container", "truck", "van", "car", "skip", "forklift", "tank", "pallets", "crates", "pipes", "spool"}


def prop(kind, b, lx, lz, turn=0.0, tint=None, layer=None):
    x, z = Z.to_world(b, lx, lz)
    p = [kind, round(float(x), 2), round(float(z), 2), round(b["yaw"] + turn, 3), tint if tint is not None else rnd.randrange(8)]
    props.append(p)
    if kind in SOLID:
        hw, hd = HALF[kind]
        box_solid(dict(x=p[1], z=p[2], yaw=p[3], hw=hw, hd=hd))


for b in buildings:
    w, d, big = b["w"], b["d"], b["size"] != "small"
    box_solid(dict(x=b["x"], z=b["z"], yaw=b["yaw"], hw=w / 2, hd=d / 2))
    if "annex" in b:
        a = b["annex"]
        box_solid(sub_box(b, a["x"] - a["w"] / 2, d / 2, a["x"] + a["w"] / 2, d / 2 + a["d"]))
    if "chimney" in b:
        x, z = Z.to_world(b, b["chimney"]["x"], b["chimney"]["z"])
        posts.append([round(float(x), 2), round(float(z), 2), 1.5])
    if "silos" in b:
        s = b["silos"]
        for i in range(s["n"]):
            x, z = Z.to_world(b, s["side"] * (w / 2 + s["r"] + 0.6), s["z"] + i * (2 * s["r"] + 0.5))
            posts.append([round(float(x), 2), round(float(z), 2), s["r"] + 0.1])
    x0, z0, x1, z1 = b["yard"]
    drive = b.get("drive", 0)
    # Along the two sides and the back, then the front corners; the way to the doors stays open.
    slots = []
    for side in (-1, 1):
        if "silos" in b and b["silos"]["side"] == side:
            continue
        lane = side * (w / 2 + (abs(x0) - w / 2) * 0.55)
        for lz in np.arange(-d / 2 + 3, d / 2 - 2, 7.5 if big else 6):
            slots.append((lane, float(lz), "side"))
    for sx in (-1, 1):
        cx = sx * ((x1 - x0) / 2 - 3.2)
        if abs(cx - drive) > (9 if big else 6):
            slots.append((cx, z1 - 4.5, "corner"))
    for lx, lz, where in slots:
        if rnd.random() < 0.38:
            continue
        if where == "side":
            kind = rnd.choice(["container", "container", "pallets", "crates", "pipes", "barrels", "skip", "spool", "tyres", "tank"] if big else ["pallets", "crates", "barrels", "tyres", "car", "spool"])
            turn = math.pi / 2 if kind == "container" else 0
            if kind == "container" and abs(x0) - w / 2 < 4.5:
                kind, turn = "pallets", 0
        else:
            kind, turn = rnd.choice(["truck", "van", "car", "container", "forklift", "crates"] if big else ["car", "car", "van", "barrels"]), rnd.uniform(-0.06, 0.06)
            if kind == "container":
                turn = 0
            if kind == "truck":
                lz -= 1.5
        prop(kind, b, lx + rnd.uniform(-0.2, 0.2), lz + rnd.uniform(-0.5, 0.5), turn + (0 if kind in ("container", "truck") else rnd.uniform(-0.12, 0.12)))
        if where == "side" and kind in ("pallets", "crates") and rnd.random() < 0.6:
            prop(rnd.choice(["barrels", "cartons"]), b, lx + rnd.uniform(-0.3, 0.3), lz + 2.0, rnd.uniform(-0.5, 0.5))
    # A row of the locals' own little cars in front of the offices.
    if big and "annex" in b:
        a = b["annex"]
        for i in range(rnd.randrange(1, 4)):
            lx = a["x"] - a["w"] / 2 + 2 + i * 3.1
            if abs(lx - drive) > 6 and lx < a["x"] + a["w"] / 2:
                prop("car", b, lx, z1 - 3.2, math.pi if rnd.random() < 0.3 else 0)

# ---------------------------------------------------------------- along the streets

building_boxes = [dict(x=b["x"], z=b["z"], yaw=b["yaw"], hw=b["w"] / 2, hd=b["d"] / 2) for b in buildings]


def paved_dist(x, z):
    """Distance to the nearest yard or drive."""
    near = [y for y in yards + drives if math.hypot(y["x"] - x, y["z"] - z) < 170]
    return min((float(Z.box_dist(y, x, z)) for y in near), default=99.0)


def wall_dist(x, z):
    near = [y for y in building_boxes if math.hypot(y["x"] - x, y["z"] - z) < 150]
    return min((float(Z.box_dist(y, x, z)) for y in near), default=99.0)


lamps, poles, signs, delineators = [], [], [], []


def spaced(p, items, gap):
    return all(math.hypot(p[0] - q[0], p[1] - q[1]) > gap for q in items)


for line, half in [(l, Z.MAIN_HALF) for l in Z.MAIN] + [(l, Z.SIDE_HALF) for l in Z.SIDE]:
    main = half > 6
    step = 34 if main else 30
    p = Z.resample(line, step)
    for i in range(1, len(p) - 1):
        t = p[i + 1] - p[i - 1]
        t /= np.hypot(*t)
        side = 1 if (i % 2 or not main) else -1
        n = np.array([t[1], -t[0]]) * side
        for off in ((14.2, 15.5) if main else (6.2, 14.4)):
            x, z = p[i] + n * off
            if look(free, x, z) > 0.8 and look(to_road, x, z) > 1.2 and wall_dist(x, z) > 1.5 and spaced((x, z), lamps, 16) and look(in_region.astype(float), x, z) > 0.5:
                lamps.append((round(float(x), 2), round(float(z), 2), round(math.atan2(-n[0], -n[1]), 3)))
                posts.append([lamps[-1][0], lamps[-1][1], 0.16])
                break
    # White plastic marker posts, the kind that line every road of the plain.
    if main:
        q = Z.resample(line, 24)
        for i in range(1, len(q) - 1):
            t = q[i + 1] - q[i - 1]
            t /= np.hypot(*t)
            for side in (-1, 1):
                n = np.array([t[1], -t[0]]) * side
                x, z = q[i] + n * (half + 1.3)
                if look(to_road, x, z) > 0.9 and paved_dist(x, z) > 1.0 and look(to_stream, x, z) > 1:
                    delineators.append((round(float(x), 2), round(float(z), 2), round(math.atan2(t[0], t[1]) + (math.pi if side < 0 else 0), 3)))

# Power line down the upper avenue: concrete poles, wired one to the next.
p = Z.resample(Z.MAIN[0], 46)
for i in range(1, len(p) - 1):
    t = p[i + 1] - p[i - 1]
    t /= np.hypot(*t)
    for off in (17.5, 20, 15.2):
        x, z = p[i] + np.array([t[1], -t[0]]) * off
        if look(free, x, z) > 1 and wall_dist(x, z) > 3 and spaced((x, z), lamps, 4):
            poles.append((round(float(x), 2), round(float(z), 2), round(math.atan2(t[0], t[1]), 3)))
            posts.append([poles[-1][0], poles[-1][1], 0.24])
            break

# Road signs where side streets meet the avenues.
for l in Z.SIDE:
    for end, nxt in ((l[0], l[1]), (l[-1], l[-2])):
        t = (nxt - end) / np.hypot(*(nxt - end))
        n = np.array([t[1], -t[0]])
        for along, off, kind in ((15.5, -6.2, "stop"), (19, 6.4, "limit")):
            x, z = end + t * along + n * off
            if look(free, x, z) > 0.4 and wall_dist(x, z) > 1:
                signs.append((kind, round(float(x), 2), round(float(z), 2), round(math.atan2(t[0], t[1]) + (0 if kind == "stop" else math.pi), 3)))
                posts.append([signs[-1][1], signs[-1][2], 0.1])

# Billboards on the verges, turned to whoever drives towards them.
billboards = []
for k, line in enumerate(Z.MAIN):
    q = Z.resample(line, 10)
    since = 9
    for i in range(3, len(q) - 3):
        t = q[i + 1] - q[i - 1]
        t /= np.hypot(*t)
        since += 1
        for side in rnd.sample((-1, 1), 2):
            n = np.array([t[1], -t[0]]) * side
            x, z = q[i] + n * 20.5
            if since < 13 or len(billboards) >= 10 or look(free, x, z) < 4 or wall_dist(x, z) < 7 or paved_dist(x, z) < 5.5 or not spaced((x, z), lamps, 6) or not spaced((x, z), poles, 6) or look(in_region.astype(float), x, z) < 0.5:
                continue
            a = -t if (i // 7 + k) % 2 else t  # which way the traffic it talks to comes from
            face = a * 0.86 - n * 0.5
            billboards.append((len(billboards), round(float(x), 2), round(float(z), 2), round(math.atan2(face[0], face[1]), 3)))
            box_solid(dict(x=float(x), z=float(z), yaw=billboards[-1][3], hw=3.6, hd=0.35))
            since = 0

# The fence round the zone; floats on the water, barriers where the road is closed.
fence = []
q = Z.resample(Z.REGION, 3.0, closed=True)
wets = Z.water_depth_t(*q.T.astype(np.float32))
for a, c, w0, w1 in zip(q[:-1], q[1:], wets[:-1], wets[1:]):
    m, d = (a + c) / 2, c - a
    yaw = round(math.atan2(-d[1], d[0]), 4)
    kind = "block" if look(to_road, m[0], m[1], 9) < 1.4 else "buoy" if max(w0, w1) > 0.35 else "fence"
    fence.append((kind, round(float(m[0]), 2), round(float(m[1]), 2), yaw, len(fence) % 2))

# ---------------------------------------------------------------- trees

trees = []
CROWN = {"plane": 6.0, "poplar": 3.0, "willow": 4.4}
grid = {}


to_motorway = Z.Raster(1.0, reach=64.0).dist(Z.VIADUCT)


def under_motorway(x, z, clear):
    return look(to_motorway, x, z, 99) < Z.VIADUCT_HALF + clear


def plant(kind, x, z, lo, hi, gap):
    s = rnd.uniform(lo, hi)
    r = CROWN[kind] * s
    if look(free, x, z, 9) < 1.2 or look(to_fence, x, z, 99) < 1.5:
        return False
    if paved_dist(x, z) < 1.0 or wall_dist(x, z) < r * 0.8:
        return False
    if not spaced((x, z), lamps, 2.5) or not spaced((x, z), poles, 2.5) or not spaced((x, z), [b[1:3] for b in billboards], r + 4) or under_motorway(x, z, r + 2):
        return False
    key = (int(x // 12), int(z // 12))
    for a in range(-1, 2):
        for c in range(-1, 2):
            for q in grid.get((key[0] + a, key[1] + c), ()):
                if math.hypot(q[0] - x, q[1] - z) < gap:
                    return False
    grid.setdefault(key, []).append((x, z))
    trees.append((kind, round(float(x), 2), round(float(z), 2), round(rnd.uniform(0, 6.28), 2), round(s, 3)))
    return True


# Willows by the pond, planes behind them.
ring = Z.resample(Z.POND_S, 4, True)
c = Z.POND_S.mean(0)
for kind, lo, hi, gap, tries in (("willow", 6, 13, 9, 220), ("plane", 17, 44, 12, 200)):
    for _ in range(tries):
        q = ring[rnd.randrange(len(ring))]
        out = (q - c) / np.hypot(*(q - c))
        plant(kind, *(q + out * rnd.uniform(lo, hi) + [rnd.uniform(-3, 3), rnd.uniform(-3, 3)]), 0.8, 1.2, gap)
# Poplars in rows along the stream, a willow now and then.
s = Z.resample(Z.STREAM_S, 7)
for i in range(1, len(s) - 1):
    t = s[i + 1] - s[i - 1]
    t /= np.hypot(*t)
    for side in (-1, 1):
        n = np.array([t[1], -t[0]]) * side
        if rnd.random() < 0.1:
            plant("willow", *(s[i] + n * 12.5), 0.8, 1.05, 6)
        elif rnd.random() < 0.82:
            plant("poplar", *(s[i] + n * 13.5), 0.85, 1.1, 5)
# Avenues lined with planes and poplars.
for k, l in enumerate(Z.MAIN):
    q = Z.resample(l, 15)
    for i in range(1, len(q) - 1):
        t = q[i + 1] - q[i - 1]
        t /= np.hypot(*t)
        for side in (-1, 1):
            n = np.array([t[1], -t[0]]) * side
            kind = "plane" if (i // 6 + k + (side > 0)) % 3 else "poplar"
            plant(kind, *(q[i] + n * rnd.uniform(17.5, 19.5)), 0.62, 0.82, 11)
# Clumps in the green left between the yards.
lined = len(trees)
for _ in range(2600):
    if len(trees) > lined + 230:
        break
    x, z = rnd.uniform(-1180, 680), rnd.uniform(-560, 330)
    if look(in_region.astype(float), x, z) < 0.5:
        continue
    kind = rnd.choice(["plane", "poplar", "poplar"])
    if plant(kind, x, z, 0.7, 1.1, 10) and kind == "poplar":
        a = rnd.uniform(0, 6.28)
        for j in range(1, rnd.randrange(2, 5)):
            plant("poplar", x + math.cos(a) * 6 * j, z + math.sin(a) * 6 * j, 0.75, 1.1, 5)
inside_trees = len(trees)
# Hay bales out on the big meadow.
for _ in range(400):
    if sum(p[0] == "bale" for p in props) >= 34:
        break
    x, z = rnd.uniform(-1050, 100), rnd.uniform(-420, 60)
    if look(in_region.astype(float), x, z) > 0.5 and look(to_fence, x, z) > 6 and look(free, x, z) > 14 and paved_dist(x, z) > 10 and all(math.hypot(t[1] - x, t[2] - z) > 6 for t in trees):
        yaw = rnd.uniform(0, 3.1)
        props.append(["bale", round(x, 2), round(z, 2), round(yaw, 3), 0])
        posts.append([round(x, 2), round(z, 2), 0.85])

# ---------------------------------------------------------------- the countryside past the fence

far = []


def countryside(kind, x, z, yaw, clear=22):
    ok = look(to_stream, x, z, 99) > clear and (look(in_region.astype(float), x, z, 0) < 0.5) and look(to_fence, x, z, 99) > clear and not under_motorway(x, z, 26)
    if ok:
        far.append((kind, x, z, yaw))
    return ok


# Crops in long blocks, as in the painted skies: strips of gold and green.
fields = []


def field(x, z, yaw, hw, hd):
    b = dict(x=x, z=z, yaw=yaw)
    px_, pz_ = rect_points(b, -hw, -hd, hw, hd, 6.0)
    if any(look(in_region.astype(float), a, q, 0) > 0.5 or look(to_stream, a, q, 99) < 16 or look(to_road, a, q, 99) < 5 or look(to_fence, a, q, 99) < 7 for a, q in zip(px_, pz_)):
        return False
    me = dict(b, hw=hw, hd=hd)
    if any(under_motorway(a, q, 6) for a, q in zip(px_, pz_)):
        return False
    if any(Z.box_dist(dict(zip(("x", "z", "yaw", "hw", "hd"), f)), px_, pz_).min() < 5 or Z.box_dist(me, *rect_points(dict(x=f[0], z=f[1], yaw=f[2]), -f[3], -f[4], f[3], f[4], 6.0)).min() < 5 for f in fields):
        return False
    if any(float(Z.box_dist(me, f[1], f[2])) < 34 for f in far):
        return False
    fields.append([round(x, 1), round(z, 1), round(yaw, 3), hw, hd, rnd.randrange(1000)])
    return True


for kind, x, z, yaw in (
    ("cascina", -640, -345, 0.5), ("cascina", 60, -590, -0.3), ("cascina", -1250, -60, 1.3), ("cascina", 610, 30, 1.0),
    ("church", -330, 372, 3.0), ("houses", -455, 385, 3.1), ("houses", -215, 372, 3.2), ("houses", 90, 372, 3.0), ("houses", -650, 370, 3.14),
    ("watertower", -330, -430, 0.0), ("houses", 330, 330, 2.7), ("cascina", -900, -260, 0.2), ("watertower", 640, 160, 0.0),
):
    if not countryside(kind, x, z, yaw):
        print("no room for", kind, x, z)
for _ in range(1500):
    if len(fields) >= 34:
        break
    q = Z.REGION[rnd.randrange(len(Z.REGION))]
    out = q - np.array([-250.0, -100.0])
    out /= np.hypot(*out)
    x, z = q + out * rnd.uniform(30, 260) + [rnd.uniform(-150, 150), rnd.uniform(-40, 40)]
    field(float(x), float(z), rnd.choice([-0.35, -0.42, 1.2, 0.1]), rnd.choice([18, 24, 32]), rnd.choice([34, 48, 60]))
for _ in range(900):
    if len(trees) - inside_trees > 330:
        break
    a = rnd.uniform(0, 6.28)
    q = Z.REGION[rnd.randrange(len(Z.REGION))]
    out = q - np.array([-250.0, -100.0])
    out /= np.hypot(*out)
    x, z = q + out * rnd.uniform(14, 330) + [rnd.uniform(-120, 120), rnd.uniform(-60, 60)]
    if look(in_region.astype(float), x, z, 0) > 0.5 or any(math.hypot(f[1] - x, f[2] - z) < 42 for f in far) or any(float(Z.box_dist(dict(zip(("x", "z", "yaw", "hw", "hd"), f)), x, z)) < 8 for f in fields):
        continue
    if rnd.random() < 0.6:  # rows of poplars between the fields
        for j in range(rnd.randrange(5, 13)):
            plant("poplar", x + math.cos(a) * 8 * j, z + math.sin(a) * 8 * j, 0.8, 1.15, 6)
    else:
        plant("plane", x, z, 0.8, 1.2, 12)
for kind, x, z, _, s in trees:
    if look(in_region.astype(float), x, z, 0) > 0.5:
        posts.append([x, z, round((0.62 if kind == "plane" else 0.42) * s, 2)])

# The culvert's parapets, both sides of the road.
for x, z, yaw, hw, hd in Z.BRIDGES:
    b = dict(x=x, z=z, yaw=yaw)
    for side in (-1, 1):
        box_solid(sub_box(b, side * (hw - 0.35) - 0.3, -hd + 1.5, side * (hw - 0.35) + 0.3, hd - 1.5))

r2 = lambda b: [round(b["x"], 2), round(b["z"], 2), round(b["yaw"], 4), round(b["hw"], 2), round(b["hd"], 2)]
plan = dict(note="Generated by art/plan.py. Do not edit by hand.", rect=R, palettes=PALETTES, buildings=buildings, yards=[r2(y) for y in yards],
            drives=[r2(y) for y in drives], props=props, lamps=lamps, poles=poles, signs=signs, billboards=billboards, fence=fence, delineators=delineators, trees=trees, far=far, fields=fields, bridges=Z.BRIDGES, solids=dict(boxes=boxes, posts=posts))
(Z.MAPS / "plan.json").write_text(json.dumps(plan, separators=(",", ":")))
print(f"{len(buildings)} buildings ({traced} traced), {len(props)} props, {len(lamps)} lamps, {len(poles)} poles, {len(billboards)} billboards, {len(fence)} fence, {len(signs)} signs, {len(delineators)} markers, {len(trees)} trees, {len(far)} far, {len(drives)} drives")

if out := os.environ.get("PREVIEW"):  # a drawing of the plan, to check it at a glance
    from collections import Counter
    from PIL import Image, ImageDraw

    print(Counter(b["size"] + "/" + b["kind"] for b in buildings), Counter(p[0] for p in props))
    im = Image.new("RGB", (2048, 1088), "#86b456")
    a = np.asarray(im).copy()
    a[~in_region] = (150, 180, 110)
    a[to_road < 0] = (80, 82, 90)
    a[(to_stream < -2.5) | (to_pond < 0)] = (80, 150, 190)
    im = Image.fromarray(a)
    g = ImageDraw.Draw(im)
    at = lambda x, z: (x - Z.RECT[0], z - Z.RECT[1])
    quad = lambda b: [at(*Z.to_world(b, sx * b["hw"], sz * b["hd"])) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for y in yards + drives:
        g.polygon(quad(y), fill="#c9c6bd")
    for b, bb in zip(buildings, building_boxes):
        g.polygon(quad(bb), fill=PALETTES[b["pal"]][0], outline="#444444")
        x0, z0 = at(*Z.to_world(b, 0, b["d"] / 2))
        g.ellipse([x0 - 2, z0 - 2, x0 + 2, z0 + 2], fill="red")
    for t in trees:
        x, z = at(t[1], t[2])
        r = CROWN[t[0]] * t[4]
        g.ellipse([x - r, z - r, x + r, z + r], fill={"plane": "#3f7d2e", "poplar": "#5f9a35", "willow": "#a3b04a"}[t[0]])
    for x, z, _ in lamps:
        x, z = at(x, z)
        g.rectangle([x - 1, z - 1, x + 1, z + 1], fill="yellow")
    for f in fence:
        x, z = at(f[1], f[2])
        g.point([x, z], fill={"fence": "#5a3a20", "buoy": "red", "block": "blue"}[f[0]])
    for _, x, z, _ in billboards:
        x, z = at(x, z)
        g.rectangle([x - 3, z - 3, x + 3, z + 3], fill="magenta")
    g.line([at(*p) for p in Z.VIADUCT], fill="#a0a0a0", width=23)
    for p in props:
        x, z = at(p[1], p[2])
        g.rectangle([x - 2, z - 2, x + 2, z + 2], fill="#c03020")
    for f in far:
        x, z = at(f[1], f[2])
        g.rectangle([x - 10, z - 10, x + 10, z + 10], fill="#b05a30")
    for f in fields:
        g.polygon(quad(dict(zip(("x", "z", "yaw", "hw", "hd"), f))), fill="#d8b050")
    im.save(out)
