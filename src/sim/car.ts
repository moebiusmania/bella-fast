import type { Contact, Course, Pose } from './course';
import { clamp } from './geom';

/** What the driver asks for. */
export interface Drive {
  throttle: number; // 0..1
  brake: number; // 0..1: brakes, then backs up once stopped
  steer: number; // -1 left .. 1 right
  nitro: boolean; // held
}

// Speeds in m/s. The little car is quicker than its speedometer admits: full speed reads 100 km/h.
export const MAX_SPEED = 52;
export const SHOWN_KMH = 100 / MAX_SPEED;
export const NITRO_TOP = 1.5;
const OFFROAD_MAX = 24;
const ENGINE = 16;
const BRAKES = 30;
const REVERSE_ACCEL = 3;
const REVERSE_MAX = 5;

const STEER_RATE = 4; // full lock in a quarter of a second
const MAX_YAW_RATE = 2.4;
const GRIP = 9; // how fast sideways speed dies, per second
const OFFROAD_GRIP = 4;
export const MAX_LATERAL_ACCEL = 24; // past this the tyres slide
const OFFROAD_LATERAL_ACCEL = 10;

export const CAR_RADIUS = 1.3;
const WALL_BOUNCE = 0.35;
const HALF_WHEELBASE = 1.1;

const NITRO_ACCEL = 14;
const NITRO_DRAIN = 1 / 3; // a full tank lasts three seconds
const NITRO_RECHARGE = 1 / 25;
const NITRO_DRIFT_RECHARGE = 1 / 8;

const HOVER_SPEED = 0.5;
export const HOVER_SHIFT = 1; // seconds to turn the wheels over

const contact: Contact = { nx: 0, nz: 0, depth: 0 };

/** The car as a point with a heading that slides over the ground. Arcade physics, no rendering. */
export class Car {
  x = 0;
  y = 0;
  z = 0;
  /** Forward is (-sin, -cos). */
  heading = 0;
  /** Nose-up angle on the banks. */
  slope = 0;
  vx = 0;
  vz = 0;
  /** Speed along the nose, negative in reverse. */
  speed = 0;
  /** Speed sideways: positive to the car's right. */
  side = 0;
  steer = 0;
  yawRate = 0;
  accel = 0;
  braking = false;
  paved = true;
  nitro = 1; // tank, 0..1
  boosting = false;
  /** Hovercraft: from the waterline until back up on flat ground, so that the shore does not switch it to and fro. */
  hovering = false;
  private locked = false; // tank run dry: let go of the button first
  private shift: { t: number; vx: number; vz: number } | null = null;
  private hit = { speed: 0, nx: 0, nz: 0 };

  place(at: Pose) {
    Object.assign(this, { x: at.x, y: 0, z: at.z, heading: at.heading, slope: 0, vx: 0, vz: 0, speed: 0, side: 0, steer: 0, yawRate: 0, accel: 0, braking: false, boosting: false, paved: true, hovering: false, shift: null });
  }

  /** Standing still while the wheels turn over. */
  get shifting(): boolean {
    return this.shift !== null;
  }

  /** How far over the wheels are: 0 driving, 1 hovering. */
  get wheelsOver(): number {
    const t = this.shift ? Math.min(1, this.shift.t / HOVER_SHIFT) : 1;
    return this.hovering ? t : 1 - t;
  }

  /** 0..1: how hard the tyres slide sideways on hard ground. */
  get drift(): number {
    if (!this.paved || Math.abs(this.speed) < 3) return 0;
    return clamp((Math.abs(this.side) - 3) / 4, 0, 1);
  }

  /** 0..1: how much rubber stays on the road. */
  get skid(): number {
    if (!this.paved || Math.abs(this.speed) < 3) return 0;
    return Math.max(this.braking ? 1 : 0, this.drift);
  }

  /** The hardest wall hit since last asked, and the way out of that wall. */
  takeHit(): { speed: number; nx: number; nz: number } {
    const h = this.hit;
    this.hit = { speed: 0, nx: 0, nz: 0 };
    return h;
  }

  step(dt: number, d: Drive, course: Course) {
    if (dt <= 0) return; // the first frame can be empty, and we divide by it
    if (this.shift) {
      this.shift.t += dt;
      if (this.shift.t < HOVER_SHIFT) return;
      ({ vx: this.vx, vz: this.vz } = this.shift);
      this.shift = null;
    }

    // Steering turns the nose; the velocity follows as far as the tyres can pull it.
    this.steer += clamp(d.steer - this.steer, -STEER_RATE * dt, STEER_RATE * dt);
    const before = -this.vx * Math.sin(this.heading) - this.vz * Math.cos(this.heading);
    const pace = Math.abs(before);
    this.yawRate = (-this.steer * Math.sign(before) * MAX_YAW_RATE * Math.min(1, pace / 6)) / (1 + pace / 45);
    this.heading += this.yawRate * dt;
    const fx = -Math.sin(this.heading);
    const fz = -Math.cos(this.heading);
    const start = this.vx * fx + this.vz * fz;
    let v = start;
    let side = -this.vx * fz + this.vz * fx;

    // Nitro.
    if (!d.nitro) this.locked = false;
    this.boosting = d.nitro && !this.locked && this.nitro > 0 && v > -0.5 && d.brake <= 0.05;
    if (this.boosting) {
      this.nitro = Math.max(0, this.nitro - NITRO_DRAIN * dt);
      if (this.nitro === 0) this.locked = true;
    }

    // Engine and brakes.
    const throttle = this.boosting ? 1 : d.throttle;
    const top = (this.paved ? MAX_SPEED : OFFROAD_MAX) * (this.hovering ? HOVER_SPEED : 1) * (this.boosting ? NITRO_TOP : 1);
    if (d.brake > 0.05) {
      if (v > 0.5) v = Math.max(0, v - BRAKES * d.brake * dt);
      else if (throttle < 0.05) v = Math.max(-REVERSE_MAX, v - REVERSE_ACCEL * d.brake * dt);
    }
    if (throttle > 0.05) {
      if (v < -0.5) v = Math.min(0, v + BRAKES * throttle * dt);
      else v += (ENGINE + (this.boosting ? NITRO_ACCEL : 0)) * throttle * (1 - v / top) * dt;
    } else if (d.brake <= 0.05) {
      v -= Math.sign(v) * Math.min(Math.abs(v), (2 + 0.002 * v * v + (this.paved ? 0 : 6)) * dt);
    }

    // Tyres.
    const grip = (this.paved ? GRIP : OFFROAD_GRIP) * (d.brake > 0.3 && pace > 15 ? 0.6 : 1);
    const pull = (this.paved ? MAX_LATERAL_ACCEL : OFFROAD_LATERAL_ACCEL) * dt;
    side -= clamp(side * (1 - Math.exp(-grip * dt)), -pull, pull);
    this.side = side;
    this.braking = d.brake > 0.05 && pace > 1 && v > 0;
    if (!this.boosting) this.nitro = Math.min(1, this.nitro + (NITRO_RECHARGE + NITRO_DRIFT_RECHARGE * this.drift) * dt);

    this.vx = fx * v - fz * side;
    this.vz = fz * v + fx * side;
    this.x += this.vx * dt;
    this.z += this.vz * dt;
    if (course.contact(this.x, this.z, CAR_RADIUS, contact)) this.bounce(contact);

    this.paved = course.paved(this.x, this.z);
    this.speed = this.vx * fx + this.vz * fz;
    this.accel = (this.speed - start) / dt;
    const front = course.height(this.x + fx * HALF_WHEELBASE, this.z + fz * HALF_WHEELBASE);
    const rear = course.height(this.x - fx * HALF_WHEELBASE, this.z - fz * HALF_WHEELBASE);
    this.y = (front + rear) / 2;
    this.slope = Math.atan2(front - rear, 2 * HALF_WHEELBASE);
    if (!this.hovering && course.wet(this.x, this.z)) this.turnWheels(true, HOVER_SPEED);
    else if (this.hovering && course.height(this.x, this.z) === 0) this.turnWheels(false, 1);
  }

  private bounce({ nx, nz, depth }: Contact) {
    this.x += nx * depth;
    this.z += nz * depth;
    const into = -(this.vx * nx + this.vz * nz);
    if (into <= 0) return;
    if (into > this.hit.speed) this.hit = { speed: into, nx, nz };
    const keep = 1 - Math.min(0.5, into * 0.03); // scraping costs speed
    this.vx = (this.vx + nx * into * (1 + WALL_BOUNCE)) * keep;
    this.vz = (this.vz + nz * into * (1 + WALL_BOUNCE)) * keep;
  }

  private turnWheels(hovering: boolean, keep: number) {
    this.hovering = hovering;
    this.shift = { t: 0, vx: this.vx * keep, vz: this.vz * keep };
    this.vx = this.vz = this.speed = this.side = this.steer = this.yawRate = this.accel = 0;
    this.braking = this.boosting = false;
  }
}
