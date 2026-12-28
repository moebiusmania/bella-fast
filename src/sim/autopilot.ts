import { MAX_LATERAL_ACCEL, type Car, type Drive } from './car';
import { clamp } from './geom';
import type { Track } from './track';

/** Drives laps: brakes for every bend ahead, steers for a point down the road. */
export function autopilot(car: Car, track: Track): Drive {
  const { s } = track.project(car.x, car.z);
  const v = car.speed;
  let target = 60;
  for (let ahead = 0; ahead < 120; ahead += 4) {
    const hold = MAX_LATERAL_ACCEL * 0.8 * Math.abs(track.radiusAt(s + ahead));
    target = Math.min(target, Math.sqrt(hold + 2 * 18 * ahead));
  }
  const [x, z] = track.pts[track.indexAt(s + 8 + 0.35 * v)];
  const dx = x - car.x;
  const dz = z - car.z;
  const right = (dx * Math.cos(car.heading) - dz * Math.sin(car.heading)) / Math.hypot(dx, dz);
  return { throttle: v < target ? 1 : 0, brake: v > target + 2 ? 1 : 0, steer: clamp(right * 4, -1, 1), nitro: false };
}
