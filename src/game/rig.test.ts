import { expect, test } from 'bun:test';
import * as THREE from 'three';
import type { CarModel } from '../render/carmodel';
import { Car } from '../sim/car';
import { Rig } from './rig';

/** As much of a car as the rig moves. */
function stub(wheels: boolean) {
  const group = () => new THREE.Group();
  const m = { object: group(), body: group(), head: wheels ? null : group(), wheels: {}, build: { wheels }, shade: { material: { uniforms: { depth: { value: 1 } } } }, turned: 0, steer: (a: number) => void (m.turned = a) };
  return m;
}
function pose(wheels: boolean, state: object, seconds = 2) {
  const model = stub(wheels);
  const rig = new Rig(model as unknown as CarModel);
  const car = Object.assign(new Car(), state);
  let [roll, pitch, lowest] = [0, 0, Infinity];
  const n = seconds * 60;
  for (let i = 0; i < n; i++) {
    rig.update(car, 1 / 60);
    if (i >= n / 2) [roll, pitch] = [roll + model.body.rotation.z / (n / 2), pitch + model.body.rotation.x / (n / 2)];
    // The lowest the hull gets: rim (1.4 m out, 0.6 up) and pods (0.95 out, 0.27 up), whichever way it tilts.
    const tilt = Math.hypot(model.body.rotation.x, model.body.rotation.z);
    for (const [r, y] of [[1.4, 0.6], [0.95, 0.27]]) lowest = Math.min(lowest, model.body.position.y + 0.65 + (y - 0.65) * Math.cos(tilt) - r * Math.sin(tilt));
  }
  return { ...model, roll, pitch, lowest };
}
// To the left: heading grows, and the driver holds the wheel at -1.
const BEND = { speed: 45, yawRate: 1.1, steer: -1 };

test('a car leans out of a bend, the saucer banks into it and its driver looks that way', () => {
  expect(pose(true, BEND).roll).toBeGreaterThan(0.05);
  const saucer = pose(false, BEND);
  expect(saucer.roll).toBeLessThan(-0.1);
  expect(saucer.head!.rotation.y).toBeGreaterThan(0.3); // +x is to the left
});

test('pulling away a car lifts its nose, the saucer dips it', () => {
  expect(pose(true, { accel: 15 }).pitch).toBeLessThan(-0.03);
  expect(pose(false, { accel: 15 }).pitch).toBeGreaterThan(0.06);
});

test('the saucer never touches the road, however hard it is driven', () => {
  expect(pose(false, {}, 8).lowest).toBeGreaterThan(0.15);
  for (const accel of [-30, 0, 30]) for (const yawRate of [-2.4, 2.4]) expect(pose(false, { speed: 50, yawRate, accel }, 6).lowest).toBeGreaterThan(0);
});

test('the saucer goes higher over water, and stays above the point where the car is', () => {
  const [road, water] = [pose(false, {}, 6), pose(false, { hovering: true }, 6)];
  expect(water.body.position.y - road.body.position.y).toBeGreaterThan(0.08);
  expect(water.object.position.y).toBe(0);
});
