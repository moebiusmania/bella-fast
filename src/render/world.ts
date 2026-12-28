import * as THREE from 'three';
import { CIRCLE, GRID, REGION, buildLevel, plan, type Level, type Mode } from '../maps/zona';
import { clamp } from '../sim/geom';
import { HALF_WIDTH, KERB_WIDTH, WALL_OFFSET, type Track } from '../sim/track';
import { WATER_Y } from '../sim/water';
import { layers, picture } from './assets';
import { Clouds } from './clouds';
import { Crowd, modelGeometry, type Copy, type ModelsHead, type Step } from './crowd';
import { Grass } from './grass';
import { groundGeometry, groundMaterial, paintGeometry, paintMaterial } from './ground';
import { mood as moodOf, type Mood, type MoodName } from './moods';
import { loadPack, type Pack } from './pack';
import { U, applyMood } from './shade';
import { Shadows } from './shadows';
import { Sky } from './sky';
import { withLeaves } from './leaves';
import { depthMaterial, propMaterial, surfaceMaps, townMaterial } from './surface';
import tints from './tints.json';
import { Water } from './water';

export type Quality = 'high' | 'low';
const BASE = `${import.meta.env.BASE_URL}zona/`;
const DETAIL = 190; // metres to which drainpipes, handles and screws are drawn

interface TownHead {
  chunks: { at: [number, number, number]; scale: number; big: number; half: [number, number, number] }[];
}
interface LightHead {
  top: number;
  open: [number, number, number];
}

interface Chunk {
  geometry: THREE.BufferGeometry;
  big: THREE.Mesh;
  small: THREE.Mesh | null;
  box: THREE.Box3;
}

/** Everything of the zone that is drawn, apart from the player's car. */
export class World {
  readonly scene = new THREE.Scene();
  readonly sky: Sky;
  readonly shadows: Shadows;
  readonly water: Water;
  readonly grass: Grass;
  readonly clouds: Clouds;
  mood!: Mood;
  level: Level;
  private chunks: Chunk[] = [];
  private always: Crowd[] = [];
  private only: Record<Mode, { crowds: Crowd[]; objects: THREE.Object3D[] }> = { open: { crowds: [], objects: [] }, track: { crowds: [], objects: [] } };
  private depth = depthMaterial();
  private lightMap: THREE.Texture | null = null;
  private baked!: LightHead;
  private view = new THREE.Frustum();
  private viewMatrix = new THREE.Matrix4();

  private constructor(
    private renderer: THREE.WebGLRenderer,
    readonly quality: Quality,
    readonly models: Pack<ModelsHead>,
  ) {
    this.sky = new Sky(renderer);
    this.shadows = new Shadows(renderer, this.scene, quality);
    this.water = new Water(quality);
    this.grass = new Grass(quality);
    this.level = buildLevel('open');
    this.clouds = new Clouds(models);
    this.scene.add(this.sky.mesh, this.water.mesh, this.grass.group, this.clouds.group);
    this.sky.mesh.layers.enable(2);
  }

  static async load(renderer: THREE.WebGLRenderer, quality: Quality, progress: (share: number) => void): Promise<World> {
    const share = { town: 0, models: 0 };
    const tell = () => progress(share.town * 0.8 + share.models * 0.2);
    const [town, models, detail, relief, groundMap, groundMat] = await Promise.all([
      loadPack<TownHead>(`${BASE}town.bin`, (v) => ((share.town = v), tell())),
      loadPack<ModelsHead>(`${BASE}models.bin`, (v) => ((share.models = v), tell())),
      layers(`${BASE}detail.webp`),
      layers(`${BASE}relief.webp`),
      picture(`${BASE}ground.webp`, { generateMipmaps: false, minFilter: THREE.LinearFilter, colorSpace: THREE.NoColorSpace }),
      groundMaterial(),
    ]);
    surfaceMaps.detail.value = detail;
    surfaceMaps.relief.value = relief;
    U.groundMap.value = groundMap;
    const w = new World(renderer, quality, models);
    w.build(town, groundMat);
    return w;
  }

  private build(town: Pack<TownHead>, groundMat: THREE.Material) {
    const ground = new THREE.Mesh(groundGeometry(town), groundMat);
    ground.frustumCulled = false;
    this.scene.add(ground);
    this.grass.heightMap.value = this.measureGround(ground.geometry);

    const marks = new THREE.Mesh(paintGeometry(town.get('marks/p'), town.get('marks/c'), town.get('marks/i')), paintMaterial());
    marks.renderOrder = 1;
    marks.frustumCulled = false;
    this.scene.add(marks);

    const material = townMaterial();
    town.head.chunks.forEach((c, i) => {
      const g = new THREE.BufferGeometry();
      const put = (name: string, key: string, width: number, normalized: boolean) => g.setAttribute(name, new THREE.BufferAttribute(town.get(`${i}/${key}`) as THREE.TypedArray, width, normalized));
      put('position', 'p', 4, false);
      put('normal', 'n', 4, true);
      put('paint', 'c', 4, true);
      put('metres', 'u', 2, false);
      const glow = town.get<Uint8Array>(`${i}/g`);
      const baked = new Uint8Array(glow.length * 4);
      for (let v = 0; v < glow.length; v++) baked[v * 4 + 3] = glow[v];
      g.setAttribute('baked', new THREE.BufferAttribute(baked, 4, true));
      const index = new THREE.BufferAttribute(town.get(`${i}/i`) as THREE.TypedArray, 1);
      const at = new THREE.Vector3(...c.at);
      const half = new THREE.Vector3(...c.half);
      const box = new THREE.Box3(at.clone().sub(half), at.clone().add(half));
      const mesh = (from: number, count: number) => {
        const part = new THREE.BufferGeometry();
        part.attributes = g.attributes;
        part.setIndex(index);
        part.setDrawRange(from, count);
        part.boundingSphere = new THREE.Sphere(new THREE.Vector3(), half.length() / c.scale);
        const m = new THREE.Mesh(part, material);
        m.position.copy(at);
        m.scale.setScalar(c.scale);
        m.updateMatrixWorld();
        m.matrixAutoUpdate = false;
        m.userData.depth = this.depth;
        m.layers.enable(1);
        this.scene.add(m);
        return m;
      };
      const big = mesh(0, c.big);
      big.layers.enable(2);
      const small = index.count > c.big ? mesh(c.big, index.count - c.big) : null;
      if (this.quality === 'low') small?.layers.disable(1); // the shadow of a door handle is not worth it
      this.chunks.push({ geometry: g, big, small, box });
    });

    this.furnish();
  }

  /** The things of the plan, each kind once with all its copies. */
  private furnish() {
    const props = propMaterial();
    const leafy = propMaterial(true);
    const leafyDepth = depthMaterial(true);
    const palette = tints.map((t) => new THREE.Color(t));
    const crowd = (kind: string, copies: Copy[], where: Mode | null, to = 900) => {
      if (!copies.length) return;
      const { geometry, big } = modelGeometry(this.models, kind);
      const steps: Step[] = [{ geometry, to }];
      if (big && big < geometry.index!.count) {
        const far = geometry.clone();
        far.setDrawRange(0, big);
        steps.unshift({ geometry, to: 90 });
        steps[1].geometry = far;
      }
      this.add(new Crowd(kind, steps, copies, props, this.depth), where);
    };
    const byKind = <T extends readonly [string, ...unknown[]]>(rows: readonly T[]) => {
      const m = new Map<string, T[]>();
      for (const r of rows) m.set(r[0], [...(m.get(r[0]) ?? []), r]);
      return m;
    };
    for (const [kind, rows] of byKind(plan.props)) crowd(kind, rows.map(([, x, z, yaw, t]) => ({ x, z, yaw, tint: palette[t % palette.length] })), null);
    crowd('lamp', plan.lamps.map(([x, z, yaw]) => ({ x, z, yaw })), null);
    crowd('pole', plan.poles.map(([x, z, yaw]) => ({ x, z, yaw })), null);
    crowd('marker', plan.delineators.map(([x, z, yaw]) => ({ x, z, yaw })), 'open', 260);
    for (const [kind, rows] of byKind(plan.signs)) crowd(kind, rows.map(([, x, z, yaw]) => ({ x, z, yaw })), 'open', 400);
    const stripes = [new THREE.Color('#e5372a'), new THREE.Color('#fbf6ea')];
    const floats = [new THREE.Color('#ff7a1f'), new THREE.Color('#fbf6ea')];
    for (const [kind, rows] of byKind(plan.fence))
      crowd(kind, rows.map(([, x, z, yaw, odd]) => ({ x, y: kind === 'buoy' ? WATER_Y : 0, z, yaw, tint: (kind === 'buoy' ? floats : stripes)[odd % 2] })), null, 420);

    const rnd = (x: number, z: number) => Math.abs(Math.sin(x * 12.9898 + z * 78.233) * 43758.5453) % 1;
    for (const [kind, rows] of byKind(plan.trees)) {
      const hang = kind === 'willow' ? 1.1 : kind === 'poplar' ? -0.5 : 0;
      const cover = this.quality === 'high' ? 1 : 0.5;
      const steps = [55, 170, 2500].map((to, i) => {
        const { geometry } = modelGeometry(this.models, `${kind}${i}`);
        return { geometry: i < 2 ? withLeaves(geometry, Math.round([5200, 1300][i] * cover), [0.34, 0.72][i], hang) : geometry, to };
      });
      const copies = rows.map(([, x, z, yaw, scale]) => {
        const k = rnd(x, z);
        return { x, z, yaw, scale, tint: new THREE.Color(0.86 + 0.26 * k, 0.9 + 0.16 * rnd(z, x), 0.82 + 0.2 * rnd(x + 9, z)) };
      });
      this.add(new Crowd(kind, steps, copies, leafy, leafyDepth), null);
    }

    this.dressCircuit(buildLevel('track').track!, crowd, stripes);
  }

  private add(c: Crowd, where: Mode | null) {
    (where ? this.only[where].crowds : this.always).push(c);
    this.scene.add(...c.meshes, ...c.casters);
  }

  /** What turns the avenues into a circuit: barriers, kerbs, tyre stacks, arrows, the arch over the line. */
  private dressCircuit(track: Track, crowd: (kind: string, copies: Copy[], where: Mode, to?: number) => void, stripes: THREE.Color[]) {
    const n = track.pts.length;
    const beside = (i: number, off: number): Copy => {
      const [x, z] = track.pts[((i % n) + n) % n];
      const [tx, tz] = track.dir[((i % n) + n) % n];
      return { x: x + tz * off, z: z - tx * off, yaw: Math.atan2(-tz, tx) };
    };
    // Barriers: one block every three metres along each side's own length.
    const blocks: Copy[] = [];
    for (const side of [-1, 1]) {
      let run = 0;
      let k = 0;
      for (let i = 0; i < n; i++) {
        const bend = 1 - (side * (WALL_OFFSET + 0.35)) / track.radiusAt(i * track.step);
        if (run <= 0) {
          blocks.push({ ...beside(i, side * (WALL_OFFSET + 0.35)), tint: stripes[k++ % 2] });
          run += 3;
        }
        run -= track.step * bend;
      }
    }
    crowd('block', blocks, 'track', 700);
    // Bends: tyres before the outer barrier, arrows over it.
    const tyres: Copy[] = [];
    const arrows: Copy[] = [];
    for (let i = 0; i < n; i += 3) {
      const r = track.radiusAt(i * track.step);
      if (Math.abs(r) > 60) continue;
      const out = -Math.sign(r);
      tyres.push(beside(i, out * (WALL_OFFSET + 1.15)));
      if (i % 9 === 0) {
        const c = beside(i, out * (WALL_OFFSET + 2.1));
        const [tx, tz] = track.dir[i];
        // Faces the drivers coming in; points along local -x, which must be the way the road turns.
        arrows.push({ ...c, yaw: Math.atan2(-tx, -tz) + (out > 0 ? 0.9 : -0.9), scale: 1.25, y: 0.55 });
      }
    }
    crowd('tyrewall', tyres, 'track', 500);
    crowd('chevron', arrows, 'track', 500);
    const line = beside(0, 0);
    const [tx, tz] = track.dir[0];
    crowd('gantry', [{ ...line, yaw: Math.atan2(tx, tz) + Math.PI }], 'track');
    const stands: Copy[] = [-26, -13, 13, 26].map((i) => {
      const c = beside(i, WALL_OFFSET + 6);
      return { ...c, yaw: Math.atan2(-tz, tx) };
    });
    crowd('stand', stands, 'track');

    const k = ribbon();
    const inner = HALF_WIDTH;
    for (let i = 0; i < n; i++) {
      const kerb = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].some((q) => Math.abs(track.radiusAt((i + q * 4 - 22) * track.step)) < 130);
      for (const s of [-1, 1]) {
        if (kerb) k.quad(beside(i, s * inner), beside(i + 1, s * inner), beside(i, s * (inner + KERB_WIDTH)), beside(i + 1, s * (inner + KERB_WIDTH)), Math.floor(i / 2) % 2 ? '#f6f2e8' : '#e0352a');
        else k.quad(beside(i, s * (inner - 0.45)), beside(i + 1, s * (inner - 0.45)), beside(i, s * (inner - 0.3)), beside(i + 1, s * (inner - 0.3)), '#f6f2e8');
      }
    }
    const cells = 14; // the chequered line
    for (let c = 0; c < cells; c++)
      for (let r = 0; r < 3; r++) {
        const w = (2 * HALF_WIDTH) / cells;
        const at = (o: number, a: number): Copy => ({ x: line.x + tz * o + tx * a, z: line.z - tx * o + tz * a, yaw: 0 });
        const o = -HALF_WIDTH + c * w;
        const a = (r - 1.5) * w;
        k.quad(at(o, a), at(o + w, a), at(o, a + w), at(o + w, a + w), (c + r) % 2 ? '#f6f2e8' : '#1d1e24');
      }
    for (const [o, s] of [[0, -GRID + 2.3], [-3.4, -GRID - 7], [3.4, -GRID - 7]]) {
      // The grid: the car's own box, and two behind it.
      const at = (dx: number, a: number): Copy => ({ x: line.x + tz * (o + dx) + tx * (s + a), z: line.z - tx * (o + dx) + tz * (s + a), yaw: 0 });
      k.quad(at(-1.3, 0), at(1.3, 0), at(-1.3, 0.16), at(1.3, 0.16), '#f6f2e8');
      for (const e of [-1.3, 1.14]) k.quad(at(e, -1.6), at(e + 0.16, -1.6), at(e, 0), at(e + 0.16, 0), '#f6f2e8');
    }
    const paint = new THREE.Mesh(k.geometry(0.02), paintMaterial());
    paint.renderOrder = 2;
    paint.frustumCulled = false;
    this.scene.add(paint);
    this.only.track.objects.push(paint);
  }

  /** Height of the ground, from above, as a picture. */
  private measureGround(g: THREE.BufferGeometry): THREE.Texture {
    const [x, z, w, d] = plan.rect;
    const target = new THREE.WebGLRenderTarget(w, d, { type: THREE.HalfFloatType, format: THREE.RedFormat, depthBuffer: true });
    const cam = new THREE.OrthographicCamera(-w / 2, w / 2, d / 2, -d / 2, 0, 20);
    cam.position.set(x + w / 2, 10, z + d / 2);
    cam.rotation.x = -Math.PI / 2;
    const s = new THREE.Scene();
    s.add(new THREE.Mesh(g, new THREE.ShaderMaterial({ side: THREE.DoubleSide, vertexShader: 'varying float y; void main() { y = position.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }', fragmentShader: 'varying float y; void main() { gl_FragColor = vec4(y, 0.0, 0.0, 1.0); }' })));
    this.renderer.setRenderTarget(target);
    this.renderer.clear();
    this.renderer.render(s, cam);
    this.renderer.setRenderTarget(null);
    return target.texture;
  }

  setMode(mode: Mode) {
    this.level = buildLevel(mode);
    for (const m of ['open', 'track'] as const) {
      for (const c of this.only[m].crowds) c.hide();
      for (const o of this.only[m].objects) o.visible = m === mode;
    }
  }

  private get crowds() {
    return [...this.always, ...this.only[this.level.mode].crowds];
  }

  /** Changes time of day: sky, light, shadows. */
  async setMood(name: MoodName) {
    const m = moodOf(name);
    const [light, map] = await Promise.all([
      loadPack<LightHead>(`${BASE}light-${m.bake}.bin`),
      picture(`${BASE}light-${m.bake}.webp`, { generateMipmaps: false, minFilter: THREE.LinearFilter, colorSpace: THREE.NoColorSpace }),
      this.sky.paint(m),
    ]);
    this.mood = m;
    this.baked = light.head;
    this.shine();
    this.clouds.tint(m.clouds[0], m.clouds[1], m.bake !== 'fog');
    this.lightMap?.dispose();
    this.lightMap = map;
    U.groundLight.value = map;
    this.chunks.forEach((c, i) => {
      const l = light.get<Uint8Array>(`${i}/l`);
      const a = c.geometry.getAttribute('baked') as THREE.BufferAttribute;
      const to = a.array as Uint8Array;
      for (let v = 0, k = 0; v < l.length; v += 3, k += 4) {
        to[k] = l[v];
        to[k + 1] = l[v + 1];
        to[k + 2] = l[v + 2];
      }
      a.needsUpdate = true;
    });
    const floor = new THREE.Color().copy(m.sun).multiplyScalar(clamp(m.toSun.y, 0, 1) / Math.PI).add(U.openLight.value);
    this.sky.reflect(floor.multiply(new THREE.Color(0.22, 0.27, 0.13)));
    this.scene.environment = this.sky.environment;
    this.redrawShadows();
  }

  /** Sets the shared light to this world's. The garage has its own. */
  shine() {
    const m = this.mood;
    applyMood(m);
    U.lightTop.value.copy(m.lift).multiplyScalar(this.baked.top);
    U.openLight.value.setRGB(...this.baked.open).multiply(m.lift);
    U.cloudy.value = m.cloudy;
    U.shadowOn.value = m.sun.r > 0.01 ? 1 : 0;
  }

  redrawShadows() {
    const xs = REGION.map((p) => p[0]);
    const zs = REGION.map((p) => p[1]);
    const box = new THREE.Box3(new THREE.Vector3(Math.min(...xs) - 90, 0, Math.min(...zs) - 90), new THREE.Vector3(Math.max(...xs) + 90, 26, Math.max(...zs) + 90));
    this.shadows.relight(this.mood.toSun, box, this.mood.sun.r > 0.01, () => {
      for (const c of this.crowds) c.castAll(1);
      for (const c of this.chunks) {
        c.big.visible = true;
        if (c.small) c.small.visible = true;
      }
    });
  }

  /** Before drawing: decides what is worth drawing, and draws shadows and reflections. */
  update(camera: THREE.PerspectiveCamera, car: THREE.Vector3, time: number) {
    this.clouds.update(Math.min(0.1, time - U.time.value));
    U.time.value = time;
    const eye = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
    this.view.setFromProjectionMatrix(this.viewMatrix.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const detail = this.quality === 'high' ? 1 : 0.6;
    for (const c of this.chunks) if (c.small) c.small.visible = c.box.distanceToPoint(eye) < DETAIL * detail;
    const crowds = this.crowds;
    const casting = this.shadows.casting(car);
    for (const c of crowds) c.update(eye, this.view, detail, casting, WATER_Y);
    this.grass.group.visible = false;
    this.shadows.update(car, (near) => crowds.forEach((c) => c.cast(near)));
    this.water.reflect(this.renderer, this.scene, camera);
    this.grass.group.visible = true;
    this.grass.update(camera);
  }

  readonly centre = new THREE.Vector3(CIRCLE.x, 0, CIRCLE.z);
}

/** Flat painted quads on the road. */
function ribbon() {
  const flat: number[] = [];
  const colors: number[] = [];
  const index: number[] = [];
  const c = new THREE.Color();
  return {
    quad(a: Copy, b: Copy, d: Copy, e: Copy, color: string) {
      const o = flat.length / 2;
      for (const p of [a, b, d, e]) flat.push(p.x, p.z);
      const hex = c.set(color).getHex(THREE.SRGBColorSpace);
      for (let i = 0; i < 4; i++) colors.push(hex >> 16, (hex >> 8) & 255, hex & 255, 255);
      index.push(o, o + 1, o + 2, o + 1, o + 3, o + 2);
    },
    geometry: (y: number) => paintGeometry(new Float32Array(flat), new Uint8Array(colors), new Uint32Array(index), y),
  };
}
