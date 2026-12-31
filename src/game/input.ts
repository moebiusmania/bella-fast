import type { Drive } from '../sim/car';
import { clamp } from '../sim/geom';
import type { Tilt } from './tilt';
import { Touch } from './touch';

export interface Controls extends Drive {
  /** Right stick, -1..1: turns the camera round the car. */
  lookX: number;
  lookY: number;
  /** The same with a finger: radians since the last frame. */
  dragX: number;
  dragY: number;
}
export type Device = 'keyboard' | 'gamepad' | 'touch';
/** Things that happen once per press. */
export type Press = 'view' | 'recenter' | 'pause' | 'confirm' | 'back' | 'up' | 'down' | 'left' | 'right' | 'horn' | 'reset';

const DEADZONE = 0.15;
const stick = (v = 0) => (Math.abs(v) > DEADZONE ? Math.sign(v) * ((Math.abs(v) - DEADZONE) / (1 - DEADZONE)) : 0);

const KEYS: Record<string, Press> = { Tab: 'view', Escape: 'pause', Enter: 'confirm', NumpadEnter: 'confirm', Space: 'confirm', Backspace: 'back', ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', KeyW: 'up', KeyS: 'down', KeyA: 'left', KeyD: 'right', KeyH: 'horn', KeyR: 'reset' };
// Standard gamepad: 0 A, 1 B, 3 Y, 6 LT, 7 RT, 9 start, 10 left stick, 11 right stick, 12-15 cross.
const BUTTONS: Record<number, Press[]> = { 0: ['confirm'], 1: ['back'], 2: ['horn'], 3: ['view'], 8: ['reset'], 9: ['pause'], 11: ['recenter'], 12: ['up'], 13: ['down'], 14: ['left'], 15: ['right'] };

/** Keyboard, the first gamepad and fingers, merged. */
export class Input {
  private keys = new Set<string>();
  private queue: Press[] = [];
  private held = new Set<number>();
  private pushed = { x: 0, y: 0 };

  private touch = new Touch((p) => this.queue.push(p));

  constructor(public device: Device, private tilt: Tilt) {
    window.addEventListener('pointerdown', (e) => {
      if (e.pointerType !== 'mouse') this.device = 'touch';
    });
    window.addEventListener('keydown', (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      this.device = 'keyboard';
      this.keys.add(e.code);
      if (['Tab', 'Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Backspace', 'Enter', 'NumpadEnter', 'Escape'].includes(e.code)) e.preventDefault(); // the game presses its own buttons, and closes its own lists
      if (!e.repeat && KEYS[e.code]) this.queue.push(KEYS[e.code]);
    });
    window.addEventListener('keyup', (e) => {
      this.keys.delete(e.code);
      if (e.code === 'Space') e.preventDefault(); // Firefox clicks on the way up
    });
    window.addEventListener('blur', () => this.keys.clear());
  }

  private get pad(): Gamepad | null {
    return navigator.getGamepads?.().find((p) => p?.connected) ?? null;
  }

  /** The presses since last asked. Call every frame, or a button held through a menu counts when it closes. */
  presses(): Press[] {
    const pad = this.pad;
    if (pad) {
      pad.buttons.forEach((b, i) => {
        if (b.pressed && !this.held.has(i)) {
          this.device = 'gamepad';
          this.held.add(i);
          this.queue.push(...(BUTTONS[i] ?? []));
        } else if (!b.pressed) this.held.delete(i);
      });
      // The left stick works as a cross in menus.
      const x = Math.round(stick(pad.axes[0]) * 0.8);
      const y = Math.round(stick(pad.axes[1]) * 0.8);
      if (x !== this.pushed.x && x) this.queue.push(x > 0 ? 'right' : 'left');
      if (y !== this.pushed.y && y) this.queue.push(y > 0 ? 'down' : 'up');
      this.pushed = { x, y };
      if (pad.axes.some((v) => Math.abs(v) > 0.4)) this.device = 'gamepad';
    }
    const q = this.queue;
    this.queue = [];
    return q;
  }

  read(): Controls {
    const on = (...codes: string[]) => (codes.some((c) => this.keys.has(c)) ? 1 : 0);
    const pad = this.pad;
    const steer = on('KeyD', 'ArrowRight') - on('KeyA', 'ArrowLeft');
    const { touch } = this;
    const drag = touch.dragged();
    return {
      throttle: Math.max(on('KeyW', 'ArrowUp'), pad?.buttons[7]?.value ?? 0, touch.throttle),
      brake: Math.max(on('KeyS', 'ArrowDown', 'KeyO', 'Space'), pad?.buttons[6]?.value ?? 0, touch.brake),
      steer: steer || stick(pad?.axes[0]) || clamp(touch.steer + (this.device === 'touch' ? this.tilt.steer : 0), -1, 1),
      nitro: on('KeyP', 'ShiftLeft', 'ShiftRight') === 1 || (pad?.buttons[0]?.pressed ?? false) || touch.nitro,
      lookX: stick(pad?.axes[2]),
      lookY: stick(pad?.axes[3]),
      dragX: drag.x,
      dragY: drag.y,
    };
  }

  /** Shakes the gamepad, where it can. */
  rumble(strong: number, weak: number, ms: number) {
    if (this.device !== 'gamepad') return;
    void this.pad?.vibrationActuator?.playEffect('dual-rumble', { duration: ms, strongMagnitude: Math.min(1, strong), weakMagnitude: Math.min(1, weak) }).catch(() => {});
  }
}
