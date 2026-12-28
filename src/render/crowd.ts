import * as THREE from 'three';
import type { Pack } from './pack';

/** Geometry stored small: positions are whole numbers, `scale` and `at` turn them back into metres. */
interface Squeezed {
  at: [number, number, number];
  scale: number;
  big: number; // index count of the parts still worth drawing from afar
}
export interface ModelsHead {
  models: Record<string, Squeezed>;
}

const attr = (a: ArrayLike<number> & ArrayBufferView, width: number, normalized: boolean) => new THREE.BufferAttribute(a as unknown as THREE.TypedArray, width, normalized);

/** One model out of the pack, in metres. */
export function modelGeometry(pack: Pack<ModelsHead>, name: string): { geometry: THREE.BufferGeometry; big: number } {
  const { at, scale, big } = pack.head.models[name] ?? {};
  if (!at) throw new Error(`models.bin has no ${name}`);
  const p = pack.get<Int16Array>(`${name}/p`);
  const pos = new Float32Array((p.length / 4) * 3);
  for (let i = 0, j = 0; i < p.length; i += 4) for (let k = 0; k < 3; k++) pos[j++] = p[i + k] * scale + at[k];
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('normal', attr(pack.get(`${name}/n`), 4, true));
  g.setAttribute('paint', attr(pack.get(`${name}/c`), 4, true));
  g.setAttribute('metres', attr(pack.get(`${name}/u`), 2, false));
  g.setAttribute('seen', attr(pack.get(`${name}/l`), 4, true));
  g.setIndex(attr(pack.get(`${name}/i`), 1, false));
  g.computeBoundingSphere();
  g.computeBoundingBox();
  return { geometry: g, big };
}

export interface Copy {
  x: number;
  y?: number;
  z: number;
  yaw: number;
  scale?: number;
  tint?: THREE.Color;
}

/** One step of detail: drawn from the previous step's distance up to `to`. */
export interface Step {
  geometry: THREE.BufferGeometry;
  to: number;
}

/** Whose shadows the maps want this frame: what lies within so many metres of the car, across the sun's rays. */
export interface Casting {
  at: THREE.Vector3;
  x: THREE.Vector3;
  y: THREE.Vector3;
  near: number;
  mid: number; // 0 while that map stays as it is
}

const WHITE = new THREE.Color(1, 1, 1);
const SLACK = 1; // metres: branches sway out of their ball
const ball = new THREE.Sphere();

/** Many copies of one thing. Every frame the ones in view are sorted into steps of detail, and so, apart from them,
 *  are the ones whose shadows are drawn: most of what is in view is too far to cast any, and some casters are not. */
export class Crowd {
  /** To be looked at, a mesh for each step. */
  readonly meshes: THREE.InstancedMesh[];
  /** To cast shadows. The first `near` copies are those the nearest map needs. */
  readonly casters: THREE.InstancedMesh[];
  private matrices: Float32Array;
  private tints: Float32Array;
  private balls: Float32Array; // x y z r
  private n: number;
  private seen: number[];
  private near: Int32Array[]; // which copies cast into the nearest map
  private rest: Int32Array[]; // and which only into the middle one
  private nears: number[];
  private rests: number[];

  constructor(name: string, private steps: Step[], copies: readonly Copy[], material: THREE.Material, depth: THREE.Material) {
    this.n = copies.length;
    this.matrices = new Float32Array(this.n * 16);
    this.tints = new Float32Array(this.n * 3);
    this.balls = new Float32Array(this.n * 4);
    const m = new THREE.Matrix4();
    const q = new THREE.Quaternion();
    const up = new THREE.Vector3(0, 1, 0);
    const s = steps[0].geometry.boundingSphere!;
    const c = new THREE.Vector3();
    copies.forEach((o, i) => {
      const k = o.scale ?? 1;
      m.compose(new THREE.Vector3(o.x, o.y ?? 0, o.z), q.setFromAxisAngle(up, o.yaw), new THREE.Vector3(k, k, k));
      m.toArray(this.matrices, i * 16);
      (o.tint ?? WHITE).toArray(this.tints, i * 3);
      c.copy(s.center).applyMatrix4(m).toArray(this.balls, i * 4);
      this.balls[i * 4 + 3] = s.radius * k + SLACK;
    });
    const room = Math.max(1, this.n);
    const mesh = (g: THREE.BufferGeometry, with_: THREE.Material) => {
      const i = new THREE.InstancedMesh(g, with_, room);
      i.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      i.frustumCulled = false;
      i.count = 0;
      i.name = name;
      return i;
    };
    this.meshes = steps.map(({ geometry }) => {
      const g = geometry.clone();
      g.setAttribute('tint', new THREE.InstancedBufferAttribute(new Float32Array(room * 3), 3).setUsage(THREE.DynamicDrawUsage));
      const seen = mesh(g, material);
      seen.layers.enable(2);
      return seen;
    });
    this.casters = this.meshes.map(({ geometry }) => {
      const caster = mesh(geometry, depth);
      caster.userData.depth = depth;
      caster.layers.set(1);
      return caster;
    });
    const none = () => steps.map(() => 0);
    [this.seen, this.nears, this.rests] = [none(), none(), none()];
    this.near = steps.map(() => new Int32Array(room));
    this.rest = steps.map(() => new Int32Array(room));
  }

  /** Sorts the copies. `water` is the height of what mirrors them: a tree above the picture may still show in it. */
  update(eye: THREE.Vector3, view: THREE.Frustum, detail: number, casting: Casting | null, water: number) {
    const { steps, balls, seen, nears, rests } = this;
    seen.fill(0);
    nears.fill(0);
    rests.fill(0);
    for (let i = 0; i < this.n; i++) {
      const x = balls[i * 4];
      const y = balls[i * 4 + 1];
      const z = balls[i * 4 + 2];
      const r = balls[i * 4 + 3];
      const d = Math.hypot(x - eye.x, y - eye.y, z - eye.z) - r;
      let k = 0;
      while (k < steps.length && d >= steps[k].to * detail) k++;
      if (k === steps.length) continue;
      if (casting) {
        const [dx, dy, dz] = [x - casting.at.x, y - casting.at.y, z - casting.at.z];
        const off = Math.max(Math.abs(dx * casting.x.x + dy * casting.x.y + dz * casting.x.z), Math.abs(dx * casting.y.x + dy * casting.y.y + dz * casting.y.z)) - r;
        if (off < casting.near) this.near[k][nears[k]++] = i;
        else if (off < casting.mid) this.rest[k][rests[k]++] = i;
      }
      ball.radius = r;
      ball.center.set(x, y, z);
      if (!view.intersectsSphere(ball)) {
        ball.center.y = 2 * water - y;
        if (!view.intersectsSphere(ball)) continue;
      }
      const mesh = this.meshes[k];
      const at = seen[k]++;
      this.put(mesh, at, i);
      const tint = mesh.geometry.getAttribute('tint').array;
      for (let j = 0; j < 3; j++) tint[at * 3 + j] = this.tints[i * 3 + j];
    }
    steps.forEach((_, k) => {
      this.send(this.meshes[k], seen[k]);
      if (seen[k]) refresh(this.meshes[k].geometry.getAttribute('tint') as THREE.InstancedBufferAttribute, seen[k] * 3);
      const caster = this.casters[k];
      for (let j = 0; j < nears[k]; j++) this.put(caster, j, this.near[k][j]);
      for (let j = 0; j < rests[k]; j++) this.put(caster, nears[k] + j, this.rest[k][j]);
      this.send(caster, nears[k] + rests[k]);
    });
  }

  /** Before a shadow map is drawn: only the copies that reach it. */
  cast(near: boolean) {
    this.casters.forEach((c, k) => {
      c.count = this.nears[k] + (near ? 0 : this.rests[k]);
      c.visible = c.count > 0;
    });
  }

  /** Every copy casts, in one step of detail: for the shadows of the whole town. */
  castAll(step: number) {
    const k = Math.min(step, this.steps.length - 1);
    for (const c of this.casters) this.send(c, 0);
    for (let i = 0; i < this.n; i++) this.put(this.casters[k], i, i);
    this.send(this.casters[k], this.n);
  }

  hide() {
    for (const m of [...this.meshes, ...this.casters]) m.visible = false;
  }

  private put(mesh: THREE.InstancedMesh, at: number, copy: number) {
    const to = mesh.instanceMatrix.array;
    for (let j = 0; j < 16; j++) to[at * 16 + j] = this.matrices[copy * 16 + j];
  }

  private send(mesh: THREE.InstancedMesh, n: number) {
    mesh.count = n;
    mesh.visible = n > 0;
    if (n) refresh(mesh.instanceMatrix, n * 16);
  }
}

/** Only the first so many numbers go to the graphics card. */
function refresh(a: THREE.InstancedBufferAttribute, count: number) {
  a.clearUpdateRanges();
  a.addUpdateRange(0, count);
  a.needsUpdate = true;
}
