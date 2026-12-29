import { expect, test } from 'bun:test';
import { buildLevel } from '../maps/zona';
import { autopilot } from '../sim/autopilot';
import { Car } from '../sim/car';
import { WALL_OFFSET } from '../sim/track';
import { Attract } from './attract';

const DT = 1 / 60;
const { track, start } = buildLevel('track');

function drive(car: Car, attract: Attract) {
  car.step(DT, autopilot(car, track!), track!);
  attract.update(car, track!, DT);
}

/** How far the camera is from the car, and whether anything beyond the barriers can be in between. */
function view(car: Car, attract: Attract) {
  const eye = attract.camera.position;
  let hidden = false;
  if (eye.y < 3)
    for (let k = 0; k <= 1; k += 0.02) hidden ||= Math.abs(track!.project(eye.x + (car.x - eye.x) * k, eye.z + (car.z - eye.z) * k).d) > WALL_OFFSET;
  return { far: Math.hypot(eye.x - car.x, eye.z - car.z), hidden };
}

test("the title's film never loses the car", () => {
  const car = new Car();
  car.place(start);
  const attract = new Attract();
  let farthest = 0;
  let hidden = 0;
  for (let i = 0; i < 200 / DT; i++) {
    drive(car, attract);
    const v = view(car, attract);
    farthest = Math.max(farthest, v.far);
    if (v.hidden) hidden++;
  }
  expect(farthest).toBeLessThan(75);
  expect(hidden).toBe(0);
});

test('the film starts over beside the car, wherever it was left', () => {
  const car = new Car();
  car.place(start);
  const attract = new Attract();
  for (let i = 0; i < 12 / DT; i++) drive(car, attract); // into a roadside shot
  car.place(start);
  attract.restart();
  drive(car, attract);
  expect(view(car, attract).far).toBeLessThan(10);
});
