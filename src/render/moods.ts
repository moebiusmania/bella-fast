import { Color, Vector3 } from 'three';
import moods from './moods.json';

/** Time of day and weather. The numbers live in moods.json because the baked light is made from them too. */
export type MoodName = keyof typeof moods;
export type Bake = 'day' | 'night' | 'fog';

export interface Mood {
  name: MoodName;
  bake: Bake;
  sky: 'sunny' | 'night' | 'fog';
  horizonV: number;
  skyTint: Color;
  /** And high up. */
  zenithTint: Color;
  skyLight: number;
  skySaturation: number;
  fill: Color;
  /** Colour times strength. */
  sun: Color;
  /** Unit vector towards the sun or the moon. */
  toSun: Vector3;
  sunGlow: number;
  haze: Color;
  hazeNear: number;
  hazeFar: number;
  lamps: boolean;
  /** Baked light times this, on screen. */
  lift: Color;
  grade: { exposure: number; shadows: Color; lights: Color; saturation: number; contrast: number; bloom: number; shafts: number; vignette: number };
  /** Lit and shaded side. */
  clouds: [Color, Color];
  cloudy: number;
}

export const MOODS = Object.keys(moods) as MoodName[];

export function mood(name: MoodName): Mood {
  const m = moods[name];
  const e = (m.elevation * Math.PI) / 180;
  const a = (m.azimuth * Math.PI) / 180;
  return {
    ...m,
    name,
    bake: m.bake as Bake,
    sky: m.sky as Mood['sky'],
    skyTint: new Color(m.skyTint),
    zenithTint: new Color(m.zenithTint),
    fill: new Color(m.fill),
    haze: new Color(m.haze),
    sun: new Color(m.sun).multiplyScalar(m.sunLight),
    lift: new Color(m.lift).multiplyScalar(m.liftBy),
    grade: { ...m.grade, shadows: new Color(m.grade.shadows), lights: new Color(m.grade.lights) },
    clouds: [new Color(m.clouds[0]), new Color(m.clouds[1])],
    toSun: new Vector3(Math.sin(a) * Math.cos(e), Math.sin(e), -Math.cos(a) * Math.cos(e)),
  };
}

/** The mood asked for in the address: `?light=night`. "sunny" is what the first version called the day. */
export function moodFromUrl(q: URLSearchParams): MoodName | null {
  const want = q.get('light');
  if (want === 'sunny') return 'day';
  return MOODS.find((m) => m === want) ?? null;
}
