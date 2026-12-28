import type { LapTimer } from '../sim/laps';
import type { Car } from '../sim/car';
import { SHOWN_KMH } from '../sim/car';
import { Minimap } from './minimap';

const $ = <T extends Element = HTMLElement>(id: string) => document.getElementById(id) as unknown as T;

export function clock(t: number | null): string {
  if (t === null) return '-:--.--';
  const cs = Math.floor(t * 100 + 1e-6);
  return `${Math.floor(cs / 6000)}:${String(Math.floor(cs / 100) % 60).padStart(2, '0')}.${String(cs % 100).padStart(2, '0')}`;
}

// The dial: 0 at lower left, 160 at lower right.
const TOP = 160;
const FROM = -130;
const SPAN = 260;
const at = (deg: number, r: number) => {
  const a = ((deg - 90) * Math.PI) / 180;
  return [120 + r * Math.cos(a), 120 + r * Math.sin(a)].map((v) => v.toFixed(2));
};
const arc = (r: number, a: number, b: number) => `M${at(a, r)}A${r} ${r} 0 ${b - a > 180 ? 1 : 0} 1 ${at(b, r)}`;

function dial(): string {
  const ticks = Array.from({ length: 33 }, (_, i) => {
    const a = FROM + (SPAN * i) / 32;
    const long = i % 4 === 0;
    return `<path d="M${at(a, 92)}L${at(a, long ? 78 : 85)}" stroke="${i >= 21 ? '#ff6a55' : '#fbfaf4'}" stroke-width="${long ? 4.5 : 2.5}"/>${long ? `<text x="${at(a, 64)[0]}" y="${Number(at(a, 64)[1]) + 6}" font-size="17" fill="#fbfaf4">${i * 5}</text>` : ''}`;
  });
  return `<svg viewBox="0 0 240 240">
    <circle cx="120" cy="120" r="116" fill="#fbfaf4"/><circle cx="120" cy="120" r="111" fill="#1b2140"/>
    <path d="${arc(102, FROM, FROM + SPAN)}" fill="none" stroke="#3a4270" stroke-width="11" stroke-linecap="round"/>
    <path class="tank" d="${arc(102, FROM, FROM + SPAN)}" fill="none" stroke="#39a9e6" stroke-width="11" stroke-linecap="round" pathLength="100" stroke-dasharray="0 200"/>
    ${ticks.join('')}
    <g class="needle"><path d="M116 128L118.6 38L121.4 38L124 128Z" fill="#e2382a" stroke="#fbfaf4" stroke-width="1"/></g>
    <circle cx="120" cy="120" r="13" fill="#e2382a" stroke="#fbfaf4" stroke-width="3"/>
    <text class="kmh" x="120" y="192">0</text><text x="120" y="211" font-size="17" fill="#fbfaf4">km/h</text>
  </svg>`;
}

/** What the driver reads: speed and nitro, times, map. */
export class Hud {
  readonly map = new Minimap($<HTMLCanvasElement>('map'));
  private dial = $('dial');
  private needle: SVGGElement;
  private tank: SVGPathElement;
  private kmh: SVGTextElement;
  private shown = new Map<Element, string>();
  private pointer = 0;
  private sweep = 0;

  constructor() {
    this.dial.innerHTML = dial();
    this.needle = this.dial.querySelector('.needle')!;
    this.tank = this.dial.querySelector('.tank')!;
    this.kmh = this.dial.querySelector('.kmh')!;
  }

  private write(el: Element, text: string) {
    if (this.shown.get(el) === text) return;
    this.shown.set(el, text);
    el.textContent = text;
  }

  start(laps: boolean) {
    $('laps').hidden = !laps;
    $('keys').classList.remove('seen');
    this.sweep = 1; // the needle swings round once, as on switching on
  }

  hideKeys() {
    $('keys').classList.add('seen');
  }

  /** Big words over the road. */
  shout(text: string, seconds = 1, small = false) {
    const el = $('shout');
    el.textContent = text;
    el.style.setProperty('--stay', `${seconds}s`);
    el.classList.remove('on');
    void el.offsetWidth; // starts the animation over
    el.classList.toggle('small', small);
    el.classList.add('on');
  }

  update(car: Car, laps: LapTimer | null, best: number | null, now: number, dt: number) {
    const kmh = Math.abs(car.speed) * SHOWN_KMH;
    this.write(this.kmh, String(Math.round(kmh)));
    this.sweep = Math.max(0, this.sweep - dt / 1.1);
    const to = Math.max(kmh, this.sweep > 0 ? TOP * Math.sin(this.sweep * Math.PI) : 0);
    this.pointer += (Math.min(TOP + 3, to) - this.pointer) * Math.min(1, dt * 14);
    this.needle.setAttribute('transform', `rotate(${(FROM + (SPAN * this.pointer) / TOP).toFixed(1)} 120 120)`);
    this.tank.setAttribute('stroke-dasharray', `${(car.nitro * 100).toFixed(1)} 200`);
    this.tank.style.opacity = car.nitro < 0.01 ? '0' : '1';
    this.dial.classList.toggle('full', car.nitro >= 1);
    this.dial.classList.toggle('boost', car.boosting);
    this.map.update(car.x, car.z, car.heading, car.speed);
    if (!laps) return;
    this.write($('lap'), laps.lap ? String(laps.lap) : 'Via!');
    this.write($('time'), clock(laps.current(now)));
    this.write($('last'), clock(laps.last));
    this.write($('best'), clock(best));
  }
}
