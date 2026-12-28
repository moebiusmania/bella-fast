import { inside, lineDist, type XZ } from './geom';

/** Where a wall pushes the car: unit normal out of the wall, and how far to move along it. */
export interface Contact {
  nx: number;
  nz: number;
  depth: number;
}

export interface Pose {
  x: number;
  z: number;
  heading: number;
}

/** What the car drives on. The car knows nothing else about the world. */
export interface Course {
  /** Hard ground: full grip and speed. */
  paved(x: number, z: number): boolean;
  /** Deepest overlap of a circle at (x, z) with a wall, written to `out`; false when clear. */
  contact(x: number, z: number, r: number, out: Contact): boolean;
  /** Height of the ground, or of the water's surface. */
  height(x: number, z: number): number;
  /** On the water itself, past the waterline. */
  wet(x: number, z: number): boolean;
}

/** Box standing on the ground: centre, yaw about +Y as in three.js, half sizes. */
export type Box = readonly [x: number, z: number, yaw: number, hw: number, hd: number];
export type Post = readonly [x: number, z: number, r: number];
export interface Street {
  line: readonly XZ[];
  half: number;
}

/** Signed distance to a box, negative inside. */
export function boxDist([bx, bz, yaw, hw, hd]: Box, x: number, z: number): number {
  const c = Math.cos(yaw);
  const s = Math.sin(yaw);
  const u = Math.abs((x - bx) * c - (z - bz) * s) - hw;
  const v = Math.abs((x - bx) * s + (z - bz) * c) - hd;
  return Math.hypot(Math.max(u, 0), Math.max(v, 0)) + Math.min(Math.max(u, v), 0);
}

const CELL = 24;

/** Things sorted into squares of ground, so that only the few around the car are looked at. */
class Cells<T> {
  private cells = new Map<number, T[]>();
  private key = (i: number, j: number) => (i + 512) * 1024 + j + 512;

  constructor(items: Iterable<T>, reach: (t: T) => { x: number; z: number; r: number }) {
    for (const t of items) {
      const { x, z, r } = reach(t);
      for (let i = Math.floor((x - r) / CELL); i <= Math.floor((x + r) / CELL); i++)
        for (let j = Math.floor((z - r) / CELL); j <= Math.floor((z + r) / CELL); j++) {
          const k = this.key(i, j);
          const cell = this.cells.get(k);
          if (cell) cell.push(t);
          else this.cells.set(k, [t]);
        }
    }
  }

  at(x: number, z: number): readonly T[] {
    return this.cells.get(this.key(Math.floor(x / CELL), Math.floor(z / CELL))) ?? [];
  }
}

export interface OpenCourseParts {
  streets: readonly Street[];
  /** The turning circle: tarmac between two radii. */
  rings?: readonly { x: number; z: number; inner: number; outer: number }[];
  /** Concrete yards and drives. */
  yards?: readonly Box[];
  boxes?: readonly Box[];
  posts?: readonly Post[];
  water?: Pick<Course, 'height' | 'wet'>;
  /** The car stays inside this outline. */
  fence: readonly XZ[];
}

const MARGIN = 3; // more than any circle that is ever tested
const near = { x: 0, z: 0 };

/** Free roaming: no circuit, only the town's own walls. */
export class OpenCourse implements Course {
  private boxes: Cells<Box>;
  private yards: Cells<Box>;
  private posts: Cells<Post>;
  private kerbs: Cells<{ a: XZ; b: XZ; half: number }>;

  constructor(private p: OpenCourseParts) {
    const round = (b: Box) => ({ x: b[0], z: b[1], r: Math.hypot(b[3], b[4]) + MARGIN });
    this.boxes = new Cells(p.boxes ?? [], round);
    this.yards = new Cells(p.yards ?? [], round);
    this.posts = new Cells(p.posts ?? [], ([x, z, r]) => ({ x, z, r: r + MARGIN }));
    // Streets in short pieces, or each would fill the square around its whole length.
    const pieces = p.streets.flatMap(({ line, half }) =>
      line.slice(1).flatMap((b, i) => {
        const a = line[i];
        const n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / CELL) || 1;
        const at = (k: number): XZ => [a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n];
        return Array.from({ length: n }, (_, k) => ({ a: at(k), b: at(k + 1), half }));
      }),
    );
    this.kerbs = new Cells(pieces, ({ a, b, half }) => ({ x: (a[0] + b[0]) / 2, z: (a[1] + b[1]) / 2, r: Math.hypot(b[0] - a[0], b[1] - a[1]) / 2 + half + 1 }));
  }

  height(x: number, z: number): number {
    return this.p.water?.height(x, z) ?? 0;
  }

  wet(x: number, z: number): boolean {
    return this.p.water?.wet(x, z) ?? false;
  }

  paved(x: number, z: number): boolean {
    if (this.wet(x, z)) return false;
    return (
      this.kerbs.at(x, z).some(({ a, b, half }) => lineDist(x, z, [a, b]) <= half + 0.5) ||
      this.yards.at(x, z).some((y) => boxDist(y, x, z) <= 0.3) ||
      (this.p.rings ?? []).some((r) => Math.hypot(x - r.x, z - r.z) <= r.outer + 0.5)
    );
  }

  contact(x: number, z: number, r: number, out: Contact): boolean {
    out.depth = 0;
    const take = (nx: number, nz: number, depth: number) => {
      if (depth <= out.depth) return;
      const l = Math.hypot(nx, nz) || 1;
      out.nx = nx / l;
      out.nz = nz / l;
      out.depth = depth;
    };
    for (const [bx, bz, yaw, hw, hd] of this.boxes.at(x, z)) {
      const c = Math.cos(yaw);
      const s = Math.sin(yaw);
      const u = (x - bx) * c - (z - bz) * s;
      const v = (x - bx) * s + (z - bz) * c;
      let lu = u - Math.max(-hw, Math.min(hw, u));
      let lv = v - Math.max(-hd, Math.min(hd, v));
      let depth: number;
      if (lu === 0 && lv === 0) {
        // The centre is in the wall: out through the nearest side.
        const pu = hw - Math.abs(u);
        const pv = hd - Math.abs(v);
        [lu, lv, depth] = pu < pv ? [Math.sign(u) || 1, 0, pu + r] : [0, Math.sign(v) || 1, pv + r];
      } else {
        depth = r - Math.hypot(lu, lv);
      }
      take(lu * c + lv * s, -lu * s + lv * c, depth);
    }
    for (const [px, pz, pr] of this.posts.at(x, z)) take(x - px, z - pz, pr + r - Math.hypot(x - px, z - pz));
    const d = lineDist(x, z, this.p.fence, true, near);
    if (!inside(x, z, this.p.fence)) take(near.x - x, near.z - z, d + r);
    else take(x - near.x, z - near.z, r - d);
    return out.depth > 0;
  }
}
