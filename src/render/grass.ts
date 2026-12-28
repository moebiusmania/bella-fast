import * as THREE from 'three';
import { seeded } from '../sim/geom';
import { BEAMS, COMMON, HAZE, SHADOW, U } from './shade';

/** Meadow that stands up: patches of blades laid out around the camera. Every blade asks the ground map whether it may
 *  grow where it stands, so tarmac, yards and water keep clear without anyone placing anything. */
const PATCH = 12; // metres
interface Range {
  tufts: number;
  blades: number;
  joints: number; // quads up a blade
  width: number;
  from: number;
  to: number;
}
const RANGES: Range[] = [
  { tufts: 2600, blades: 5, joints: 2, width: 0.0135, from: 0, to: 24 },
  { tufts: 1000, blades: 3, joints: 1, width: 0.032, from: 24, to: 62 },
  { tufts: 320, blades: 2, joints: 1, width: 0.1, from: 62, to: 130 },
];

const box = new THREE.Box3();

export class Grass {
  readonly group = new THREE.Group();
  readonly heightMap: { value: THREE.Texture | null } = { value: null };
  private fields: { mesh: THREE.InstancedMesh; range: Range }[];
  private frustum = new THREE.Frustum();
  private matrix = new THREE.Matrix4();

  constructor(quality: 'high' | 'low') {
    const share = quality === 'high' ? 1 : 0.4;
    const material = grassMaterial(this.heightMap);
    this.fields = RANGES.map((range, i) => {
      const mesh = new THREE.InstancedMesh(patch({ ...range, tufts: Math.round(range.tufts * share) }, 7 + i), material, 700);
      mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      mesh.frustumCulled = false;
      mesh.count = 0;
      this.group.add(mesh);
      return { mesh, range };
    });
  }

  update(camera: THREE.PerspectiveCamera) {
    const eye = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
    this.frustum.setFromProjectionMatrix(this.matrix.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const counts = this.fields.map(() => 0);
    const far = RANGES[RANGES.length - 1].to;
    const R = Math.ceil(far / PATCH);
    const ci = Math.floor(eye.x / PATCH);
    const cj = Math.floor(eye.z / PATCH);
    for (let i = ci - R; i <= ci + R; i++)
      for (let j = cj - R; j <= cj + R; j++) {
        const x = (i + 0.5) * PATCH;
        const z = (j + 0.5) * PATCH;
        const d = Math.hypot(x - eye.x, z - eye.z, eye.y * 0.7);
        const k = this.fields.findIndex((f) => d < f.range.to);
        if (k < 0 || counts[k] >= 700) continue;
        box.min.set(x - PATCH / 2 - 0.5, -0.5, z - PATCH / 2 - 0.5);
        box.max.set(x + PATCH / 2 + 0.5, 1.2, z + PATCH / 2 + 0.5);
        if (!this.frustum.intersectsBox(box)) continue;
        // Turned by quarters, so that one patch repeated does not show.
        const turn = ((((i * 7 + j * 13) % 4) + 4) % 4) * (Math.PI / 2);
        this.matrix.makeRotationY(turn).setPosition(x, 0, z);
        this.fields[k].mesh.setMatrixAt(counts[k]++, this.matrix);
      }
    this.fields.forEach(({ mesh }, k) => {
      mesh.count = counts[k];
      mesh.visible = counts[k] > 0;
      mesh.instanceMatrix.clearUpdateRanges();
      mesh.instanceMatrix.addUpdateRange(0, counts[k] * 16);
      mesh.instanceMatrix.needsUpdate = true;
    });
  }
}

function patch({ tufts, blades, joints, width, from, to }: Range, seed: number): THREE.BufferGeometry {
  const rnd = seeded(seed);
  const root: number[] = []; // x, z of the blade; chance of being there; chance of a flower
  const blade: number[] = []; // direction x, z; height share; side * width
  const head: number[] = []; // corner of a flower's head, or nothing
  const lean: number[] = []; // how far the tip bends; fades out between these distances
  const index: number[] = [];
  let n = 0;
  for (let t = 0; t < tufts; t++) {
    const x = (rnd() - 0.5) * PATCH;
    const z = (rnd() - 0.5) * PATCH;
    const keep = rnd();
    const flower = rnd();
    for (let b = 0; b < blades; b++) {
      const a = rnd() * Math.PI * 2;
      const r = rnd() * 0.09 * (1 + width * 8);
      const tall = 0.6 + 0.4 * rnd();
      const bow = 0.2 + rnd() * 0.5;
      const first = n;
      for (let j = 0; j <= joints; j++) {
        const h = j / joints;
        for (const s of j === joints ? [0] : [-1, 1]) {
          root.push(x + Math.cos(a) * r, z + Math.sin(a) * r, keep, flower + (b === 0 ? 0 : 2));
          blade.push(Math.cos(a), Math.sin(a), h * tall, s * width * (1 - h * 0.45));
          lean.push(bow, from, to);
          head.push(0, 0);
          n++;
        }
      }
      for (let j = 0; j < joints; j++) {
        const o = first + j * 2;
        if (j === joints - 1) index.push(o, o + 1, o + 2);
        else index.push(o, o + 1, o + 2, o + 1, o + 3, o + 2);
      }
      if (b === 0 && from < 60 && flower < 0.3) {
        for (const [u, v] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
          root.push(x + Math.cos(a) * r, z + Math.sin(a) * r, keep, flower);
          blade.push(Math.cos(a), Math.sin(a), tall, 0);
          lean.push(bow, from, to);
          head.push(u, v);
        }
        index.push(n, n + 1, n + 2, n + 1, n + 3, n + 2);
        n += 4;
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(n * 3), 3));
  g.setAttribute('root', new THREE.Float32BufferAttribute(root, 4));
  g.setAttribute('blade', new THREE.Float32BufferAttribute(blade, 4));
  g.setAttribute('lean', new THREE.Float32BufferAttribute(lean, 3));
  g.setAttribute('head', new THREE.Float32BufferAttribute(head, 2));
  g.setIndex(index);
  return g;
}

const grassMaterial = (heightMap: { value: THREE.Texture | null }) =>
  new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    uniforms: { ...U, heightMap },
    vertexShader: /* glsl */ `
      ${COMMON}
      ${SHADOW}
      ${BEAMS}
      attribute vec4 root;
      attribute vec4 blade;
      attribute vec3 lean;
      attribute vec2 head;
      uniform sampler2D heightMap;
      varying vec3 vColor;
      varying vec3 vWorld;
      varying vec4 vHead; // corner, which flower, turn
      void main() {
        bool bloom = head.x != 0.0;
        vHead = vec4(head, 0.0, root.x * 9.0);
        vec3 at = (instanceMatrix * vec4(root.x, 0.0, root.y, 1.0)).xyz;
        vec2 p = at.xz;
        float dist = distance(cameraPosition, at);
        vec3 g = groundAt(p);
        float dip = texture2D(heightMap, onMap(p)).r;
        // Tall in soft clumps, short along the kerbs, none on hard or bare ground.
        float lush = fnoise(p * 0.16);
        float edge = max(g.x, g.y);
        float grow = smoothstep(-0.05, -0.75, edge) * (1.0 - smoothstep(0.35, 0.7, g.z)) * smoothstep(-0.3, -0.2, dip);
        grow *= step(root.z, 0.45 + 0.75 * lush);
        float tall = (0.16 + 0.42 * lush * lush + 0.2 * smoothstep(-1.5, -6.0, edge) * lush + 0.35 * smoothstep(-0.03, -0.15, dip)) * grow;
        tall *= 1.0 - smoothstep(lean.z - 30.0 * step(100.0, lean.z), lean.z, dist) * step(100.0, lean.z);
        if (tall < 0.03 || (bloom && root.w > 0.3 * smoothstep(0.52, 0.7, fnoise(p * 0.07 + 31.0)))) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vColor = vec3(0.0); vWorld = at; return; }
        // Poppies, daisies and dandelions gather in drifts, on stalks of their own height.
        if (root.w < 0.3) tall = tall * 0.7 + 0.14;
        float h = blade.z;
        float gust = sin(time * 1.9 + p.x * 0.35 + p.y * 0.27) * 0.5 + sin(time * 3.7 + p.x * 1.3 - p.y * 0.9) * 0.22 + 0.45;
        vec2 bend = blade.xy * lean.x + wind.xy * gust * 0.42 * wind.z;
        vec3 q = at;
        q.y += dip + h * tall * (1.0 - 0.16 * dot(bend, bend) * h);
        q.xz += bend * h * h * tall;
        // Blades turn to the eye a little, so that none vanishes edge on.
        vec2 side = normalize(mix(vec2(-blade.y, blade.x), normalize(vec2(cameraPosition.z - at.z, at.x - cameraPosition.x)), 0.6));
        q.xz += side * blade.w;
        vec3 c = grassColor(p) * mix(vec3(0.62, 0.72, 0.6), vec3(1.4, 1.32, 1.05), h) * (0.82 + 0.36 * hash1(root.xy));
        if (bloom) {
          float kind = hash1(floor(p * 0.12));
          vHead.z = kind < 0.4 ? 1.0 : kind < 0.72 ? 2.0 : 3.0;
          c = vec3(1.0);
          vec3 right = vec3(side.x, 0.0, side.y), up = normalize(cross(right, normalize(q - cameraPosition)));
          q += (right * head.x + normalize(up + vec3(0.0, 0.6, 0.0)) * head.y) * (kind < 0.4 ? 0.05 : 0.036) * (1.0 + dist * 0.012);
        }
        float lit = sunShade(vec3(at.x, at.y + dip + 0.12 + 0.25 * h * tall, at.z), vec3(0.0, 1.0, 0.0));
        vec3 look = normalize(q - cameraPosition);
        float into = pow(clamp(dot(look, toSun), 0.0, 1.0), 3.0);
        vec3 ambient = lightAt(p) * (0.55 + 0.5 * h);
        vec3 sun = sunLight * lit * 0.31831 * (toSun.y * (0.62 + 0.45 * h) + into * h * 1.1);
        vec3 l;
        vec3 beam = beamLight(q, l) * 0.31831 * (0.35 + 0.65 * h);
        vColor = c * (ambient + sun + beam);
        vWorld = q;
        gl_Position = projectionMatrix * viewMatrix * vec4(q, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      ${HAZE}
      varying vec3 vColor;
      varying vec3 vWorld;
      varying vec4 vHead;
      void main() {
        vec3 c = vColor;
        if (vHead.z > 0.5) {
          float r = length(vHead.xy), a = atan(vHead.y, vHead.x) + vHead.w;
          bool poppy = vHead.z < 1.5, daisy = vHead.z > 1.5 && vHead.z < 2.5;
          float edge = poppy ? 0.86 + 0.1 * sin(a * 4.0) : daisy ? 0.7 + 0.26 * abs(sin(a * 5.0)) : 0.84 + 0.12 * sin(a * 13.0);
          if (r > edge) discard;
          vec3 petal = poppy ? vec3(0.9, 0.07, 0.03) * (0.65 + 0.5 * r) : daisy ? vec3(0.95, 0.94, 0.9) : vec3(1.0, 0.72, 0.06) * (0.7 + 0.35 * r);
          vec3 eye = poppy ? vec3(0.05, 0.03, 0.05) : vec3(0.95, 0.6, 0.05);
          c *= mix(eye, petal, smoothstep(0.24, 0.32, r));
        }
        gl_FragColor = vec4(throughAir(c, cameraPosition, vWorld), 1.0);
      }`,
  });
