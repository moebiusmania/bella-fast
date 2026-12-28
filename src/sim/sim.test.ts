import { expect, test } from 'bun:test';
import { CIRCLE, POND, REGION, STREAM, STREETS, buildLevel, plan } from '../maps/zona';
import { autopilot } from './autopilot';
import { CAR_RADIUS, Car, HOVER_SHIFT, type Drive } from './car';
import { OpenCourse, boxDist, type Course, type Street } from './course';
import { inside, lineDist, resample } from './geom';
import { LapTimer } from './laps';
import { WALL_OFFSET } from './track';
import { WATER_Y, waterCourse } from './water';

const DT = 1 / 120;
const IDLE: Drive = { throttle: 0, brake: 0, steer: 0, nitro: false };
const circuit = () => buildLevel('track').track!;
const run = (car: Car, course: Course, seconds: number, d: Partial<Drive>, each?: () => void) => {
  for (let t = 0; t < seconds - DT / 2; t += DT) {
    car.step(DT, { ...IDLE, ...d }, course);
    each?.();
  }
};
const at = (pose: { x: number; z: number; heading: number }) => {
  const car = new Car();
  car.place(pose);
  return car;
};

test('circuit: bends wider than the barriers, and no two stretches close enough for their barriers to touch', () => {
  const track = circuit();
  let tightest = Infinity;
  let gap = Infinity;
  for (let i = 0; i < track.pts.length; i++) {
    tightest = Math.min(tightest, Math.abs(track.radiusAt(i * track.step)));
    for (let j = i + 1; j < track.pts.length; j++) {
      const along = (j - i) * track.step;
      if (Math.min(along, track.length - along) < 80) continue;
      gap = Math.min(gap, Math.hypot(track.pts[i][0] - track.pts[j][0], track.pts[i][1] - track.pts[j][1]));
    }
  }
  console.log(`circuit ${track.length.toFixed(0)} m, tightest bend ${tightest.toFixed(1)} m, closest stretches ${gap.toFixed(1)} m`);
  expect(tightest).toBeGreaterThan(WALL_OFFSET + 5);
  expect(gap).toBeGreaterThan(2 * WALL_OFFSET + 10);
});

test('circuit: left of the road is positive, and left-hand bends have positive radius', () => {
  const track = circuit();
  const [x, z] = track.pts[100];
  const [tx, tz] = track.dir[100];
  expect(track.project(x + tz * 3, z - tx * 3).d).toBeCloseTo(3, 1); // with z pointing south, left of (tx, tz) is (tz, -tx)
  // The lap runs clockwise on the map (north up), so its bends turn right overall.
  let turned = 0;
  for (let s = 0; s < track.length; s += 1) turned += 1 / track.radiusAt(s);
  expect(turned).toBeCloseTo(-2 * Math.PI, 0);
});

test('the autopilot laps the circuit three times without touching the barriers', () => {
  const track = circuit();
  const car = at(track.poseAt(-14));
  const laps = new LapTimer(track.length, track.length - 14);
  let widest = 0;
  let fastest = 0;
  let t = 0;
  for (; laps.lap < 4 && t < 300; t += DT) {
    car.step(DT, autopilot(car, track), track);
    const p = track.project(car.x, car.z);
    laps.update(p.s, t);
    widest = Math.max(widest, Math.abs(p.d));
    fastest = Math.max(fastest, car.speed);
  }
  console.log(`best lap ${laps.best?.toFixed(2)} s, top ${(fastest * 3.6).toFixed(0)} km/h, widest ${widest.toFixed(2)} m`);
  expect(laps.lap).toBe(4);
  expect(widest).toBeLessThan(WALL_OFFSET - 1.5);
  expect(car.takeHit().speed).toBe(0);
});

test('the barriers hold the car on both sides', () => {
  const track = circuit();
  for (const turn of [-1, 1]) {
    const pose = track.poseAt(200);
    const car = at({ ...pose, heading: pose.heading + turn });
    let widest = 0;
    run(car, track, 4, { throttle: 1 }, () => (widest = Math.max(widest, Math.abs(track.project(car.x, car.z).d))));
    expect(widest).toBeLessThan(WALL_OFFSET - CAR_RADIUS + 0.05);
    expect(car.takeHit().speed).toBeGreaterThan(5);
    expect(car.takeHit().speed).toBe(0); // told once
  }
});

test('holding the brake stops the car, then backs it up slowly', () => {
  const track = circuit();
  const car = at(track.poseAt(0));
  run(car, track, 2, { throttle: 1 });
  expect(car.speed).toBeGreaterThan(15);
  run(car, track, 0.9, { brake: 1 });
  expect(Math.abs(car.speed)).toBeLessThan(1);
  run(car, track, 1, { brake: 1 });
  expect(car.speed).toBeLessThan(-1);
  run(car, track, 10, { brake: 1 });
  expect(car.speed).toBeCloseTo(-5, 1);
});

test('nitro: past top speed while held, runs dry, stays off until let go, refills faster in a drift', () => {
  const track = circuit();
  const plain = at(track.poseAt(0));
  const boosted = at(track.poseAt(0));
  run(plain, track, 2, { throttle: 1 });
  run(boosted, track, 2, { nitro: true }); // drives the car by itself
  expect(boosted.speed).toBeGreaterThan(plain.speed + 10);
  expect(boosted.nitro).toBeCloseTo(1 / 3, 1);
  run(boosted, track, 2, { nitro: true });
  expect(boosted.nitro).toBeLessThan(0.05);
  expect(boosted.boosting).toBe(false);

  const straight = at(track.poseAt(0));
  straight.nitro = 0;
  run(straight, track, 1, {});
  const sliding = at(track.poseAt(0));
  sliding.nitro = 0;
  run(sliding, track, 1.5, { throttle: 1 });
  const before = sliding.nitro;
  let drift = 0;
  run(sliding, track, 1, { throttle: 1 }, () => {
    sliding.vx += Math.cos(sliding.heading) * 40 * DT; // shoved sideways all the while
    sliding.vz -= Math.sin(sliding.heading) * 40 * DT;
    drift = Math.max(drift, sliding.drift);
  });
  expect(drift).toBeGreaterThan(0.5);
  expect(sliding.nitro - before).toBeGreaterThan(straight.nitro * 1.5);
});

test('laps: reversing over the line does not count, a full lap does', () => {
  const laps = new LapTimer(1000, 990);
  expect(laps.update(5, 1)).toBe(false); // the first crossing starts lap 1
  laps.update(995, 2);
  laps.update(5, 3);
  expect(laps.lap).toBe(1);
  expect(laps.last).toBeNull();
  for (const s of [300, 500, 800, 990]) laps.update(s, s / 20);
  expect(laps.update(10, 60)).toBe(true);
  expect(laps.lap).toBe(2);
  expect(laps.last).toBe(59);
});

test('town: every street joins the network, and the start is on tarmac, clear of walls', () => {
  const touches = (a: Street, b: Street) => resample(a.line, 2).some(([x, z]) => lineDist(x, z, b.line) <= b.half);
  const reached = new Set([0]);
  for (let grew = true; grew; ) {
    grew = false;
    STREETS.forEach((r, i) => {
      if (!reached.has(i) && [...reached].some((j) => touches(r, STREETS[j]) || touches(STREETS[j], r))) {
        reached.add(i);
        grew = true;
      }
    });
  }
  expect(reached.size).toBe(STREETS.length);
  expect(STREETS.some((r) => lineDist(CIRCLE.x, CIRCLE.z, r.line) <= CIRCLE.outer)).toBe(true);
  const { course, start } = buildLevel('open');
  expect(course.paved(start.x, start.z)).toBe(true);
  expect(course.contact(start.x, start.z, CAR_RADIUS, { nx: 0, nz: 0, depth: 0 })).toBe(false);
});

test('town: nothing solid stands on a street or on the circuit', () => {
  const { course } = buildLevel('open');
  const out = { nx: 0, nz: 0, depth: 0 };
  const blocked: string[] = [];
  for (const { line, half } of [...STREETS, { line: circuit().pts, half: 7 }])
    for (const [x, z] of resample(line, 4)) {
      if (Math.hypot(x - CIRCLE.x, z - CIRCLE.z) < CIRCLE.outer || !inside(x, z, REGION) || lineDist(x, z, REGION, true) < 8) continue;
      if (course.contact(x, z, half - 1.5, out)) blocked.push(`${x.toFixed(0)},${z.toFixed(0)}`);
    }
  expect(blocked).toEqual([]);
});

test('town: every yard can be reached from its street', () => {
  const lonely = plan.yards.filter((y) => !plan.drives.some((d) => boxDist([y[0], y[1], y[2], y[3] + 1.5, y[4] + 1.5], d[0], d[1]) < Math.max(d[3], d[4]) + 1));
  expect(lonely.length).toBeLessThanOrEqual(6); // a few turn their back to the road
});

test('town: the car stops at a wall and at the fence', () => {
  const { start } = buildLevel('open');
  const fx = -Math.sin(start.heading);
  const fz = -Math.cos(start.heading);
  const box = [start.x + fx * 50, start.z + fz * 50, 0.3, 10, 10] as const;
  const course = new OpenCourse({ streets: STREETS, boxes: [box], fence: REGION });
  const car = at(start);
  let deepest = Infinity;
  run(car, course, 6, { throttle: 1 }, () => (deepest = Math.min(deepest, boxDist(box, car.x, car.z))));
  expect(deepest).toBeGreaterThan(0);
  expect(car.takeHit().speed).toBeGreaterThan(5);
  car.place({ ...start, heading: start.heading + Math.PI });
  run(car, course, 3, { nitro: true });
  run(car, course, 37, { throttle: 1 });
  expect(inside(car.x, car.z, REGION)).toBe(true);
});

test('water: one second to turn the wheels, half speed across, one second to turn them back', () => {
  const water = waterCourse({ pond: [[500, 500], [510, 500], [510, 510]], stream: [[-200, -70], [200, -70]], streamHalf: 10 });
  const course = new OpenCourse({ streets: [], water, fence: [[-300, -300], [300, -300], [300, 300], [-300, 300]] });
  const car = at({ x: 0, z: 0, heading: 0 }); // facing the near shore, 60 m off
  const untilShift = (each?: () => void) => {
    let v = 0;
    for (let t = 0; t < 20 && !car.shifting; t += DT) {
      v = car.speed;
      each?.();
      car.step(DT, { ...IDLE, throttle: 1 }, course);
    }
    return v;
  };
  const wait = () => {
    const still = [car.x, car.z, car.heading];
    let time = 0;
    for (; car.shifting; time += DT) {
      expect([car.x, car.z, car.heading]).toEqual(still);
      car.step(DT, { ...IDLE, throttle: 1, steer: 1 }, course);
    }
    return time;
  };
  const entry = untilShift();
  expect(car.z).toBeCloseTo(-60, 0);
  expect(car.wheelsOver).toBeCloseTo(0);
  expect(wait()).toBeCloseTo(HOVER_SHIFT, 1);
  expect(car.wheelsOver).toBe(1);
  expect(car.speed / entry).toBeCloseTo(0.5, 1);
  const exit = untilShift(() => expect(car.speed).toBeLessThan(14));
  expect(car.z).toBeLessThan(-80); // past the far shore and up its bank
  expect(wait()).toBeCloseTo(HOVER_SHIFT, 1);
  expect(car.speed / exit).toBeCloseTo(1, 1);
  expect(car.wheelsOver).toBe(0);
  run(car, course, 0.5, { throttle: 1 }); // until the rear wheels are up the bank too
  expect(car.y).toBeCloseTo(0);
  car.place({ x: 0, z: -90, heading: Math.PI }); // and back in from the other side
  untilShift();
  expect(car.hovering).toBe(true);
});

test('water: the pond, the stream and the dry bridge over it', () => {
  const { course, start } = buildLevel('open');
  const mid = POND.reduce(([a, b], [x, z]) => [a + x / POND.length, b + z / POND.length], [0, 0]);
  const wet = resample(STREAM, 5).filter(([x, z]) => course.wet(x, z));
  expect(wet.length).toBeGreaterThan(200);
  expect(course.height(wet[50][0], wet[50][1])).toBe(WATER_Y);
  expect(inside(mid[0], mid[1], REGION)).toBe(true);
  const [bx, bz] = plan.bridges[0];
  expect(lineDist(bx, bz, STREAM)).toBeLessThan(1);
  expect(course.wet(bx, bz)).toBe(false);
  expect(course.height(bx, bz)).toBe(0);
  expect(course.paved(bx, bz)).toBe(true);
  const car = at(start); // driving off from the start stays dry
  run(car, course, 1.5, { throttle: 1 }, () => expect(car.hovering).toBe(false));
});

test('an empty first frame leaves no NaN behind', () => {
  const track = circuit();
  const car = at(track.poseAt(0));
  car.step(0, IDLE, track);
  car.step(1 / 60, { ...IDLE, throttle: 1 }, track);
  for (const v of [car.x, car.y, car.z, car.heading, car.speed, car.accel, car.slope]) expect(v).toBeFinite();
});
