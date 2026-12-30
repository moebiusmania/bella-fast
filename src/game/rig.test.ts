import { expect, test } from 'bun:test';
import * as THREE from 'three';
import { BUILDS, carNames, type CarModel, type CarName } from '../render/carmodel';
import { Car } from '../sim/car';
import { Rig } from './rig';

/** As much of a car as the rig moves. */
function stub(name: CarName) {
  const group = () => new THREE.Group();
  const build = BUILDS[name];
  const wheels = Object.fromEntries(Object.entries(build.wheels?.at ?? {}).map(([k, at]) => [k, Object.assign(group(), { userData: { rest: new THREE.Vector3(...at) } })]));
  const m = { object: group(), body: group(), head: build.neck ? group() : null, wheels, build, shade: { material: { uniforms: { depth: { value: 1 } } } }, turned: 0, steer: (a: number) => void (m.turned = a) };
  return m;
}
function pose(name: CarName, state: object, seconds = 2) {
  const model = stub(name);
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
  expect(pose('hobby', BEND).roll).toBeGreaterThan(0.05);
  const saucer = pose('ufo', BEND);
  expect(saucer.roll).toBeLessThan(-0.1);
  expect(saucer.head!.rotation.y).toBeGreaterThan(0.3); // +x is to the left
});

test('pulling away a car lifts its nose, the saucer dips it', () => {
  expect(pose('hobby', { accel: 15 }).pitch).toBeLessThan(-0.03);
  expect(pose('ufo', { accel: 15 }).pitch).toBeGreaterThan(0.06);
});

test('the saucer never touches the road, however hard it is driven', () => {
  expect(pose('ufo', {}, 8).lowest).toBeGreaterThan(0.15);
  for (const accel of [-30, 0, 30]) for (const yawRate of [-2.4, 2.4]) expect(pose('ufo', { speed: 50, yawRate, accel }, 6).lowest).toBeGreaterThan(0);
});

test('the saucer goes higher over water, and stays above the point where the car is', () => {
  const [road, water] = [pose('ufo', {}, 6), pose('ufo', { hovering: true }, 6)];
  expect(water.body.position.y - road.body.position.y).toBeGreaterThan(0.08);
  expect(water.object.position.y).toBe(0);
});

test('every wheel stands on the ground, and takes its car as far as it turns', () => {
  for (const name of carNames) {
    const { wheels } = BUILDS[name];
    if (!wheels) continue;
    for (const [, y] of Object.values(wheels.at)) expect(y).toBeCloseTo(wheels.radius, 3);
    const model = stub(name);
    new Rig(model as unknown as CarModel).update(Object.assign(new Car(), { speed: 6 }), 0.05);
    expect(model.wheels.fl.rotation.x * wheels.radius).toBeCloseTo(6 * 0.05, 5);
  }
});

test('the heavy car leans as far as the light one, but takes longer about it', () => {
  expect(pose('protector', BEND, 6).roll).toBeCloseTo(pose('hobby', BEND, 6).roll, 2);
  const after = (name: CarName) => {
    const model = stub(name);
    const rig = new Rig(model as unknown as CarModel);
    for (let i = 0; i < 6; i++) rig.update(Object.assign(new Car(), BEND), 1 / 60);
    return model.body.rotation.z;
  };
  expect(after('protector')).toBeLessThan(after('hobby') * 0.75);
});

test('the PROTECTOR is the largest, by a little', () => {
  const [big, small] = [BUILDS.protector.wheels!, BUILDS.hobby.wheels!];
  const base = (w: typeof big) => w.at.fl[2] - w.at.rl[2];
  for (const ratio of [big.radius / small.radius, big.at.fl[0] / small.at.fl[0], base(big) / base(small)]) {
    expect(ratio).toBeGreaterThan(1);
    expect(ratio).toBeLessThan(1.3);
  }
});

test('steering right turns the wheel clockwise, as the driver sees it', () => {
  // The driver looks along +z: clockwise is a positive angle about an axis that points away from them.
  for (const name of carNames) expect([name, BUILDS[name].steering.axis[2] > 0]).toEqual([name, true]);
});
