import { buildLevel, type Mode } from '../maps/zona';
import type { Station } from '../game/audio';
import type { Device } from '../game/input';
import type { MoodName } from '../render/moods';
import type { CarName, Lacquer } from '../render/carmodel';
import { Minimap } from './minimap';

export type Screen = 'loading' | 'title' | 'garage' | 'track' | 'drive' | 'pause';
export type Action = 'next' | 'back' | 'resume' | 'rescue' | 'restart' | 'mute' | 'tilt' | 'menu' | 'install' | 'full' | 'music';
export type Way = 'up' | 'down' | 'left' | 'right';

type Paint = Lacquer & { id: string; name: string };

/** On offer. Each car has its own paints; the first is how it leaves the works. */
const CARS: { car: CarName; name: string; from: string; about: string; paints: Paint[] }[] = [
  {
    car: 'hobby',
    name: 'HOBBY-T',
    from: 'PV',
    about: 'Magari si spegne in salita a freddo, ma ti porta dove devi andare.',
    paints: [
      { id: 'silver', name: 'Grigio', color: '#c3cad3', metal: 0.5, rough: 0.28 },
      { id: 'pearl', name: 'Bianco', color: '#f6f8fa', metal: 0.35, rough: 0.22 },
    ],
  },
  {
    car: 'protector',
    name: 'PROTECTOR',
    from: 'PV',
    about: 'Con 9 posti, nessuno resta a casa!',
    paints: [{ id: 'green', name: 'Verde inglese', color: '#1f4a3a', metal: 0.25, rough: 0.26 }],
  },
  {
    car: 'ufo',
    name: 'UFO',
    from: 'SPAZIO',
    about: 'Usata dai migliori omini verdi quando devono venire sulla Terra a rapire qualcuno.',
    paints: [
      { id: 'chrome', name: 'Cromo', color: '#d9dfe6', metal: 0.85, rough: 0.16 },
      { id: 'mars', name: 'Rosso Marte', color: '#e2604a', metal: 0.4, rough: 0.24 },
      { id: 'venus', name: 'Verde Venere', color: '#8fd9b6', metal: 0.4, rough: 0.24 },
    ],
  },
];
const TRACK = 'Zona industriale';
const MODES: { mode: Mode; name: string; about: string }[] = [
  { mode: 'open', name: 'Area di pratica', about: 'Giri dove vuoi, senza tempo.' },
  { mode: 'track', name: 'Giro a tempo', about: 'Il circuito tra i capannoni, 2,4\u00a0km.' },
];
const LIGHTS: { light: MoodName; name: string }[] = [
  { light: 'day', name: 'Giorno' },
  { light: 'night', name: 'Notte' },
  { light: 'fog', name: 'Nebbia' },
];
const RADIO: { station: Station; name: string }[] = [
  { station: 'crossover', name: 'Crossover' },
  { station: 'dance', name: 'Truzzo' },
  { station: 'punk', name: 'Punk' },
  { station: 'pop', name: 'Pop' },
];
/** Jokes that change the drive. Any number of them can be on. */
type Modifier = 'duel' | 'sparks';
const MODIFIERS: { modifier: Modifier; name: string; about: string }[] = [
  { modifier: 'duel', name: 'Truzzo o Punk?', about: 'Alterna i due ogni 30 secondi. Non esistono alternative.' },
  { modifier: 'sparks', name: 'the clever-son', about: 'Facciamo scintille!' },
];
const NOTES = ['Si scalda il motore', 'Si gonfiano le gomme', 'Si dà una lucidata', 'Si fa il pieno'];
const PAINTINGS = [1444986486, 2540206707, 3870801744].map((n) => `${import.meta.env.BASE_URL}loading/zona_industriale_${n}.webp`);

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const photo = (light: MoodName) => `${import.meta.env.BASE_URL}postcards/${LIGHTS.some((l) => l.light === light) ? light : 'day'}.webp`;

/** The screens over the game: which one shows, what is chosen on it, and moving about it with keys or a gamepad. */
export class Menu {
  screen: Screen = 'loading';
  mode: Mode;
  light: MoodName;
  car: CarName;
  private radio: Station = RADIO[0].station;
  private modifiers = new Set<Modifier>();
  /** The paint last chosen for each car. */
  private painted = Object.fromEntries(CARS.map((c) => [c.car, c.paints[0]])) as Record<CarName, Paint>;
  private root = $('ui');
  private volume = $<HTMLInputElement>('music');
  private loud = 70; // %: what the music goes back to when it is turned on again; at first, as in audio.ts

  constructor(
    choice: { car: CarName; mode: Mode; light: MoodName },
    private act: (a: Action) => void,
  ) {
    this.car = choice.car;
    this.mode = choice.mode;
    this.light = choice.light;
    $('track-name').textContent = TRACK;
    for (const { car, name } of CARS) this.option('cars', car, name, () => this.present(car));
    this.present(this.car);
    for (const { mode, name, about } of MODES) this.option('modes', mode, `${name}<small>${about}</small>`, () => (this.mode = mode));
    for (const { light, name } of LIGHTS) this.option('lights', light, `<img src="${photo(light)}" alt="">${name}`, () => (this.light = light));
    for (const { station, name } of RADIO) this.option('stations', station, name, () => (this.radio = station));
    for (const { modifier, name, about } of MODIFIERS) this.option('jokes', modifier, `${name}<small>${about}</small>`, () => this.modifiers.delete(modifier) || this.modifiers.add(modifier), true);
    for (const b of this.root.querySelectorAll<HTMLElement>('[data-open]')) b.addEventListener('click', () => {
      $<HTMLDialogElement>(b.dataset.open!).showModal();
      this.first()?.focus({ focusVisible: true } as FocusOptions);
    });
    for (const b of this.root.querySelectorAll('[data-close]')) b.addEventListener('click', () => this.close());
    for (const d of this.root.querySelectorAll('dialog')) d.addEventListener('click', (e) => e.target === d && this.close()); // beside the list
    for (const b of this.root.querySelectorAll<HTMLElement>('[data-do]')) b.addEventListener('click', () => this.act(b.dataset.do as Action));
    this.volume.addEventListener('input', () => {
      this.gauge();
      this.act('music');
    });
    this.newPainting();
    this.reflect();
  }

  get paint(): Paint {
    return this.painted[this.car];
  }

  /** What the radio plays on the drive; several tunes take turns. */
  get playing(): Station[] {
    return this.modifiers.has('duel') ? ['dance', 'punk'] : [this.radio];
  }

  /** Whether nitro and drifting strike sparks. */
  get sparks(): boolean {
    return this.modifiers.has('sparks');
  }

  /** Puts a car on the turntable: its plate, its words, its paints. */
  private present(car: CarName) {
    const { name, from, about, paints } = CARS.find((c) => c.car === car)!;
    this.car = car;
    $('car-from').textContent = from;
    $('car-name').textContent = name;
    $('car-about').textContent = about;
    for (const b of $('paints').querySelectorAll('.option')) b.remove();
    for (const p of paints) this.option('paints', p.id, `<i style="background:${p.color}"></i>${p.name}`, () => (this.painted[car] = p));
  }

  /** One to choose from a group; or, with `many`, to turn on and off beside the others. */
  private option(group: string, value: string, html: string, choose: () => void, many = false) {
    const b = document.createElement('button');
    b.className = 'option';
    b.setAttribute('role', many ? 'checkbox' : 'radio');
    b.dataset.value = value;
    b.innerHTML = html;
    const pick = () => {
      choose();
      this.reflect();
    };
    const set = $(group);
    set.append(b);
    if (many) return b.addEventListener('click', pick); // the list stays open for more
    if (!set.closest('dialog')) b.addEventListener('focus', pick); // a list that was opened waits for a yes
    b.addEventListener('click', () => {
      pick();
      if (!this.close()) this.first()?.focus({ focusVisible: true } as FocusOptions); // chosen: on to the way out
    });
    set.setAttribute('role', 'radiogroup');
  }

  private reflect() {
    for (const b of this.root.querySelectorAll<HTMLElement>('.option')) b.setAttribute('aria-checked', String([this.car, this.mode, this.light, this.paint.id, this.radio, ...this.modifiers].includes(b.dataset.value!)));
    $('radio-is').textContent = RADIO.find((r) => r.station === this.radio)!.name;
    $<HTMLButtonElement>('radio-set').disabled = this.modifiers.has('duel'); // it has its own music
    const { size } = this.modifiers;
    $('modifiers-are').textContent = size ? `${size} ${size > 1 ? 'attivi' : 'attivo'}` : 'Nessuno';
    const img = $<HTMLImageElement>('card-photo');
    if (!img.src.endsWith(photo(this.light))) img.src = photo(this.light);
    Minimap.stamp($<HTMLCanvasElement>('stamp-map'), buildLevel(this.mode));
  }

  /** The list that is open over the screen. */
  private get list() {
    return this.root.querySelector<HTMLDialogElement>('dialog[open]');
  }

  /** Closes it, back to the button that opened it. Returns whether there was one. */
  close(): boolean {
    const { list } = this;
    list?.close();
    if (list) this.root.querySelector<HTMLElement>(`[data-open="${list.id}"]`)!.focus({ focusVisible: true } as FocusOptions);
    return !!list;
  }

  private first() {
    const { list } = this;
    if (list) return list.querySelector<HTMLElement>('[aria-checked="true"]') ?? list.querySelector<HTMLElement>('.option');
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
    for (const b of this.root.querySelectorAll('[data-do="mute"]')) b.textContent = on ? 'Audio spento' : 'Audio acceso';
  }

  /** How loud the music is, 0..1. */
  get music() {
    return this.volume.valueAsNumber / 100;
  }
  set music(v: number) {
    this.volume.value = String(v * 100);
    this.gauge();
  }

  private gauge() {
    const v = this.volume.valueAsNumber;
    if (v) this.loud = v;
    $('music-is').textContent = v ? `Musica ${v}%` : 'Musica spenta';
    this.volume.setAttribute('aria-valuetext', v ? `${v}%` : 'spenta');
    this.volume.style.setProperty('--level', `${v}%`);
  }

  /** Moves the slider as a hand would. Returns whether it moved. */
  private slide(to: number): boolean {
    const was = this.volume.value;
    this.volume.value = String(to); // stops at the ends by itself
    if (this.volume.value === was) return false;
    this.volume.dispatchEvent(new Event('input'));
    return true;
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

  full(on: boolean) {
    $('full').textContent = on ? 'Esci da schermo intero' : 'Schermo intero';
  }

  /** Whether the page may fill the screen. */
  fullable(on: boolean) {
    $('full').hidden = !on;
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

  /** Presses the thing in focus; the music it turns off, or on again. */
  confirm() {
    const el = document.activeElement as HTMLElement | null;
    if (el === this.volume) return void this.slide(this.music ? 0 : this.loud);
    (el && this.root.contains(el) ? el : this.first())?.click();
  }

  /** To the nearest button that way; on the slider, left and right are quieter and louder. Returns whether anything moved. */
  move(way: Way): boolean {
    const all = [...(this.list ?? this.root.querySelector(`section.${this.screen}`)!).querySelectorAll<HTMLElement>(':is(button, input):enabled')].filter((b) => b.offsetParent);
    const now = document.activeElement as HTMLElement;
    if (!all.includes(now)) {
      this.first()?.focus();
      return true;
    }
    if (now === this.volume && (way === 'left' || way === 'right')) return this.slide(this.volume.valueAsNumber + (way === 'left' ? -10 : 10));
    const mid = (e: HTMLElement) => {
      const r = (e.closest('label') ?? e).getBoundingClientRect(); // the slider's whole sign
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
    // Focus chooses: coming to a group, land on what is chosen there, or passing through would change it.
    const group = best?.closest('[role="radiogroup"]');
    if (group && !group.contains(now)) best = group.querySelector<HTMLElement>('[aria-checked="true"]') ?? best;
    best?.focus({ focusVisible: true } as FocusOptions);
    return !!best;
  }
}
