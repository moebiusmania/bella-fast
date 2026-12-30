import * as THREE from 'three';
import hobby from './car.json';
import { modelGeometry, type ModelsHead } from './crowd';
import { materials } from './materials.json';
import type { Pack } from './pack';
import protector from './protector.json';
import { U, finish } from './shade';
import ufo from './ufo.json';

type WheelName = 'fl' | 'fr' | 'rl' | 'rr';
const WHEELS: WheelName[] = ['fl', 'fr', 'rl', 'rr'];

export type CarName = 'hobby' | 'protector' | 'ufo';
/** What it sounds like: see src/game/audio.ts. */
export type Voice = 'twin' | 'diesel' | 'saucer';
type Place = [number, number, number];

export interface Wheels {
  at: Record<WheelName, Place>;
  radius: number;
  tread: number; // half the width of the mark they leave
  /** How quickly the body answers on its springs: 1 for a light car, less for a heavy one. */
  spring: number;
}

/** Where things are on a car, and what is its own. Things in pairs: the left one, the other is its mirror image. */
interface Build {
  parts: string; // what its parts are called in models.bin
  steering: { at: Place; axis: Place };
  /** Driver's eye. */
  seat: Place;
  /** A driver one can see, whose head turns about its neck. */
  neck?: Place;
  /** None: it hovers. */
  wheels: Wheels | null;
  voice: Voice;
  /** How much further back and higher than usual it is followed, for the road to be seen past it. */
  room: [number, number];
  /** Half its width, its height, half its length: what the motion blur leaves sharp. */
  size: Place;
  beam: Place; // where the light of both headlamps comes from
  tail: Place;
  headlamp: Place;
  pipe: Place; // where the nitro comes out
}
const place = (a: number[]) => a as Place;
const wheelsAt = (p: typeof hobby.pivots) => ({ fl: place(p.Wheel_FL), fr: place(p.Wheel_FR), rl: place(p.Wheel_RL), rr: place(p.Wheel_RR) });
export const BUILDS: Record<CarName, Build> = {
  hobby: {
    parts: 'hero',
    steering: { at: place(hobby.pivots.Steering_Wheel), axis: place(hobby.steerAxis) },
    seat: [0.33, 1.33, -0.1],
    wheels: { at: wheelsAt(hobby.pivots), radius: 0.32, tread: 0.085, spring: 1 },
    voice: 'twin',
    room: [0, 0],
    size: [1.05, 1.75, 1.95],
    beam: [0, 0.62, 1.55],
    tail: [0, 0.6, -1.75],
    headlamp: [0.53, 0.63, 1.72],
    pipe: [0.36, 0.3, -1.76],
  },
  protector: {
    parts: 'protector',
    steering: { at: place(protector.pivots.Steering_Wheel), axis: place(protector.steerAxis) },
    seat: [0.43, 1.47, -0.14],
    wheels: { at: wheelsAt(protector.pivots), radius: 0.4, tread: 0.11, spring: 0.72 },
    voice: 'diesel',
    room: [0.3, 0.55],
    size: [1.1, 2.15, 2.15],
    beam: [0, 0.89, 1.75],
    tail: [0, 0.8, -1.9],
    headlamp: [0.607, 0.89, 1.72],
    pipe: [0.47, 0.375, -1.92],
  },
  ufo: {
    parts: 'ufo',
    steering: { at: place(ufo.pivots.Steering_Wheel), axis: place(ufo.steerAxis) },
    seat: [0, 1.27, -0.08],
    neck: place(ufo.pivots.Driver_Head),
    wheels: null,
    voice: 'saucer',
    room: [0, 0],
    size: [1.55, 2.05, 1.55],
    beam: [0, 0.7, 1.5],
    tail: [0, 0.65, -1.5],
    headlamp: [0.54, 0.7, 1.33],
    pipe: [0.3, 0.5, -1.33],
  },
};

export const carNames = Object.keys(BUILDS) as CarName[];

/** How the lamps shine, 0..1 each. `chase` is how many times the bulbs have gone round, `under` how hard the hover ring glows. */
export const lamps = { head: { value: 0 }, tail: { value: 0 }, brake: { value: 0 }, blinkL: { value: 0 }, blinkR: { value: 0 }, dirt: { value: 0 }, chase: { value: 0 }, under: { value: 1 } };

/** A car's paint: the colour as seen (sRGB), how much of it is metal flake, how soft its mirror is. */
export interface Lacquer {
  color: string;
  metal: number;
  rough: number;
}
const lacquer = { lacquer: { value: new THREE.Color() }, flake: { value: 0 }, satin: { value: 0 } };

const TABLE = (() => {
  const n = materials.length;
  const list = (f: (m: (typeof materials)[number]) => number) => `float[${n}](${materials.map((m) => f(m).toFixed(3)).join(', ')})`;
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

/** `mirrors`: it has bare metal that should show the sky. */
function bodyMaterial(mirrors: boolean): THREE.MeshPhysicalMaterial {
  const m = new THREE.MeshPhysicalMaterial({ roughness: 1, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.03 });
  m.defines = { ...m.defines, OWN_LIGHTS: '', ...(mirrors && { MIRRORS: '' }) };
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
    head: `${TABLE}\nuniform float stageOn; uniform vec3 stageKey, stageFrom;\nuniform float head, tail, brake, blinkL, blinkR, dirt, chase, under, clearly, flake, satin;\nuniform vec3 lacquer;\ncentroid varying vec3 vPaint; centroid varying vec3 vBaked; varying vec3 vOwn; flat varying float vPart;`,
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
      else if (kind == 4.0) glowing = vec3(1.0, 0.32, 0.02) * (vOwn.x > 0.0 ? blinkL : blinkR) * 5.0;
      else if (kind == 5.0) {
        // Two waves of light run round the bulbs; the one on the aerial, in the middle, beats with them.
        float round = dot(vOwn.xz, vOwn.xz) < 0.01 ? 0.0 : atan(vOwn.x, vOwn.z) * 0.15915494 * 2.0;
        glowing = vPaint * (0.3 + 3.2 * pow(0.5 + 0.5 * cos(6.2831853 * (round - chase)), 3.0));
      } else if (kind == 6.0) glowing = vPaint * under * 1.8;`,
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
function underneath({ at, tread }: Wheels, length: number): THREE.Mesh<THREE.PlaneGeometry, THREE.ShaderMaterial> {
  const [track, , front] = at.fl;
  const f = (v: number) => v.toFixed(3);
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
          float under = 1.0 - smoothstep(-0.55, 0.5, box(vAt, vec2(${f(track + 0.205)}, ${f(length)}), 0.3));
          vec2 w = vec2(abs(vAt.x) - ${f(track)}, vAt.y > 0.0 ? vAt.y - ${f(front)} : vAt.y + ${f(-at.rl[2])});
          float wheel = 1.0 - smoothstep(-0.06, 0.12, box(w, vec2(${f(tread + 0.025)}, 0.17), 0.05));
          gl_FragColor = vec4(0.012, 0.01, 0.02, max(under * under * 0.8, wheel * 0.9) * depth);
        }`,
    }),
  );
  m.position.y = 0.012;
  m.renderOrder = 4;
  return m;
}

/** Under the saucer: its shadow, softer for hanging in the air, and in it the light of the hover ring. */
function aura(): THREE.Mesh<THREE.PlaneGeometry, THREE.ShaderMaterial> {
  const m = new THREE.Mesh(
    new THREE.PlaneGeometry(5, 5).rotateX(-Math.PI / 2),
    new THREE.ShaderMaterial({
      transparent: true,
      premultipliedAlpha: true, // it both darkens and shines
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -4,
      polygonOffsetUnits: -8,
      uniforms: { depth: { value: 1 }, under: lamps.under, chase: lamps.chase },
      vertexShader: 'varying vec2 vAt; void main() { vAt = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: /* glsl */ `
        uniform float depth, under, chase;
        varying vec2 vAt;
        void main() {
          float r = length(vAt);
          float dark = (1.0 - smoothstep(0.5, 1.65, r)) * 0.62 * depth;
          float ripple = 0.88 + 0.12 * sin(r * 13.0 - chase * 12.0);
          float glow = (exp(-r * r * 1.5) * 0.5 + exp(-pow((r - 0.45) * 3.4, 2.0)) * 0.35) * ripple * under * smoothstep(2.5, 1.6, r);
          gl_FragColor = vec4(vec3(0.012, 0.01, 0.02) * dark + vec3(0.2, 1.0, 0.68) * glow, dark);
        }`,
    }),
  );
  m.position.y = 0.012;
  m.renderOrder = 4;
  return m;
}

/** A car: body on springs, and four wheels that roll, steer and fold flat to hover, or none and a driver one can see. */
export class CarModel {
  readonly object = new THREE.Group();
  readonly body = new THREE.Group();
  readonly wheels: Partial<Record<WheelName, THREE.Group>> = {};
  /** The driver's, if there is one to see. */
  readonly head: THREE.Group | null = null;
  readonly steering = new THREE.Group();
  readonly build: Build;
  private steerAxis: THREE.Vector3;
  /** Contact shade; `depth` fades it when the car leaves the ground. */
  readonly shade: THREE.Mesh<THREE.PlaneGeometry, THREE.ShaderMaterial>;
  /** Driver's eye. */
  readonly seat = new THREE.Object3D();

  constructor(
    readonly name: CarName,
    models: Pack<ModelsHead>,
    depth: THREE.Material,
  ) {
    const build = (this.build = BUILDS[name]);
    this.steerAxis = new THREE.Vector3(...build.steering.axis);
    this.shade = build.wheels ? underneath(build.wheels, build.size[2] - 0.23) : aura();
    const body = bodyMaterial(!build.wheels);
    const mesh = (name: string, material: THREE.Material, casts = true) => {
      const { geometry } = modelGeometry(models, `${build.parts}_${name}`);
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
    if (build.wheels)
      for (const k of WHEELS) {
        const g = new THREE.Group();
        g.rotation.order = 'YXZ';
        g.position.set(...build.wheels.at[k]);
        g.userData.rest = g.position.clone();
        g.add(mesh(k, body));
        this.object.add(g);
        this.wheels[k] = g;
      }
    if (build.neck) {
      this.head = new THREE.Group();
      this.head.rotation.order = 'YXZ';
      this.head.position.set(...build.neck);
      this.head.add(mesh('head', body));
      this.body.add(this.head);
    }
    this.steering.position.set(...build.steering.at);
    this.seat.position.set(...build.seat);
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

  /** From inside, the panes would be all reflection and the cabin black: eyes get used to its shade. And we look out of the driver's head. */
  seeThrough(on: boolean) {
    if (this.head) this.head.visible = !on;
    stageUniforms.clearly.value = on ? 1 : 0;
  }

  /** Tells the shaders where lamps and flames are. */
  shine(beam: number) {
    const m = this.body.matrixWorld;
    U.beamPos.value.set(...this.build.beam).applyMatrix4(m);
    U.beamDir.value.set(0, -0.05, 1).transformDirection(m);
    U.beamSide.value.set(1, 0, 0).transformDirection(m);
    U.beamColor.value.setRGB(1, 0.88, 0.68).multiplyScalar(beam * 26);
    U.tailPos.value.set(...this.build.tail).applyMatrix4(m);
    U.tailColor.value.setRGB(1, 0.05, 0.02).multiplyScalar(beam * 0.05 + lamps.brake.value * 0.35 * Math.min(1, beam + 0.15));
  }
}
