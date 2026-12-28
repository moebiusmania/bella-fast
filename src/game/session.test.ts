import { beforeEach, expect, test } from 'bun:test';
import { buildLevel, STREETS } from '../maps/zona';
import { autopilot } from '../sim/autopilot';
import { lineDist } from '../sim/geom';
import { Session } from './session';

const kept = new Map<string, string>();
globalThis.localStorage = { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v) } as Storage;
beforeEach(() => kept.clear());

const FLAT_OUT = { throttle: 1, brake: 0, steer: 0, nitro: false };
const DT = 1 / 60;

test('a timed run counts down 3, 2, 1, go, and holds the car until then', () => {
  const s = new Session(buildLevel('track'));
  const { x, z } = s.car;
  const counted: number[] = [];
  for (let t = 0; t < 6 && s.waiting; t += DT) {
    const e = s.update(DT, FLAT_OUT);
    if (e.count !== undefined) counted.push(e.count);
    if (s.waiting) expect(Math.hypot(s.car.x - x, s.car.z - z)).toBeLessThan(0.01);
  }
  expect(counted).toEqual([3, 2, 1, 0]);
  for (let i = 0; i < 60; i++) s.update(DT, FLAT_OUT);
  expect(s.car.speed).toBeGreaterThan(5);
});

test('free roaming starts at once, with no laps', () => {
  const s = new Session(buildLevel('open'));
  expect(s.waiting).toBe(false);
  expect(s.laps).toBeNull();
});

test('laps are reported, and the best one is kept for the next drive', () => {
  const level = buildLevel('track');
  const s = new Session(level);
  const laps: { time: number; best: boolean }[] = [];
  for (let t = 0; t < 400 && laps.length < 2; t += DT) {
    const e = s.update(DT, autopilot(s.car, level.track!));
    if (e.lap) laps.push(e.lap);
  }
  expect(laps.length).toBe(2);
  expect(laps[0].best).toBe(true);
  expect(laps[1].best).toBe(laps[1].time < laps[0].time);
  const best = Math.min(laps[0].time, laps[1].time);
  expect(s.best).toBe(best);
  expect(new Session(level).best).toBe(best);
});

test('a rescue puts the car back on a road, standing', () => {
  for (const mode of ['open', 'track'] as const) {
    const s = new Session(buildLevel(mode));
    s.car.place({ x: 60, z: 20, heading: 1 });
    s.rescue();
    expect(s.level.course.paved(s.car.x, s.car.z)).toBe(true);
    expect(s.car.speed).toBe(0);
    if (mode === 'open') expect(Math.min(...STREETS.map((r) => lineDist(s.car.x, s.car.z, r.line)))).toBeLessThan(0.5);
  }
});
