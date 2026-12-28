/** Finds how sharp the picture can be while the game stays smooth: the only way to know what a tablet can do is to
 *  watch it, and it does less once it is warm. Goes down a step when frames come late, tries the next one up when
 *  they have long been on time. Counts pixels drawn to a CSS pixel. */
const STEPS = [0.8, 0.95, 1.1, 1.25, 1.4, 1.6, 1.8, 2];
const START = 1.25;
const LATE = 1 / 50; // seconds a frame: slower than this is too slow
const EASY = 1 / 57; // and quicker than this leaves room to spare
const WINDOW = 0.8; // seconds measured before judging
const PATIENCE = 4; // good windows in a row before trying more
const HITCH = 0.12; // longer frames are something loading, not something drawing
const RETRY = 40; // seconds before a step that was too much is tried again; twice as long each time it fails
const LONGEST = 320;

export class Pace {
  /** Frames a second over the last stretch measured. */
  fps = 0;
  private steps: number[];
  private at: number;
  private clock = 0;
  private sum = 0;
  private count = 0;
  private good = 0;
  private settled = 0; // when the last change of size has had its moment
  private lid = { at: Infinity, until: 0, wait: RETRY }; // the step that was too much, and until when to stay under it
  /** On the way down: from which step, how slow it was before the last one, how many in a row changed nothing. */
  private fall: { from: number; was: number; vain: number } | null = null;
  private hold = { until: 0, next: RETRY }; // pixels are not what is slow: leave them be for a while

  constructor(dense: number) {
    this.steps = [...STEPS.filter((s) => s < dense), dense];
    this.at = this.steps.reduce((best, s, i) => (s <= START ? i : best), 0);
  }

  get scale() {
    return this.steps[this.at];
  }

  /** Takes the true time since the last frame. */
  update(dt: number) {
    this.clock += dt;
    if (dt > HITCH) this.sum = this.count = 0;
    if (dt > HITCH || this.clock < this.settled) return;
    this.sum += dt;
    this.count++;
    if (this.sum < WINDOW) return;
    const mean = this.sum / this.count;
    this.sum = this.count = 0;
    this.fps = 1 / mean;
    if (mean > LATE) return this.late(mean);
    this.fall = null;
    this.good = mean < EASY ? this.good + 1 : 0;
    const next = this.at + 1;
    if (this.good >= PATIENCE && next < this.steps.length && (next < this.lid.at || this.clock > this.lid.until)) this.go(next);
  }

  private late(mean: number) {
    this.good = 0;
    if (this.clock < this.hold.until) return;
    const f = (this.fall ??= { from: this.at, was: Infinity, vain: 0 });
    if (f.was) f.vain = mean > f.was * 0.94 ? f.vain + 1 : 0;
    f.was = 0; // judged
    const lowest = this.at === 0;
    if (f.vain >= 2 || (f.vain && lowest)) {
      // Battery saving holds the screen at 30, say: a blurred picture would be for nothing.
      this.hold = { until: this.clock + this.hold.next, next: this.hold.next * 2 };
      this.fall = null;
      this.go(f.from);
    } else if (!lowest) {
      const wait = this.at === this.lid.at ? Math.min(LONGEST, this.lid.wait * 2) : RETRY;
      this.lid = { at: this.at, until: this.clock + wait, wait };
      f.was = mean;
      this.go(this.at - 1);
    }
  }

  private go(to: number) {
    this.at = to;
    this.good = 0;
    this.settled = this.clock + 0.25;
  }
}
