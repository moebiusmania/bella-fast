import * as THREE from 'three';
import { COMMON, U, finish } from './shade';

/** Materials of everything solid: buildings, the things standing around, trees. Colour is painted on the vertices;
 *  sheet metal, plaster, brick and so on come from two texture arrays laid out in metres. */

// Layer order and metres to a tile, as in art/textures.py.
const TILE = [2, 1.2, 2.4, 3, 4, 1.6, 1.6, 4, 1.2, 2.4, 2, 1, 1.6, 2, 3];
const GLASS = 7;
const LEAF = 12;

export const surfaceMaps = {
  detail: { value: null as THREE.DataArrayTexture | null },
  relief: { value: null as THREE.DataArrayTexture | null },
};

const SWAY = /* glsl */ `
/** Branches lean with the gusts, leaves tremble. */
vec3 sway(vec3 p, float loose, vec3 root) {
  float gust = 0.6 + 0.4 * sin(time * 0.7 + root.x * 0.05 + root.z * 0.04);
  float t = time * 1.6 + root.x * 0.7 + root.z * 1.3;
  vec3 move = vec3(wind.x, 0.0, wind.y) * (sin(t) * 0.5 + 0.35) * gust * p.y * 0.012;
  move += 0.035 * vec3(sin(t * 3.1 + p.y * 2.3 + p.z * 1.7), sin(t * 2.7 + p.x * 2.1), cos(t * 3.4 + p.x * 1.9 + p.y * 1.1)) * gust;
  return p + move * loose * wind.z;
}
`;

const HEAD = /* glsl */ `
centroid varying vec3 vPaint;
centroid varying vec4 vBaked;
varying vec2 vMetres;
flat varying float vLayer;
`;

const SURFACE = /* glsl */ `
uniform highp sampler2DArray detail;
uniform highp sampler2DArray relief;
const float TILE[${TILE.length}] = float[${TILE.length}](${TILE.map((v) => v.toFixed(2)).join(', ')});

/** Tilts a face's normal by a relief map laid out along uv, without stored tangents. */
vec3 bend(vec3 n, vec3 p, vec2 uv, vec2 slope) {
  vec3 px = dFdx(p), py = dFdy(p);
  vec2 ux = dFdx(uv), uy = dFdy(uv);
  vec3 a = cross(py, n), b = cross(n, px);
  vec3 t = a * ux.x + b * uy.x, s = a * ux.y + b * uy.y;
  float k = inversesqrt(max(max(dot(t, t), dot(s, s)), 1e-12));
  return normalize(n + (t * slope.x + s * slope.y) * k);
}

/** A row of rooms behind a pane: where the line of sight ends up on floor, ceiling or walls. */
vec3 roomBehind(vec3 p, vec3 dir, vec3 n, vec2 m, float lampOn, float warm) {
  vec3 across = normalize(cross(vec3(0.0, 1.0, 0.0), n));
  vec3 d = vec3(dot(dir, across), dir.y, -dot(dir, n));
  vec2 cell = vec2(3.2, 3.0), at = vec2(dot(p, across), p.y) / cell, id = floor(at);
  vec3 o = vec3((fract(at) - 0.5) * 2.0, -1.0), r = d / vec3(cell * 0.5, 1.9);
  vec3 k = abs(1.0 / r) - (1.0 / r) * o;
  float t = min(min(k.x, k.y), k.z);
  vec3 q = o + r * t;
  float h = hash1(id + floor(p.xz * 0.05));
  vec3 wall = mix(vec3(0.5, 0.42, 0.33), vec3(0.32, 0.42, 0.46), h);
  float shelf = step(0.45, fract(q.x * 1.5 + h)) * step(q.y, 0.1 + 0.5 * hash1(floor(q.xx * 1.5) + id));
  vec3 c = k.z <= min(k.x, k.y) ? mix(wall, wall * vec3(0.45, 0.4, 0.42), shelf) : k.y < k.x ? (d.y > 0.0 ? vec3(0.62) : wall * 0.45) : wall * 0.8;
  float deep = 0.5 - 0.5 * q.z;
  return c * mix(0.25 + 0.75 * deep, 1.0, lampOn) ;
}
`;

const BODY = /* glsl */ `
int layer = int(vLayer + 0.5);
vec3 at = vec3(vec2(vMetres.x, -vMetres.y) / TILE[layer], vLayer); // rows run down the picture
vec3 tex = texture(detail, at).rgb;
vec3 rel = texture(relief, at).rgb;
diffuseColor.rgb = vPaint * tex * 2.0;
rough = clamp(rel.b, 0.05, 1.0);
worldNormal = bend(flatNormal, vWorld, vMetres, rel.rg * 2.0 - 1.0);
ambient = vBaked.rgb;
float glow = vBaked.a * 255.0;
bool pane = layer == ${GLASS};
bool leaf = layer == ${LEAF};
vec3 sight = normalize(vWorld - cameraPosition);
if (pane) {
  // Glass: a dim room behind it, and the sky on it.
  worldNormal = normalize(flatNormal + 0.012 * vec3(vnoise(vMetres * 0.9) - 0.5, vnoise(vMetres * 0.9 + 9.0) - 0.5, 0.0));
  rough = 0.06;
  bool upright = abs(flatNormal.y) < 0.4;
  float lampOn = glow > 80.0 ? lampGlow : 0.0;
  vec3 tone = glow > 120.0 ? vec3(0.75, 0.93, 1.0) : vec3(1.0, 0.72, 0.38);
  vec3 inside = upright ? roomBehind(vWorld, sight, flatNormal, vMetres, lampOn, 1.0) : vec3(0.2);
  diffuseColor.rgb = vPaint * 0.25;
  glowing = inside * (vPaint * 0.55 * dot(ambient, vec3(0.33)) + tone * lampOn * 1.5);
} else {
  // Nothing outdoors stays one flat colour: big soft patches, and splashed earth at the foot of the walls.
  float patchy = fnoise(vMetres * 0.33 + vWorld.xz * 0.05);
  diffuseColor.rgb *= 0.93 + 0.14 * patchy;
  #ifdef GROUNDED
    float foot = exp(-max(vWorld.y, 0.0) * 2.6) * (0.35 + 0.65 * vnoise(vWorld.xz * 1.7 + vWorld.y)) * step(abs(flatNormal.y), 0.5);
    diffuseColor.rgb = mix(diffuseColor.rgb, EARTH * 0.8, foot * 0.38);
  #endif
  if (glow > 200.0) glowing = vPaint * (lampGlow * 6.0 + 0.05);
  else if (glow > 80.0) glowing = vPaint * lampGlow * 1.3;
}
`;

const paneAfter = /* glsl */ `
if (pane) {
  float f = 0.1 + 0.9 * pow(1.0 - clamp(dot(-sight, worldNormal), 0.0, 1.0), 4.0);
  outgoingLight += getIBLRadiance(geometryViewDir, geometryNormal, 0.05) * f * mix(open, 1.0, 0.4) * 0.8;
}
`;

const base = () => new THREE.MeshStandardMaterial({ roughness: 1, metalness: 0 });
const uniforms = () => ({ detail: surfaceMaps.detail, relief: surfaceMaps.relief });

/** Buildings and rooms: light baked into every vertex. */
export function townMaterial(outdoors = true): THREE.MeshStandardMaterial {
  const m = base();
  if (outdoors) m.defines = { ...m.defines, GROUNDED: '' };
  return finish(m, {
    key: outdoors ? 'town' : 'room',
    uniforms: uniforms(),
    vertexHead: `attribute vec4 paint; attribute vec2 metres; attribute vec4 baked;\n${HEAD}`,
    vertex: /* glsl */ `
      vPaint = toLinear(paint.rgb);
      vLayer = floor(paint.a * 255.0 + 0.5);
      vMetres = metres / 160.0;
      vBaked = vec4(unpackLight(baked.rgb), baked.a);`,
    head: HEAD + SURFACE,
    surface: BODY,
    after: paneAfter,
  });
}

const PROP_LIGHT = /* glsl */ `
/** Light for something that stands on the ground: the open sky it sees, and the lit ground around its feet. */
vec3 standingLight(vec3 at, vec2 seen) {
  vec3 floorLight = lightAt(at.xz);
  vec3 g = groundAt(at.xz);
  vec3 c = mix(mix(GRASS * 1.3, CONCRETE, smoothstep(-0.5, 0.5, g.y)), TARMAC, smoothstep(-0.5, 0.5, g.x));
  return floorLight * seen.x + c * (floorLight + sunLight * max(toSun.y, 0.0) * 0.31831 * 0.7) * seen.y;
}
`;

/** Things repeated all over the zone, and trees when `leafy`. Each copy may have its own tint. */
export function propMaterial(leafy = false): THREE.MeshStandardMaterial {
  const m = base();
  if (leafy) m.defines = { ...m.defines, LEAFY: '' };
  return finish(m, {
    key: leafy ? 'leafy' : 'prop',
    uniforms: uniforms(),
    vertexHead: `attribute vec4 paint; attribute vec2 metres; attribute vec4 seen; attribute vec3 tint;\n${HEAD}\n${PROP_LIGHT}\n${SWAY}`,
    vertex: /* glsl */ `
      vPaint = toLinear(paint.rgb);
      vLayer = floor(paint.a * 255.0 + 0.5);
      vMetres = metres / 160.0;
      vBaked.a = seen.a;
      #ifdef LEAFY
        vPaint *= tint;
        transformed = sway(transformed, seen.a, instanceMatrix[3].xyz);
        vBaked.a = 0.0;
      #else
        if (abs(seen.a * 255.0 - 1.0) < 0.5) { vPaint *= tint; vBaked.a = 0.0; }
      #endif`,
    vertexEnd: /* glsl */ `
      #ifdef LEAFY
        vBaked.rgb = standingLight(instanceMatrix[3].xyz, seen.xy);
      #else
        vBaked.rgb = standingLight(vWorld, seen.xy);
      #endif`,
    head: HEAD + SURFACE,
    surface: BODY,
    after:
      paneAfter +
      (leafy
        ? /* glsl */ `
      if (leaf) {
        // Sun through the leaves, strongest looking into it.
        float back = clamp(dot(-flatNormal, toSun) * 0.7 + 0.3, 0.0, 1.0);
        float into = pow(clamp(dot(sight, toSun), 0.0, 1.0), 4.0);
        outgoingLight += diffuseColor.rgb * vec3(1.05, 1.1, 0.45) * sunLight * back * (0.05 + 0.22 * into) * clamp(vBaked.g / max(openLight.g, 1e-3), 0.0, 1.0);
      }`
        : ''),
  });
}

/** What the shadow maps are drawn with. */
export function depthMaterial(leafy = false): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: U,
    defines: leafy ? { LEAFY: '' } : {},
    side: THREE.DoubleSide,
    polygonOffset: true,
    polygonOffsetFactor: 1.5,
    polygonOffsetUnits: 2,
    colorWrite: false,
    vertexShader: /* glsl */ `
      ${COMMON}
      ${leafy ? `attribute vec4 seen;\n${SWAY}` : ''}
      void main() {
        vec4 p = vec4(position, 1.0);
        #ifdef LEAFY
          p.xyz = sway(p.xyz, seen.a, instanceMatrix[3].xyz);
        #endif
        #ifdef USE_INSTANCING
          p = instanceMatrix * p;
        #endif
        gl_Position = projectionMatrix * modelViewMatrix * p;
      }`,
    fragmentShader: 'void main() {}',
  });
}
