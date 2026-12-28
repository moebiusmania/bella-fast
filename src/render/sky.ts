import * as THREE from 'three';
import fog from '../../skyboxes/po_valley_fog_minimal.webp';
import night from '../../skyboxes/po_valley_night_minimal.webp';
import sunny from '../../skyboxes/po_valley_sunny_minimal.webp';
import { picture } from './assets';
import type { Mood } from './moods';
import { U } from './shade';

const FILES = { sunny, night, fog };

/** Direction to a place on the painted panorama. The band over the horizon is squeezed: it was painted like a narrow
 *  photograph, and wrapped all the way round its far hills would stand too tall. Same as art/sky.py. */
const ON_PAINTING = /* glsl */ `
vec2 onPainting(vec3 d, float horizonV) {
  float e = asin(clamp(d.y, -1.0, 1.0)) / 1.5707963;
  return vec2(atan(d.z, d.x) / 6.2831853 + 0.5, e >= 0.0 ? mix(horizonV, 1.0, pow(e, 0.6)) : horizonV * (1.0 + e));
}
`;

/** The painted sky, with a sun bright enough to bloom. */
export class Sky {
  readonly mesh: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>;
  environment: THREE.Texture | null = null;
  private pmrem: THREE.PMREMGenerator;
  private room = new THREE.Scene();
  private env: THREE.WebGLRenderTarget | null = null;
  private low: THREE.DataTexture | null = null;

  constructor(renderer: THREE.WebGLRenderer) {
    this.pmrem = new THREE.PMREMGenerator(renderer);
    const material = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: {
        painting: { value: null },
        horizonV: { value: 0.38 },
        tint: { value: new THREE.Color(1, 1, 1) },
        zenith: { value: new THREE.Color(1, 1, 1) },
        sunColor: { value: new THREE.Color(0, 0, 0) },
        floorColor: { value: new THREE.Color(0, 0, 0) },
        reflected: { value: 0 }, // as the reflections see it: no sun, a floor
        toSun: U.toSun,
        time: U.time,
        haze: U.haze,
        skyLow: U.skyLow,
        hazeColor: U.hazeColor,
        saturation: { value: 1 },
      },
      vertexShader: /* glsl */ `
        varying vec3 vToward;
        void main() {
          vToward = position;
          gl_Position = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0);
          gl_Position.z = gl_Position.w * 0.999999;
        }`,
      fragmentShader: /* glsl */ `
        uniform sampler2D painting;
        uniform float horizonV;
        uniform vec3 tint;
        uniform vec3 zenith;
        uniform vec3 sunColor;
        uniform vec3 floorColor;
        uniform float reflected;
        uniform vec3 toSun;
        uniform float time;
        uniform float saturation;
        varying vec3 vToward;
        ${ON_PAINTING}
        void main() {
          vec3 d = normalize(vToward);
          vec3 c = texture2D(painting, onPainting(d, horizonV)).rgb * tint * mix(vec3(1.0), zenith, smoothstep(0.03, 0.5, d.y));
          float a = dot(d, toSun);
          if (reflected > 0.5) {
            c = mix(vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), c, saturation);
            c = mix(c, floorColor, smoothstep(0.02, -0.06, d.y));
          } else {
            c += sunColor * (smoothstep(0.99955, 0.9998, a) * 30.0 + pow(max(a, 0.0), 900.0) * 1.2 + pow(max(a, 0.0), 60.0) * 0.16 + pow(max(a, 0.0), 7.0) * 0.07);
          }
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    this.mesh = new THREE.Mesh(new THREE.SphereGeometry(10, 48, 24), material);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 10; // after everything solid: only what shows is painted
  }

  async paint(m: Mood) {
    const u = this.mesh.material.uniforms;
    const old = u.painting.value as THREE.Texture | null;
    const t = await picture(FILES[m.sky], { colorSpace: THREE.SRGBColorSpace, generateMipmaps: false, minFilter: THREE.LinearFilter, wrapS: THREE.RepeatWrapping });
    u.painting.value = t;
    old?.dispose();
    u.horizonV.value = m.horizonV;
    u.tint.value.copy(m.skyTint);
    u.zenith.value.copy(m.zenithTint);
    u.sunColor.value.copy(m.sun).multiplyScalar(m.sunGlow);
    u.saturation.value = m.skySaturation;

    // The haze's colours: the sky low over the horizon, blurred along it, with the sun's glow in it.
    const W = 128;
    const H = 32;
    const img = t.image as HTMLImageElement;
    const c = new OffscreenCanvas(256, 128);
    const g = c.getContext('2d', { willReadFrequently: true })!;
    g.drawImage(img, 0, 0, 256, 128);
    const px = g.getImageData(0, 0, 256, 128).data;
    const data = new Uint16Array(W * H * 4);
    const color = new THREE.Color();
    const sum = new THREE.Color();
    const toward = new THREE.Vector3();
    for (let j = 0; j < H; j++) {
      const y = (j + 0.5) / H;
      const v = m.horizonV + (1 - m.horizonV) * Math.pow(Math.asin(Math.max(y, 0.035)) / (Math.PI / 2), 0.6);
      const row = Math.min(127, Math.floor((1 - v) * 128));
      for (let i = 0; i < W; i++) {
        sum.setRGB(0, 0, 0);
        const R = 14;
        for (let k = -R; k <= R; k++) {
          const at = (row * 256 + ((i * 2 + k + 256) % 256)) * 4;
          sum.add(color.setRGB(px[at] / 255, px[at + 1] / 255, px[at + 2] / 255, THREE.SRGBColorSpace));
        }
        sum.multiplyScalar(1 / (2 * R + 1)).multiply(m.skyTint);
        const a = ((i + 0.5) / W - 0.5) * 2 * Math.PI;
        const s = Math.sqrt(1 - y * y);
        toward.set(Math.cos(a) * s, y, Math.sin(a) * s);
        const glow = Math.pow(Math.max(0, toward.dot(m.toSun)), 7) * 0.07 * m.sunGlow;
        sum.r += m.sun.r * glow;
        sum.g += m.sun.g * glow;
        sum.b += m.sun.b * glow;
        const o = (j * W + i) * 4;
        [sum.r, sum.g, sum.b, 1].forEach((x, k) => (data[o + k] = THREE.DataUtils.toHalfFloat(x)));
      }
    }
    this.low?.dispose();
    this.low = new THREE.DataTexture(data, W, H, THREE.RGBAFormat, THREE.HalfFloatType);
    this.low.wrapS = THREE.RepeatWrapping;
    this.low.minFilter = this.low.magFilter = THREE.LinearFilter;
    this.low.needsUpdate = true;
    U.skyLow.value = this.low;
  }

  /** What shiny things mirror: this sky over a floor of the given light. */
  reflect(floor: THREE.Color) {
    const u = this.mesh.material.uniforms;
    u.floorColor.value.copy(floor);
    u.reflected.value = 1;
    const parent = this.mesh.parent;
    this.room.add(this.mesh);
    this.env?.dispose();
    this.env = this.pmrem.fromScene(this.room, 0, 0.1, 50);
    this.environment = this.env.texture;
    parent?.add(this.mesh);
    u.reflected.value = 0;
  }
}
