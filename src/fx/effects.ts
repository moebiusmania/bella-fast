import * as THREE from 'three';
import type { CarModel, Wheels } from '../render/carmodel';
import type { World } from '../render/world';
import type { Car } from '../sim/car';
import { WATER_Y } from '../sim/water';
import { Flames } from './flames';
import { Glow } from './glow';
import { Puffs } from './puffs';
import { Skids } from './skids';
import { Streaks } from './streaks';

const SMOKE = new THREE.Color('#f4efe8');
const EARTH = new THREE.Color('#c9a877');
const SPRAY = new THREE.Color('#e6f4f6');
const RUBBER = new THREE.Color(0.02, 0.02, 0.026);
const FURROW = new THREE.Color(0.16, 0.1, 0.05);
const SPARK = new THREE.Color(9, 4.2, 1.1);
const IRON = new THREE.Color(10, 7.8, 0.1);
const BLADE = new THREE.Color(0.2, 0.36, 0.05);
const AIR = new THREE.Color(0.7, 0.8, 1);
const MOTE = new THREE.Color(0.5, 3.4, 2.2);

/** Everything the car throws up behind it. */
export class Effects {
  private puffs = new Puffs();
  private sparks = new Streaks(true);
  private bits = new Streaks(false);
  private skids = new Skids();
  private flames = new Flames();
  private glow = new Glow();
  private owed = { smoke: 0, dust: 0, spray: 0, air: 0, wake: 0, motes: 0, strikes: 0 };
  private wheels: Wheels | null = null;

  constructor(
    private world: World,
    model: CarModel,
  ) {
    this.board(model);
    world.scene.add(this.puffs.mesh, this.sparks.mesh, this.bits.mesh, this.skids.mesh, this.glow.group);
  }

  /** From now on they are this car's. */
  board(model: CarModel) {
    this.wheels = model.build.wheels;
    this.flames.mount(model.build.pipe);
    this.glow.mount(model.build.headlamp);
    model.body.add(this.flames.group, this.glow.beams);
  }

  relight() {
    const { lamps, bake } = this.world.mood;
    this.glow.set(lamps ? (bake === 'fog' ? 1.5 : 1) : 0, lamps ? (bake === 'fog' ? 2.2 : 0.75) : 0);
  }

  clear() {
    for (const e of [this.puffs, this.sparks, this.bits, this.skids]) e.clear();
  }

  /** No flame, no beams: the car is indoors. */
  rest() {
    this.flames.update(false, 1);
    this.glow.beams.visible = false;
  }

  /** A wall hit: sparks along it, a cloud of dust. */
  hit(car: Car, speed: number, nx: number, nz: number) {
    if (speed < 2.5) return;
    const x = car.x - nx * 1.0;
    const z = car.z - nz * 1.0;
    const n = Math.min(46, speed * 3.4);
    for (let i = 0; i < n; i++) {
      const r = () => Math.random() - 0.5;
      const v = 2 + speed * 0.35 * Math.random();
      this.sparks.add({ x: x + r() * 0.7, y: 0.35 + r() * 0.4, z: z + r() * 0.7, vx: nx * v + car.vx * 0.55 + r() * 5, vy: 1 + Math.random() * 4.5, vz: nz * v + car.vz * 0.55 + r() * 5, life: 0.3 + Math.random() * 0.6, width: 0.012, trail: 0.03, color: SPARK, gravity: 12, bounce: 0.4 });
    }
    for (let i = 0; i < Math.min(10, speed * 0.7); i++)
      this.puffs.add({ x: x + (Math.random() - 0.5), y: 0.3, z: z + (Math.random() - 0.5), vx: nx * 3 + (Math.random() - 0.5) * 4, vy: 1 + Math.random(), vz: nz * 3 + (Math.random() - 0.5) * 4, size: 0.5, grow: 1.6, life: 0.9, color: SMOKE, alpha: 0.4, weight: 0 });
  }

  /** `grinding`: nitro and drifting strike sparks from the wheels. */
  update(car: Car, dt: number, camera: THREE.Camera, grinding: boolean) {
    const eye = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
    this.flames.update(car.boosting, dt);
    const fx = -Math.sin(car.heading);
    const fz = -Math.cos(car.heading);
    const v = Math.abs(car.speed);
    const { wheels } = this;
    const rear = wheels ? [wheels.at.rl, wheels.at.rr] : [];
    const front = wheels ? [wheels.at.fl, wheels.at.fr] : [];
    const touching = [...rear, ...front].map(([left, , ahead]) => ({ x: car.x + fx * ahead + fz * left, z: car.z + fz * ahead - fx * left })); // the ground
    const moving = !car.shifting;
    const dry = car.wheelsOver === 0;

    const rubbing = moving && dry ? car.skid * (car.braking && car.drift < 0.3 ? 0.7 : 1) : 0;
    const digging = moving && dry && !car.paved && v > 5 ? Math.min(1, 0.25 + Math.abs(car.side) * 0.12 + (car.braking ? 0.4 : 0)) : 0;
    touching.forEach((w, i) => {
      const y = car.y;
      const { tread } = wheels!;
      if (car.paved) this.skids.press(i, w.x, w.z, y, tread, i < 2 || car.braking ? rubbing * 0.72 : rubbing * 0.35, RUBBER);
      else this.skids.press(i, w.x, w.z, y, tread + 0.005, i < 2 ? digging * 0.6 : 0, FURROW);
    });

    const emit = (key: keyof typeof this.owed, rate: number, make: () => void) => {
      this.owed[key] += rate * dt;
      while (this.owed[key] > 1) {
        this.owed[key]--;
        make();
      }
    };
    const r = () => Math.random() - 0.5;
    // Thrown up by a rear wheel, or blown out from under the saucer all round.
    const pick = () => {
      if (wheels) return { ...touching[Math.random() < 0.5 ? 0 : 1], out: [0, 0] };
      const a = Math.random() * Math.PI * 2;
      const [x, z] = [Math.cos(a), Math.sin(a)];
      return { x: car.x + x * 1.1, z: car.z + z * 1.1, out: [x * 2.6, z * 2.6] };
    };
    // The saucer has no tyres to burn: sliding, it sheds sparks of light from its rim.
    emit('motes', !wheels && rubbing > 0.25 ? 80 * rubbing * Math.min(1, v / 14) : 0, () => {
      const { x, z, out } = pick();
      this.sparks.add({ x: x + out[0] * 0.12, y: car.y + 0.45 + r() * 0.3, z: z + out[1] * 0.12, vx: car.vx * 0.3 + out[0] * 0.6 + r(), vy: 0.6 + Math.random() * 1.4, vz: car.vz * 0.3 + out[1] * 0.6 + r(), life: 0.45 + Math.random() * 0.5, width: 0.01, trail: 0.028, color: MOTE, gravity: -0.8, bounce: 0 });
    });
    // Iron on iron: every strike throws a handful, from any wheel, somewhere along the way of this frame.
    emit('strikes', grinding && moving && dry ? 45 * Math.max(car.boosting ? 1 : 0, car.drift) : 0, () => {
      const w = wheels ? touching[Math.floor(Math.random() * 4)] : pick();
      const ago = Math.random() * dt;
      for (let i = 0; i < 9; i++)
        this.sparks.add({ x: w.x - car.vx * ago, y: car.y + (wheels ? 0.06 : 0.4), z: w.z - car.vz * ago, vx: car.vx * (0.45 + Math.random() * 0.45) + r() * 7, vy: 0.5 + Math.random() * 4, vz: car.vz * (0.45 + Math.random() * 0.45) + r() * 7, life: 0.2 + Math.random() * 0.45, width: 0.009, trail: 0.03, color: IRON, gravity: 12, bounce: 0.4 });
    });
    emit('smoke', wheels && rubbing > 0.25 ? 70 * rubbing * Math.min(1, v / 14) : 0, () => {
      const w = pick();
      this.puffs.add({ x: w.x + r() * 0.3, y: 0.16, z: w.z + r() * 0.3, vx: car.vx * 0.22 + r() * 1.4, vy: 0.5 + Math.random() * 0.9, vz: car.vz * 0.22 + r() * 1.4, size: 0.35 + Math.random() * 0.25, grow: 1.7 + Math.random(), life: 0.9 + Math.random() * 0.8, color: SMOKE, alpha: 0.34 * rubbing, weight: -0.25 });
    });
    emit('dust', !car.paved && dry && moving && v > 4 ? 46 * Math.min(1, v / 18) : 0, () => {
      const w = pick();
      this.puffs.add({ x: w.x, y: 0.14, z: w.z, vx: car.vx * 0.3 + w.out[0] + r() * 1.8, vy: 0.7 + Math.random() * 1.1, vz: car.vz * 0.3 + w.out[1] + r() * 1.8, size: 0.35, grow: 1.5 + Math.random(), life: 0.9 + Math.random() * 0.9, color: EARTH, alpha: 0.26, weight: 0 });
      if (Math.random() < 0.6)
        this.bits.add({ x: w.x + r() * 0.3, y: 0.12, z: w.z + r() * 0.3, vx: car.vx * 0.45 + r() * 3, vy: 1.8 + Math.random() * 2.6, vz: car.vz * 0.45 + r() * 3, life: 0.6 + Math.random() * 0.4, width: 0.012, trail: 0.022, color: Math.random() < 0.75 ? BLADE : FURROW, gravity: 9, bounce: 0.1 });
    });
    if (car.wheelsOver > 0.4) {
      const strength = moving ? Math.min(1, v / 9) : 0.6;
      emit('spray', 34 + 60 * strength, () => {
        const a = Math.random() * Math.PI * 2;
        const [ox, oz] = [Math.cos(a), Math.sin(a) * 1.5];
        const x = car.x + -fz * ox + fx * oz;
        const z = car.z + fx * ox + fz * oz;
        this.puffs.add({ x, y: car.y + 0.05, z, vx: (x - car.x) * 1.8 + car.vx * 0.25, vy: 0.5 + Math.random() * 1.1, vz: (z - car.z) * 1.8 + car.vz * 0.25, size: 0.22, grow: 1.0, life: 0.55 + Math.random() * 0.35, color: SPRAY, alpha: 0.3 + 0.2 * strength, weight: 2.2 });
        if (Math.random() < 0.7) this.bits.add({ x, y: car.y + 0.05, z, vx: (x - car.x) * 2.6 + r() * 2 + car.vx * 0.3, vy: 1.4 + Math.random() * 2.4 * (0.4 + strength), vz: (z - car.z) * 2.6 + r() * 2 + car.vz * 0.3, life: 0.5, width: 0.014, trail: 0.03, color: SPRAY, gravity: 9.8, bounce: 0, alpha: 0.8 });
      });
      // Rings and froth on the water itself.
      emit('wake', car.y < WATER_Y * 0.7 ? 9 : 0, () => {
        const w = this.world.water.wake.pop()!;
        w.set(car.x - fx * 1.2, car.z - fz * 1.2, 0, 0.35 + 0.65 * strength);
        this.world.water.wake.unshift(w);
      });
    }
    for (const w of this.world.water.wake) w.z += dt;

    // Air rushing past at full tilt.
    const rush = car.boosting ? 1 : Math.max(0, (v - 42) / 30);
    emit('air', rush * 75, () => {
      const a = Math.random() * Math.PI * 2;
      const d = 2.4 + Math.random() * 5;
      const ahead = 14 + Math.random() * 16;
      const h = 1.2 + Math.sin(a) * d;
      if (h < 0.3) return;
      const x = car.x + fx * ahead + -fz * Math.cos(a) * d;
      const z = car.z + fz * ahead + fx * Math.cos(a) * d;
      this.sparks.add({ x, y: h, z, vx: -fx * 16, vy: 0, vz: -fz * 16, life: 0.4, width: 0.008, trail: 0.13, color: AIR, gravity: 0, bounce: 0, alpha: 0.2 });
    });

    this.puffs.update(dt, eye);
    this.sparks.update(dt);
    this.bits.update(dt);
  }

}
