import { expect, test } from 'bun:test';
import { assist, lean } from './tilt';
import { stickDrive } from './touch';

const deg = (r: number) => (r * 180) / Math.PI;

/** The angles a device reports when its picture is turned by `angle`, it is tipped back from upright by `back` and
 *  then turned clockwise like a wheel by `wheel`. */
function held(angle: number, back: number, wheel: number) {
  const [a, t, w] = [angle, back, wheel].map((d) => (d * Math.PI) / 180);
  // Up, seen on the screen: right, top, and out of the glass.
  const right = -Math.sin(w) * Math.cos(t);
  const top = Math.cos(w) * Math.cos(t);
  const out = Math.sin(t);
  // The same along the device's own sides, then as beta and gamma.
  const x = right * Math.cos(a) + top * Math.sin(a);
  const y = -right * Math.sin(a) + top * Math.cos(a);
  const beta = Math.asin(y);
  return [deg(out < 0 ? Math.PI - beta : beta), deg(Math.atan2(-x, out)), angle] as const;
}

test('a thumb in the corner of the stick accelerates and steers fully', () => {
  const d = stickDrive(0.8, 0.6);
  expect(d).toEqual({ steer: 1, throttle: 1, brake: 0 });
});

test('the stick at rest, or nearly, asks for nothing', () => {
  for (const [x, y] of [[0, 0], [0.09, 0.09], [-0.09, -0.2]]) expect(stickDrive(x, y)).toEqual({ steer: x < 0 ? -0 : 0, throttle: 0, brake: 0 });
});

test('pulling the stick back brakes, left is left', () => {
  const d = stickDrive(-0.5, -0.9);
  expect(d.brake).toBe(1);
  expect(d.throttle).toBe(0);
  expect(d.steer).toBeLessThan(-0.3);
  expect(d.steer).toBeGreaterThan(-1);
});

test('turning the tablet like a wheel steers that way, whichever side is up', () => {
  for (const angle of [0, 90, 180, 270])
    for (const back of [5, 40]) {
      expect(deg(lean(...held(angle, back, 0)))).toBeCloseTo(0, 5);
      expect(lean(...held(angle, back, 20))).toBeGreaterThan(0.2);
      expect(lean(...held(angle, back, -20))).toBeLessThan(-0.2);
    }
  expect(deg(lean(...held(90, 0, 20)))).toBeCloseTo(20, 5);
});

test('lying flat, lowering one side steers towards it', () => {
  expect(deg(lean(0, 15, 0))).toBeCloseTo(15, 5); // upright picture, right side down
  expect(deg(lean(15, 0, 90))).toBeCloseTo(15, 5); // turned left: the top of the device is the left of the picture
  expect(deg(lean(-15, 0, 270))).toBeCloseTo(15, 5);
});

test('leaning helps, but never takes the wheel', () => {
  expect(assist(0.03)).toBe(0);
  expect(assist(0.2)).toBeGreaterThan(0.2);
  expect(assist(2)).toBe(0.65);
  expect(assist(-2)).toBe(-0.65);
});
