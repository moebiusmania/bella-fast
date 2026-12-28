import { clamp } from '../sim/geom';

const RAD = Math.PI / 180;
const SLACK = 2.5 * RAD; // hands are never quite still
const FULL = 24 * RAD; // leaning this far gives all the help there is: less than makes a tablet turn its picture
const HELP = 0.65; // of full lock: the rest is the stick's
const CROOKED = 20 * RAD; // how far from level "straight ahead" may be
const KEPT = 'bella-fast.tilt';

/** How far the screen leans to the right, like a steering wheel, in radians: the same held upright or lying flat.
 *  `angle` is how far the picture is turned on the device. */
export function lean(beta: number, gamma: number, angle: number): number {
  const [b, g, a] = [beta * RAD, gamma * RAD, angle * RAD];
  // Which way is up, along the device's own short and long sides.
  const x = -Math.cos(b) * Math.sin(g);
  const y = Math.sin(b);
  return Math.asin(clamp(y * Math.sin(a) - x * Math.cos(a), -1, 1));
}

/** What leaning adds to the stick, -1..1. */
export function assist(by: number): number {
  return Math.sign(by) * HELP * clamp((Math.abs(by) - SLACK) / (FULL - SLACK), 0, 1);
}

type Asks = { requestPermission?: () => Promise<PermissionState> };

/** The gyroscope lends the stick a hand. Straight ahead is however the tablet is held on setting off. */
export class Tilt {
  /** Browsers tell it only to pages that came over https. */
  readonly there = isSecureContext && 'DeviceOrientationEvent' in window;
  on = localStorage.getItem(KEPT) !== '0';
  private rest: number | null = null;
  private by = 0;
  private listening = false;

  get steer() {
    return this.on ? assist(this.by) : 0;
  }

  /** iPads want to be asked, and only while a tap is being dealt with. */
  async ask() {
    if (!this.there || !this.on || this.listening) return;
    this.listening = true;
    const { requestPermission } = DeviceOrientationEvent as unknown as Asks;
    if (requestPermission && (await requestPermission.call(DeviceOrientationEvent).catch(() => 'denied')) !== 'granted') {
      this.listening = false;
      return;
    }
    window.addEventListener('deviceorientation', (e) => {
      if (e.beta === null || e.gamma === null) return; // a computer, with nothing to feel
      const now = lean(e.beta, e.gamma, screen.orientation?.angle ?? window.orientation ?? 0);
      this.rest ??= clamp(now, -CROOKED, CROOKED);
      this.by = now - this.rest;
    });
    window.addEventListener('orientationchange', () => this.level());
  }

  /** The way it is held now is straight ahead. */
  level() {
    this.rest = null;
    this.by = 0;
  }

  toggle() {
    this.on = !this.on;
    localStorage.setItem(KEPT, this.on ? '1' : '0');
    this.level();
    void this.ask();
  }
}
