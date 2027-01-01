import menuTune from '../../music/00-menu.mp3';
import crossoverTune from '../../music/01-crossover.mp3';
import danceTune from '../../music/02-dance.mp3';
import punkTune from '../../music/03-punk.mp3';
import popTune from '../../music/04-pop.mp3';
import type { Voice } from '../render/carmodel';
import { clamp } from '../sim/geom';

/** All sound is made here, note by note: only the music is a recording. To be made once the player has touched something. */
const GEARS = [14, 24, 34, 44, 62]; // m/s at which each gear runs out
const SOFT = 0.05;
/** The music. Every tune comes to an end; it starts `again` that many seconds in, once the end has rung out, on the beat. */
const TUNES = {
  menu: { url: menuTune, again: 161.03 },
  crossover: { url: crossoverTune, again: 185.67 },
  dance: { url: danceTune, again: 188.89 },
  punk: { url: punkTune, again: 134.55 },
  pop: { url: popTune, again: 160.08 },
};
export type Tune = keyof typeof TUNES;
/** What the car's radio gets. */
export type Station = Exclude<Tune, 'menu'>;
/** s: how long each tune is heard when several share the radio. */
const TURN = 30;
/** Engines: how high they turn, how bright they sound, how loud they breathe, how hard they knock; and the horn that goes with them. */
const ENGINES = {
  twin: { pitch: 1, bright: 1, breath: 1, knock: 0, horn: [415, 523], honk: [[0, 0.11], [0.17, 0.3]] },
  diesel: { pitch: 0.66, bright: 0.72, breath: 1.5, knock: 0.16, horn: [233, 294], honk: [[0, 0.2], [0.27, 0.5]] },
};

export interface Heard {
  speed: number;
  throttle: number;
  skid: number;
  boosting: boolean;
  paved: boolean;
  over: number; // 0..1 hovering
  inside: boolean;
  voice: Voice;
}

export class Sound {
  private ctx = new AudioContext();
  private noise: AudioBuffer;
  private out: DynamicsCompressorNode;
  private master: GainNode;
  private world: GainNode; // everything that falls silent with the game
  private engine: { oscs: [OscillatorNode, number][]; filter: BiquadFilterNode; gain: GainNode; growl: GainNode; knock: GainNode };
  private loops: Record<'screech' | 'wind' | 'gravel' | 'nitro' | 'spray' | 'hum', { gain: GainNode; filter: BiquadFilterNode }>;
  private voice: { tones: [OscillatorNode, number][]; waver: OscillatorNode; depth: GainNode; gain: GainNode };
  /** The music that is on: its tunes, and since when and which of them is heard. */
  private tune: { names: string; gain: GainNode; parts: { source: AudioBufferSourceNode; gain: GainNode }[]; since: number; turn: number } | null = null;
  private air: GainNode;
  private airTimer = 0;
  private night = false;
  private gear = 0;
  private lift = 0; // throttle let go for a moment while the gear changes
  private lastThump = 0;
  private boosted = false;
  static muted = localStorage.getItem('bella-fast.muted') === '1';
  /** The music's, 0..1. */
  static volume = Number(localStorage.getItem('bella-fast.music') ?? 0.7);

  constructor() {
    const { ctx } = this;
    this.noise = ctx.createBuffer(1, ctx.sampleRate * 3, ctx.sampleRate);
    const d = this.noise.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    this.out = ctx.createDynamicsCompressor();
    this.out.threshold.value = -14;
    this.out.ratio.value = 5;
    this.master = ctx.createGain();
    this.master.gain.value = Sound.muted ? 0 : 0.7;
    this.world = ctx.createGain();
    this.world.gain.value = 0;
    this.world.connect(this.master).connect(this.out).connect(ctx.destination);

    // The little twin: half orders give it its uneven beat.
    const shape = (parts: number[]) => ctx.createPeriodicWave(new Float32Array(parts.length + 1), new Float32Array([0, ...parts]));
    const filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.Q.value = 1.6;
    const drive = ctx.createWaveShaper();
    drive.curve = Float32Array.from({ length: 257 }, (_, i) => Math.tanh((i / 128 - 1) * 2.4));
    const gain = ctx.createGain();
    gain.gain.value = 0;
    const body = ctx.createBiquadFilter(); // the tin box round it
    body.type = 'peaking';
    body.frequency.value = 240;
    body.gain.value = 7;
    filter.connect(drive).connect(body).connect(gain).connect(this.world);
    const oscs = ([[1, [1, 0.62, 0.5, 0.3, 0.26, 0.14, 0.1], 0.42], [0.5, [0.7, 0.2, 0.5, 0.1, 0.3], 0.34], [2.01, [0.6, 0.3, 0.2], 0.12]] as const).map(([ratio, parts, level]) => {
      const o = ctx.createOscillator();
      o.setPeriodicWave(shape([...parts]));
      const g = ctx.createGain();
      g.gain.value = level;
      o.connect(g).connect(filter);
      o.start();
      return [o, ratio] as [OscillatorNode, number];
    });
    const growl = ctx.createGain(); // intake breath, beaten by the engine
    growl.gain.value = 0;
    this.source(growl).playbackRate.value = 0.5;
    const throat = ctx.createBiquadFilter();
    throat.type = 'bandpass';
    throat.frequency.value = 420;
    throat.Q.value = 0.8;
    growl.connect(throat).connect(this.world);
    const knock = ctx.createGain(); // a diesel's rattle: its breath comes in blows, one for each turn
    knock.gain.value = 0;
    oscs[0][0].connect(knock).connect(growl.gain);
    this.engine = { oscs, filter, gain, growl, knock };

    // The saucer: pure tones that waver together, as in the films.
    const voice = ctx.createGain();
    voice.gain.value = 0;
    voice.connect(this.world);
    const waver = ctx.createOscillator();
    const depth = ctx.createGain();
    waver.connect(depth);
    waver.start();
    const tones = ([[1, 'sine', 0.6], [1.5, 'sine', 0.16], [0.5, 'triangle', 0.4]] as const).map(([ratio, type, level]) => {
      const o = ctx.createOscillator();
      o.type = type;
      depth.connect(o.detune);
      const g = ctx.createGain();
      g.gain.value = level;
      o.connect(g).connect(voice);
      o.start();
      return [o, ratio] as [OscillatorNode, number];
    });
    this.voice = { tones, waver, depth, gain: voice };

    const loop = (type: BiquadFilterType, frequency: number, q: number) => {
      const f = ctx.createBiquadFilter();
      f.type = type;
      f.frequency.value = frequency;
      f.Q.value = q;
      const g = ctx.createGain();
      g.gain.value = 0;
      this.source(f);
      f.connect(g).connect(this.world);
      return { gain: g, filter: f };
    };
    this.loops = {
      screech: loop('bandpass', 1500, 9),
      wind: loop('bandpass', 700, 0.5),
      gravel: loop('lowpass', 520, 0.8),
      nitro: loop('bandpass', 1300, 0.7),
      spray: loop('highpass', 1800, 0.4),
      hum: loop('bandpass', 170, 5),
    };
    this.air = ctx.createGain();
    this.air.gain.value = 0.5;
    this.air.connect(this.master);
  }

  /** Browsers keep it quiet until the player does something. */
  wake() {
    if (this.ctx.state !== 'running') void this.ctx.resume(); // iPads also call it "interrupted"
  }

  /** Out of sight, out of hearing. */
  sleep() {
    void this.ctx.suspend();
  }

  /** Sets how loud the music is. */
  turn(volume: number) {
    Sound.volume = volume;
    localStorage.setItem('bella-fast.music', String(volume));
    this.tune?.gain.gain.setTargetAtTime(volume, this.ctx.currentTime, SOFT);
  }

  /** What to play, from the top each time it changes; nothing for silence. Several tunes run side by side and are heard in turns. To be told every frame. */
  music(...names: Tune[]) {
    if (names.join() === (this.tune?.names ?? '')) return this.pass();
    if (this.tune) {
      const { gain, parts } = this.tune;
      this.tune = null; // unpacked a tune takes some 70 MB: not kept for later
      gain.gain.setTargetAtTime(0, this.ctx.currentTime, 0.25);
      for (const { source } of parts) source.stop(this.ctx.currentTime + 1.5);
    }
    if (!names.length) return;
    const gain = this.ctx.createGain();
    gain.gain.value = Sound.volume;
    gain.connect(this.master);
    this.tune = { names: names.join(), gain, parts: [], since: 0, turn: 0 };
    this.play(this.tune, names).catch((e) => console.warn('No music', e)); // the game goes on without
  }

  private async play(tune: NonNullable<Sound['tune']>, names: Tune[]) {
    const buffers = await Promise.all(names.map(async (name) => {
      const { url } = TUNES[name];
      const res = await fetch(url);
      if (!res.ok) throw new Error(`${url}: ${res.status}`);
      return this.ctx.decodeAudioData(await res.arrayBuffer());
    }));
    if (this.tune !== tune) return; // something else is on by now
    tune.since = this.ctx.currentTime;
    tune.parts = names.map((name, i) => {
      const source = this.ctx.createBufferSource();
      source.buffer = buffers[i];
      source.loop = true;
      source.loopEnd = TUNES[name].again;
      const gain = this.ctx.createGain();
      gain.gain.value = i ? 0 : 1;
      source.connect(gain).connect(tune.gain);
      source.start(tune.since);
      return { source, gain };
    });
  }

  /** Fades over to the next tune when the one that is heard has had its turn. By the audio's clock, which stands still while the page is out of sight. */
  private pass() {
    if (!this.tune || this.tune.parts.length < 2) return;
    const { parts, since } = this.tune;
    const now = this.ctx.currentTime;
    const turn = Math.floor((now - since) / TURN) % parts.length;
    if (turn === this.tune.turn) return;
    this.tune.turn = turn;
    parts.forEach(({ gain }, i) => gain.gain.setTargetAtTime(i === turn ? 1 : 0, now, 0.6)); // over in about 2 s
  }

  private source(to: AudioNode): AudioBufferSourceNode {
    const s = this.ctx.createBufferSource();
    s.buffer = this.noise;
    s.loop = true;
    s.connect(to);
    s.start(0, Math.random() * 3);
    return s;
  }

  mute(on: boolean) {
    Sound.muted = on;
    localStorage.setItem('bella-fast.muted', on ? '1' : '0');
    this.master.gain.setTargetAtTime(on ? 0 : 0.7, this.ctx.currentTime, 0.05);
  }

  /** How loud the driving is: 0 in menus and while paused. */
  level(v: number) {
    this.world.gain.setTargetAtTime(v, this.ctx.currentTime, 0.12);
  }

  place(night: boolean, outdoors: boolean) {
    this.night = night;
    this.air.gain.setTargetAtTime(outdoors ? 0.5 : 0, this.ctx.currentTime, 0.4);
  }

  update(h: Heard, dt: number) {
    const now = this.ctx.currentTime;
    const v = Math.abs(h.speed);
    const set = (p: AudioParam, to: number, t = SOFT) => p.setTargetAtTime(to, now, t);
    // Changes up at the top of a gear, down a little below it, so it does not hunt.
    if (v > GEARS[this.gear] && this.gear < GEARS.length - 1) {
      this.gear++;
      this.lift = 0.16;
    } else if (this.gear > 0 && v < GEARS[this.gear - 1] - 3) this.gear--;
    this.lift = Math.max(0, this.lift - dt);
    const low = this.gear ? GEARS[this.gear - 1] * 0.55 : 0;
    const revs = clamp((v - low) / (GEARS[this.gear] - low), 0, 1.15);
    const load = this.lift > 0 ? 0 : h.throttle;
    const wheels = h.voice !== 'saucer';
    const { pitch, bright, breath, knock } = ENGINES[h.voice === 'diesel' ? 'diesel' : 'twin'];
    const hz = (26 + revs * 92 + load * 5 + (h.boosting ? 16 : 0) + h.over * 20 + Math.sin(now * 31) * 0.5) * pitch;
    for (const [o, ratio] of this.engine.oscs) set(o.frequency, hz * ratio, 0.035);
    set(this.engine.filter.frequency, ((h.inside ? 260 : 380) + revs * 900 + load * 1300) * bright);
    set(this.engine.gain.gain, wheels ? 0.1 + load * 0.11 + revs * 0.05 : 0);
    set(this.engine.growl.gain, wheels ? load * (0.08 + revs * 0.12) * breath : 0);
    set(this.engine.knock.gain, wheels ? knock * (0.6 + load * 0.4) * (h.inside ? 0.6 : 1) : 0);
    // The saucer glides up with its speed instead of changing gear, and wails when it slides.
    const { tones, waver, depth, gain } = this.voice;
    const fast = Math.min(1.5, v / 52);
    for (const [o, ratio] of tones) set(o.frequency, (135 + fast * 300 + h.throttle * 22 + h.over * 40 + (h.boosting ? 90 : 0)) * ratio, 0.09);
    set(waver.frequency, 4.6 + fast * 2.4 + h.skid * 2);
    set(depth.gain, 16 + h.skid * 75, 0.08);
    set(gain.gain, wheels ? 0 : 0.055 + h.throttle * 0.05 + fast * 0.03);

    const { screech, wind, gravel, nitro, spray, hum } = this.loops;
    set(screech.gain.gain, wheels ? h.skid * 0.55 * Math.min(1, v / 9) : 0);
    set(screech.filter.frequency, 1050 + v * 9 + Math.sin(now * 23) * 60);
    set(wind.gain.gain, (v / 52) ** 2 * (h.inside ? 0.07 : 0.13));
    set(wind.filter.frequency, 380 + v * 13);
    set(gravel.gain.gain, h.paved || h.over > 0.5 ? 0 : Math.min(1, v / 14) * 0.34);
    set(nitro.gain.gain, h.boosting ? 0.5 : 0, h.boosting ? 0.03 : 0.12);
    set(nitro.filter.frequency, h.boosting ? 2100 : 700, 0.4);
    if (h.boosting && !this.boosted) this.burst(0.5, 260, 1900, 0.35);
    this.boosted = h.boosting;
    set(spray.gain.gain, h.over * (0.04 + Math.min(1, v / 20) * 0.11));
    set(hum.gain.gain, wheels ? h.over * 0.7 : 0.2 + h.over * 0.5);
    set(hum.filter.frequency, 150 + v * 5);
  }

  /** Birds by day, crickets by night. */
  ambience(dt: number) {
    if ((this.airTimer -= dt) > 0 || this.ctx.state !== 'running') return;
    const t = this.ctx.currentTime + 0.05;
    const pan = Math.random() * 1.6 - 0.8;
    if (this.night) {
      this.airTimer = 0.5 + Math.random() * 0.5;
      const f = 4200 + Math.random() * 500;
      for (let i = 0; i < 3; i++) this.note(f, f, t + i * 0.055, 0.035, 0.018, 'sine', this.air, pan);
      return;
    }
    this.airTimer = 0.9 + Math.random() * 3.2;
    const f = 2300 + Math.random() * 1900;
    const n = 2 + Math.floor(Math.random() * 5);
    for (let i = 0; i < n; i++) this.note(f * (0.9 + 0.25 * Math.random()), f * (0.85 + 0.45 * Math.random()), t + i * (0.09 + 0.05 * Math.random()), 0.08, 0.022, 'sine', this.air, pan);
  }

  private note(from: number, to: number, at: number, length: number, level: number, type: OscillatorType = 'triangle', out: AudioNode = this.master, pan = 0) {
    const o = this.ctx.createOscillator();
    o.type = type;
    o.frequency.setValueAtTime(from, at);
    o.frequency.exponentialRampToValueAtTime(to, at + length);
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(0, at);
    g.gain.linearRampToValueAtTime(level, at + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0005, at + length);
    const p = this.ctx.createStereoPanner();
    p.pan.value = pan;
    o.connect(g).connect(p).connect(out);
    o.start(at);
    o.stop(at + length + 0.02);
  }

  private burst(level: number, from: number, to: number, length: number, type: BiquadFilterType = 'bandpass') {
    const t = this.ctx.currentTime;
    const s = this.ctx.createBufferSource();
    s.buffer = this.noise;
    const f = this.ctx.createBiquadFilter();
    f.type = type;
    f.frequency.setValueAtTime(from, t);
    f.frequency.exponentialRampToValueAtTime(to, t + length);
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(level, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + length);
    s.connect(f).connect(g).connect(this.master);
    s.start(t, Math.random() * 2);
    s.stop(t + length);
  }

  hit(speed: number) {
    const now = this.ctx.currentTime;
    if (speed < 2.5 || now - this.lastThump < 0.14) return;
    this.lastThump = now;
    const k = Math.min(1, speed / 15);
    this.burst(0.9 * k, 900, 110, 0.3, 'lowpass');
    this.note(150, 48, now, 0.22, 0.5 * k, 'sine');
    for (const f of [523, 811, 1370]) this.note(f, f * 0.96, now + Math.random() * 0.01, 0.18 + 0.2 * k, 0.05 * k, 'square');
  }

  /** The wheels fold flat, or drop back; the saucer gathers itself. */
  fold(voice: Voice) {
    const t = this.ctx.currentTime;
    if (voice === 'saucer') {
      for (const f of [170, 255, 340]) this.note(f, f * 2.4, t, 1, 0.09, 'sine');
      return;
    }
    for (let i = 0; i < 5; i++) this.note(150 + i * 70, 200 + i * 80, t + i * 0.16, 0.12, 0.1, 'square');
    this.burst(0.35, 400, 1500, 0.9);
  }

  horn(voice: Voice) {
    const t = this.ctx.currentTime;
    if (voice === 'saucer') {
      for (const [a, from, to] of [[0, 520, 1250], [0.17, 1250, 620], [0.34, 620, 1500]]) this.note(from, to, t + a, 0.2, 0.3, 'triangle');
      return;
    }
    const { horn, honk } = ENGINES[voice];
    for (const [a, l] of honk) for (const f of horn) this.note(f, f, t + a, l, 0.42, 'sawtooth');
  }

  move() {
    this.note(520, 620, this.ctx.currentTime, 0.06, 0.09);
  }
  confirm() {
    const t = this.ctx.currentTime;
    [523, 659, 784].forEach((f, i) => this.note(f, f, t + i * 0.055, 0.14, 0.12));
  }
  back() {
    this.note(480, 330, this.ctx.currentTime, 0.12, 0.1);
  }
  count(go: boolean) {
    this.note(go ? 1046 : 523, go ? 1046 : 523, this.ctx.currentTime, go ? 0.6 : 0.22, 0.2, 'square');
  }
  lap(best: boolean) {
    const t = this.ctx.currentTime;
    (best ? [659, 784, 988, 1318] : [659, 784]).forEach((f, i) => this.note(f, f, t + i * 0.09, 0.22, 0.14));
  }
}
