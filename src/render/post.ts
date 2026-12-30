import * as THREE from 'three';
import { Pass } from './screen';

/** What happens to a frame between the world and the screen: contact shade, light shafts, bloom, motion blur, tone. */
export interface Look {
  exposure: number;
  /** Pushes shadows and lights towards a colour; 1 is neutral. */
  shadows: THREE.Color;
  lights: THREE.Color;
  saturation: number;
  contrast: number;
  bloom: number;
  shafts: number;
  vignette: number;
}

const half = (w: number, h: number, set: THREE.RenderTargetOptions = {}) =>
  new THREE.WebGLRenderTarget(Math.max(1, w), Math.max(1, h), { type: THREE.HalfFloatType, depthBuffer: false, generateMipmaps: false, ...set });

const DEPTH = /* glsl */ `
uniform sampler2D depthMap;
uniform mat4 fromScreen;
vec3 worldAt(vec2 uv, float z) { vec4 p = fromScreen * vec4(vec3(uv, z) * 2.0 - 1.0, 1.0); return p.xyz / p.w; }
`;
const IGN = 'float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }';

const MIPS = 6;
const BLUR = { high: 40, low: 16 }; // looks at so many places round a pixel to throw it out of focus

export class Post {
  readonly size = new THREE.Vector2(1, 1);
  target!: THREE.WebGLRenderTarget;
  /** 0..1 */
  speed = 0;
  boost = 0;
  fade = 0; // to black
  look: Look = { exposure: 1, shadows: new THREE.Color(1, 1, 1), lights: new THREE.Color(1, 1, 1), saturation: 1, contrast: 1, bloom: 1, shafts: 0, vignette: 1 };
  /** Where the car is: its pixels travel with the camera and stay sharp. */
  readonly toCar = new THREE.Matrix4();
  /** Half the car's width, its height, half its length. */
  readonly carSize = new THREE.Vector3();
  /** Off in menus. */
  motion = true;
  /** Focus distance and how fast things blur away from it; 0 is off. */
  readonly focus = new THREE.Vector2(6, 0);

  private ao!: THREE.WebGLRenderTarget;
  private aoSoft!: THREE.WebGLRenderTarget;
  private blurred!: THREE.WebGLRenderTarget;
  private rays!: [THREE.WebGLRenderTarget, THREE.WebGLRenderTarget];
  private mips: THREE.WebGLRenderTarget[] = [];
  private ups: THREE.WebGLRenderTarget[] = [];
  private black: THREE.DataTexture;
  private white: THREE.DataTexture;
  private before = new THREE.Matrix4();
  private now = new THREE.Matrix4();
  private started = false;

  private aoPass: Pass;
  private aoBlur: Pass;
  private down: Pass;
  private up: Pass;
  private mask: Pass;
  private shaft: Pass;
  private move: Pass;
  private last: Pass;

  constructor(
    private renderer: THREE.WebGLRenderer,
    private quality: 'high' | 'low',
  ) {
    const dot = (v: number) => {
      const t = new THREE.DataTexture(new Uint8Array([v, v, v, 255]), 1, 1);
      t.needsUpdate = true;
      return t;
    };
    this.black = dot(0);
    this.white = dot(255);
    const shared = { depthMap: { value: null as THREE.Texture | null }, fromScreen: { value: new THREE.Matrix4() } };

    this.aoPass = new Pass(
      { ...shared, eye: { value: new THREE.Vector3() }, texel: { value: new THREE.Vector2() }, lens: { value: 1 } },
      /* glsl */ `
      ${DEPTH}
      ${IGN}
      uniform vec3 eye;
      uniform vec2 texel;
      uniform float lens;
      void main() {
        float z = texture2D(depthMap, at).r;
        if (z >= 0.99999) { gl_FragColor = vec4(1.0); return; }
        vec3 p = worldAt(at, z);
        float dist = distance(p, eye);
        if (dist > 90.0) { gl_FragColor = vec4(1.0, dist, 0.0, 1.0); return; }
        // The face this pixel lies on, from whichever neighbours are on it too.
        vec3 r = worldAt(at + vec2(texel.x, 0.0), texture2D(depthMap, at + vec2(texel.x, 0.0)).r) - p;
        vec3 l = p - worldAt(at - vec2(texel.x, 0.0), texture2D(depthMap, at - vec2(texel.x, 0.0)).r);
        vec3 u = worldAt(at + vec2(0.0, texel.y), texture2D(depthMap, at + vec2(0.0, texel.y)).r) - p;
        vec3 d = p - worldAt(at - vec2(0.0, texel.y), texture2D(depthMap, at - vec2(0.0, texel.y)).r);
        vec3 n = normalize(cross(dot(r, r) < dot(l, l) ? r : l, dot(u, u) < dot(d, d) ? u : d));
        float reach = 0.55 + dist * 0.02;
        float radius = clamp(reach * lens / dist, 3.0 * texel.y, 0.16);
        float turn = ign(gl_FragCoord.xy) * 6.2831853, dark = 0.0;
        const int N = 12;
        for (int i = 0; i < N; i++) {
          float k = (float(i) + 0.5) / float(N), a = turn + float(i) * 2.39996;
          vec2 q = at + vec2(cos(a) * texel.x / texel.y, sin(a)) * radius * sqrt(k);
          vec3 v = worldAt(q, texture2D(depthMap, q).r) - p;
          float len = length(v);
          dark += max(0.0, dot(v, n) / len - 0.12) * smoothstep(reach * 1.6, reach * 0.4, len);
        }
        float open = 1.0 - min(1.0, dark / float(N) * 2.1);
        gl_FragColor = vec4(mix(open, 1.0, smoothstep(45.0, 90.0, dist)), dist, 0.0, 1.0);
      }`,
    );
    this.aoBlur = new Pass(
      { map: { value: null }, texel: { value: new THREE.Vector2() } },
      /* glsl */ `
      uniform sampler2D map;
      uniform vec2 texel;
      void main() {
        vec2 c = texture2D(map, at).rg;
        float sum = 0.0, w = 0.0;
        for (int i = -2; i < 3; i++) for (int j = -2; j < 3; j++) {
          vec2 s = texture2D(map, at + vec2(i, j) * texel).rg;
          float k = exp(-abs(s.y - c.y) * 12.0 / (0.3 + c.y * 0.15));
          sum += s.x * k;
          w += k;
        }
        gl_FragColor = vec4(sum / w, c.y, 0.0, 1.0);
      }`,
    );
    this.down = new Pass(
      { map: { value: null }, texel: { value: new THREE.Vector2() }, first: { value: 0 } },
      /* glsl */ `
      uniform sampler2D map;
      uniform vec2 texel;
      uniform float first;
      vec3 get(vec2 o) { return min(texture2D(map, at + o * texel).rgb, vec3(24.0)); }
      float calm(vec3 c) { return 1.0 / (1.0 + max(c.r, max(c.g, c.b))); }
      void main() {
        vec3 a = get(vec2(-1, -1)), b = get(vec2(1, -1)), c = get(vec2(-1, 1)), d = get(vec2(1, 1));
        vec3 e = get(vec2(0)), f = get(vec2(-2, 0)), g = get(vec2(2, 0)), h = get(vec2(0, -2)), i = get(vec2(0, 2));
        vec3 j = get(vec2(-2, -2)), k = get(vec2(2, -2)), l = get(vec2(-2, 2)), m = get(vec2(2, 2));
        vec3 q0 = (a + b + c + d) * 0.25, q1 = (j + f + h + e) * 0.25, q2 = (h + k + e + g) * 0.25, q3 = (f + e + l + i) * 0.25, q4 = (e + g + i + m) * 0.25;
        if (first > 0.5) {
          float w0 = calm(q0) * 0.5, w1 = calm(q1) * 0.125, w2 = calm(q2) * 0.125, w3 = calm(q3) * 0.125, w4 = calm(q4) * 0.125;
          vec3 s = (q0 * w0 + q1 * w1 + q2 * w2 + q3 * w3 + q4 * w4) / (w0 + w1 + w2 + w3 + w4);
          float light = max(s.r, max(s.g, s.b));
          gl_FragColor = vec4(s * smoothstep(0.75, 1.9, light), 1.0);
        } else gl_FragColor = vec4(q0 * 0.5 + (q1 + q2 + q3 + q4) * 0.125, 1.0);
      }`,
    );
    this.up = new Pass(
      { map: { value: null }, own: { value: null }, texel: { value: new THREE.Vector2() } },
      /* glsl */ `
      uniform sampler2D map;
      uniform sampler2D own;
      uniform vec2 texel;
      void main() {
        vec3 s = texture2D(map, at).rgb * 4.0;
        for (int i = -1; i < 2; i += 2) {
          s += (texture2D(map, at + vec2(i, 0) * texel).rgb + texture2D(map, at + vec2(0, i) * texel).rgb) * 2.0;
          s += texture2D(map, at + vec2(i, i) * texel).rgb + texture2D(map, at + vec2(i, -i) * texel).rgb;
        }
        gl_FragColor = vec4(texture2D(own, at).rgb + s / 16.0 * 0.85, 1.0);
      }`,
    );
    this.mask = new Pass(
      { map: { value: null }, depthMap: shared.depthMap },
      /* glsl */ `
      uniform sampler2D map;
      uniform sampler2D depthMap;
      void main() { gl_FragColor = vec4(texture2D(depthMap, at).r > 0.99999 ? min(texture2D(map, at).rgb, vec3(3.0)) : vec3(0.0), 1.0); }`,
    );
    this.shaft = new Pass(
      { map: { value: null }, sun: { value: new THREE.Vector2() }, reach: { value: 1 } },
      /* glsl */ `
      ${IGN}
      uniform sampler2D map;
      uniform vec2 sun;
      uniform float reach;
      void main() {
        vec2 go = (sun - at) * reach / 14.0;
        vec2 p = at + go * ign(gl_FragCoord.xy);
        vec3 s = vec3(0.0);
        for (int i = 0; i < 14; i++) { s += texture2D(map, p).rgb * step(abs(p.x - 0.5), 0.5) * step(abs(p.y - 0.5), 0.5); p += go; }
        gl_FragColor = vec4(s / 14.0, 1.0);
      }`,
    );
    this.move = new Pass(
      { map: { value: null }, ...shared, before: { value: new THREE.Matrix4() }, toCar: { value: this.toCar }, carSize: { value: this.carSize }, amount: { value: 1 }, focus: { value: this.focus }, eye: this.aoPass.material.uniforms.eye, texel: { value: new THREE.Vector2() } },
      /* glsl */ `
      ${DEPTH}
      ${IGN}
      uniform sampler2D map;
      uniform mat4 before;
      uniform mat4 toCar;
      uniform vec3 carSize;
      uniform float amount;
      uniform vec2 focus;
      uniform vec3 eye;
      uniform vec2 texel;
      bool onCar(vec3 p) { vec3 q = (toCar * vec4(p, 1.0)).xyz; return abs(q.x) < carSize.x && q.y > 0.035 && q.y < carSize.y && abs(q.z) < carSize.z; }
      float blurOf(float z, vec2 uv) { float d = distance(worldAt(uv, z), eye); return clamp((d - focus.x) * focus.y / max(d, 0.1), -1.0, 1.0); }
      void main() {
        float z = texture2D(depthMap, at).r;
        vec3 c = texture2D(map, at).rgb;
        if (focus.y > 0.0) {
          float own = blurOf(z, at), w = 1.0;
          float turn = ign(gl_FragCoord.xy) * 6.2831853;
          for (int i = 0; i < ${BLUR[quality]}; i++) {
            float a = turn + float(i) * 2.39996, r = sqrt((float(i) + 0.5) / ${BLUR[quality]}.0);
            vec2 q = at + vec2(cos(a), sin(a)) * r * texel * 18.0;
            float theirs = blurOf(texture2D(depthMap, q).r, q);
            float k = clamp((theirs > own ? min(abs(theirs), abs(own) + 0.02) : abs(theirs)) * 18.0 - r * 18.0 + 0.5, 0.0, 1.0);
            c += min(texture2D(map, q).rgb, vec3(12.0)) * k;
            w += k;
          }
          gl_FragColor = vec4(c / w, 1.0);
          return;
        }
        vec3 p = worldAt(at, z);
        vec4 q = before * vec4(p, 1.0);
        vec2 v = (at - (q.xy / q.w * 0.5 + 0.5)) * amount;
        float l = length(v);
        if (onCar(p) || l < 0.0008 || q.w <= 0.0) { gl_FragColor = vec4(c, 1.0); return; }
        v *= min(1.0, 0.045 / l);
        float jitter = ign(gl_FragCoord.xy) - 0.5, w = 1.0;
        for (int i = 0; i < 9; i++) {
          vec2 s = at + v * ((float(i) + 0.5 + jitter) / 9.0 - 0.5);
          if (abs(s.x - 0.5) > 0.5 || abs(s.y - 0.5) > 0.5) continue;
          if (onCar(worldAt(s, texture2D(depthMap, s).r))) continue;
          c += texture2D(map, s).rgb;
          w += 1.0;
        }
        gl_FragColor = vec4(c / w, 1.0);
      }`,
    );
    this.last = new Pass(
      {
        map: { value: null }, aoMap: { value: null }, glow: { value: null }, rays: { value: null },
        exposure: { value: 1 }, bloom: { value: 1 }, shafts: { value: 0 }, saturation: { value: 1 }, contrast: { value: 1 }, vignette: { value: 1 },
        shadows: { value: new THREE.Color() }, lights: { value: new THREE.Color() }, speed: { value: 0 }, boost: { value: 0 }, fade: { value: 0 }, time: { value: 0 }, aspect: { value: 1 },
      },
      /* glsl */ `
      ${IGN}
      uniform sampler2D map, aoMap, glow, rays;
      uniform float exposure, bloom, shafts, saturation, contrast, vignette, speed, boost, fade, time, aspect;
      uniform vec3 shadows, lights;
      /** Khronos PBR Neutral: colours stay what they are until they get close to white. */
      vec3 neutral(vec3 c) {
        const float start = 0.8 - 0.04, desat = 0.15;
        float x = min(c.r, min(c.g, c.b));
        c -= x < 0.08 ? x - 6.25 * x * x : 0.04;
        float peak = max(c.r, max(c.g, c.b));
        if (peak < start) return c;
        float d = 1.0 - start, to = 1.0 - d * d / (peak + d - start);
        c *= to / peak;
        return mix(vec3(to), c, 1.0 / (desat * (peak - to) + 1.0));
      }
      vec3 toScreen(vec3 c) { return mix(pow(c, vec3(1.0 / 2.4)) * 1.055 - 0.055, c * 12.92, vec3(lessThanEqual(c, vec3(0.0031308)))); }
      void main() {
        vec2 out2 = at - 0.5;
        float r2 = dot(out2 * vec2(aspect, 1.0), out2 * vec2(aspect, 1.0));
        vec3 c;
        float split = (0.0009 * speed + 0.0045 * boost) * smoothstep(0.05, 0.7, r2);
        if (split > 0.0002) c = vec3(texture2D(map, at - out2 * split).r, texture2D(map, at).g, texture2D(map, at + out2 * split).b);
        else c = texture2D(map, at).rgb;
        float ao = texture2D(aoMap, at).r;
        c *= mix(vec3(1.0), mix(vec3(0.16, 0.12, 0.2), vec3(1.0), ao), 0.85);
        c += texture2D(glow, at).rgb * bloom * 0.085;
        c += texture2D(rays, at).rgb * shafts;
        c *= exposure;
        float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
        c = max(mix(vec3(l), c, saturation), 0.0);
        c *= mix(shadows, lights, smoothstep(0.0, 0.7, l));
        c = pow(c / 0.35, vec3(contrast)) * 0.35;
        c *= 1.0 - vignette * smoothstep(0.18, 1.35, r2) * (0.42 + 0.25 * boost);
        c = toScreen(clamp(neutral(c), 0.0, 1.0));
        float grain = ign(gl_FragCoord.xy + fract(time) * 61.0) - 0.5;
        c += grain * (0.012 + 1.0 / 255.0);
        gl_FragColor = vec4(c * (1.0 - fade), 1.0);
      }`,
    );
  }

  resize(w: number, h: number) {
    if (this.size.x === w && this.size.y === h) return;
    this.size.set(w, h);
    for (const t of [this.target, this.ao, this.aoSoft, this.blurred, ...(this.rays ?? []), ...this.mips, ...this.ups]) t?.dispose();
    const depth = new THREE.DepthTexture(w, h, THREE.UnsignedIntType);
    this.target = new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, samples: this.quality === 'high' ? 4 : 2, depthTexture: depth, generateMipmaps: false });
    const [hw, hh] = [w >> 1, h >> 1];
    const linear = { minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter };
    this.ao = half(hw, hh, { format: THREE.RGFormat, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    this.aoSoft = half(hw, hh, { format: THREE.RGFormat, ...linear });
    this.blurred = half(w, h, linear);
    this.rays = [half(w >> 2, h >> 2, linear), half(w >> 2, h >> 2, linear)];
    this.mips = Array.from({ length: MIPS }, (_, i) => half(w >> (i + 1), h >> (i + 1), linear));
    this.ups = Array.from({ length: MIPS - 1 }, (_, i) => half(w >> (i + 1), h >> (i + 1), linear));
    this.started = false;
  }

  /** The camera jumped: do not smear the frame across the jump. */
  cut() {
    this.started = false;
  }

  /** What is drawn from now on is the frame. */
  begin() {
    this.target.resolveDepthBuffer = this.quality === 'high' || this.focus.y > 0; // else nobody reads it
    this.renderer.setRenderTarget(this.target);
    this.renderer.clear();
  }

  render(camera: THREE.PerspectiveCamera, toSun: THREE.Vector3, dt: number, time: number) {
    const r = this.renderer;
    const { x: w, y: h } = this.size;
    this.now.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    if (!this.started) this.before.copy(this.now);
    this.started = true;
    const depth = this.target.depthTexture!;
    const a = this.aoPass.material.uniforms;
    a.depthMap.value = depth;
    a.fromScreen.value.copy(this.now).invert();
    a.eye.value.setFromMatrixPosition(camera.matrixWorld);

    const high = this.quality === 'high';
    if (high) {
      a.texel.value.set(2 / w, 2 / h);
      a.lens.value = camera.projectionMatrix.elements[5] / 2;
      this.aoPass.render(r, this.ao);
      this.aoBlur.material.uniforms.map.value = this.ao.texture;
      this.aoBlur.material.uniforms.texel.value.set(2 / w, 2 / h);
      this.aoBlur.render(r, this.aoSoft);
    }

    // Shafts, while the sun is in front of us.
    const s = toSun.clone().multiplyScalar(1000).add(a.eye.value as THREE.Vector3).project(camera);
    const facing = toSun.dot(new THREE.Vector3(0, 0, -1).transformDirection(camera.matrixWorld));
    const shafts = high ? this.look.shafts * THREE.MathUtils.smoothstep(facing, 0.35, 0.8) : 0;
    if (shafts > 0) {
      this.mask.material.uniforms.map.value = this.target.texture;
      this.mask.render(r, this.rays[0]);
      const u = this.shaft.material.uniforms;
      u.sun.value.set(s.x * 0.5 + 0.5, s.y * 0.5 + 0.5);
      for (const [i, reach] of [[0, 0.5], [1, 0.12]] as const) {
        u.map.value = this.rays[i].texture;
        u.reach.value = reach;
        this.shaft.render(r, this.rays[1 - i]);
      }
    }

    // Shutter open for half of a 60th of a second, whatever the frame rate.
    let image = this.target;
    const focusing = this.focus.y > 0;
    if ((this.motion && high) || focusing) {
      const u = this.move.material.uniforms;
      u.map.value = this.target.texture;
      u.before.value.copy(this.before);
      u.amount.value = focusing ? 0 : Math.min(1, 0.011 / Math.max(dt, 1e-3));
      u.texel.value.set(1 / w, 1 / h).multiplyScalar(h / 1080);
      this.move.render(r, this.blurred);
      image = this.blurred;
    }

    const d = this.down.material.uniforms;
    let from: THREE.WebGLRenderTarget = image;
    this.mips.forEach((m, i) => {
      d.map.value = from.texture;
      d.texel.value.set(1 / from.width, 1 / from.height);
      d.first.value = i === 0 ? 1 : 0;
      this.down.render(r, m);
      from = m;
    });
    const p = this.up.material.uniforms;
    for (let i = MIPS - 2; i >= 0; i--) {
      p.map.value = from.texture;
      p.own.value = this.mips[i].texture;
      p.texel.value.set(1 / from.width, 1 / from.height);
      this.up.render(r, this.ups[i]);
      from = this.ups[i];
    }

    const u = this.last.material.uniforms;
    const k = this.look;
    Object.assign(u.map, { value: image.texture });
    u.aoMap.value = high ? this.aoSoft.texture : this.white;
    u.glow.value = this.ups[0].texture;
    u.rays.value = shafts > 0 ? this.rays[0].texture : this.black;
    for (const n of ['exposure', 'bloom', 'saturation', 'contrast', 'vignette', 'shadows', 'lights'] as const) u[n].value = k[n];
    u.shafts.value = shafts;
    u.speed.value = this.speed;
    u.boost.value = this.boost;
    u.fade.value = this.fade;
    u.time.value = time;
    u.aspect.value = w / h;
    this.last.render(r, null);
    this.before.copy(this.now);
  }
}
