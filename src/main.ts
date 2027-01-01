import * as THREE from 'three';
import '@fontsource/lilita-one/latin-400.css';
import '@fontsource/barlow-condensed/latin-600.css';
import '@fontsource/barlow-condensed/latin-700.css';
import '@fontsource/barlow-condensed/latin-700-italic.css';
import './ui/style.css';
import { Effects } from './fx/effects';
import { Attract } from './game/attract';
import { Sound } from './game/audio';
import { ChaseCamera } from './game/camera';
import { Input, type Press } from './game/input';
import { Rig } from './game/rig';
import { Session } from './game/session';
import { Tilt } from './game/tilt';
import { plan, type Mode } from './maps/zona';
import * as app from './pwa/app';
import { CarModel, lamps, type CarName, carNames } from './render/carmodel';
import { Garage } from './render/garage';
import { moodFromUrl, type MoodName } from './render/moods';
import { Pace } from './render/pace';
import { Post } from './render/post';
import { depthMaterial } from './render/surface';
import { World, type Quality } from './render/world';
import { autopilot } from './sim/autopilot';
import { boxDist, type Box } from './sim/course';
import { ease, headingAlong } from './sim/geom';
import { clock, Hud } from './ui/hud';
import { Menu, type Action } from './ui/menu';

// ?quality=low|high  ?light=day|morning|afternoon|night|fog  ?mode=track  ?car=protector|ufo  ?fps
// To look into something: ?pose=x,z,heading skips the menus and puts the car there; ?eye=x,y,z,tx,ty,tz holds the camera.
const q = new URLSearchParams(location.search);
const numbers = (name: string) => q.get(name)?.split(',').map(Number);
// Tablets and phones get the light way of drawing by themselves. iPads call themselves Macs, but no Mac takes fingers.
const handheld = navigator.maxTouchPoints > 1 && /Mac|iPad|iPhone|Android/.test(navigator.userAgent);
const quality: Quality = q.get('quality') === 'low' || (handheld && q.get('quality') !== 'high') ? 'low' : 'high';
const pace = new Pace(devicePixelRatio); // the light way also trades sharpness for a steady frame rate
const pose = numbers('pose');
const eye = numbers('eye');
const straightIn = q.has('drive') || !!pose || !!eye;
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

let sound: Sound | null = null;
let ready = false;
const tilt = new Tilt();
const input = new Input(handheld ? 'touch' : 'keyboard', tilt);
const hud = new Hud();
const menu = new Menu({ car: carNames.find((n) => n === q.get('car')) ?? 'hobby', mode: q.get('mode') === 'track' ? 'track' : 'open', light: moodFromUrl(q) ?? 'day' }, act);
menu.muted(Sound.muted);
menu.music = Sound.volume;
menu.tilting(tilt.on);
menu.tiltable(tilt.there);
app.installable((on) => menu.installable(on));
menu.full(false);
// iPhones never let a page do it, and the installed game does it by itself.
menu.fullable(document.fullscreenEnabled && !matchMedia('(display-mode: fullscreen)').matches);

/** Sound starts with the first key, click or button. */
function wake() {
  sound ??= new Sound();
  sound.wake();
  hush();
}
/** Tells it where we are. */
function hush() {
  sound?.place(!inGarage && world.mood.name === 'night', !inGarage);
}
// Lifting a finger counts as asking for sound; putting it down does not.
for (const e of ['keydown', 'pointerdown', 'pointerup'] as const) window.addEventListener(e, () => ready && wake());

const canvas = document.querySelector<HTMLCanvasElement>('#view')!;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
renderer.info.autoReset = false;
// A tablet may take the graphics away while we are out of sight, and with them all that was drawn once for good.
canvas.addEventListener('webglcontextrestored', () => location.reload());
const post = new Post(renderer, quality);
const chase = new ChaseCamera();
const attract = new Attract();
const showroom = new THREE.PerspectiveCamera(34, 16 / 9, 0.1, 100);

const world = await World.load(renderer, quality, (v) => menu.progress(v * 0.85));
await world.setMood(menu.light);
menu.progress(0.93);
const garage = await Garage.load(renderer, world.sky.environment!, `${import.meta.env.BASE_URL}zona/garage.bin`);
world.shine(); // loading the garage lit it
const cars = Object.fromEntries(carNames.map((n) => [n, new CarModel(n, world.models, depthMaterial())])) as Record<CarName, CarModel>;
let model = cars[menu.car];
let rig = new Rig(model);
const fx = new Effects(world, model);
model.paint(menu.paint);
post.carSize.set(...model.build.size);
let session: Session;
let inGarage = false;
let parked: Session['car']; // what stands in the garage: never driven
let spin = 0.62; // how the car stands on the turntable
let swing = 0.35; // and how fast it turns
let busy = false; // changing scene

// ---------------------------------------------------------------- changing scene

/** Puts the car on the road of a mode. */
function enter(mode: Mode) {
  if (inGarage) {
    garage.leave();
    inGarage = false;
    world.shine();
  }
  world.scene.add(model.object);
  if (world.level.mode !== mode) {
    world.setMode(mode);
    world.redrawShadows();
  }
  session = new Session(world.level);
  if (pose) session.car.place({ x: pose[0], z: pose[1], heading: pose[2] });
  rig.still();
  rig.update(session.car, 0); // the model stands where the car does, even if nothing moves it after (reduced motion)
  fx.clear();
  fx.relight();
  chase.settle(session.car);
  post.cut();
}

function toGarage() {
  if (inGarage) return;
  inGarage = true;
  garage.enter(model);
  for (const l of [lamps.head, lamps.tail, lamps.brake]) l.value = 0;
  // Wheels down and straight, whatever the car was up to.
  parked = new Session(world.level).car;
  rig.still();
  rig.update(parked, 0);
  fx.rest();
  post.cut();
}

/** Another car takes the place of the one on the turntable. */
function swap(name: CarName) {
  const old = model;
  model = cars[name];
  old.object.parent!.add(model.object);
  old.object.removeFromParent();
  rig = new Rig(model);
  rig.update(parked, 0);
  fx.board(model);
  post.carSize.set(...model.build.size);
}

/** Darkens, changes, lights up again. */
async function change(to: () => void | Promise<void>) {
  if (busy) return;
  busy = true;
  fading = 1;
  await wait(260);
  await to();
  fading = 0;
  busy = false;
}
let fading = 0;
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const frames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));

async function light(name: MoodName) {
  if (world.mood.name !== name) await world.setMood(name);
}

async function title() {
  await light(moodFromUrl(q) ?? 'day');
  enter('track');
  attract.restart();
  hush();
  menu.show('title');
  freshen();
}

/** A new version starts here, where nothing is lost by it. */
function freshen() {
  if (menu.screen === 'title' && app.renew()) menu.news('Nuova versione: si riparte!');
}

async function drive() {
  menu.load();
  await frames(); // so the painting shows before the work starts
  const shown = performance.now();
  await light(menu.light);
  menu.progress(0.6);
  enter(menu.mode);
  hud.map.set(world.level);
  menu.progress(1);
  if (!straightIn) await wait(Math.max(0, 900 - (performance.now() - shown)));
  hush();
  hud.start(!!session.laps);
  keysFor = 14;
  tilt.level();
  menu.show('drive');
}
let keysFor = 0; // seconds the list of keys stays up

function act(a: Action) {
  if (a === 'music') return sound?.turn(menu.music);
  if (busy) return;
  const s = menu.screen;
  if (a === 'mute') {
    sound?.mute(!Sound.muted);
    menu.muted(Sound.muted);
    return;
  }
  if (a === 'tilt') {
    tilt.toggle();
    menu.tilting(tilt.on);
    return;
  }
  if (a === 'install') return menu.news(app.install());
  if (a === 'full') {
    if (document.fullscreenElement) void document.exitFullscreen();
    // Some browsers don't count a gamepad's button as asking.
    else document.documentElement.requestFullscreen({ navigationUI: 'hide' }).then(() => menu.news(), () => menu.news('Per lo schermo intero serve un clic o la tastiera'));
    return;
  }
  if (a === 'back') sound?.back();
  else sound?.confirm();
  if (a === 'next') {
    if (s === 'title') void change(() => (toGarage(), hush(), menu.news(), menu.show('garage')));
    else if (s === 'garage') menu.show('track');
    else if (s === 'track') {
      if (input.device === 'touch') void tilt.ask();
      void change(drive);
    }
  } else if (a === 'back') {
    if (s === 'garage') void change(title);
    else if (s === 'track') menu.show('garage');
  } else if (a === 'resume') resume();
  else if (a === 'rescue') {
    rescue();
    resume();
  }
  else if (a === 'restart') {
    void change(() => {
      enter(menu.mode);
      hud.start(!!session.laps);
      resume();
    });
  } else if (a === 'menu') void change(title);
}

function resume() {
  tilt.level();
  menu.show('drive');
}

/** Back on the road. */
function rescue() {
  session.rescue();
  rig.still();
  chase.settle(session.car);
  post.cut();
}

function press(p: Press) {
  wake();
  const s = menu.screen;
  if (s === 'drive') {
    if (p === 'view') {
      chase.next();
      post.cut();
    } else if (p === 'recenter') chase.recenter();
    else if (p === 'horn') sound?.horn(model.build.voice);
    else if (p === 'reset') rescue();
    else if (p === 'pause' && !busy) menu.show('pause');
    return;
  }
  if (s === 'loading' || busy) return;
  if (p === 'confirm') menu.confirm();
  else if (p === 'pause' || p === 'back') {
    if (menu.close()) sound?.back();
    else act(s === 'pause' ? 'resume' : 'back');
  }
  else if (p === 'up' || p === 'down' || p === 'left' || p === 'right') {
    if (menu.move(p)) sound?.move();
  }
}

// Turning the car by hand in the garage.
let hand = 0;
window.addEventListener('pointermove', (e) => {
  const by = e.clientX - hand;
  hand = e.clientX;
  if (!inGarage || !e.buttons) return;
  spin += by * 0.008;
  swing = by * 0.05;
});
window.addEventListener('pointerdown', (e) => (hand = e.clientX));
document.addEventListener('visibilitychange', () => {
  if (document.hidden && menu.screen === 'drive') menu.show('pause');
  if (document.hidden) sound?.sleep();
  else sound?.wake();
});
// Full screen, the browser keeps Esc to leave it: ask for it back, it is our pause. Where it isn't given, leaving pauses.
document.addEventListener('fullscreenchange', () => {
  const on = !!document.fullscreenElement;
  menu.full(on);
  if (on) void (navigator as { keyboard?: { lock?(keys: string[]): Promise<void> } }).keyboard?.lock?.(['Escape']).catch(() => {});
  else if (menu.screen === 'drive') menu.show('pause');
});

// ---------------------------------------------------------------- the frame

/** Buildings near the car, for the camera to keep out of. */
let near: Box[] = [];
function clear(x: number, z: number) {
  return near.every((b) => boxDist(b, x, z) > 0.35);
}

const counter = q.has('fps') ? document.getElementById('fps')! : null;
if (counter) counter.hidden = false;
let last = performance.now();
let time = 0;
let boost = 0;
let beam = 0;
const dark = new THREE.Vector3(0, 1, 0);

function frame(stamp: number) {
  requestAnimationFrame(frame);
  const real = (stamp - last) / 1000;
  const dt = Math.min(0.05, Math.max(0.0001, real));
  last = stamp;
  time += dt;
  for (const p of input.presses()) press(p);
  menu.device(input.device);

  if (!busy) pace.update(real);
  const dense = quality === 'low' ? Math.min(devicePixelRatio, pace.scale) : devicePixelRatio;
  if (counter) counter.textContent = `${pace.fps.toFixed(0)} fps · ${dense}x`;
  const w = Math.round(innerWidth * dense);
  const h = Math.round(innerHeight * dense);
  if (post.size.x !== w || post.size.y !== h) {
    renderer.setSize(w, h, false);
    post.resize(w, h);
  }
  post.fade += (fading - post.fade) * ease(fading ? 16 : 7, dt);
  const s = menu.screen;
  sound?.level(s === 'drive' && !busy ? 1 : 0);
  // The radio comes on with the loading picture, and stays on in the pause.
  sound?.music(...(!Sound.volume ? [] : s === 'title' || s === 'garage' || s === 'track' ? (['menu'] as const) : menu.playing));
  renderer.info.reset();
  if (inGarage) showGarage(dt);
  else if (s !== 'loading') showRoad(s, dt);
  if (import.meta.env.DEV) Object.assign(window, { stats: { calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, screen: s, dt, car: session.car, ready: s !== 'loading' && !busy && post.fade < 0.02 } });
}

function lens(c: THREE.PerspectiveCamera, shift: number) {
  const { x: w, y: h } = post.size;
  c.aspect = w / h;
  // Moves the subject aside, to leave room for the words.
  if (shift && w > h) c.setViewOffset(w, h, -w * shift, 0, w, h);
  else c.clearViewOffset();
  c.updateProjectionMatrix();
  c.updateMatrixWorld();
}

function paint(scene: THREE.Scene, camera: THREE.PerspectiveCamera, toSun: THREE.Vector3, dt: number) {
  post.begin();
  renderer.render(scene, camera);
  post.toCar.copy(model.object.matrixWorld).invert();
  post.render(camera, toSun, dt, time);
}

function showGarage(dt: number) {
  const { lookX } = input.read();
  swing += ((calm ? 0 : 0.35) - swing) * ease(1.2, dt);
  spin += (swing + lookX * 2.4) * dt;
  if (menu.car !== model.name) swap(menu.car);
  model.paint(menu.paint);
  if (!calm) rig.update(parked, dt); // the saucer hovers here too
  garage.turn(model, spin);
  const c = showroom;
  // The choice of road is made at the same bench: the camera only steps aside.
  const aside = menu.screen === 'track' ? 1 : 0;
  look += (aside - look) * ease(3.2, dt);
  c.position.set(3.3 - 1.9 * look, 1.45 + 0.35 * look, 6.0 - 0.5 * look);
  c.lookAt(-0.2 - 1.2 * look, 0.95 + 0.25 * look, -0.4);
  c.fov = post.size.x < post.size.y ? 58 : 40;
  lens(c, 0.06 * (1 - look));
  model.object.updateMatrixWorld();
  post.look = garage.look;
  post.motion = false;
  post.speed = post.boost = 0;
  post.focus.set(6.2 - 3.4 * look, 0.35 + 0.65 * look);
  paint(garage.scene, c, dark, dt);
}
let look = 0;

function showRoad(s: typeof menu.screen, dt: number) {
  const { car, level } = session;
  const film = s === 'title';
  const still = s === 'pause';
  const c = input.read();
  const drive = film ? autopilot(car, level.track!) : c;
  if (!still && !(film && calm)) {
    const e = session.update(dt, drive);
    if (!film) tell(e, dt);
    const hit = car.takeHit();
    if (hit.speed > 0) {
      const f = -(hit.nx * -Math.sin(car.heading) + hit.nz * -Math.cos(car.heading));
      const r = -(hit.nx * Math.cos(car.heading) - hit.nz * Math.sin(car.heading));
      fx.hit(car, hit.speed, hit.nx, hit.nz);
      rig.hit(Math.min(16, hit.speed), f, r);
      chase.jolt(Math.min(0.9, hit.speed / 14));
      if (!film) {
        sound?.hit(hit.speed);
        input.rumble(hit.speed / 14, 0.4, 160);
      }
    }
    if (!film) {
      const folding = car.shifting;
      if (folding && !wasFolding) sound?.fold(model.build.voice);
      wasFolding = folding;
      if (car.boosting) input.rumble(0.15, 0.45, 60);
      else if (car.skid > 0.5) input.rumble(0, car.skid * 0.3, 60);
      sound?.update({ speed: car.speed, throttle: c.throttle, skid: car.wheelsOver ? 0 : car.skid, boosting: car.boosting, paved: car.paved, over: car.wheelsOver, inside: chase.inside, voice: model.build.voice }, dt);
    }
    rig.update(car, dt);
  }
  sound?.ambience(dt);
  boost += ((car.boosting ? 1 : 0) - boost) * ease(car.boosting ? 9 : 4, dt);

  const cam = film ? attract.camera : chase.camera;
  if (film) {
    if (calm) {
      const f = headingAlong(1, 0) + car.heading;
      cam.position.set(car.x + Math.sin(f) * 6, 1.3, car.z + Math.cos(f) * 6);
      cam.lookAt(car.x, 0.8, car.z);
    } else if (attract.update(car, level.track!, dt)) post.cut();
    lens(cam, 0.19);
  } else {
    near = plan.solids.boxes.filter((b) => Math.hypot(b[0] - car.x, b[1] - car.z) < Math.hypot(b[3], b[4]) + 18);
    lens(cam, 0);
    chase.update(car, model, c, boost, still ? Math.min(dt, 0.0001) : dt, clear);
  }
  if (eye) {
    cam.position.set(eye[0], eye[1], eye[2]);
    cam.lookAt(eye[3], eye[4], eye[5]);
    cam.updateMatrixWorld();
  }
  model.seeThrough(!film && chase.inside && !eye);

  const lit = world.mood.lamps ? 1 : 0;
  beam += (lit - beam) * ease(6, dt);
  lamps.head.value = beam;
  lamps.tail.value = lit;
  model.object.updateMatrixWorld();
  model.shine(beam);
  if (!still) fx.update(car, dt, cam, !film && menu.sparks);
  world.update(cam, model.object.position, time);
  post.look = world.mood.grade;
  post.motion = !still && !calm;
  post.focus.y = 0;
  post.speed = film ? 0 : Math.min(1, Math.abs(car.speed) / 52);
  post.boost = film ? 0 : boost;
  paint(world.scene, cam, world.mood.toSun, still ? 0.016 : dt);
  if (!film) hud.update(car, session.laps, session.best, session.now, dt);
}
let wasFolding = false;

/** Puts what happened into words and sounds. */
function tell(e: ReturnType<Session['update']>, dt: number) {
  if (e.count !== undefined) {
    hud.shout(e.count ? String(e.count) : 'Via!', e.count ? 0.95 : 1.1);
    sound?.count(!e.count);
  }
  if (e.lap) {
    hud.shout(e.lap.best ? `Record! ${clock(e.lap.time)}` : clock(e.lap.time), 2.6, true);
    sound?.lap(e.lap.best);
  }
  if (keysFor > 0 && (keysFor -= dt) <= 0) hud.hideKeys();
}

// ---------------------------------------------------------------- off we go

enter(straightIn ? menu.mode : 'track');
renderer.compile(world.scene, chase.camera);
menu.progress(1);
await document.fonts.ready;
if (straightIn) await drive();
else await title();
post.fade = 1;
ready = true;
requestAnimationFrame(frame);
void app.keep((what) => {
  if (what === 'newer') freshen();
  else menu.news('Scaricato: si gioca anche senza rete');
});
