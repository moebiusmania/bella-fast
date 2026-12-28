import * as THREE from 'three';
import { stage, type CarModel } from './carmodel';
import { loadPack } from './pack';
import type { Look } from './post';
import { U } from './shade';
import { townMaterial } from './surface';

interface Head {
  at: [number, number, number];
  scale: number;
  top: number;
  floor: [number, number, number];
}

// The lamps are warm; the eye gets used to it.
const LIFT = new THREE.Color(0.66, 0.765, 1.02);
export const TABLE = 0.09; // height of the turntable

/** The workshop where the car is chosen. */
export class Garage {
  readonly scene = new THREE.Scene();
  readonly look: Look = { exposure: 1.04, shadows: new THREE.Color('#fff8ff'), lights: new THREE.Color('#fffaf0'), saturation: 1.05, contrast: 1, bloom: 1.2, shafts: 0, vignette: 0.9 };

  private constructor(private head: Head) {}

  static async load(renderer: THREE.WebGLRenderer, outside: THREE.Texture, url: string): Promise<Garage> {
    const pack = await loadPack<Head>(url);
    const garage = new Garage(pack.head);
    const g = new THREE.BufferGeometry();
    const put = (name: string, key: string, width: number, normalized: boolean) => g.setAttribute(name, new THREE.BufferAttribute(pack.get(key) as THREE.TypedArray, width, normalized));
    put('position', 'p', 4, false);
    put('normal', 'n', 4, true);
    put('paint', 'c', 4, true);
    put('metres', 'u', 2, false);
    put('baked', 'l', 4, true);
    g.setIndex(new THREE.BufferAttribute(pack.get('i') as THREE.TypedArray, 1));
    const room = new THREE.Mesh(g, townMaterial(false));
    room.position.set(...pack.head.at);
    room.scale.setScalar(pack.head.scale);
    room.frustumCulled = false;
    garage.scene.add(room);

    // What the lacquer mirrors: the room itself, seen from where the car stands.
    garage.scene.environment = outside;
    garage.shine();
    const target = new THREE.WebGLCubeRenderTarget(256, { type: THREE.HalfFloatType, generateMipmaps: false });
    const eye = new THREE.CubeCamera(0.1, 50, target);
    eye.position.set(0, 1.1, 0);
    eye.update(renderer, garage.scene);
    const pmrem = new THREE.PMREMGenerator(renderer);
    garage.scene.environment = pmrem.fromCubemap(target.texture).texture;
    pmrem.dispose();
    target.dispose();
    return garage;
  }

  /** Sets the shared light to this room's. */
  private shine() {
    U.sunLight.value.setRGB(0, 0, 0);
    U.shadowOn.value = 0;
    U.cloudy.value = 0;
    U.lampGlow.value = 0.42;
    U.haze.value.set(1e6, 2e6, 1);
    U.nitro.value.w = 0;
    U.beamColor.value.setRGB(0, 0, 0);
    U.tailColor.value.setRGB(0, 0, 0);
    U.lightTop.value.copy(LIFT).multiplyScalar(this.head.top);
    U.openLight.value.setRGB(...this.head.floor).multiply(LIFT);
  }

  enter(model: CarModel) {
    this.shine();
    const floor = U.openLight.value;
    stage.on.value = 1;
    stage.above.value.copy(floor).multiplyScalar(0.6);
    stage.below.value.copy(floor).multiplyScalar(0.32);
    stage.key.value.copy(floor).multiplyScalar(0.7);
    this.scene.add(model.object);
  }

  /** The caller puts the car back in its world and lights that again. */
  leave() {
    stage.on.value = 0;
  }

  turn(model: CarModel, yaw: number) {
    model.object.position.set(0, TABLE, 0);
    model.object.rotation.set(0, yaw, 0);
  }
}
