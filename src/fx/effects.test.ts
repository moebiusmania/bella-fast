import { expect, test } from 'bun:test';
import * as THREE from 'three';
import { BUILDS, carNames, type CarModel, type CarName } from '../render/carmodel';
import type { World } from '../render/world';
import { Car } from '../sim/car';
import { Effects } from './effects';

/** How many hot sparks are in the air after half a second of this. */
function sparks(name: CarName, state: object, grinding = true) {
  const scene = new THREE.Scene();
  const world = { scene, water: { wake: [new THREE.Vector4()] } } as unknown as World;
  const fx = new Effects(world, { build: BUILDS[name], body: new THREE.Group() } as unknown as CarModel);
  const car = Object.assign(new Car(), state);
  for (let i = 0; i < 30; i++) fx.update(car, 1 / 60, new THREE.PerspectiveCamera(), grinding);
  let n = 0;
  for (const { geometry } of scene.children as THREE.Mesh<THREE.InstancedBufferGeometry>[]) {
    const tone = geometry?.getAttribute('tone');
    for (let i = 0; tone && i < Math.min(tone.count, geometry.instanceCount); i++) if (tone.getX(i) > 5) n++; // the air rushing past is pale
  }
  return n;
}
const NITRO = { speed: 60, vz: -60, boosting: true };
const DRIFT = { speed: 30, vz: -30, side: 7 };

test('with "the clever-son" nitro and drifting strike sparks, whatever the car', () => {
  for (const name of carNames) for (const state of [NITRO, DRIFT]) {
    expect(sparks(name, state)).toBeGreaterThan(40);
    expect(sparks(name, state, false)).toBe(0);
  }
});

test('plain driving, braking and hovering strike none', () => {
  for (const state of [{ speed: 50, vz: -50 }, { speed: 30, vz: -30, braking: true }, { ...NITRO, hovering: true }]) expect(sparks('hobby', state)).toBe(0);
});
