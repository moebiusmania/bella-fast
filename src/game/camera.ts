import * as THREE from 'three';
import { ease, lerp } from '../sim/geom';
import type { Car } from '../sim/car';
import type { CarModel } from '../render/carmodel';
import type { Controls } from './input';

interface View {
  back: number;
  up: number;
  ahead: number; // looks at a point this far before the car
  high: number; // and this high
}
const VIEWS: View[] = [
  { back: 5.9, up: 2.15, ahead: 5, high: 1.0 },
  { back: 12, up: 7.6, ahead: 6, high: 0.4 },
];
const COCKPIT = VIEWS.length;
const FOV = 52;
const RECENTRE = 5; // seconds after the stick is let go

/** Follows the car. Hangs back when it pulls away, swings out when it slides, shakes when it should. */
export class ChaseCamera {
  readonly camera = new THREE.PerspectiveCamera(FOV, 16 / 9, 0.15, 6000);
  view = 0;
  private yaw = 0;
  private reach = 0;
  private lift = 0;
  private orbit = new THREE.Vector2();
  private idle = 99;
  private shake = 0;
  private seed = 0;
  private fov = FOV;
  private swing = 0;

  get inside() {
    return this.view === COCKPIT;
  }

  next() {
    this.view = (this.view + 1) % (COCKPIT + 1);
    this.orbit.set(0, 0);
  }

  recenter() {
    this.idle = 99;
    this.orbit.set(0, 0);
  }

  jolt(k: number) {
    this.shake = Math.min(1, this.shake + k);
  }

  /** Jumps behind the car. */
  settle(car: Car) {
    this.yaw = car.heading;
    this.reach = this.lift = this.shake = this.swing = 0;
    this.fov = FOV;
    this.recenter();
  }

  update(car: Car, model: CarModel, look: Pick<Controls, 'lookX' | 'lookY' | 'dragX' | 'dragY'>, boost: number, dt: number, free: (x: number, z: number) => boolean) {
    const c = this.camera;
    if (look.lookX || look.lookY || look.dragX || look.dragY) {
      this.idle = 0;
      this.orbit.x += look.dragX - look.lookX * 2.6 * dt;
      this.orbit.y = THREE.MathUtils.clamp(this.orbit.y + look.dragY + look.lookY * 1.6 * dt, -0.45, 0.9);
    } else if ((this.idle += dt) > RECENTRE) {
      this.orbit.x = Math.atan2(Math.sin(this.orbit.x), Math.cos(this.orbit.x)) * (1 - ease(4, dt));
      this.orbit.y *= 1 - ease(4, dt);
    }
    const pace = Math.min(1, Math.abs(car.speed) / 52);
    this.shake = Math.max(0, this.shake - dt * 1.9);
    this.seed += dt * (16 + 20 * boost);
    const tremble = this.shake * this.shake * 0.22 + boost * 0.012 + (car.paved ? 0 : pace * 0.02) + pace * pace * 0.0035;
    const wob = (k: number) => Math.sin(this.seed * k + k * 9) * Math.sin(this.seed * k * 0.63 + k) * tremble;
    this.fov = lerp(this.fov, FOV + 9 * pace * pace + 15 * boost, ease(boost > 0.2 ? 5 : 2.6, dt));

    if (this.inside) {
      model.body.updateWorldMatrix(true, false);
      model.seat.updateWorldMatrix(false, false);
      c.position.setFromMatrixPosition(model.seat.matrixWorld);
      c.quaternion.setFromRotationMatrix(model.seat.matrixWorld);
      c.rotateY(Math.PI + this.orbit.x * 0.8 - car.steer * 0.09);
      c.rotateX(-0.045 - this.orbit.y * 0.5);
      c.position.x += wob(1.1) * 0.12;
      c.position.y += wob(1.7) * 0.12;
      this.lens(this.fov + 12, 0.04);
      return;
    }
    const v = VIEWS[this.view];
    const [further, higher] = model.build.room;
    const reach = v.back + further + this.reach;
    // The heading is followed with a lag; in a slide the camera leans towards where the car is going.
    const slide = Math.abs(car.speed) > 4 ? Math.atan2(car.side, Math.abs(car.speed)) : 0;
    this.swing = lerp(this.swing, THREE.MathUtils.clamp(slide * 0.5, -0.35, 0.35), ease(3, dt));
    const turn = Math.atan2(Math.sin(car.heading - this.yaw), Math.cos(car.heading - this.yaw));
    this.yaw += turn * ease(5.2, dt);
    this.reach = lerp(this.reach, THREE.MathUtils.clamp(car.accel * 0.035, -0.5, 0.9) + boost * 0.7 + pace * 0.5, ease(2.4, dt));
    this.lift = lerp(this.lift, car.y, ease(8, dt));
    const yaw = this.yaw - this.swing + this.orbit.x;
    const tilt = this.orbit.y;
    let back = reach * Math.cos(tilt);
    // Never inside a building.
    for (let d = 1.5; d < back; d += 0.5)
      if (!free(car.x + Math.sin(yaw) * d, car.z + Math.cos(yaw) * d)) {
        back = Math.max(2.4, d - 0.6);
        break;
      }
    const up = v.up + higher + reach * Math.sin(tilt) - pace * 0.25;
    c.position.set(car.x + Math.sin(yaw) * back + wob(1.1), Math.max(0.35, this.lift + up) + wob(1.7), car.z + Math.cos(yaw) * back + wob(1.3));
    const ahead = v.ahead * Math.cos(this.orbit.x) * Math.cos(tilt);
    c.lookAt(car.x - Math.sin(this.yaw) * ahead, this.lift + v.high, car.z - Math.cos(this.yaw) * ahead);
    c.rotateZ(car.yawRate * pace * 0.022 + wob(0.8) * 0.12);
    this.lens(this.fov, 0.15);
  }

  private lens(fov: number, near: number) {
    const c = this.camera;
    c.near = near;
    c.fov = c.aspect < 1.2 ? fov * 1.25 : fov;
    c.updateProjectionMatrix();
    c.updateMatrixWorld();
  }
}
