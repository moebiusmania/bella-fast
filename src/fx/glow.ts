import * as THREE from 'three';
import { plan } from '../maps/zona';
import { U } from '../render/shade';

/** Light you can see in the air: cones under the street lamps, halos round the bulbs, the car's own beams. */
export class Glow {
  readonly group = new THREE.Group();
  readonly beams = new THREE.Group();
  private strength = { value: 0 };
  private beam = { value: 0 };

  constructor() {
    const n = plan.lamps.length;
    const bulbs = plan.lamps.map(([x, z, yaw]) => new THREE.Vector3(x + Math.sin(yaw) * 2.45, 8.9, z + Math.cos(yaw) * 2.45));
    const cone = new THREE.CylinderGeometry(0.16, 1, 1, 24, 1, true).translate(0, -0.5, 0);
    const shader = (additive: { value: number }) => ({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      uniforms: { ...U, strength: additive },
    });
    const cones = new THREE.InstancedMesh(
      cone,
      new THREE.ShaderMaterial({
        ...shader(this.strength),
        vertexShader: /* glsl */ `
          varying float vDown; varying vec3 vN; varying vec3 vWorld;
          void main() {
            vDown = -position.y;
            vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0);
            vWorld = w.xyz;
            vN = mat3(modelMatrix) * mat3(instanceMatrix) * vec3(normal.x, 0.0, normal.z);
            gl_Position = projectionMatrix * viewMatrix * w;
          }`,
        fragmentShader: /* glsl */ `
          uniform float strength;
          varying float vDown; varying vec3 vN; varying vec3 vWorld;
          void main() {
            vec3 v = cameraPosition - vWorld;
            float d = length(v);
            float face = abs(dot(normalize(vN), normalize(vec3(v.x, 0.0, v.z))));
            float a = pow(face, 2.2) * pow(max(0.0, 1.0 - vDown), 1.7) * exp(-d * 0.006) * smoothstep(1.0, 5.0, d);
            gl_FragColor = vec4(vec3(1.0, 0.66, 0.32), a * strength * 0.13);
          }`,
      }),
      n,
    );
    const m = new THREE.Matrix4();
    bulbs.forEach((b, i) => cones.setMatrixAt(i, m.compose(b, new THREE.Quaternion(), new THREE.Vector3(4.6, 8.9, 4.6))));
    cones.frustumCulled = false;
    cones.renderOrder = 35;

    const quad = new THREE.InstancedBufferGeometry();
    const plane = new THREE.PlaneGeometry(2, 2);
    quad.index = plane.index;
    quad.setAttribute('position', plane.getAttribute('position'));
    quad.setAttribute('at', new THREE.InstancedBufferAttribute(new Float32Array(bulbs.flatMap((b) => b.toArray())), 3));
    quad.instanceCount = n;
    const halos = new THREE.Mesh(
      quad,
      new THREE.ShaderMaterial({
        ...shader(this.strength),
        vertexShader: /* glsl */ `
          attribute vec3 at;
          varying vec2 vAt; varying float vFar;
          void main() {
            vAt = position.xy;
            vec4 p = viewMatrix * vec4(at, 1.0);
            vFar = -p.z;
            p.xy += position.xy * (0.8 + vFar * 0.018);
            p.z += 0.8;
            gl_Position = projectionMatrix * p;
          }`,
        fragmentShader: /* glsl */ `
          uniform float strength;
          varying vec2 vAt; varying float vFar;
          void main() {
            float r = length(vAt);
            float a = exp(-r * r * 9.0) * 0.55 + exp(-r * 3.4) * 0.25 * smoothstep(1.0, 0.6, r);
            gl_FragColor = vec4(vec3(1.0, 0.72, 0.4), a * strength * 0.8 * exp(-vFar * 0.0022));
          }`,
      }),
    );
    halos.frustumCulled = false;
    halos.renderOrder = 36;
    this.group.add(cones, halos);

    // The headlamps' shafts: hollow wedges, brightest seen from the side.
    const ray = new THREE.CylinderGeometry(0.1, 1, 1, 24, 6, true).translate(0, -0.5, 0).rotateX(-Math.PI / 2); // opens towards +z
    const rays = new THREE.ShaderMaterial({
      ...shader(this.beam),
      vertexShader: /* glsl */ `
        varying float vT; varying vec3 vN; varying vec3 vWorld;
        void main() {
          vT = position.z;
          vec3 p = vec3(position.x * 2.1, position.y * 0.75, position.z * 13.0);
          vec4 w = modelMatrix * vec4(p, 1.0);
          vWorld = w.xyz;
          vN = mat3(modelMatrix) * normalize(vec3(normal.x, normal.y * 2.0, 0.0));
          gl_Position = projectionMatrix * viewMatrix * w;
        }`,
      fragmentShader: /* glsl */ `
        uniform float strength;
        varying float vT; varying vec3 vN; varying vec3 vWorld;
        void main() {
          float face = abs(dot(normalize(vN), normalize(cameraPosition - vWorld)));
          float a = pow(face, 2.0) * pow(max(0.0, 1.0 - vT), 2.2) * smoothstep(0.0, 0.03, vT) * smoothstep(-0.1, 0.35, vWorld.y);
          gl_FragColor = vec4(vec3(1.0, 0.9, 0.7), a * strength * 0.16);
        }`,
    });
    for (let i = 0; i < 2; i++) {
      const r = new THREE.Mesh(ray, rays);
      r.rotation.x = 0.035;
      r.renderOrder = 37;
      r.frustumCulled = false;
      this.beams.add(r);
    }
  }

  /** Before a car's headlamps: the left one, and its mirror image. */
  mount([x, y, z]: readonly [number, number, number]) {
    this.beams.children.forEach((r, i) => r.position.set(i ? x : -x, y, z));
  }

  /** How much the air shows light: a little on a clear night, a lot in fog. */
  set(lamps: number, beam: number) {
    this.strength.value = lamps;
    this.beam.value = beam;
    this.group.visible = lamps > 0;
    this.beams.visible = beam > 0;
  }
}
