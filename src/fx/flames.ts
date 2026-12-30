import * as THREE from 'three';
import { U } from '../render/shade';

/** The nitro's twin flames, out of the tail. */
export class Flames {
  readonly group = new THREE.Group();
  private power = { value: 0 };
  private light = new THREE.Vector3(); // from where the flames light the road

  constructor() {
    const g = new THREE.CylinderGeometry(1, 1, 1, 18, 14, true).translate(0, 0.5, 0).rotateX(-Math.PI / 2); // grows towards -z
    const m = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      uniforms: { time: U.time, power: this.power },
      vertexShader: /* glsl */ `
        uniform float time; uniform float power;
        varying float vT; varying float vA; varying vec3 vN; varying vec3 vV;
        void main() {
          float t = -position.z;
          vT = t;
          vA = atan(position.y, position.x);
          float shape = 0.075 * (0.55 + 1.9 * t) * pow(1.0 - t, 0.65) * (0.65 + 0.35 * power);
          float flick = 1.0 + 0.16 * sin(time * 61.0 + t * 17.0) + 0.1 * sin(time * 97.0 + vA * 3.0);
          vec3 p = vec3(position.xy * shape * flick, position.z * (1.15 * power * (0.9 + 0.12 * sin(time * 43.0))));
          p.xy += vec2(sin(time * 23.0 + t * 9.0), cos(time * 19.0 + t * 8.0)) * 0.02 * t;
          vec4 q = modelViewMatrix * vec4(p, 1.0);
          vN = normalMatrix * vec3(position.xy, 0.25);
          vV = -q.xyz;
          gl_Position = projectionMatrix * q;
        }`,
      fragmentShader: /* glsl */ `
        uniform float time; uniform float power;
        varying float vT; varying float vA; varying vec3 vN; varying vec3 vV;
        void main() {
          float face = abs(dot(normalize(vN), normalize(vV)));
          float core = pow(face, 1.6);
          float wave = 0.75 + 0.25 * sin(vT * 26.0 - time * 70.0);
          vec3 c = mix(vec3(0.95, 1.0, 1.25) * 7.0, vec3(0.1, 0.42, 1.5) * 4.0, smoothstep(0.0, 0.35, vT));
          c = mix(c, vec3(0.75, 0.22, 1.15) * 2.2, smoothstep(0.4, 1.0, vT));
          gl_FragColor = vec4(c * wave, core * (1.0 - vT) * power);
        }`,
    });
    for (let i = 0; i < 2; i++) {
      const f = new THREE.Mesh(g, m);
      f.renderOrder = 42;
      f.frustumCulled = false;
      this.group.add(f);
    }
  }

  /** Out of a car's pipes: the left one, and its mirror image. */
  mount([x, y, z]: readonly [number, number, number]) {
    this.group.children.forEach((f, i) => f.position.set(i ? x : -x, y, z));
    this.light.set(0, y + 0.05, z - 0.54);
  }

  update(on: boolean, dt: number) {
    const to = on ? 1 : 0;
    this.power.value += (to - this.power.value) * (1 - Math.exp(-(on ? 16 : 9) * dt));
    this.group.visible = this.power.value > 0.02;
    if (!this.group.visible) {
      U.nitro.value.w = 0;
      return;
    }
    this.group.updateWorldMatrix(true, false);
    const p = this.light.clone().applyMatrix4(this.group.matrixWorld);
    U.nitro.value.set(p.x, p.y, p.z, this.power.value * (0.85 + 0.15 * Math.sin(U.time.value * 60)) * 0.6);
  }
}
