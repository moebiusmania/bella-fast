import * as THREE from 'three';
import { seeded } from '../sim/geom';
import { modelGeometry, type ModelsHead } from './crowd';
import type { Pack } from './pack';
import { HAZE, U } from './shade';

/** Balloon clouds drifting over the plain. */
export class Clouds {
  readonly group = new THREE.Group();
  private drift: { mesh: THREE.Mesh; speed: number }[] = [];
  private material: THREE.ShaderMaterial;

  constructor(models: Pack<ModelsHead>) {
    this.material = new THREE.ShaderMaterial({
      uniforms: { ...U, lit: { value: new THREE.Color(1, 1, 1) }, shade: { value: new THREE.Color(0.6, 0.7, 0.85) } },
      vertexShader: /* glsl */ `
        attribute vec4 seen;
        varying vec3 vWorld; varying vec3 vN; varying vec2 vSeen;
        void main() {
          vec4 w = modelMatrix * vec4(position, 1.0);
          vWorld = w.xyz;
          vN = mat3(modelMatrix) * normal;
          vSeen = seen.xy;
          gl_Position = projectionMatrix * viewMatrix * w;
          gl_Position.z = min(gl_Position.z, gl_Position.w * 0.99999);
        }`,
      fragmentShader: /* glsl */ `
        uniform vec3 toSun; uniform vec3 lit; uniform vec3 shade;
        varying vec3 vWorld; varying vec3 vN; varying vec2 vSeen;
        ${HAZE}
        void main() {
          vec3 n = normalize(vN), v = normalize(cameraPosition - vWorld);
          // Light goes a long way into a cloud: the shaded side stays bright.
          float wrap = smoothstep(-0.75, 0.95, dot(n, toSun));
          float k = wrap * (0.55 + 0.45 * vSeen.x) * (0.72 + 0.28 * vSeen.y);
          vec3 c = mix(shade, lit, clamp(k * 1.12, 0.0, 1.0));
          float edge = pow(1.0 - clamp(dot(n, v), 0.0, 1.0), 2.5);
          // Against the sun the thin edges glow, and some of that light comes through the whole cloud.
          float against = pow(clamp(dot(-v, toSun), 0.0, 1.0), 5.0);
          c = mix(c, lit, 0.45 * against) + lit * edge * (0.05 + 0.22 * against);
          vec3 sky = skyToward(-v);
          c = mix(c, sky, clamp(0.08 + 0.5 * smoothstep(1400.0, 3600.0, length(cameraPosition - vWorld)) + 0.45 * edge, 0.0, 0.85));
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    const shapes = [0, 1, 2, 3, 4].map((i) => modelGeometry(models, `cloud${i}`).geometry);
    const rnd = seeded(12);
    for (let i = 0; i < 26; i++) {
      const mesh = new THREE.Mesh(shapes[i % 5], this.material);
      const a = (i / 26) * Math.PI * 2 * 2.618 + rnd() * 0.3;
      const far = 1100 + 2100 * rnd();
      const size = far * (0.075 + 0.075 * rnd());
      mesh.position.set(Math.cos(a) * far, 210 + far * (0.12 + 0.2 * rnd()), Math.sin(a) * far);
      mesh.scale.set(size, size * 0.85, size);
      mesh.rotation.y = -a + Math.PI / 2 + (rnd() - 0.5) * 0.8;
      mesh.renderOrder = 11;
      mesh.layers.enable(2);
      this.group.add(mesh);
      this.drift.push({ mesh, speed: 2.5 + rnd() * 3 });
    }
  }

  tint(lit: THREE.Color, shade: THREE.Color, on: boolean) {
    this.group.visible = on;
    this.material.uniforms.lit.value.copy(lit);
    this.material.uniforms.shade.value.copy(shade);
  }

  update(dt: number) {
    for (const { mesh, speed } of this.drift) {
      mesh.position.x += speed * dt;
      if (mesh.position.x > 3400) mesh.position.x -= 6800;
    }
  }
}
