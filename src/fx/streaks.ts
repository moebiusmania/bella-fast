import * as THREE from 'three';
import { HAZE, U } from '../render/shade';

/** Bright bits drawn as lines along their path: sparks, blades of grass, drops, rushing air. */
const MAX = 420;

export interface Streak {
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  life: number;
  width: number;
  /** Seconds of its path that show. */
  trail: number;
  color: THREE.Color; // may be brighter than white
  gravity: number;
  bounce: number;
  alpha?: number;
}

export class Streaks {
  readonly mesh: THREE.Mesh<THREE.InstancedBufferGeometry, THREE.ShaderMaterial>;
  private list: (Streak & { age: number })[] = [];
  private a = new Float32Array(MAX * 4);
  private b = new Float32Array(MAX * 3);
  private c = new Float32Array(MAX * 4);

  constructor(additive: boolean) {
    const g = new THREE.InstancedBufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, 0, 0, 1, 0, 0, -1, 1, 0, 1, 1, 0]), 3));
    g.setIndex([0, 1, 2, 1, 3, 2]);
    g.setAttribute('head', new THREE.InstancedBufferAttribute(this.a, 4).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('tail', new THREE.InstancedBufferAttribute(this.b, 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('tone', new THREE.InstancedBufferAttribute(this.c, 4).setUsage(THREE.DynamicDrawUsage));
    this.mesh = new THREE.Mesh(
      g,
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
        uniforms: U,
        vertexShader: /* glsl */ `
          attribute vec4 head; attribute vec3 tail; attribute vec4 tone;
          varying vec2 vAt; varying vec4 vTone; varying vec3 vWorld;
          void main() {
            vec3 p = mix(head.xyz, tail, position.y), along = normalize(head.xyz - tail + vec3(1e-5));
            vec3 side = normalize(cross(along, p - cameraPosition));
            float w = max(head.w, distance(p, cameraPosition) * 0.0007);
            vWorld = p + side * position.x * w + along * w * (0.5 - position.y);
            vAt = position.xy;
            vTone = vec4(tone.rgb, tone.a * head.w / w);
            gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
          }`,
        fragmentShader: /* glsl */ `
          ${HAZE}
          varying vec2 vAt; varying vec4 vTone; varying vec3 vWorld;
          void main() {
            float a = (1.0 - vAt.x * vAt.x) * (1.0 - vAt.y) * vTone.a;
            gl_FragColor = vec4(${additive ? 'vTone.rgb' : 'throughAir(vTone.rgb, cameraPosition, vWorld)'}, a);
          }`,
      }),
    );
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 41;
  }

  add(s: Streak) {
    if (this.list.length >= MAX) this.list.shift();
    this.list.push({ ...s, age: 0 });
  }

  clear() {
    this.list.length = 0;
  }

  update(dt: number) {
    this.list = this.list.filter((s) => (s.age += dt) < s.life);
    this.list.forEach((s, i) => {
      s.vy -= s.gravity * dt;
      s.x += s.vx * dt;
      s.y += s.vy * dt;
      s.z += s.vz * dt;
      if (s.y < 0.02 && s.bounce > 0) {
        s.y = 0.02;
        s.vy = Math.abs(s.vy) * s.bounce;
        s.vx *= 0.7;
        s.vz *= 0.7;
      }
      this.a.set([s.x, s.y, s.z, s.width], i * 4);
      this.b.set([s.x - s.vx * s.trail, Math.max(s.bounce ? 0.01 : -9, s.y - s.vy * s.trail), s.z - s.vz * s.trail], i * 3);
      this.c.set([s.color.r, s.color.g, s.color.b, (s.alpha ?? 1) * Math.min(1, s.age * 30) * (1 - s.age / s.life)], i * 4);
    });
    const g = this.mesh.geometry;
    g.instanceCount = this.list.length;
    this.mesh.visible = this.list.length > 0;
    for (const n of ['head', 'tail', 'tone']) g.getAttribute(n).needsUpdate = true;
  }
}
