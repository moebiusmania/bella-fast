/** Counts laps from the distance along the circuit. A lap counts only if the car went all the way round. */
export class LapTimer {
  /** 0 until the car first crosses the line. */
  lap = 0;
  last: number | null = null;
  best: number | null = null;
  private since = 0;
  private halfway = false;

  constructor(
    private length: number,
    private s: number,
  ) {}

  /** Returns true on the step that completes a lap. */
  update(s: number, now: number): boolean {
    const from = this.s / this.length;
    const to = s / this.length;
    this.s = s;
    if (to > 0.45 && to < 0.55) this.halfway = true;
    const forwards = from > 0.75 && to < 0.25;
    const backwards = from < 0.25 && to > 0.75;
    if (!forwards && !backwards) return false;
    const done = forwards && this.halfway;
    this.halfway = false;
    if (done) {
      this.last = now - this.since;
      this.best = Math.min(this.best ?? Infinity, this.last);
    }
    if (done || (forwards && this.lap === 0)) {
      this.lap++;
      this.since = now;
    }
    return done;
  }

  current(now: number): number | null {
    return this.lap === 0 ? null : now - this.since;
  }
}
