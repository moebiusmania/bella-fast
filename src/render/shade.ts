import * as THREE from 'three';
import { plan } from '../maps/zona';
import type { Mood } from './moods';

/** What every surface of the world shares: baked light, sun shadows at three ranges, haze. One set of uniforms,
 *  one piece of GLSL, plugged into three's physical material by `finish`. */

const [rx, rz, rw, rd] = plan.rect;

const blank = (() => {
  const t = new THREE.DataTexture(new Uint8Array([128, 128, 128, 255]), 1, 1);
  t.needsUpdate = true;
  return t;
})();
const noShadow = (() => {
  const t = new THREE.DepthTexture(1, 1, THREE.UnsignedShortType);
  t.compareFunction = THREE.LessEqualCompare;
  return t;
})();

export const U = {
  time: { value: 0 },
  wind: { value: new THREE.Vector3(0.8, 0.6, 1) }, // direction on the ground, strength
  rect: { value: new THREE.Vector4(rx, rz, 1 / rw, 1 / rd) },
  groundMap: { value: blank as THREE.Texture }, // distances to tarmac and concrete, bare earth
  groundLight: { value: blank as THREE.Texture },
  lightTop: { value: new THREE.Color(1, 1, 1) }, // brightest baked light, times the mood's lift
  openLight: { value: new THREE.Color(1, 1, 1) }, // baked light on level ground in the clear
  toSun: { value: new THREE.Vector3(0, 1, 0) },
  sunLight: { value: new THREE.Color(0, 0, 0) },
  shadowFar: { value: noShadow as THREE.Texture },
  shadowMid: { value: noShadow as THREE.Texture },
  shadowNear: { value: noShadow as THREE.Texture },
  shadowMat: { value: [new THREE.Matrix4(), new THREE.Matrix4(), new THREE.Matrix4()] },
  shadowTexel: { value: new THREE.Vector3(1, 1, 1) }, // metres to a texel: far, mid, near
  shadowSize: { value: new THREE.Vector3(1, 1, 1) }, // 1 / texels along x
  shadowOn: { value: 0 },
  cloudy: { value: 0 }, // how dark the clouds' shadows are
  beamMap: { value: noShadow as THREE.Texture },
  beamMat: { value: new THREE.Matrix4() },
  beamPos: { value: new THREE.Vector3() },
  beamDir: { value: new THREE.Vector3(0, 0, 1) },
  beamSide: { value: new THREE.Vector3(1, 0, 0) },
  beamColor: { value: new THREE.Color(0, 0, 0) },
  tailPos: { value: new THREE.Vector3() },
  tailColor: { value: new THREE.Color(0, 0, 0) },
  skyLow: { value: blank as THREE.Texture }, // the sky blurred, for the haze to fade into
  haze: { value: new THREE.Vector3(160, 1500, 1) }, // starts at, 63% at, height falloff
  hazeColor: { value: new THREE.Vector4(1, 1, 1, 0) }, // rgb, and how much of it over the sky's own
  lampGlow: { value: 0 },
  nitro: { value: new THREE.Vector4(0, 0, 0, 0) }, // where the flames light the ground, and how much
} satisfies Record<string, THREE.IUniform>;

export function applyMood(m: Mood) {
  U.toSun.value.copy(m.toSun);
  U.sunLight.value.copy(m.sun);
  U.haze.value.set(m.hazeNear, m.hazeFar, m.name === 'night' ? 60 : 140);
  U.lampGlow.value = m.lamps ? (m.bake === 'night' ? 1 : 0.6) : 0;
}

export const COMMON = /* glsl */ `
uniform float time;
uniform vec3 wind;
uniform vec4 rect;
uniform sampler2D groundMap;
uniform sampler2D groundLight;
uniform vec3 lightTop;
uniform vec3 openLight;
uniform vec3 toSun;
uniform vec3 sunLight;
uniform float lampGlow;

vec3 toLinear(vec3 c) { return c * (c * (c * 0.305306011 + 0.682171111) + 0.012522878); }
vec3 unpackLight(vec3 b) { return b * b * b * lightTop; }
vec2 onMap(vec2 p) { return vec2((p.x - rect.x) * rect.z, 1.0 - (p.y - rect.y) * rect.w); }
float offMap(vec2 uv) { vec2 d = max(abs(uv - 0.5) - 0.485, 0.0); return smoothstep(0.0, 0.015, max(d.x, d.y)); }

/** Baked light on the ground at a place: the light a white floor there would give off. */
vec3 lightAt(vec2 p) {
  vec2 uv = onMap(p);
  return mix(unpackLight(texture2D(groundLight, uv).rgb), openLight, offMap(uv));
}

float hash1(vec2 p) { vec3 q = fract(p.xyx * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec2 hash2(vec2 p) { float n = hash1(p); return vec2(n, hash1(p + n + 17.17)); }
float vnoise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash1(i), hash1(i + vec2(1, 0)), f.x), mix(hash1(i + vec2(0, 1)), hash1(i + vec2(1, 1)), f.x), f.y);
}
float fnoise(vec2 p) { return vnoise(p) * 0.55 + vnoise(p * 2.03 + 7.1) * 0.3 + vnoise(p * 4.1 + 3.7) * 0.15; }

/** What lies on the ground: x tarmac, y concrete, both as metres inside the edge; z bare earth 0..1. */
vec3 groundAt(vec2 p) {
  vec3 g = texture2D(groundMap, onMap(p)).rgb;
  return vec3((g.xy * 255.0 - 128.0) / 127.0 * 8.0, g.z);
}

const vec3 GRASS = vec3(0.235, 0.41, 0.06);
const vec3 EARTH = vec3(0.45, 0.33, 0.175);
const vec3 TARMAC = vec3(0.225, 0.222, 0.235);
const vec3 CONCRETE = vec3(0.55, 0.5, 0.43);

/** Grass is never one green: big soft patches, sunburnt and lush. Shared with the blades that stand on it. */
vec3 grassColor(vec2 p) {
  float a = fnoise(p * 0.021), b = fnoise(p * 0.11 + 40.0);
  vec3 c = mix(GRASS * vec3(0.72, 0.9, 0.85), GRASS * vec3(1.65, 1.3, 1.1), smoothstep(0.3, 0.75, a));
  return mix(c, GRASS * vec3(2.1, 1.35, 1.5), smoothstep(0.55, 0.85, b) * 0.4);
}
`;

export const SHADOW = /* glsl */ `
uniform highp sampler2DShadow shadowFar;
uniform highp sampler2DShadow shadowMid;
uniform highp sampler2DShadow shadowNear;
uniform mat4 shadowMat[3];
uniform vec3 shadowTexel;
uniform vec3 shadowSize;
uniform float shadowOn;
uniform float cloudy;

/** Five by five texels, evenly weighted at the edges, in nine taps: soft and free of noise. */
float soft(highp sampler2DShadow m, vec3 p) {
  vec2 size = vec2(textureSize(m, 0)), texel = 1.0 / size;
  vec2 uv = p.xy * size, base = floor(uv + 0.5);
  float s = uv.x + 0.5 - base.x, t = uv.y + 0.5 - base.y;
  base = (base - 0.5) * texel;
  vec3 uw = vec3(4.0 - 3.0 * s, 7.0, 1.0 + 3.0 * s), vw = vec3(4.0 - 3.0 * t, 7.0, 1.0 + 3.0 * t);
  vec3 u = vec3((3.0 - 2.0 * s) / uw.x - 2.0, (3.0 + s) / uw.y, s / uw.z + 2.0) * texel.x;
  vec3 v = vec3((3.0 - 2.0 * t) / vw.x - 2.0, (3.0 + t) / vw.y, t / vw.z + 2.0) * texel.y;
  float sum = 0.0;
  sum += uw.x * vw.x * texture(m, vec3(base + vec2(u.x, v.x), p.z));
  sum += uw.y * vw.x * texture(m, vec3(base + vec2(u.y, v.x), p.z));
  sum += uw.z * vw.x * texture(m, vec3(base + vec2(u.z, v.x), p.z));
  sum += uw.x * vw.y * texture(m, vec3(base + vec2(u.x, v.y), p.z));
  sum += uw.y * vw.y * texture(m, vec3(base + vec2(u.y, v.y), p.z));
  sum += uw.z * vw.y * texture(m, vec3(base + vec2(u.z, v.y), p.z));
  sum += uw.x * vw.z * texture(m, vec3(base + vec2(u.x, v.z), p.z));
  sum += uw.y * vw.z * texture(m, vec3(base + vec2(u.y, v.z), p.z));
  sum += uw.z * vw.z * texture(m, vec3(base + vec2(u.z, v.z), p.z));
  return sum / 144.0;
}

vec3 inShadowMap(int i, vec3 w) { return (shadowMat[i] * vec4(w, 1.0)).xyz; }
float room(vec3 p) { vec2 d = 0.5 - abs(p.xy - 0.5); return min(d.x, d.y); }

/** How much of the sun reaches a point, 0..1; n is the face it lies on. */
float sunShade(vec3 w, vec3 n) {
  if (shadowOn < 0.5) return 1.0;
  float cloud = 1.0 - cloudy * smoothstep(0.56, 0.72, fnoise(w.xz * 0.0045 - wind.xy * time * 0.011));
  float lean = 1.0 - clamp(dot(n, toSun), 0.0, 1.0);
  vec3 push = n * (0.6 + 2.2 * lean);
  float lit = 1.0;
  vec3 a = inShadowMap(2, w + push * shadowTexel.z);
  float k = smoothstep(0.0, 0.08, room(a));
  if (k < 1.0) {
    vec3 b = inShadowMap(1, w + push * shadowTexel.y);
    float j = smoothstep(0.0, 0.08, room(b));
    if (j < 1.0) {
      vec3 c = inShadowMap(0, w + push * shadowTexel.x * 0.7);
      if (room(c) > 0.001) lit = soft(shadowFar, c);
    }
    if (j > 0.0) lit = mix(lit, soft(shadowMid, b), j);
  }
  if (k > 0.0) lit = mix(lit, soft(shadowNear, a), k);
  return lit * cloud;
}
`;

export const HAZE = /* glsl */ `
uniform sampler2D skyLow;
uniform vec3 haze;
uniform vec4 hazeColor;

vec3 skyToward(vec3 d) { return texture2D(skyLow, vec2(atan(d.z, d.x) * 0.15915494 + 0.5, clamp(d.y, 0.03, 1.0))).rgb; }

/** Far things take the colour of the sky behind them; the low air is thicker. */
vec3 throughAir(vec3 c, vec3 from, vec3 to) {
  vec3 d = to - from;
  float l = length(d);
  d /= max(l, 1e-4);
  float slope = d.y * l / haze.z;
  float thick = exp(-max(from.y, 0.0) / haze.z) * (abs(slope) > 1e-3 ? (1.0 - exp(-slope)) / slope : 1.0);
  float f = 1.0 - exp(-max(0.0, l - haze.x) / haze.y * thick);
  vec3 air = mix(skyToward(d), hazeColor.rgb, hazeColor.a);
  return mix(c, air, clamp(f, 0.0, 1.0));
}
`;

export const BEAMS = /* glsl */ `
uniform highp sampler2DShadow beamMap;
uniform mat4 beamMat;
uniform vec3 beamPos;
uniform vec3 beamDir;
uniform vec3 beamSide;
uniform vec3 beamColor;
uniform vec3 tailPos;
uniform vec3 tailColor;
uniform vec4 nitro;

/** The two headlamps as one pattern: a wide flat fan with two hot spots, cut off at the top like a real dipped beam. */
vec3 beamLight(vec3 w, out vec3 l) {
  vec3 d = w - beamPos;
  float far = length(d);
  l = -d / far;
  float ahead = dot(d, beamDir);
  if (ahead < 0.05 || beamColor.r <= 0.0) return vec3(0.0);
  float x = dot(d, beamSide) / ahead, y = d.y / ahead;
  float fan = exp(-x * x * 5.0) * (1.0 - smoothstep(-0.02, 0.055, y)) * smoothstep(-0.6, -0.08, y);
  float hot = exp(-pow(abs(abs(x) - 0.1) * 9.0, 2.0)) * exp(-pow((y + 0.035) * 22.0, 2.0));
  vec4 q = beamMat * vec4(w, 1.0);
  vec3 p = q.xyz / q.w;
  float lit = q.w > 0.0 && abs(p.x - 0.5) < 0.5 && abs(p.y - 0.5) < 0.5 ? texture(beamMap, vec3(p.xy, p.z - 0.0006)) : 1.0;
  return beamColor * (fan * 0.55 + hot * 1.9) * lit * 40.0 / (60.0 + far * far * 0.55) * smoothstep(110.0, 40.0, far);
}
`;

export interface Surface {
  /** Vertex shader: declarations, then code that runs with `transformed` and `objectNormal` in object space. */
  vertexHead?: string;
  vertex?: string;
  /** Runs once `vWorld` is known. */
  vertexEnd?: string;
  head?: string;
  /** Fills in `diffuseColor`, `rough`, `metal`, `ambient` (baked light), `glowing`, and may bend `worldNormal`. */
  surface: string;
  /** Fragment code after the lights, with `outgoingLight` open to change. */
  after?: string;
  uniforms?: Record<string, THREE.IUniform>;
  /** Tells three to keep differently patched materials apart. */
  key: string;
  noHaze?: boolean;
  /** How much env-map reflection fades where the baked light is dark. */
  physical?: boolean;
}

/** Plugs a surface into a standard or physical material. */
export function finish<M extends THREE.MeshStandardMaterial>(m: M, s: Surface): M {
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U, s.uniforms);
    const put = (src: string, chunk: string, code: string) => {
      const at = `#include <${chunk}>`;
      if (!src.includes(at)) throw new Error(`three has no ${chunk} here any more`);
      return src.replace(at, () => code);
    };
    let v = sh.vertexShader;
    v = put(v, 'common', `#include <common>\n${COMMON}\nvarying vec3 vWorld;\ncentroid varying vec3 vFace;\n${s.vertexHead ?? ''}`);
    v = put(v, 'beginnormal_vertex', `#include <beginnormal_vertex>\nvec3 transformed = vec3(position);\n${s.vertex ?? ''}`);
    v = put(v, 'begin_vertex', '');
    v = put(
      v,
      'worldpos_vertex',
      /* glsl */ `
      vec4 atWorld = vec4(transformed, 1.0);
      vec3 faceTo = objectNormal;
      #ifdef USE_INSTANCING
        atWorld = instanceMatrix * atWorld;
        faceTo = mat3(instanceMatrix) * faceTo;
      #endif
      atWorld = modelMatrix * atWorld;
      vWorld = atWorld.xyz;
      vFace = mat3(modelMatrix) * faceTo;
      ${s.vertexEnd ?? ''}`,
    );
    sh.vertexShader = v;

    let f = sh.fragmentShader;
    f = put(f, 'common', `#include <common>\n${COMMON}\n${SHADOW}\n${HAZE}\n${BEAMS}\nvarying vec3 vWorld;\ncentroid varying vec3 vFace;\n${s.head ?? ''}`);
    f = put(
      f,
      'map_fragment',
      /* glsl */ `
      vec3 ambient = vec3(0.0), glowing = vec3(0.0);
      float rough = 0.8, metal = 0.0, coat = 0.0, wetness = 0.0;
      vec3 flatNormal = normalize(vFace);
      #ifdef DOUBLE_SIDED
        if (!gl_FrontFacing) flatNormal = -flatNormal;
      #endif
      vec3 worldNormal = flatNormal;
      ${s.surface}`,
    );
    f = put(f, 'color_fragment', '');
    f = put(f, 'roughnessmap_fragment', 'float roughnessFactor = rough;');
    f = put(f, 'metalnessmap_fragment', 'float metalnessFactor = metal;');
    f = put(
      f,
      'normal_fragment_begin',
      /* glsl */ `
      float faceDirection = gl_FrontFacing ? 1.0 : -1.0;
      vec3 normal = normalize((viewMatrix * vec4(worldNormal, 0.0)).xyz);
      vec3 nonPerturbedNormal = normalize((viewMatrix * vec4(flatNormal, 0.0)).xyz);`,
    );
    f = put(f, 'normal_fragment_maps', '');
    f = put(f, 'emissivemap_fragment', 'totalEmissiveRadiance = glowing;');
    f = put(f, 'lights_physical_fragment', `#include <lights_physical_fragment>\n#ifdef USE_CLEARCOAT\nmaterial.clearcoat *= coat;\n#endif`);
    f = put(
      f,
      'lights_fragment_begin',
      /* glsl */ `
      vec3 geometryPosition = -vViewPosition;
      vec3 geometryNormal = normal;
      vec3 geometryViewDir = normalize(vViewPosition);
      vec3 geometryClearcoatNormal = vec3(0.0);
      #ifdef USE_CLEARCOAT
        geometryClearcoatNormal = clearcoatNormal;
      #endif
      #ifdef MIRRORS
        // How much of its surroundings a surface mirrors: three works it out in the chunk replaced here, and without it
        // bare metal is black. Only what asks for it gets it: everything else was tuned by eye without.
        material.dfg = texture2D(dfgLUT, vec2(material.roughness, saturate(dot(normal, geometryViewDir)))).rg;
      #endif
      IncidentLight directLight;
      directLight.visible = true;
      float sunlit = dot(flatNormal, toSun) > -0.05 ? sunShade(vWorld, flatNormal) : 0.0;
      directLight.direction = (viewMatrix * vec4(toSun, 0.0)).xyz;
      directLight.color = sunLight * sunlit;
      RE_Direct(directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
      if (beamColor.r > 0.0) {
        vec3 l;
        vec3 c = beamLight(vWorld, l);
        // The beam skims the road: lit as if from a little higher, or only walls would show it.
        directLight.direction = (viewMatrix * vec4(normalize(l + vec3(0.0, 0.5, 0.0)), 0.0)).xyz;
        directLight.color = c;
        RE_Direct(directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
        #ifndef OWN_LIGHTS
        vec3 t = vWorld - tailPos;
        ambient += tailColor * max(0.0, 0.4 - dot(worldNormal, normalize(t))) / (0.6 + dot(t, t));
        #endif
      }
      if (nitro.w > 0.0) {
        vec3 t = vWorld - nitro.xyz;
        ambient += vec3(0.45, 0.75, 2.0) * nitro.w * max(0.0, 0.3 - dot(worldNormal, normalize(t))) / (0.5 + dot(t, t));
      }
      vec3 irradiance = vec3(0.0), iblIrradiance = ambient * PI, radiance = vec3(0.0), clearcoatRadiance = vec3(0.0);
      // What a dark corner reflects is dark too.
      float open = clamp(dot(ambient, vec3(0.3, 0.6, 0.1)) / max(dot(openLight, vec3(0.3, 0.6, 0.1)) * 0.75, 1e-3), 0.0, 1.0);`,
    );
    f = put(
      f,
      'lights_fragment_maps',
      /* glsl */ `
      #ifdef USE_ENVMAP
        radiance += getIBLRadiance(geometryViewDir, geometryNormal, material.roughness) * open;
        #ifdef USE_CLEARCOAT
          clearcoatRadiance += getIBLRadiance(geometryViewDir, geometryClearcoatNormal, material.clearcoatRoughness) * mix(open, 1.0, 0.35);
        #endif
      #endif`,
    );
    f = put(f, 'opaque_fragment', `${s.after ?? ''}\n${s.noHaze ? '' : 'outgoingLight = throughAir(outgoingLight, cameraPosition, vWorld);'}\n#include <opaque_fragment>`);
    sh.fragmentShader = f;
  };
  m.customProgramCacheKey = () => s.key;
  return m;
}
