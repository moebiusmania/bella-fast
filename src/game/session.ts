import type { Level } from '../maps/zona';
import { STREETS } from '../maps/zona';
import { Car, type Drive } from '../sim/car';
import { headingAlong } from '../sim/geom';
import { LapTimer } from '../sim/laps';

const STEP = 1 / 120; // the longest step the simulation takes, in seconds
const WAIT = 3; // the lights before a timed run
const HELD: Drive = { throttle: 0, brake: 0, steer: 0, nitro: false };
const RECORD = 'bella-fast.zona-industriale.best';

/** What happened during a frame, for the sound, the effects and the words on screen. */
export interface Events {
  count?: number; // 3, 2, 1, 0 = go
  lap?: { time: number; best: boolean };
}

/** One drive: the car, its course, the start and the laps. */
export class Session {
  readonly car = new Car();
  readonly laps: LapTimer | null;
  /** Fastest lap so far, earlier drives included. */
  best: number | null = null;
  now = 0;
  private wait: number;

  constructor(readonly level: Level) {
    this.car.place(level.start);
    const { track } = level;
    this.laps = track ? new LapTimer(track.length, track.project(this.car.x, this.car.z).s) : null;
    this.wait = track ? WAIT + 0.6 : 0;
    const kept = Number(localStorage.getItem(RECORD));
    if (track && kept > 0) this.best = kept;
  }

  get waiting() {
    return this.wait > 0;
  }

  update(dt: number, drive: Drive): Events {
    const out: Events = {};
    if (this.wait > 0) {
      const before = Math.ceil(this.wait);
      this.wait -= dt;
      const after = Math.max(0, Math.ceil(this.wait));
      if (after < before && after <= WAIT) out.count = after;
      if (this.wait > 0) drive = { ...HELD, steer: drive.steer };
    }
    const n = Math.max(1, Math.ceil(dt / STEP - 1e-9));
    for (let i = 0; i < n; i++) {
      this.now += dt / n;
      this.car.step(dt / n, drive, this.level.course);
      if (!this.laps) continue;
      const done = this.laps.update(this.level.track!.project(this.car.x, this.car.z).s, this.now);
      if (!done) continue;
      const time = this.laps.last!;
      const best = this.best === null || time < this.best;
      if (best) {
        this.best = time;
        localStorage.setItem(RECORD, String(time));
      }
      out.lap = { time, best };
    }
    return out;
  }

  /** Back on the nearest road, facing along it. */
  rescue() {
    const { car, level } = this;
    if (level.track) return car.place(level.track.poseAt(level.track.project(car.x, car.z).s));
    let least = Infinity;
    let to = level.start;
    for (const { line } of STREETS)
      for (let i = 1; i + 1 < line.length; i++) {
        const [x, z] = line[i];
        const d = Math.hypot(x - car.x, z - car.z);
        if (d >= least) continue;
        least = d;
        const [ax, az] = line[i - 1];
        const [bx, bz] = line[i + 1];
        const heading = headingAlong(bx - ax, bz - az);
        const against = Math.cos(heading - car.heading) < 0;
        to = { x, z, heading: against ? heading + Math.PI : heading };
      }
    car.place(to);
  }
}
