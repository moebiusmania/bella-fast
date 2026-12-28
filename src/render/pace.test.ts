import { expect, test } from 'bun:test';
import { Pace } from './pace';

/** Runs a machine whose frames take `cost(scale)` seconds, on a screen that shows one every 60th at most. */
function run(p: Pace, seconds: number, cost: (scale: number, t: number) => number) {
  const seen: number[] = [];
  for (let t = 0; t < seconds; ) {
    const dt = Math.max(1 / 60, cost(p.scale, t));
    p.update(dt);
    t += dt;
    if (seen.at(-1) !== p.scale) seen.push(p.scale);
  }
  return seen;
}

test('a quick machine climbs to every pixel the screen has', () => {
  const p = new Pace(2);
  expect(p.scale).toBe(1.25);
  run(p, 60, () => 0.008);
  expect(p.scale).toBe(2);
});

test('a slow one comes down until frames are on time, and does not keep going up and down', () => {
  const p = new Pace(2);
  const cost = (s: number) => 0.006 + 0.0125 * s * s; // 25 ms at the start, 17 ms at 0.95
  run(p, 10, cost);
  expect(p.scale).toBe(0.95);
  expect(run(p, 25, cost)).toEqual([0.95]);
  // It looks now and then whether there is room again, ever less often.
  expect(run(p, 300, cost).length).toBeLessThanOrEqual(7);
});

test('getting warm costs sharpness, cooling down gives it back', () => {
  const p = new Pace(2);
  run(p, 60, (s) => 0.004 + 0.006 * s * s);
  const cool = p.scale;
  run(p, 20, (s) => 0.004 + 0.012 * s * s);
  expect(p.scale).toBeLessThan(cool);
  run(p, 120, (s) => 0.004 + 0.006 * s * s);
  expect(p.scale).toBe(cool);
});

test('when fewer pixels change nothing, the picture stays sharp', () => {
  const p = new Pace(2);
  run(p, 30, () => 1 / 30);
  expect(p.scale).toBe(1.25);
});

test('a machine that is too slow even at the bottom stays at the bottom', () => {
  const p = new Pace(2);
  const cost = (s: number) => 0.012 + 0.02 * s * s;
  run(p, 10, cost);
  expect(run(p, 30, cost)).toEqual([0.8]);
});

test('loading hitches are not held against it', () => {
  const p = new Pace(2);
  for (let i = 0; i < 50; i++) p.update(0.4);
  expect(p.scale).toBe(1.25);
});

test('a screen with few pixels never gets more than it has', () => {
  const p = new Pace(1);
  run(p, 60, () => 0.004);
  expect(p.scale).toBe(1);
});
