import { buildLevel, type Mode } from '../maps/zona';
import type { Device } from '../game/input';
import type { MoodName } from '../render/moods';
import type { Lacquer } from '../render/carmodel';
import { Minimap } from './minimap';

export type Screen = 'loading' | 'title' | 'garage' | 'track' | 'drive' | 'pause';
export type Action = 'next' | 'back' | 'resume' | 'rescue' | 'restart' | 'mute' | 'tilt' | 'menu' | 'install';
export type Way = 'up' | 'down' | 'left' | 'right';

/** On offer. One car and one place for now. */
const CAR = {
  name: 'HOBBY-T',
  about: '100 km/h su strada, 150 con il nitro. In acqua galleggia.',
  // The paints this car comes in, its own; the first is how it leaves the works.
  paints: [
    { id: 'silver', name: 'Grigio metallizzato', color: '#c3cad3', metal: 0.5, rough: 0.28 },
    { id: 'pearl', name: 'Bianco metallizzato', color: '#f6f8fa', metal: 0.35, rough: 0.22 },
  ] satisfies (Lacquer & { id: string; name: string })[],
};
const TRACK = 'Zona industriale';
const MODES: { mode: Mode; name: string; about: string }[] = [
  { mode: 'open', name: 'Area di pratica', about: 'Giri dove vuoi, senza tempo.' },
  { mode: 'track', name: 'Giro a tempo', about: 'Il circuito tra i capannoni, 2,4 km.' },
];
const LIGHTS: { light: MoodName; name: string }[] = [
  { light: 'day', name: 'Giorno' },
  { light: 'night', name: 'Notte' },
  { light: 'fog', name: 'Nebbia' },
];
const NOTES = ['Si scalda il motore', 'Si gonfiano le gomme', 'Si dà una lucidata', 'Si alza la sbarra'];
const PAINTINGS = [1444986486, 2540206707, 3870801744].map((n) => `${import.meta.env.BASE_URL}loading/zona_industriale_${n}.webp`);

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const photo = (light: MoodName) => `${import.meta.env.BASE_URL}postcards/${LIGHTS.some((l) => l.light === light) ? light : 'day'}.webp`;

/** The screens over the game: which one shows, what is chosen on it, and moving about it with keys or a gamepad. */
export class Menu {
  screen: Screen = 'loading';
  mode: Mode;
  light: MoodName;
  paint = CAR.paints[0];
  private root = $('ui');

  constructor(
    choice: { mode: Mode; light: MoodName },
    private act: (a: Action) => void,
  ) {
    this.mode = choice.mode;
    this.light = choice.light;
    $('car-name').textContent = CAR.name;
    $('car-about').textContent = CAR.about;
    $('track-name').textContent = TRACK;
    for (const p of CAR.paints) this.option('paints', p.id, `<i style="background:${p.color}"></i>${p.name}`, () => (this.paint = p));
    for (const { mode, name, about } of MODES) this.option('modes', mode, `${name}<small>${about}</small>`, () => (this.mode = mode));
    for (const { light, name } of LIGHTS) this.option('lights', light, `<img src="${photo(light)}" alt="">${name}`, () => (this.light = light));
    for (const b of this.root.querySelectorAll<HTMLElement>('[data-do]')) b.addEventListener('click', () => this.act(b.dataset.do as Action));
    this.newPainting();
    this.reflect();
  }

  private option(group: string, value: string, html: string, choose: () => void) {
    const b = document.createElement('button');
    b.className = 'option';
    b.setAttribute('role', 'radio');
    b.dataset.value = value;
    b.innerHTML = html;
    const pick = () => {
      choose();
      this.reflect();
    };
    b.addEventListener('focus', pick);
    b.addEventListener('click', () => {
      pick();
      this.first()?.focus({ focusVisible: true } as FocusOptions); // chosen: on to the way out
    });
    const set = $(group);
    set.setAttribute('role', 'radiogroup');
    set.append(b);
  }

  private reflect() {
    for (const b of this.root.querySelectorAll<HTMLElement>('.option')) b.setAttribute('aria-checked', String([this.mode, this.light, this.paint.id].includes(b.dataset.value!)));
    const img = $<HTMLImageElement>('card-photo');
    if (!img.src.endsWith(photo(this.light))) img.src = photo(this.light);
    Minimap.stamp($<HTMLCanvasElement>('stamp-map'), buildLevel(this.mode));
  }

  private first() {
    return this.root.querySelector<HTMLElement>(`section.${this.screen} [data-first]`);
  }

  show(screen: Screen) {
    this.screen = this.root.dataset.screen = screen;
    (document.activeElement as HTMLElement | null)?.blur();
    if (screen === 'track') this.reflect();
    // Visible only after the style is applied; hidden things take no focus.
    requestAnimationFrame(() => this.first()?.focus({ preventScroll: true, focusVisible: true } as FocusOptions));
  }

  device(d: Device) {
    if (this.root.dataset.device !== d) this.root.dataset.device = d;
  }

  muted(on: boolean) {
    $('mute').textContent = on ? 'Audio spento' : 'Audio acceso';
  }

  tilting(on: boolean) {
    $('tilt').textContent = on ? 'Sterzo inclinabile acceso' : 'Sterzo inclinabile spento';
  }

  /** Whether there is a gyroscope we may ask. */
  tiltable(on: boolean) {
    $('tilt').hidden = $('tilt-key').hidden = !on;
  }

  installable(on: boolean) {
    $('install').hidden = !on;
  }

  /** A word on the title screen; none takes it away. */
  news(text = '') {
    $('news').textContent = text;
    $('news').hidden = !text;
  }

  private newPainting() {
    $<HTMLImageElement>('loading-art').src = PAINTINGS[Math.floor(Math.random() * PAINTINGS.length)];
  }

  load() {
    this.newPainting();
    this.progress(0);
    this.show('loading');
  }

  progress(share: number) {
    $('loading-bar').style.width = `${Math.round(share * 100)}%`;
    $('loading-bar').parentElement!.setAttribute('aria-valuenow', String(Math.round(share * 100)));
    $('loading-note').textContent = NOTES[Math.min(NOTES.length - 1, Math.floor(share * NOTES.length))];
  }

  /** Presses the thing in focus. */
  confirm() {
    const el = document.activeElement as HTMLElement | null;
    (el && this.root.contains(el) ? el : this.first())?.click();
  }

  /** To the nearest button that way. Returns whether there was one. */
  move(way: Way): boolean {
    const all = [...this.root.querySelectorAll<HTMLElement>(`section.${this.screen} button`)].filter((b) => b.offsetParent);
    const now = document.activeElement as HTMLElement;
    if (!all.includes(now)) {
      this.first()?.focus();
      return true;
    }
    const mid = (e: HTMLElement) => {
      const r = e.getBoundingClientRect();
      return [r.left + r.width / 2, r.top + r.height / 2];
    };
    const [x, y] = mid(now);
    const [dx, dy] = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] }[way];
    let best: HTMLElement | null = null;
    let least = Infinity;
    for (const e of all) {
      const [ex, ey] = mid(e);
      const along = (ex - x) * dx + (ey - y) * dy;
      const across = Math.abs((ex - x) * dy) + Math.abs((ey - y) * dx);
      if (along < 8 || across > along * 3 + 60) continue;
      if (along + across * 2 < least) [best, least] = [e, along + across * 2];
    }
    best?.focus({ focusVisible: true } as FocusOptions);
    return !!best;
  }
}
