import * as THREE from 'three';
import asphaltUrl from '../textures/asphalt.jpg';
import asphaltNormalUrl from '../textures/asphalt_normal.jpg';
import concreteUrl from '../textures/concrete.jpg';
import grassUrl from '../textures/grass.jpg';
import mudUrl from '../textures/mud.jpg';
import { tiled } from './assets';
import type { Pack } from './pack';
import { finish } from './shade';

/** How the ground looks at a place. Kerb lines come from the distance map, so they stay sharp from any height. */
const GROUND = /* glsl */ `
uniform sampler2D grassMap, asphaltMap, asphaltNormal, concreteMap, mudMap;
varying float vWet;

/** Two scales of the same picture, so that its repeat never shows. */
vec3 twice(sampler2D m, vec2 p, float size) {
  vec3 a = texture2D(m, p / size).rgb, b = texture2D(m, vec2(p.y, -p.x) / (size * 3.7) + 0.31).rgb;
  return a * (0.55 + b * 0.9);
}

/** The plain beyond the town: long strips of maize, wheat, lucerne and ploughed earth between ditches. */
vec3 fieldsAt(vec2 p, vec3 lawn, out float strength) {
  float big = floor(p.x / 900.0) + floor(p.y / 700.0) * 3.0;
  float a = 0.25 + 0.5 * hash1(vec2(big, 3.0));
  vec2 q = mat2(cos(a), sin(a), -sin(a), cos(a)) * p;
  float row = floor(q.y / 210.0);
  vec2 cell = vec2(floor((q.x + hash1(vec2(row, 1.0)) * 300.0) / 135.0), row);
  vec2 f = vec2(fract((q.x + hash1(vec2(row, 1.0)) * 300.0) / 135.0) * 135.0, fract(q.y / 210.0) * 210.0);
  float edge = min(min(f.x, 135.0 - f.x), min(f.y, 210.0 - f.y));
  float kind = hash1(cell + 0.7);
  vec3 c = kind < 0.28 ? vec3(0.56, 0.42, 0.12) : kind < 0.5 ? vec3(0.13, 0.29, 0.045) : kind < 0.72 ? vec3(0.25, 0.42, 0.07) : kind < 0.86 ? vec3(0.33, 0.2, 0.105) : vec3(0.4, 0.46, 0.1);
  float lines = 0.5 + 0.5 * sin(f.x * (kind < 0.5 ? 2.1 : 0.8));
  float seen = 1.0 - smoothstep(0.1, 0.8, fwidth(f.x));
  c *= 0.86 + 0.22 * lines * seen + 0.2 * fnoise(p * 0.02);
  strength = smoothstep(2.0, 5.0, edge);
  return mix(lawn * 0.8, c, strength);
}
`;

const SURFACE = /* glsl */ `
vec2 p = vWorld.xz;
float dist = distance(cameraPosition, vWorld);
float near = 1.0 - smoothstep(30.0, 160.0, dist);
vec3 g = groundAt(p);
float ragged = (fnoise(p * 1.3) - 0.5) * 0.5 + (vnoise(p * 6.0) - 0.5) * 0.14;
float px = max(fwidth(p.x) + fwidth(p.y), 0.01);

// Meadow.
vec3 lawn = grassColor(p);
vec3 blades = twice(grassMap, p, 3.1);
lawn *= mix(vec3(1.0), 0.45 + blades * 1.75, 0.75);
float town = 1.0 - offMap(onMap(p));
float farm;
vec3 crops = fieldsAt(p, lawn, farm);
float outside = smoothstep(0.02, 0.3, 1.0 - town);
vec3 color = mix(lawn, crops * (0.75 + blades * 0.6), outside);
rough = 0.95;
vec3 tilt = vec3(0.0);
tilt.xz = (vec2(blades.g, blades.r) - 0.33) * 0.5 * near;

// Bare earth: worn verges, tracks under the trees.
float earth = smoothstep(0.32, 0.62, g.z + ragged * 0.7);
vec3 mud = twice(mudMap, p, 2.6);
color = mix(color, EARTH * (0.5 + mud * 1.5), earth * 0.9);
rough = mix(rough, 0.92, earth);

// Banks: reeds' mud, darker and shinier towards the water.
float bank = smoothstep(0.02, 0.35, vWet + ragged * 0.25);
color = mix(color, EARTH * vec3(0.62, 0.6, 0.55) * (0.5 + mud * 1.2), bank);
float soaked = smoothstep(0.5, 0.95, vWet + ragged * 0.12);
color *= 1.0 - 0.55 * soaked;
rough = mix(rough, 0.28, soaked);

// Concrete yards: cast slabs, joints, tyre marks and spills.
float slab = smoothstep(-px, px, g.y + ragged * 0.22);
if (slab > 0.0) {
  vec3 t = twice(concreteMap, p, 4.0);
  vec2 j = abs(fract(p / 5.0) - 0.5) * 5.0;
  float joint = 1.0 - smoothstep(0.02, 0.02 + max(px, 0.05), 2.5 - max(j.x, j.y));
  float tone = hash1(floor(p / 5.0));
  vec3 c = CONCRETE * (0.62 + t * 0.62) * (0.93 + 0.14 * tone);
  c *= 1.0 - 0.45 * joint * near;
  float oil = smoothstep(0.68, 0.8, fnoise(p * 0.45 + 90.0));
  c = mix(c, c * vec3(0.52, 0.5, 0.5), oil * 0.7);
  c = mix(c, EARTH * 0.9, 0.3 * smoothstep(1.2, 0.0, g.y) * fnoise(p * 2.0));
  color = mix(color, c, slab);
  rough = mix(rough, 0.82 - 0.35 * oil, slab);
  tilt *= 1.0 - slab;
}

// Tarmac: bleached by the sun, mended in patches, polished where the wheels run, dusty along its edge.
float road = smoothstep(-px, px, g.x + ragged * 0.3);
if (road > 0.0) {
  vec3 t = texture2D(asphaltMap, p / 5.0).rgb;
  vec3 n = texture2D(asphaltNormal, p / 5.0).rgb * 2.0 - 1.0;
  float bleach = fnoise(p * 0.06 + 11.0);
  vec3 c = TARMAC * (0.52 + t * 4.0) * (0.8 + 0.42 * bleach); // the picture averages 0.12
  vec2 id = floor(p / vec2(9.0, 7.0));
  vec2 at = abs(fract(p / vec2(9.0, 7.0)) - 0.5) * vec2(9.0, 7.0);
  float mend = step(0.9, hash1(id + 0.3)) * smoothstep(0.05, 0.0, max(at.x - 1.0 - 2.0 * hash1(id + 5.0), at.y - 0.8 - 1.2 * hash1(id + 9.0)));
  c *= 1.0 - 0.3 * mend;
  // Cracks sealed with tar.
  float w = abs(fnoise(p * 0.16 + fnoise(p * 0.9) * 0.35) - 0.5);
  float crack = (1.0 - smoothstep(0.0015, 0.0045, w)) * smoothstep(0.66, 0.78, vnoise(p * 0.045 + 3.0)) * near;
  c *= 1.0 - 0.45 * crack;
  float dust = smoothstep(1.6, 0.0, g.x + ragged) * (0.35 + 0.5 * fnoise(p * 0.8));
  c = mix(c, EARTH * 0.85, dust * 0.55);
  color = mix(color, c, road);
  rough = mix(rough, 0.86 - 0.16 * bleach - 0.3 * crack - 0.12 * mend, road);
  tilt = mix(tilt, vec3(n.x, 0.0, -n.y) * 0.55 * near, road);
}
diffuseColor.rgb = color;
worldNormal = normalize(flatNormal + tilt);
ambient = lightAt(p) * mix(1.0, 0.72, soaked);
`;

export async function groundMaterial(): Promise<THREE.MeshStandardMaterial> {
  const [grass, asphalt, normal, concrete, mud] = await Promise.all([tiled(grassUrl), tiled(asphaltUrl), tiled(asphaltNormalUrl, THREE.NoColorSpace), tiled(concreteUrl), tiled(mudUrl)]);
  return finish(new THREE.MeshStandardMaterial({ roughness: 1, metalness: 0 }), {
    key: 'ground',
    uniforms: { grassMap: { value: grass }, asphaltMap: { value: asphalt }, asphaltNormal: { value: normal }, concreteMap: { value: concrete }, mudMap: { value: mud } },
    vertexHead: 'attribute float wet; varying float vWet;',
    vertex: 'vWet = wet;',
    head: GROUND,
    surface: SURFACE,
  });
}

export function groundGeometry(town: Pack<unknown>): THREE.BufferGeometry {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(town.get<Float32Array>('ground/p'), 3));
  g.setAttribute('normal', new THREE.BufferAttribute(town.get<Float32Array>('ground/n').slice(), 3));
  g.setAttribute('wet', new THREE.BufferAttribute(new Float32Array(town.get('ground/w')), 1));
  g.setIndex(new THREE.BufferAttribute(town.get<Uint32Array>('ground/i'), 1));
  return g;
}

/** Road markings: thermoplastic paint, worn through in places. */
export function paintMaterial(): THREE.MeshStandardMaterial {
  const m = new THREE.MeshStandardMaterial({ roughness: 1, metalness: 0, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4, transparent: true, depthWrite: false, side: THREE.DoubleSide });
  return finish(m, {
    key: 'paint',
    vertexHead: 'attribute vec4 paint; varying vec3 vPaint;',
    vertex: 'vPaint = toLinear(paint.rgb);',
    head: 'varying vec3 vPaint;',
    surface: /* glsl */ `
      flatNormal = worldNormal = vec3(0.0, 1.0, 0.0);
      vec2 p = vWorld.xz;
      float worn = fnoise(p * 1.4) * 0.6 + fnoise(p * 9.0) * 0.4;
      diffuseColor.rgb = vPaint * (0.78 + 0.2 * fnoise(p * 3.0));
      diffuseColor.a = smoothstep(0.26, 0.36, worn) * 0.95;
      rough = 0.62;
      ambient = lightAt(p);`,
  });
}

export function paintGeometry(flat: Float32Array, colors: Uint8Array, index: Uint32Array, y = 0.012): THREE.BufferGeometry {
  const n = flat.length / 2;
  const pos = new Float32Array(n * 3);
  const nor = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    pos.set([flat[i * 2], y, flat[i * 2 + 1]], i * 3);
    nor[i * 3 + 1] = 1;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  g.setAttribute('paint', new THREE.BufferAttribute(colors, 4, true));
  g.setIndex(new THREE.BufferAttribute(index, 1));
  return g;
}
