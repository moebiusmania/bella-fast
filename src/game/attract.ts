import * as THREE from 'three';
import type { Track } from '../sim/track';
import { WALL_OFFSET } from '../sim/track';
import type { Car } from '../sim/car';
import { ease } from '../sim/geom';

/** The title's film: the car laps on its own, caught by cameras beside the road, before its nose and in the air. */
type Kind = 'nose' | 'roadside' | 'sky' | 'low';
const REEL: [Kind, number][] = [['nose', 9], ['roadside', 9], ['sky', 8], ['low', 7], ['roadside', 9]];

export class Attract {
  readonly camera = new THREE.PerspectiveCamera(38, 16 / 9, 0.15, 6000);
  private shot = -1;
  private left = 0;
  private spot = new THREE.Vector3();
  private yaw = 0;
  private side = 1;

  /** Back to the first shot, for a car that has been put somewhere else. */
  restart() {
    this.shot = -1;
    this.left = 0;
  }

  /** Returns true on a cut. */
  update(car: Car, track: Track, dt: number): boolean {
    const c = this.camera;
    const at = new THREE.Vector3(car.x, car.y, car.z);
    const kind = REEL[Math.max(0, this.shot) % REEL.length][0];
    this.left -= dt;
    // A camera that stands still loses the car: round a bend, or too far down the road once it has gone by.
    const passed = (this.spot.x - car.x) * -Math.sin(car.heading) + (this.spot.z - car.z) * -Math.cos(car.heading) < 0;
    const gone = kind === 'roadside' && this.shot >= 0 && ((passed && at.distanceTo(this.spot) > 46) || !sees(track, this.spot, car.x, car.z));
    const cut = this.left <= 0 || gone;
    if (cut) {
      this.shot++;
      const [next, seconds] = REEL[this.shot % REEL.length];
      this.left = seconds;
      this.side = -this.side;
      this.yaw = car.heading;
      if (next === 'roadside') this.stand(car, track);
    }
    const now = REEL[this.shot % REEL.length][0];
    this.yaw += Math.atan2(Math.sin(car.heading - this.yaw), Math.cos(car.heading - this.yaw)) * ease(2.6, dt);
    const f = new THREE.Vector3(-Math.sin(this.yaw), 0, -Math.cos(this.yaw));
    const r = new THREE.Vector3(-f.z, 0, f.x);
    const from = (ahead: number, right: number, up: number) => at.clone().addScaledVector(f, ahead).addScaledVector(r, right * this.side).setY(up);
    const aim = at.clone().setY(0.75);
    let fov = 38;
    if (now === 'nose') c.position.copy(from(6.6, 2.7, 0.95));
    else if (now === 'low') c.position.copy(from(-6.2, 4.0, 0.75));
    else if (now === 'sky') c.position.copy(from(-19, 9, 13));
    else {
      c.position.copy(this.spot);
      fov = THREE.MathUtils.clamp(900 / Math.max(14, at.distanceTo(this.spot)), 20, 46);
    }
    c.lookAt(aim);
    c.fov = fov;
    return cut;
  }

  /** A place beside the road ahead, as far as the car can be watched all the way there. */
  private stand(car: Car, track: Track) {
    const from = track.project(car.x, car.z).s;
    const off = this.side * (WALL_OFFSET - 1.6);
    for (let ahead = 20 + 0.8 * Math.max(0, car.speed); ; ahead -= 4) {
      const i = track.indexAt(from + ahead);
      const [x, z] = track.pts[i];
      const [tx, tz] = track.dir[i];
      this.spot.set(x + tz * off, 1.1 + Math.random() * 1.4, z - tx * off);
      let clear = sees(track, this.spot, car.x, car.z);
      for (let a = 4; clear && a <= ahead; a += 4) clear = sees(track, this.spot, ...track.pts[track.indexAt(from + a)]);
      if (clear || ahead <= 8) return;
    }
  }
}

/** Whether the line from the camera to a place stays between the barriers: trees and sheds all stand beyond them. */
function sees(track: Track, eye: THREE.Vector3, x: number, z: number): boolean {
  const n = Math.ceil(Math.hypot(x - eye.x, z - eye.z) / 2);
  for (let k = 1; k < n; k++) if (Math.abs(track.project(eye.x + ((x - eye.x) * k) / n, eye.z + ((z - eye.z) * k) / n).d) > WALL_OFFSET) return false;
  return true;
}
