import * as THREE from 'three';
import type { Casting } from './crowd';
import { U } from './shade';

/** Sun shadows at three ranges, each its own map: the whole town, drawn once; the streets around, redrawn when the car
 *  has moved on; the car and what is next to it, every frame. All sit on fixed grids in the sun's own frame, so
 *  nothing crawls whatever the camera does. */
const MID = 132; // metres across
const NEAR = 26;
const STALE = 7; // metres the car goes before the middle map is drawn again
const DEPTH = 160; // how far up the light's path casters are kept

export class Shadows {
  private far: THREE.WebGLRenderTarget | null = null;
  private mid: THREE.WebGLRenderTarget;
  private near: THREE.WebGLRenderTarget;
  private cam = new THREE.OrthographicCamera();
  private axes = { x: new THREE.Vector3(), y: new THREE.Vector3(), z: new THREE.Vector3() };
  private midAt = new THREE.Vector3(1e9, 0, 0);

  constructor(
    private renderer: THREE.WebGLRenderer,
    private scene: THREE.Scene,
    private quality: 'high' | 'low',
  ) {
    const n = quality === 'high' ? 2048 : 1024;
    this.mid = depthTarget(n, n);
    this.near = depthTarget(n, n);
    U.shadowMid.value = this.mid.depthTexture!;
    U.shadowNear.value = this.near.depthTexture!;
    this.cam.layers.set(1);
    // Until something is drawn into them, all maps say "no shadow"; the driver wants real depth textures even so.
    const empty = depthTarget(4, 4);
    U.shadowFar.value = U.beamMap.value = empty.depthTexture!;
    for (const t of [empty, this.mid, this.near]) {
      renderer.setRenderTarget(t);
      renderer.clear();
    }
    renderer.setRenderTarget(null);
  }

  /** New light: the town's shadows are drawn once more. `everything` puts every caster in place for it. */
  relight(toSun: THREE.Vector3, box: THREE.Box3, on: boolean, everything: () => void) {
    U.shadowOn.value = on ? 1 : 0;
    if (!on) return;
    const { x, y, z } = this.axes;
    z.copy(toSun);
    x.set(0, 1, 0).cross(z).normalize();
    y.crossVectors(z, x);
    const lo = new THREE.Vector3(Infinity, Infinity, Infinity);
    const hi = lo.clone().negate();
    for (let i = 0; i < 8; i++) {
      const c = new THREE.Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z);
      c.set(c.dot(x), c.dot(y), c.dot(z));
      lo.min(c);
      hi.max(c);
    }
    const size = hi.clone().sub(lo);
    const max = Math.min(this.quality === 'high' ? 8192 : 4096, this.renderer.capabilities.maxTextureSize);
    const texel = Math.max(size.x, size.y) / max;
    this.far?.dispose();
    this.far = depthTarget(Math.ceil(size.x / texel), Math.ceil(size.y / texel), THREE.UnsignedShortType);
    U.shadowFar.value = this.far.depthTexture!;
    everything();
    const at = new THREE.Vector3().addScaledVector(x, (lo.x + hi.x) / 2).addScaledVector(y, (lo.y + hi.y) / 2).addScaledVector(z, (lo.z + hi.z) / 2);
    this.draw(this.far, 0, at, size.x, size.y, size.z / 2, size.z / 2);
    this.midAt.set(1e9, 0, 0);
  }

  /** What the coming `update` needs to have cast. */
  casting(car: THREE.Vector3): Casting | null {
    if (!U.shadowOn.value) return null;
    const { x, y } = this.axes;
    const texels = 2; // the maps sit on their grids, not quite on the car
    return { at: car, x, y, near: NEAR / 2 + (texels * NEAR) / this.near.width, mid: this.midAt.distanceTo(car) > STALE ? MID / 2 + (texels * MID) / this.mid.width : 0 };
  }

  /** `cast` puts in place the casters of the map about to be drawn. */
  update(car: THREE.Vector3, cast: (near: boolean) => void) {
    if (!U.shadowOn.value) return;
    if (this.midAt.distanceTo(car) > STALE) {
      this.midAt.copy(car);
      cast(false);
      this.draw(this.mid, 1, car, MID, MID, DEPTH, DEPTH);
    }
    cast(true);
    this.draw(this.near, 2, car, NEAR, NEAR, 60, 40);
  }

  private draw(target: THREE.WebGLRenderTarget, i: number, centre: THREE.Vector3, w: number, h: number, before: number, behind: number) {
    const { x, y, z } = this.axes;
    const texel = w / target.width;
    const u = Math.round(centre.dot(x) / texel) * texel;
    const v = Math.round(centre.dot(y) / texel) * texel;
    const at = new THREE.Vector3().addScaledVector(x, u).addScaledVector(y, v).addScaledVector(z, centre.dot(z) + before);
    const c = this.cam;
    c.left = -w / 2;
    c.right = w / 2;
    c.top = h / 2;
    c.bottom = -h / 2;
    c.near = 0;
    c.far = before + behind;
    c.updateProjectionMatrix();
    c.matrixWorld.makeBasis(x, y, z).setPosition(at);
    c.matrixWorld.decompose(c.position, c.quaternion, c.scale);
    renderDepth(this.renderer, this.scene, c, target);
    U.shadowMat.value[i].set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1).multiply(c.projectionMatrix).multiply(c.matrixWorldInverse);
    U.shadowTexel.value.setComponent(i, texel);
    U.shadowSize.value.setComponent(i, 1 / target.width);
  }
}

export function depthTarget(w: number, h: number, type: THREE.TextureDataType = THREE.UnsignedIntType): THREE.WebGLRenderTarget {
  const depth = new THREE.DepthTexture(w, h, type);
  depth.compareFunction = THREE.LessEqualCompare;
  depth.minFilter = depth.magFilter = THREE.LinearFilter;
  return new THREE.WebGLRenderTarget(w, h, { depthTexture: depth, format: THREE.RedFormat, generateMipmaps: false });
}

const swapped: { mesh: THREE.Mesh; was: THREE.Material | THREE.Material[] }[] = [];

/** Draws only depth, with the material each caster names in `userData.depth`. Casters are on layer 1. */
export function renderDepth(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: THREE.Camera, target: THREE.WebGLRenderTarget) {
  scene.traverseVisible((o) => {
    if (!(o instanceof THREE.Mesh) || !o.layers.isEnabled(1)) return;
    swapped.push({ mesh: o, was: o.material });
    o.material = o.userData.depth;
  });
  const before = renderer.getRenderTarget();
  renderer.setRenderTarget(target);
  renderer.clear();
  renderer.render(scene, camera);
  renderer.setRenderTarget(before);
  for (const s of swapped) s.mesh.material = s.was;
  swapped.length = 0;
}
