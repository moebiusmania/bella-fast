import * as THREE from 'three';
import { HAZE, U } from '../render/shade';

/** Rubber left on the road and furrows left in the grass: a long ribbon per wheel, the oldest metres reused. */
const PIECES = 1400;
const STEP = 0.35;

export class Skids {
  readonly mesh: THREE.Mesh;
  private pos = new Float32Array(PIECES * 4 * 3);
  private tone = new Float32Array(PIECES * 4 * 4);
  private next = 0;
  private last = new Map<number, { x: number; z: number; lx: number; lz: number; rx: number; rz: number; a: number } | null>();

  constructor() {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('tone', new THREE.BufferAttribute(this.tone, 4).setUsage(THREE.DynamicDrawUsage));
    const index = new Uint32Array(PIECES * 6);
    for (let i = 0; i < PIECES; i++) index.set([0, 1, 2, 1, 3, 2].map((k) => i * 4 + k), i * 6);
    g.setIndex(new THREE.BufferAttribute(index, 1));
    this.mesh = new THREE.Mesh(
      g,
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
        polygonOffset: true,
        polygonOffsetFactor: -3,
        polygonOffsetUnits: -6,
        uniforms: U,
        vertexShader: 'attribute vec4 tone; varying vec4 vTone; varying vec3 vWorld; void main() { vTone = tone; vWorld = position; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }',
        fragmentShader: /* glsl */ `
          ${HAZE}
          uniform vec3 openLight;
          varying vec4 vTone; varying vec3 vWorld;
          void main() { gl_FragColor = vec4(throughAir(vTone.rgb * openLight, cameraPosition, vWorld), vTone.a); }`,
      }),
    );
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 3;
  }

  clear() {
    this.tone.fill(0);
    this.last.clear();
    this.mesh.geometry.getAttribute('tone').needsUpdate = true;
  }

  /** The wheel is at (x, z), half `w` wide, pressing with strength `a`. */
  press(wheel: number, x: number, z: number, y: number, w: number, a: number, color: THREE.Color) {
    const was = this.last.get(wheel);
    if (a < 0.04) {
      this.last.set(wheel, null);
      return;
    }
    if (!was) {
      this.last.set(wheel, { x, z, lx: x, lz: z, rx: x, rz: z, a: 0 });
      return;
    }
    const dx = x - was.x;
    const dz = z - was.z;
    const l = Math.hypot(dx, dz);
    if (l < STEP) return;
    if (l > 5) {
      this.last.set(wheel, null);
      return;
    }
    const [nx, nz] = [(dz / l) * w, (-dx / l) * w];
    const now = { x, z, lx: x + nx, lz: z + nz, rx: x - nx, rz: z - nz, a };
    if (was.a === 0) Object.assign(was, { lx: was.x + nx, lz: was.z + nz, rx: was.x - nx, rz: was.z - nz });
    const i = this.next;
    this.next = (this.next + 1) % PIECES;
    const h = y + 0.016;
    this.pos.set([was.lx, h, was.lz, was.rx, h, was.rz, now.lx, h, now.lz, now.rx, h, now.rz], i * 12);
    for (let k = 0; k < 4; k++) this.tone.set([color.r, color.g, color.b, k < 2 ? was.a : a], (i * 4 + k) * 4);
    const g = this.mesh.geometry;
    for (const [n, s] of [['position', 12], ['tone', 16]] as const) {
      const b = g.getAttribute(n) as THREE.BufferAttribute;
      b.addUpdateRange(i * s, s);
      b.needsUpdate = true;
    }
    this.last.set(wheel, now);
  }
}
