import * as THREE from 'three';
import spec from './car.json';
import { modelGeometry, type ModelsHead } from './crowd';
import type { Pack } from './pack';
import { U, finish } from './shade';

type WheelName = 'fl' | 'fr' | 'rl' | 'rr';
const WHEELS: Record<WheelName, keyof typeof spec.pivots> = { fl: 'Wheel_FL', fr: 'Wheel_FR', rl: 'Wheel_RL', rr: 'Wheel_RR' };
export const WHEEL_RADIUS = 0.32;

/** How the lamps shine, 0..1 each. */
export const lamps = { head: { value: 0 }, tail: { value: 0 }, brake: { value: 0 }, blinkL: { value: 0 }, blinkR: { value: 0 }, dirt: { value: 0 } };

/** A car's paint: the colour as seen (sRGB), how much of it is metal flake, how soft its mirror is. */
export interface Lacquer {
  color: string;
  metal: number;
  rough: number;
}
const lacquer = { lacquer: { value: new THREE.Color() }, flake: { value: 0 }, satin: { value: 0 } };

const TABLE = (() => {
  const n = spec.materials.length;
  const list = (f: (m: (typeof spec.materials)[number]) => number) => `float[${n}](${spec.materials.map((m) => f(m).toFixed(3)).join(', ')})`;
  return `const float ROUGH[${n}] = ${list((m) => m.rough)};\nconst float METAL[${n}] = ${list((m) => m.metal)};\nconst float KIND[${n}] = ${list((m) => m.kind)};`;
})();

const LIGHT = /* glsl */ `
vec3 standingLight(vec3 at, vec2 seen) {
  vec3 floorLight = lightAt(at.xz);
  vec3 g = groundAt(at.xz);
  vec3 c = mix(mix(GRASS * 1.3, CONCRETE, smoothstep(-0.5, 0.5, g.y)), TARMAC * 1.3, smoothstep(-0.5, 0.5, g.x));
  return floorLight * seen.x + c * (floorLight + sunLight * max(toSun.y, 0.0) * 0.31831 * 0.7) * seen.y;
}
`;

/** Where the car stands: the menus' garage has no ground map, and brings its own light. */
export const stage = { on: { value: 0 }, above: { value: new THREE.Color(1, 1, 1) }, below: { value: new THREE.Color(0.4, 0.35, 0.3) }, key: { value: new THREE.Color(0, 0, 0) }, from: { value: new THREE.Vector3(0.45, 0.62, 0.64) } };

function bodyMaterial(): THREE.MeshPhysicalMaterial {
  const m = new THREE.MeshPhysicalMaterial({ roughness: 1, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.03 });
  m.defines = { ...m.defines, OWN_LIGHTS: '' };
  return finish(m, {
    key: 'hero',
    uniforms: { ...lamps, ...lacquer, clearly: stageUniforms.clearly, stageOn: stage.on, stageAbove: stage.above, stageBelow: stage.below, stageKey: stage.key, stageFrom: stage.from },
    vertexHead: /* glsl */ `
      attribute vec4 paint; attribute vec4 seen;
      uniform float stageOn; uniform vec3 stageAbove, stageBelow;
      centroid varying vec3 vPaint; centroid varying vec3 vBaked; varying vec3 vOwn; flat varying float vPart;
      ${LIGHT}`,
    vertex: 'vPaint = toLinear(paint.rgb); vPart = floor(paint.a * 255.0 + 0.5); vOwn = position;',
    vertexEnd: 'vBaked = stageOn > 0.5 ? stageAbove * seen.x + stageBelow * seen.y : standingLight(vWorld, seen.xy);',
    head: `${TABLE}\nuniform float stageOn; uniform vec3 stageKey, stageFrom;\nuniform float head, tail, brake, blinkL, blinkR, dirt, clearly, flake, satin;\nuniform vec3 lacquer;\ncentroid varying vec3 vPaint; centroid varying vec3 vBaked; varying vec3 vOwn; flat varying float vPart;`,
    surface: /* glsl */ `
      int part = int(vPart + 0.5);
      float kind = KIND[part];
      diffuseColor.rgb = vPaint;
      rough = ROUGH[part];
      metal = METAL[part];
      ambient = vBaked + clearly * lightTop * 0.13 * (0.75 + 0.25 * worldNormal.y);
      if (stageOn > 0.5) ambient += stageKey * pow(dot(worldNormal, stageFrom) * 0.5 + 0.5, 2.5);
      if (kind == 1.0) {
        // Lacquer, with the dust of the yards thrown up along the sills.
        coat = 1.0;
        diffuseColor.rgb = lacquer;
        metal = flake;
        rough = satin;
        float splash = smoothstep(0.62, 0.2, vOwn.y + (fnoise(vOwn.zy * 5.0) - 0.5) * 0.35) * dirt;
        diffuseColor.rgb = mix(diffuseColor.rgb, EARTH * 0.8, splash * 0.75);
        metal *= 1.0 - splash;
        coat *= 1.0 - splash;
      } else if (kind == 2.0) glowing = vec3(1.0, 0.92, 0.76) * head * 7.0;
      else if (kind == 3.0) { coat = 0.6; glowing = vec3(1.0, 0.035, 0.012) * (tail * 1.3 + brake * 5.5); }
      else if (kind == 4.0) glowing = vec3(1.0, 0.32, 0.02) * (vOwn.x > 0.0 ? blinkL : blinkR) * 5.0;`,
  });
}

function glassMaterial(): THREE.MeshPhysicalMaterial {
  return finish(new THREE.MeshPhysicalMaterial({ roughness: 1, metalness: 0, transparent: true, depthWrite: false }), {
    key: 'heroglass',
    uniforms: { ...stageUniforms },
    vertexHead: `attribute vec4 paint; attribute vec4 seen; uniform float stageOn; uniform vec3 stageAbove, stageBelow; centroid varying vec3 vBaked;\n${LIGHT}`,
    vertexEnd: 'vBaked = stageOn > 0.5 ? stageAbove * seen.x + stageBelow * seen.y : standingLight(vWorld, seen.xy);',
    head: 'centroid varying vec3 vBaked; uniform float clearly;',
    surface: 'diffuseColor = vec4(vec3(0.02, 0.035, 0.04), 0.0); rough = 0.03; ambient = max(vBaked, openLight * 0.6);',
    after: /* glsl */ `
      float edge = pow(1.0 - clamp(dot(normalize(cameraPosition - vWorld), worldNormal), 0.0, 1.0), 3.0);
      vec3 shine = totalSpecular + getIBLRadiance(geometryViewDir, geometryNormal, 0.03) * (0.05 + 0.75 * edge);
      diffuseColor.a = mix(clamp(0.3 + 0.6 * edge, 0.0, 0.9), 0.06, clearly);
      outgoingLight = (vec3(0.01, 0.02, 0.022) * diffuseColor.a + shine * mix(1.0, 0.25, clearly)) / max(diffuseColor.a, 0.02);`,
  });
}
const stageUniforms = { stageOn: stage.on, stageAbove: stage.above, stageBelow: stage.below, clearly: { value: 0 } };

/** The dark under the car, softest at its edges: what tells the eye that it touches the ground. */
function underneath(): THREE.Mesh<THREE.PlaneGeometry, THREE.ShaderMaterial> {
  const m = new THREE.Mesh(
    new THREE.PlaneGeometry(3.4, 5.4).rotateX(-Math.PI / 2),
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -4,
      polygonOffsetUnits: -8,
      uniforms: { depth: { value: 1 } },
      vertexShader: 'varying vec2 vAt; void main() { vAt = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: /* glsl */ `
        uniform float depth;
        varying vec2 vAt;
        float box(vec2 p, vec2 h, float r) { vec2 d = abs(p) - h + r; return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r; }
        void main() {
          float under = 1.0 - smoothstep(-0.55, 0.5, box(vAt, vec2(0.86, 1.72), 0.3));
          vec2 w = vec2(abs(vAt.x) - 0.655, vAt.y > 0.0 ? vAt.y - 1.09 : vAt.y + 1.18);
          float wheel = 1.0 - smoothstep(-0.06, 0.12, box(w, vec2(0.11, 0.17), 0.05));
          gl_FragColor = vec4(0.012, 0.01, 0.02, max(under * under * 0.8, wheel * 0.9) * depth);
        }`,
    }),
  );
  m.position.y = 0.012;
  m.renderOrder = 4;
  return m;
}

/** The little car: body on springs, four wheels that roll, steer and fold flat to hover. */
export class CarModel {
  readonly object = new THREE.Group();
  readonly body = new THREE.Group();
  readonly wheels: Record<WheelName, THREE.Group>;
  readonly steering = new THREE.Group();
  private steerAxis = new THREE.Vector3().fromArray(spec.steerAxis);
  /** Contact shade; `depth` fades it when the car leaves the ground. */
  readonly shade = underneath();
  /** Driver's eye. */
  readonly seat = new THREE.Object3D();

  constructor(models: Pack<ModelsHead>, depth: THREE.Material) {
    const body = bodyMaterial();
    const mesh = (name: string, material: THREE.Material, casts = true) => {
      const { geometry } = modelGeometry(models, `hero_${name}`);
      const m = new THREE.Mesh(geometry, material);
      m.userData.depth = depth;
      if (casts) m.layers.enable(1);
      m.layers.enable(2);
      return m;
    };
    this.object.rotation.order = 'YXZ';
    this.body.rotation.order = 'YXZ';
    const glass = mesh('glass', glassMaterial(), false);
    glass.renderOrder = 30;
    this.steering.add(mesh('steer', body));
    this.body.add(mesh('body', body), glass, this.steering, this.seat);
    this.object.add(this.body, this.shade);
    this.wheels = Object.fromEntries(
      (Object.keys(WHEELS) as WheelName[]).map((k) => {
        const g = new THREE.Group();
        g.rotation.order = 'YXZ';
        const [x, y, z] = spec.pivots[WHEELS[k]];
        g.position.set(x, y, z);
        g.userData.rest = g.position.clone();
        g.add(mesh(k, body));
        this.object.add(g);
        return [k, g];
      }),
    ) as Record<WheelName, THREE.Group>;
    this.steering.position.fromArray(spec.pivots.Steering_Wheel);
    this.seat.position.set(0.33, 1.33, -0.1);
  }

  paint(p: Lacquer) {
    lacquer.lacquer.value.set(p.color);
    lacquer.flake.value = p.metal;
    lacquer.satin.value = p.rough;
  }

  /** Turns the wheel in the driver's hands, by an angle in radians. */
  steer(angle: number) {
    this.steering.quaternion.setFromAxisAngle(this.steerAxis, angle);
  }

  /** From inside, the panes would be all reflection and the cabin black: eyes get used to its shade. */
  seeThrough(on: boolean) {
    stageUniforms.clearly.value = on ? 1 : 0;
  }

  /** Tells the shaders where lamps and flames are. */
  shine(beam: number) {
    const m = this.body.matrixWorld;
    U.beamPos.value.set(0, 0.62, 1.55).applyMatrix4(m);
    U.beamDir.value.set(0, -0.05, 1).transformDirection(m);
    U.beamSide.value.set(1, 0, 0).transformDirection(m);
    U.beamColor.value.setRGB(1, 0.88, 0.68).multiplyScalar(beam * 26);
    U.tailPos.value.set(0, 0.6, -1.75).applyMatrix4(m);
    U.tailColor.value.setRGB(1, 0.05, 0.02).multiplyScalar(beam * 0.05 + lamps.brake.value * 0.35 * Math.min(1, beam + 0.15));
  }
}
