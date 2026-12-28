import * as THREE from 'three';
import { seeded } from '../sim/geom';

const LEAF_LAYER = 12;

/** Covers a tree's crown with leaves: folded kites that keep the crown's own soft shading, so it reads as a fluffy
 *  mass with a leafy edge and not as confetti. */
export function withLeaves(g: THREE.BufferGeometry, count: number, size: number, hang: number): THREE.BufferGeometry {
  const rnd = seeded(count);
  const pos = g.getAttribute('position');
  const nor = g.getAttribute('normal');
  const paint = g.getAttribute('paint');
  const metres = g.getAttribute('metres');
  const seen = g.getAttribute('seen');
  const index = g.index!;
  const a = new THREE.Vector3();
  const b = new THREE.Vector3();
  const c = new THREE.Vector3();
  // Triangles of the crown, by running area.
  const tris: number[] = [];
  const area: number[] = [];
  let sum = 0;
  for (let t = 0; t < index.count; t += 3) {
    const i = index.getX(t);
    if (Math.round(paint.getW(i) * 255) !== LEAF_LAYER) continue;
    a.fromBufferAttribute(pos, i);
    b.fromBufferAttribute(pos, index.getX(t + 1)).sub(a);
    c.fromBufferAttribute(pos, index.getX(t + 2)).sub(a);
    sum += b.cross(c).length() / 2;
    tris.push(t);
    area.push(sum);
  }
  const n0 = pos.count;
  const n = n0 + count * 4;
  const out = {
    position: new Float32Array(n * 3),
    normal: new Int8Array(n * 4),
    paint: new Uint8Array(n * 4),
    metres: new Int16Array(n * 2),
    seen: new Uint8Array(n * 4),
  };
  out.position.set(pos.array as Float32Array);
  out.normal.set(nor.array as Int8Array);
  out.paint.set(paint.array as Uint8Array);
  out.metres.set(metres.array as Int16Array);
  out.seen.set(seen.array as Uint8Array);
  const idx = new Uint32Array(index.count + count * 6);
  idx.set(index.array as Uint32Array);
  const at = new THREE.Vector3();
  const up = new THREE.Vector3();
  const along = new THREE.Vector3();
  const side = new THREE.Vector3();
  const p = new THREE.Vector3();
  const m = new THREE.Vector3();
  for (let k = 0; k < count; k++) {
    const want = rnd() * sum;
    let lo = 0;
    let hi = area.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (area[mid] < want) lo = mid + 1;
      else hi = mid;
    }
    const t = tris[lo];
    let u = rnd();
    let v = rnd();
    if (u + v > 1) [u, v] = [1 - u, 1 - v];
    const ids = [index.getX(t), index.getX(t + 1), index.getX(t + 2)];
    const w = [1 - u - v, u, v];
    at.set(0, 0, 0);
    up.set(0, 0, 0);
    ids.forEach((i, j) => {
      at.addScaledVector(a.fromBufferAttribute(pos, i), w[j]);
      up.addScaledVector(b.fromBufferAttribute(nor, i), w[j]);
    });
    up.normalize();
    const i0 = ids[0];
    along.set(rnd() - 0.5, rnd() - 0.5 - hang, rnd() - 0.5).normalize();
    along.addScaledVector(up, -along.dot(up) + 0.35 + 0.5 * rnd()).normalize();
    side.crossVectors(along, up).normalize();
    const s = size * (0.65 + 0.7 * rnd());
    const light = 0.86 + 0.34 * rnd();
    const o = n0 + k * 4;
    // Base, left, tip, right; the sides lift a little.
    const shape: [number, number, number][] = [[0, 0, -0.05], [0.42, 0.34, 0.1], [1, 0, 0.02], [0.42, -0.34, 0.1]];
    shape.forEach(([l, d, h], j) => {
      p.copy(at).addScaledVector(along, l * s).addScaledVector(side, d * s).addScaledVector(up, h * s);
      p.toArray(out.position, (o + j) * 3);
      m.copy(up).addScaledVector(side, d * 0.7).addScaledVector(along, (l - 0.4) * 0.45).normalize();
      out.normal.set([m.x * 127, m.y * 127, m.z * 127, 0], (o + j) * 4);
      for (let q = 0; q < 3; q++) out.paint[(o + j) * 4 + q] = Math.min(255, paint.getComponent(i0, q) * 255 * light * (j === 2 ? 1.1 : 1));
      out.paint[(o + j) * 4 + 3] = LEAF_LAYER;
      for (let q = 0; q < 2; q++) out.metres[(o + j) * 2 + q] = metres.getComponent(i0, q);
      // Tips stand clear of the crown and see more sky.
      out.seen.set([Math.min(255, seen.getX(i0) * 255 * (j === 0 ? 0.8 : 1.12)), seen.getY(i0) * 255, 0, Math.min(255, seen.getW(i0) * 255 * 1.15)], (o + j) * 4);
    });
    idx.set([o, o + 1, o + 2, o, o + 2, o + 3], index.count + k * 6);
  }
  const r = new THREE.BufferGeometry();
  r.setAttribute('position', new THREE.BufferAttribute(out.position, 3));
  r.setAttribute('normal', new THREE.BufferAttribute(out.normal, 4, true));
  r.setAttribute('paint', new THREE.BufferAttribute(out.paint, 4, true));
  r.setAttribute('metres', new THREE.BufferAttribute(out.metres, 2));
  r.setAttribute('seen', new THREE.BufferAttribute(out.seen, 4, true));
  r.setIndex(new THREE.BufferAttribute(idx, 1));
  r.boundingSphere = g.boundingSphere;
  r.boundingBox = g.boundingBox;
  return r;
}
