import type { Contact, Course, Pose } from './course';
import { headingAlong, resample, spline, type XZ } from './geom';

export const HALF_WIDTH = 7;
export const KERB_WIDTH = 1.2;
/** The barriers' line, from the centre of the road. */
export const WALL_OFFSET = 13;

export interface TrackPoint {
  /** Distance along the centreline from the start line. */
  s: number;
  /** Signed offset from it, positive to the left. */
  d: number;
}

/** Closed circuit, one sample every metre; increasing index is the driving direction, index 0 the start line. */
export class Track implements Course {
  readonly pts: readonly XZ[];
  /** Unit directions of travel. */
  readonly dir: readonly XZ[];
  readonly length: number;
  readonly step: number;
  private last = 0;

  constructor(layout: readonly XZ[]) {
    const p = resample(spline(layout, 400), 1, true);
    p.pop(); // the last repeats the first
    this.pts = p;
    const n = p.length;
    this.dir = p.map((_, i) => {
      const a = p[(i + n - 1) % n];
      const b = p[(i + 1) % n];
      const l = Math.hypot(b[0] - a[0], b[1] - a[1]);
      return [(b[0] - a[0]) / l, (b[1] - a[1]) / l];
    });
    this.length = p.reduce((s, a, i) => s + Math.hypot(p[(i + 1) % n][0] - a[0], p[(i + 1) % n][1] - a[1]), 0);
    this.step = this.length / n;
  }

  /** Signed radius of the bend at arc length s: positive turns left. */
  radiusAt(s: number): number {
    const a = this.dir[this.indexAt(s - 5)];
    const b = this.dir[this.indexAt(s + 5)];
    return -10 / Math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]);
  }

  indexAt(s: number): number {
    const n = this.pts.length;
    return ((Math.round(s / this.step) % n) + n) % n;
  }

  poseAt(s: number): Pose {
    const i = this.indexAt(s);
    return { x: this.pts[i][0], z: this.pts[i][1], heading: headingAlong(this.dir[i][0], this.dir[i][1]) };
  }

  project(x: number, z: number, out: TrackPoint = { s: 0, d: 0 }): TrackPoint {
    const n = this.pts.length;
    const far = (i: number) => (x - this.pts[i][0]) ** 2 + (z - this.pts[i][1]) ** 2;
    // Follow the road from where the last question was asked; look everywhere only when that leads nowhere.
    let i = this.last;
    let d = far(i);
    for (let moved = true; moved; ) {
      moved = false;
      for (const k of [(i + 1) % n, (i + n - 1) % n]) {
        const q = far(k);
        if (q < d) (i = k), (d = q), (moved = true);
      }
    }
    if (d > WALL_OFFSET ** 2) {
      for (let k = 0; k < n; k++) {
        const q = far(k);
        if (q < d) (i = k), (d = q);
      }
    }
    this.last = i;
    const [tx, tz] = this.dir[i];
    const dx = x - this.pts[i][0];
    const dz = z - this.pts[i][1];
    out.s = (((i * this.step + dx * tx + dz * tz) % this.length) + this.length) % this.length;
    out.d = dx * tz - dz * tx;
    return out;
  }

  private at: TrackPoint = { s: 0, d: 0 };

  paved(x: number, z: number): boolean {
    return Math.abs(this.project(x, z, this.at).d) <= HALF_WIDTH + KERB_WIDTH;
  }

  contact(x: number, z: number, r: number, out: Contact): boolean {
    const { d } = this.project(x, z, this.at);
    const depth = Math.abs(d) - (WALL_OFFSET - r);
    if (depth <= 0) return false;
    const [tx, tz] = this.dir[this.last];
    const side = Math.sign(d);
    out.nx = -tz * side;
    out.nz = tx * side;
    out.depth = depth;
    return true;
  }

  height(): number {
    return 0;
  }

  wet(): boolean {
    return false;
  }
}
