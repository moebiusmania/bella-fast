import { MathUtils } from 'three';
import { lamps, type CarModel, type Wheels } from '../render/carmodel';
import { ease } from '../sim/geom';
import type { Car } from '../sim/car';

/** A weight on a spring. */
class Spring {
  x = 0;
  private v = 0;
  constructor(
    private stiffness: number,
    private damping: number,
  ) {}
  update(to: number, dt: number) {
    this.v += (this.stiffness * (to - this.x) - this.damping * this.v) * dt;
    this.x += this.v * dt;
  }
  kick(v: number) {
    this.v += v;
  }
  still() {
    this.x = this.v = 0;
  }
}

const LIFT = 0.15; // hovering: body over the water
const DROP = 0.3; // hovering: wheels under the body
const GROW = 0.25;

// The saucer.
const HEART = 0.65; // height of the point it tilts about
const RISE = 0.14; // how much higher it goes over water
const LOOK = 0.6; // how far the driver turns to look into a bend, in radians

/** Moves the model as the simulated car does, with the weight and bounce the simulation leaves out. */
export class Rig {
  private roll: Spring;
  private pitch: Spring;
  private bounce: Spring;
  private spin = 0;
  private way = 0;
  private time = 0;

  constructor(private model: CarModel) {
    // Tyres are stiff, air is not. A heavy body goes through the same motions, only slower.
    const { wheels } = model.build;
    const on = (stiffness: number, damping: number, k = wheels!.spring) => new Spring(stiffness * k * k, damping * k);
    this.roll = wheels ? on(120, 8) : new Spring(44, 7.5);
    this.pitch = wheels ? on(130, 8.5) : new Spring(44, 7.5);
    this.bounce = wheels ? on(210, 11) : new Spring(40, 8);
  }

  still() {
    for (const s of [this.roll, this.pitch, this.bounce]) s.still();
  }

  /** A wall hit from the side `right` (-1..1) and `front`. */
  hit(speed: number, front: number, right: number) {
    this.pitch.kick(front * speed * 0.05);
    this.roll.kick(-right * speed * 0.06);
    this.bounce.kick(speed * 0.03);
  }

  update(car: Car, dt: number) {
    const over = MathUtils.smoothstep(car.wheelsOver, 0, 1);
    const { wheels } = this.model.build;
    if (wheels) this.drive(car, wheels, over, dt);
    else this.float(car, over, dt);
    this.model.shade.material.uniforms.depth.value = 1 - over;
    lamps.brake.value += ((car.braking ? 1 : 0) - lamps.brake.value) * ease(22, dt);
  }

  /** The saucer: banks into the bends, dips its nose to pull away, bobs on the air. It meets water by rising. */
  private float(car: Car, over: number, dt: number) {
    const { object, body, head } = this.model;
    this.time += dt;
    const t = this.time;
    object.position.set(car.x, car.y, car.z);
    object.rotation.set(-car.slope, car.heading + Math.PI, 0);
    const n = Math.max(1, Math.ceil(dt / 0.008));
    for (let i = 0; i < n; i++) {
      this.roll.update(MathUtils.clamp(-car.speed * car.yawRate * 0.0035, -0.24, 0.24) + 0.014 * Math.sin(t * 1.3), dt / n);
      this.pitch.update(MathUtils.clamp(car.accel * 0.0075, -0.16, 0.13) + 0.012 * Math.sin(t * 1.07 + 1), dt / n);
      this.bounce.update(RISE * over + 0.028 * Math.sin(t * 1.9), dt / n);
    }
    const [roll, pitch] = [this.roll.x, this.pitch.x];
    body.rotation.set(pitch, 0, roll);
    // Tilting, it rises: its rim keeps clear of the road.
    body.position.set(Math.sin(roll) * HEART, this.bounce.x + Math.hypot(roll, pitch) * 0.45, -Math.sin(pitch) * HEART);
    if (head) {
      const k = ease(9, dt);
      head.rotation.y += (-car.steer * LOOK - head.rotation.y) * k;
      head.rotation.x += (-pitch * 0.7 - head.rotation.x) * k;
      head.rotation.z += (-roll * 0.6 - head.rotation.z) * k;
    }
    this.model.steer(car.steer * 0.9); // no further: there are hands on it
    // At most two flashes a second for each bulb, however fast it goes.
    lamps.chase.value += dt * (0.45 + 1.1 * Math.min(1, Math.abs(car.speed) / 52) + (car.boosting ? 0.4 : 0));
    lamps.under.value += (1 + over * 0.8 + (car.boosting ? 0.7 : 0) - lamps.under.value) * ease(4, dt);
  }

  private drive(car: Car, { radius }: Wheels, over: number, dt: number) {
    const { object, body, wheels } = this.model;
    this.way += car.speed * dt;
    const v = Math.abs(car.speed);
    const rough = (car.paved ? 0.0025 : 0.016) * Math.min(1, v / 14) * (1 - over);
    const float = over * 0.03 * Math.sin(performance.now() / 420);
    object.position.set(car.x, car.y + LIFT * over + float, car.z);
    object.rotation.set(-car.slope, car.heading + Math.PI, 0);

    const n = Math.max(1, Math.ceil(dt / 0.008)); // springs stay stable whatever the frame rate
    for (let i = 0; i < n; i++) {
      this.roll.update(MathUtils.clamp(car.speed * car.yawRate * 0.0052, -0.1, 0.1), dt / n);
      this.pitch.update(MathUtils.clamp(-car.accel * 0.0042, -0.06, 0.085), dt / n);
      this.bounce.update(rough * (Math.sin(this.way * 1.9) + Math.sin(this.way * 3.3 + 1) * 0.7), dt / n);
    }
    body.rotation.set(this.pitch.x, 0, this.roll.x);
    body.position.y = this.bounce.x - Math.abs(this.roll.x) * 0.12;

    this.spin = (this.spin + (car.speed * dt) / radius + over * dt * 14) % (Math.PI * 2);
    for (const [k, w] of Object.entries(wheels)) {
      const left = k[1] === 'l' ? 1 : -1;
      const front = k[0] === 'f';
      const rest = w.userData.rest as { x: number; y: number; z: number };
      w.rotation.order = 'YZX';
      w.rotation.set(this.spin, front ? -car.steer * 0.45 * (1 - over) : 0, (-left * over * Math.PI) / 2);
      const bump = rough * 1.6 * Math.sin(this.way * 2.4 + (front ? 0 : 2.1) + left);
      w.position.set(rest.x, rest.y - DROP * over + (over > 0 ? 0 : Math.max(-0.02, bump)), rest.z);
      w.scale.setScalar(1 + GROW * over);
    }
    this.model.steer(car.steer * 1.9);
  }
}
