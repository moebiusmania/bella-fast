import * as THREE from 'three';
import { COMMON, HAZE, U } from '../render/shade';

/** Smoke, dust and spray: little round clouds, shaded like the big ones. */
const MAX = 700;

export interface Puff {
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  size: number;
  grow: number; // metres per second
  life: number;
  color: THREE.Color;
  alpha: number;
  weight: number; // falls, or rises when negative
}

export class Puffs {
  readonly mesh: THREE.InstancedMesh<THREE.InstancedBufferGeometry, THREE.ShaderMaterial>;
  private list: (Puff & { age: number; seed: number })[] = [];
  private at = new Float32Array(MAX * 4);
  private tone = new Float32Array(MAX * 4);
  private seed = new Float32Array(MAX * 2);

  constructor() {
    const quad = new THREE.PlaneGeometry(1, 1);
    const g = new THREE.InstancedBufferGeometry();
    g.index = quad.index;
    g.setAttribute('position', quad.getAttribute('position'));
    for (const [name, a, n] of [['at', this.at, 4], ['tone', this.tone, 4], ['seed', this.seed, 2]] as const) g.setAttribute(name, new THREE.InstancedBufferAttribute(a, n).setUsage(THREE.DynamicDrawUsage));
    const m = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: U,
      vertexShader: /* glsl */ `
        attribute vec4 at; attribute vec4 tone; attribute vec2 seed;
        varying vec2 vUv; varying vec4 vTone; varying vec2 vSeed; varying vec3 vWorld; varying vec3 vRight; varying vec3 vUp; varying vec3 vLight;
        ${COMMON}
        void main() {
          vUv = position.xy * 2.0;
          vTone = tone;
          vSeed = seed;
          vRight = vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]);
          vUp = vec3(viewMatrix[0][1], viewMatrix[1][1], viewMatrix[2][1]);
          float c = cos(seed.x * 6.28), s = sin(seed.x * 6.28);
          vec2 p = mat2(c, s, -s, c) * position.xy * at.w;
          vWorld = at.xyz + vRight * p.x + vUp * p.y;
          vLight = lightAt(at.xz);
          vUv = mat2(c, s, -s, c) * vUv;
          gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
        }`,
      fragmentShader: /* glsl */ `
        varying vec2 vUv; varying vec4 vTone; varying vec2 vSeed; varying vec3 vWorld; varying vec3 vRight; varying vec3 vUp; varying vec3 vLight;
        ${COMMON}
        ${HAZE}
        void main() {
          float r = length(vUv);
          vec2 q = vUv * 1.7 + vSeed * 40.0;
          float lumps = fnoise(q + vSeed.y * 0.6);
          float body = 1.0 - smoothstep(0.35 + 0.5 * lumps, 0.62 + 0.42 * lumps, r);
          if (body <= 0.003) discard;
          vec3 view = cross(vRight, vUp);
          vec2 bumpy = vUv + (vec2(lumps, fnoise(q.yx + 5.0)) - 0.5) * 0.9;
          vec3 n = normalize(vRight * bumpy.x + vUp * bumpy.y + view * sqrt(max(0.05, 1.0 - dot(bumpy, bumpy) * 0.8)));
          float wrap = clamp(dot(n, toSun) * 0.5 + 0.5, 0.0, 1.0);
          vec3 c = vTone.rgb * (vLight * (0.75 + 0.3 * n.y) + sunLight * 0.31831 * (0.25 + 0.75 * wrap));
          // Thins out where it meets the ground, so no straight cut shows.
          float a = vTone.a * body * smoothstep(-0.48, 0.25, vWorld.y);
          gl_FragColor = vec4(throughAir(c, cameraPosition, vWorld), a);
        }`,
    });
    this.mesh = new THREE.InstancedMesh(g, m, MAX) as unknown as typeof this.mesh;
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 40;
  }

  add(p: Puff) {
    if (this.list.length >= MAX) this.list.shift();
    this.list.push({ ...p, age: 0, seed: Math.random() });
  }

  clear() {
    this.list.length = 0;
  }

  update(dt: number, eye: THREE.Vector3) {
    this.list = this.list.filter((p) => (p.age += dt) < p.life);
    for (const p of this.list) {
      const drag = Math.exp(-2.2 * dt);
      p.vx *= drag;
      p.vz *= drag;
      p.vy = p.vy * drag - p.weight * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.z += p.vz * dt;
      p.size += p.grow * dt;
    }
    // Far ones first.
    const d = (p: Puff) => (p.x - eye.x) ** 2 + (p.y - eye.y) ** 2 + (p.z - eye.z) ** 2;
    this.list.sort((a, b) => d(b) - d(a));
    this.list.forEach((p, i) => {
      const t = p.age / p.life;
      const a = p.alpha * Math.min(1, t * 9) * (1 - t) ** 1.4;
      this.at.set([p.x, p.y, p.z, p.size], i * 4);
      this.tone.set([p.color.r, p.color.g, p.color.b, a], i * 4);
      this.seed.set([p.seed, p.seed * 7 + p.age * 0.35], i * 2);
    });
    this.mesh.count = this.list.length;
    this.mesh.visible = this.list.length > 0;
    for (const n of ['at', 'tone', 'seed']) this.mesh.geometry.getAttribute(n).needsUpdate = true;
  }
}
