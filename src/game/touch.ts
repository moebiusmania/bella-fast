import { clamp } from '../sim/geom';
import type { Press } from './input';

const TAP = 300; // ms a finger may stay for a tap
const TWICE = 350; // ms between the two of a double tap
const STILL = 12; // px it may wander meanwhile
const TURN = 3.2; // radians the camera turns for a finger dragged right across the screen

/** What the stick asks for; x to the right and y up, 1 at the rim. Everything is reached well before the rim, so that
 *  a thumb in a corner of it steers and accelerates fully. */
export function stickDrive(x: number, y: number) {
  const share = (v: number, from: number, to: number) => clamp((v - from) / (to - from), 0, 1);
  return { steer: Math.sign(x) * share(Math.abs(x), 0.1, 0.8) ** 1.4, throttle: share(y, 0.1, 0.5), brake: share(-y, 0.25, 0.7) };
}

interface Finger {
  down?(e: PointerEvent): void;
  move?(e: PointerEvent): void;
  up?(e: PointerEvent, tapped: boolean): void;
}

/** Follows one finger from where it lands on an element until it is lifted, wherever it goes. */
function finger(el: HTMLElement, on: Finger) {
  let id: number | null = null;
  let from = { x: 0, y: 0, t: 0, far: false };
  el.addEventListener('pointerdown', (e) => {
    if (id !== null || e.pointerType === 'mouse' || (e.target as Element).closest('[data-finger]') !== el) return;
    id = e.pointerId;
    from = { x: e.clientX, y: e.clientY, t: e.timeStamp, far: false };
    el.setPointerCapture(id);
    on.down?.(e);
  });
  el.addEventListener('pointermove', (e) => {
    if (e.pointerId !== id) return;
    from.far ||= Math.hypot(e.clientX - from.x, e.clientY - from.y) > STILL;
    if (from.far) on.move?.(e);
  });
  const end = (e: PointerEvent) => {
    if (e.pointerId !== id) return;
    id = null;
    on.up?.(e, e.type === 'pointerup' && !from.far && e.timeStamp - from.t < TAP);
  };
  el.addEventListener('pointerup', end);
  el.addEventListener('pointercancel', end);
}

/** Driving with fingers. The stick is the only thing added to the screen: holding the dial is nitro, the map pauses,
 *  the car itself honks, two taps on the road change the view and a finger dragged over it looks around. */
export class Touch {
  steer = 0;
  throttle = 0;
  brake = 0;
  nitro = false;
  private drag = { x: 0, y: 0 };

  constructor(press: (p: Press) => void) {
    const $ = (id: string) => document.getElementById(id)!;
    const zone = $('stick');
    const ring = zone.querySelector('i')!;
    const knob = zone.querySelector('b')!;
    let mid = { x: 0, y: 0, r: 1 };
    const follow = (e: PointerEvent) => {
      const [x, y] = [(e.clientX - mid.x) / mid.r, (e.clientY - mid.y) / mid.r];
      Object.assign(this, stickDrive(x, -y));
      const k = mid.r / Math.max(1, Math.hypot(x, y));
      knob.style.transform = `translate(${x * k}px, ${y * k}px)`;
    };
    finger(zone, {
      down: (e) => {
        const box = ring.getBoundingClientRect();
        mid = { x: box.left + box.width / 2, y: box.top + box.height / 2, r: box.width / 2 };
        const [dx, dy] = [e.clientX - mid.x, e.clientY - mid.y];
        if (Math.hypot(dx, dy) > mid.r) {
          // The thumb came down beside it: it comes to the thumb.
          ring.style.transform = `translate(${dx}px, ${dy}px)`;
          mid.x = e.clientX;
          mid.y = e.clientY;
        }
        zone.classList.add('held');
        follow(e);
      },
      move: follow,
      up: () => {
        Object.assign(this, { steer: 0, throttle: 0, brake: 0 });
        zone.classList.remove('held');
        ring.style.transform = knob.style.transform = '';
      },
    });

    const dial = $('dial');
    const boost = (on: boolean) => {
      this.nitro = on;
      dial.classList.toggle('held', on);
    };
    finger(dial, { down: () => boost(true), up: () => boost(false) });
    finger($('map'), { up: (_, tapped) => tapped && press('pause') });

    const road = document.querySelector<HTMLElement>('.hud')!;
    let was = { x: 0, y: 0 };
    let last = { x: 0, y: 0, t: -1e9 };
    finger(road, {
      down: (e) => (was = { x: e.clientX, y: e.clientY }),
      move: (e) => {
        this.drag.x += ((e.clientX - was.x) / innerWidth) * TURN;
        this.drag.y += ((e.clientY - was.y) / innerWidth) * TURN;
        was = { x: e.clientX, y: e.clientY };
      },
      up: (e, tapped) => {
        if (!tapped) return;
        const [x, y] = [e.clientX, e.clientY];
        // The car, or the wheel from inside, is always low in the middle.
        if (Math.abs(x / innerWidth - 0.5) < 0.14 && y / innerHeight > 0.5) return press('horn');
        const again = e.timeStamp - last.t < TWICE && Math.hypot(x - last.x, y - last.y) < 60;
        last = { x, y, t: again ? -1e9 : e.timeStamp };
        if (again) press('view');
      },
    });
  }

  /** How far the finger on the road has gone since last asked, in radians. */
  dragged() {
    const d = this.drag;
    this.drag = { x: 0, y: 0 };
    return d;
  }
}
