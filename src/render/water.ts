import * as THREE from 'three';
import { POND, STREAM, STREAM_HALF } from '../maps/zona';
import { inside, lineDist } from '../sim/geom';
import { WATER_Y } from '../sim/water';
import { COMMON, HAZE, U } from './shade';

const CELL = 3;

/** The pond and the stream: one sheet at the waterline, seen only where the ground dips under it. */
export class Water {
  readonly mesh: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>;
  private target: THREE.WebGLRenderTarget;
  private cam = new THREE.PerspectiveCamera();
  private frustum = new THREE.Frustum();
  private cells: THREE.Box3[];
  /** Trail of the hovering car: x, z, age, strength. */
  readonly wake = Array.from({ length: 24 }, () => new THREE.Vector4(0, 0, 99, 0));

  constructor(quality: 'high' | 'low') {
    this.target = new THREE.WebGLRenderTarget(quality === 'high' ? 1024 : 512, quality === 'high' ? 512 : 256, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
    const { geometry, cells } = sheet();
    this.cells = cells;
    const material = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: true,
      uniforms: { ...U, mirror: { value: this.target.texture }, mirrorMat: { value: new THREE.Matrix4() }, mirrored: { value: 0 }, wake: { value: this.wake } },
      vertexShader: /* glsl */ `
        attribute float deep;
        attribute vec2 flow;
        varying float vDeep;
        varying vec2 vFlow;
        varying vec3 vWorld;
        varying vec4 vMirror;
        uniform mat4 mirrorMat;
        void main() {
          vDeep = deep;
          vFlow = flow;
          vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
          vMirror = mirrorMat * vec4(vWorld, 1.0);
          gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
        }`,
      fragmentShader: /* glsl */ `
        ${COMMON}
        ${HAZE}
        uniform sampler2D mirror;
        uniform float mirrored;
        uniform vec4 wake[24];
        varying float vDeep;
        varying vec2 vFlow;
        varying vec3 vWorld;
        varying vec4 vMirror;
        float waves(vec2 p) {
          vec2 q = p - vFlow * time;
          return vnoise(q * 0.55 + time * 0.12) * 0.6 + vnoise(q * 1.7 - time * 0.21) * 0.28 + vnoise(q * 4.3 + time * 0.4) * 0.12;
        }
        void main() {
          vec2 p = vWorld.xz;
          float dist = distance(cameraPosition, vWorld);
          float e = 0.06 + dist * 0.004;
          float h = waves(p), foam = 0.0, push = 0.0;
          vec2 slope = vec2(waves(p + vec2(e, 0.0)) - h, waves(p + vec2(0.0, e)) - h) / e * 0.16;
          for (int i = 0; i < 24; i++) {
            vec4 k = wake[i];
            if (k.z > 6.0) continue;
            vec2 d = p - k.xy;
            float r = length(d), ring = 0.7 + k.z * 1.5, live = k.w * exp(-k.z * 0.7);
            float x = (r - ring) * 2.2;
            slope += d / max(r, 0.1) * sin(x * 2.0) * exp(-x * x * 0.5) * live * 0.3;
            foam += exp(-r * r / (0.5 + k.z * 0.9)) * live * 0.9;
          }
          vec3 n = normalize(vec3(-slope.x, 1.0, -slope.y));
          vec3 v = normalize(vWorld - cameraPosition);
          float f = 0.03 + 0.97 * pow(1.0 - clamp(dot(-v, n), 0.0, 1.0), 5.0);
          vec3 up = reflect(v, n);
          up.y = abs(up.y);
          vec3 sky = skyToward(up);
          if (mirrored > 0.5) {
            vec2 uv = vMirror.xy / vMirror.w + slope * vec2(0.5, 1.0) / (1.0 + dist * 0.03);
            sky = textureLod(mirror, clamp(uv, 0.002, 0.998), 1.0).rgb;
          }
          vec3 lit = lightAt(p);
          float deep = 1.0 - exp(-max(vDeep, 0.0) * 1.5);
          vec3 body = mix(vec3(0.2, 0.34, 0.22), vec3(0.03, 0.15, 0.15), deep) * (lit + sunLight * toSun.y * 0.2);
          // Froth along the shore and in the car's wake.
          float lap = sin(vDeep * 14.0 - time * 1.4 + vnoise(p * 0.8) * 5.0) * 0.5 + 0.5;
          float edge = smoothstep(0.32, 0.0, vDeep) * smoothstep(0.35, 0.8, lap * 0.7 + vnoise(p * 3.0) * 0.55);
          foam = max(edge * 0.55, 0.72 * smoothstep(0.35, 0.95, foam * (0.35 + 0.6 * vnoise(p * 2.2 - time * 0.2) + 0.6 * vnoise(p * 7.0 + time * 0.3))));
          vec3 c = mix(body, sky, f);
          vec3 half2 = normalize(toSun - v);
          float glint = pow(max(dot(n, half2), 0.0), 600.0) * 22.0 + pow(max(dot(n, half2), 0.0), 90.0) * 0.35;
          c += sunLight * glint;
          c = mix(c, vec3(0.72, 0.8, 0.8) * (lit + sunLight * toSun.y * 0.3183), foam);
          float a = max(max(mix(0.5, 0.97, deep), f), foam);
          gl_FragColor = vec4(throughAir(c, cameraPosition, vWorld), a * smoothstep(-0.02, 0.06, vDeep));
        }`,
    });
    this.mesh = new THREE.Mesh(geometry, material);
    this.mesh.position.y = WATER_Y;
    this.mesh.renderOrder = 20;
    this.mesh.frustumCulled = false;
    this.cam.layers.set(2);
  }

  /** Draws what the water mirrors, only while some of it is close and in view. */
  reflect(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: THREE.PerspectiveCamera) {
    const u = this.mesh.material.uniforms;
    this.frustum.setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const eye = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
    const seen = this.cells.filter((b) => this.frustum.intersectsBox(b));
    this.mesh.visible = seen.length > 0;
    const on = eye.y > WATER_Y && seen.some((b) => b.distanceToPoint(eye) < 170);
    u.mirrored.value = on ? 1 : 0;
    if (!on) return;
    // The eye under the water, looking up; its picture is upside down, so the matrix that finds a point in it is its own.
    const c = this.cam;
    const flip = new THREE.Matrix4().makeScale(1, -1, 1).setPosition(0, 2 * WATER_Y, 0);
    const ahead = new THREE.Vector3(0, 0, -1).transformDirection(camera.matrixWorld);
    const up = new THREE.Vector3(0, 1, 0).transformDirection(camera.matrixWorld);
    c.position.copy(eye).applyMatrix4(flip);
    c.up.set(up.x, -up.y, up.z).negate();
    c.lookAt(c.position.x + ahead.x, c.position.y - ahead.y, c.position.z + ahead.z);
    c.updateMatrixWorld();
    c.projectionMatrix.copy(camera.projectionMatrix);
    u.mirrorMat.value.set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1).multiply(c.projectionMatrix).multiply(c.matrixWorldInverse);
    // Its near plane lies on the water, so that nothing below shows (Lengyel's oblique frustum).
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -WATER_Y + 0.02).applyMatrix4(c.matrixWorldInverse);
    const clip = new THREE.Vector4(plane.normal.x, plane.normal.y, plane.normal.z, plane.constant);
    const e = c.projectionMatrix.elements;
    const q = new THREE.Vector4((Math.sign(clip.x) + e[8]) / e[0], (Math.sign(clip.y) + e[9]) / e[5], -1, (1 + e[10]) / e[14]);
    clip.multiplyScalar(2 / clip.dot(q));
    e[2] = clip.x;
    e[6] = clip.y;
    e[10] = clip.z + 1;
    e[14] = clip.w;
    c.projectionMatrixInverse.copy(c.projectionMatrix).invert();
    this.mesh.visible = false;
    const before = renderer.getRenderTarget();
    renderer.setRenderTarget(this.target);
    renderer.clear();
    renderer.render(scene, c);
    renderer.setRenderTarget(before);
    this.mesh.visible = true;
  }
}

/** Squares over and next to the water, with its depth and flow at every corner. */
function sheet() {
  const pos: number[] = [];
  const deep: number[] = [];
  const flow: number[] = [];
  const index: number[] = [];
  const ids = new Map<string, number>();
  const cells = new Map<string, THREE.Box3>();
  const near = { x: 0, z: 0 };
  /** Metres inside the shore. */
  const within = (x: number, z: number) => {
    const s = STREAM_HALF - lineDist(x, z, STREAM);
    if (s > 0) return { s, stream: true };
    const d = lineDist(x, z, POND, true);
    return inside(x, z, POND) ? { s: d, stream: false } : { s: Math.max(s, -d), stream: s > -d };
  };
  const corner = (i: number, j: number) => {
    const key = `${i},${j}`;
    let k = ids.get(key);
    if (k !== undefined) return k;
    const x = i * CELL;
    const z = j * CELL;
    const w = within(x, z);
    // As dug by art/basin.py: shelving over sixteen metres in the pond, a shallow V in the stream.
    deep.push(w.stream ? (w.s / STREAM_HALF) * 1.3 : w.s > 0 ? 2.2 * Math.min(1, w.s / 16) : w.s * 0.2);
    let f: [number, number] = [0.05, 0.03];
    if (w.stream) {
      lineDist(x, z, STREAM, false, near);
      const at = STREAM.reduce((b, p, k2) => (Math.hypot(p[0] - near.x, p[1] - near.z) < Math.hypot(STREAM[b][0] - near.x, STREAM[b][1] - near.z) ? k2 : b), 0);
      const a = STREAM[Math.max(0, at - 1)];
      const b = STREAM[Math.min(STREAM.length - 1, at + 1)];
      const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      f = [((b[0] - a[0]) / l) * 0.7, ((b[1] - a[1]) / l) * 0.7];
    }
    flow.push(...f);
    k = pos.push(x, 0, z) / 3 - 1;
    ids.set(key, k);
    return k;
  };
  const cover = (x: number, z: number) => {
    const i = Math.floor(x / CELL);
    const j = Math.floor(z / CELL);
    const key = `${i},${j}`;
    if (cells.has(`#${key}`)) return;
    cells.set(`#${key}`, new THREE.Box3());
    const [a, b, c, d] = [corner(i, j), corner(i + 1, j), corner(i, j + 1), corner(i + 1, j + 1)];
    if (Math.max(deep[a], deep[b], deep[c], deep[d]) < -0.4) return;
    index.push(a, c, b, b, c, d);
    const big = `${Math.floor(x / 60)},${Math.floor(z / 60)}`;
    const box = cells.get(big) ?? new THREE.Box3();
    box.expandByPoint(new THREE.Vector3(i * CELL, WATER_Y, j * CELL)).expandByPoint(new THREE.Vector3((i + 1) * CELL, WATER_Y, (j + 1) * CELL));
    cells.set(big, box);
  };
  for (let k = 1; k < STREAM.length; k++) {
    const [ax, az] = STREAM[k - 1];
    const [bx, bz] = STREAM[k];
    const l = Math.hypot(bx - ax, bz - az);
    for (let s = 0; s <= l; s += CELL * 0.7)
      for (let o = -STREAM_HALF - 3; o <= STREAM_HALF + 3; o += CELL * 0.7) cover(ax + ((bx - ax) * s + (bz - az) * o) / l, az + ((bz - az) * s - (bx - ax) * o) / l);
  }
  const xs = POND.map((p) => p[0]);
  const zs = POND.map((p) => p[1]);
  for (let x = Math.min(...xs) - CELL; x < Math.max(...xs) + CELL; x += CELL) for (let z = Math.min(...zs) - CELL; z < Math.max(...zs) + CELL; z += CELL) cover(x, z);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geometry.setAttribute('deep', new THREE.Float32BufferAttribute(deep, 1));
  geometry.setAttribute('flow', new THREE.Float32BufferAttribute(flow, 2));
  geometry.setIndex(index);
  return { geometry, cells: [...cells].filter(([k, b]) => !k.startsWith('#') && !b.isEmpty()).map(([, b]) => b) };
}
