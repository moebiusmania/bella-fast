import { MathUtils } from 'three';
import { WHEEL_RADIUS, lamps, type CarModel } from '../render/carmodel';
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

/** Moves the model as the simulated car does, with the weight and bounce the simulation leaves out. */
export class Rig {
  private roll = new Spring(120, 8);
  private pitch = new Spring(130, 8.5);
  private bounce = new Spring(210, 11);
  private spin = 0;
  private way = 0;

  constructor(private model: CarModel) {}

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
    const { object, body, wheels } = this.model;
    const over = MathUtils.smoothstep(car.wheelsOver, 0, 1);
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

    this.spin = (this.spin + (car.speed * dt) / WHEEL_RADIUS + over * dt * 14) % (Math.PI * 2);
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
    this.model.shade.material.uniforms.depth.value = 1 - over;
    this.model.steer(car.steer * 1.9);
    lamps.brake.value += ((car.braking ? 1 : 0) - lamps.brake.value) * ease(22, dt);
  }
}
