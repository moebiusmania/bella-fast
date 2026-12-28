/** Plane geometry on the ground: metres, x = east, z = south. */
export type XZ = readonly [number, number];

export const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
export const smoothstep = (x: number, a: number, b: number) => {
  const t = clamp((x - a) / (b - a), 0, 1);
  return t * t * (3 - 2 * t);
};
/** Framerate-independent approach: what is left of the way after `dt` at `rate` per second. */
export const ease = (rate: number, dt: number) => 1 - Math.exp(-rate * dt);
/** Heading that faces along (dx, dz). Forward is (-sin, -cos), as three.js cameras look. */
export const headingAlong = (dx: number, dz: number) => Math.atan2(-dx, -dz);

/** Corner cutting; must match chaikin() in art/zona.py, which shapes the ground. */
export function smooth(p: readonly XZ[], closed: boolean, rounds: number): XZ[] {
  let line = p.slice();
  for (let r = 0; r < rounds; r++) {
    const out: XZ[] = closed ? [] : [line[0]];
    for (let i = 0; i < line.length - (closed ? 0 : 1); i++) {
      const a = line[i];
      const b = line[(i + 1) % line.length];
      out.push([a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25], [a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75]);
    }
    if (!closed) out.push(line[line.length - 1]);
    line = out;
  }
  return line;
}

/** Distance from a point to a polyline; the nearest point goes to `near`. */
export function lineDist(x: number, z: number, line: readonly XZ[], closed = false, near?: { x: number; z: number }): number {
  let best = Infinity;
  for (let i = 0; i < line.length - (closed ? 0 : 1); i++) {
    const [ax, az] = line[i];
    const [bx, bz] = line[(i + 1) % line.length];
    const dx = bx - ax;
    const dz = bz - az;
    const t = clamp(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    const qx = ax + dx * t;
    const qz = az + dz * t;
    const d = (x - qx) ** 2 + (z - qz) ** 2;
    if (d < best) {
      best = d;
      if (near) (near.x = qx), (near.z = qz);
    }
  }
  return Math.sqrt(best);
}

export function inside(x: number, z: number, poly: readonly XZ[]): boolean {
  let odd = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, zi] = poly[i];
    const [xj, zj] = poly[j];
    if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) odd = !odd;
  }
  return odd;
}

/** Evenly spaced points, about `step` apart, ends included. */
export function resample(line: readonly XZ[], step: number, closed = false): XZ[] {
  const p = closed ? [...line, line[0]] : line;
  const s = [0];
  for (let i = 1; i < p.length; i++) s.push(s[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]));
  const n = Math.max(1, Math.round(s[s.length - 1] / step));
  const out: XZ[] = [];
  for (let k = 0, i = 1; k <= n; k++) {
    const at = (s[s.length - 1] * k) / n;
    while (i < p.length - 1 && s[i] < at) i++;
    const t = clamp((at - s[i - 1]) / (s[i] - s[i - 1] || 1), 0, 1);
    out.push([lerp(p[i - 1][0], p[i][0], t), lerp(p[i - 1][1], p[i][1], t)]);
  }
  return out;
}

/** Closed centripetal Catmull-Rom through the points; same curve as catmull() in art/zona.py. */
export function spline(p: readonly XZ[], per: number): XZ[] {
  const out: XZ[] = [];
  const n = p.length;
  for (let i = 0; i < n; i++) {
    const q = [-1, 0, 1, 2].map((k) => p[(i + k + n) % n]);
    const d = [0, 1, 2].map((k) => Math.max(Math.hypot(q[k + 1][0] - q[k][0], q[k + 1][1] - q[k][1]) ** 0.5, 1e-4));
    const tangents = [0, 1].map((c) => [
      ((q[1][c] - q[0][c]) / d[0] - (q[2][c] - q[0][c]) / (d[0] + d[1]) + (q[2][c] - q[1][c]) / d[1]) * d[1],
      ((q[2][c] - q[1][c]) / d[1] - (q[3][c] - q[1][c]) / (d[1] + d[2]) + (q[3][c] - q[2][c]) / d[2]) * d[1],
    ]);
    for (let k = 0; k < per; k++) {
      const t = k / per;
      const at = (c: 0 | 1) => {
        const [t1, t2] = tangents[c];
        return q[1][c] + t1 * t + (-3 * q[1][c] + 3 * q[2][c] - 2 * t1 - t2) * t * t + (2 * q[1][c] - 2 * q[2][c] + t1 + t2) * t ** 3;
      };
      out.push([at(0), at(1)]);
    }
  }
  return out;
}

/** Small seeded random generator (mulberry32), for things that must come out the same every time. */
export function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
