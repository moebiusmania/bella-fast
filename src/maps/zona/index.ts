import { OpenCourse, type Box, type Course, type Pose, type Post, type Street } from '../../sim/course';
import { headingAlong, smooth, type XZ } from '../../sim/geom';
import { Track } from '../../sim/track';
import { waterCourse } from '../../sim/water';
import planJson from './plan.json';
import streetsJson from './streets.json';
import traceJson from './trace.json';

/** The industrial zone: streets, water and fence traced from drafts/zona_industriale_map.png, all the rest planned by art/plan.py. */
export type Spot = readonly [x: number, z: number, yaw: number];
export type Thing = readonly [kind: string, x: number, z: number, yaw: number, detail: number];

export interface Plan {
  rect: readonly [x: number, z: number, w: number, d: number];
  yards: readonly Box[];
  drives: readonly Box[];
  bridges: readonly Box[];
  props: readonly Thing[]; // detail: which tint
  fence: readonly Thing[];
  trees: readonly Thing[]; // detail: scale
  lamps: readonly Spot[];
  poles: readonly Spot[];
  delineators: readonly Spot[];
  signs: readonly (readonly [kind: string, x: number, z: number, yaw: number])[];
  solids: { boxes: readonly Box[]; posts: readonly Post[] };
}

export const plan = planJson as unknown as Plan;

const px = (p: number[]): XZ => [(p[0] - traceJson.origin[0]) * traceJson.scale, (p[1] - traceJson.origin[1]) * traceJson.scale];
const xz = (p: number[]): XZ => [p[0], p[1]];

export const REGION = traceJson.region.map(xz);
export const POND = smooth(traceJson.pond.map(xz), true, 2);
export const STREAM = smooth(traceJson.stream.map(xz), false, 2);
export const STREAM_HALF = 6;
const street = (half: number) => (line: number[][]): Street => ({ line: line.map(px), half });
export const STREETS: readonly Street[] = [...streetsJson.main.map(street(streetsJson.mainHalf)), ...streetsJson.side.map(street(streetsJson.sideHalf))];
const [cx, cz] = px(streetsJson.circle.center);
export const CIRCLE = { x: cx, z: cz, inner: streetsJson.circle.inner, outer: streetsJson.circle.outer };

export type Mode = 'open' | 'track';

export interface Level {
  mode: Mode;
  course: Course;
  track: Track | null;
  start: Pose;
}

/** How far behind the line the car waits. */
export const GRID = 14;

export function buildLevel(mode: Mode): Level {
  const track = new Track(streetsJson.circuit.map(px));
  if (mode === 'track') return { mode, course: track, track, start: track.poseAt(-GRID) };
  // The tarmac of the circuit's hairpins is there in both modes.
  const course = new OpenCourse({
    streets: [...STREETS, { line: [...track.pts.filter((_, i) => i % 3 === 0), track.pts[0]], half: 7 }],
    rings: [CIRCLE],
    yards: [...plan.yards, ...plan.drives],
    boxes: plan.solids.boxes,
    posts: [...plan.solids.posts, [CIRCLE.x, CIRCLE.z, 0.6]],
    water: waterCourse({ pond: POND, stream: STREAM, streamHalf: STREAM_HALF, culverts: plan.bridges }),
    fence: REGION,
  });
  const [a, b] = [px([632, 590]), px([634, 566])]; // the road in from the south, looking at the fork
  const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
  const back = 18;
  return { mode, course, track: null, start: { x: b[0] - ((b[0] - a[0]) / d) * back, z: b[1] - ((b[1] - a[1]) / d) * back, heading: headingAlong(b[0] - a[0], b[1] - a[1]) } };
}
