import { boxDist, type Box, type Course } from './course';
import { clamp, inside, lineDist, type XZ } from './geom';

export const WATER_Y = -0.45;
const POND_BANK = 3.5;
const STREAM_BANK = 2.5;

export interface WaterShape {
  pond: readonly XZ[];
  stream: readonly XZ[];
  streamHalf: number;
  /** Where a street crosses on solid ground. */
  culverts?: readonly Box[];
}

/** The banks and the surface as the car rides them. art/zona.py's water_depth_t() digs the same shape into the ground. */
export function waterCourse({ pond, stream, streamHalf, culverts = [] }: WaterShape): Pick<Course, 'height' | 'wet'> {
  const bounds = (line: readonly XZ[], m: number) => {
    const x = line.map((p) => p[0]);
    const z = line.map((p) => p[1]);
    return [Math.min(...x) - m, Math.max(...x) + m, Math.min(...z) - m, Math.max(...z) + m];
  };
  const pondBox = bounds(pond, POND_BANK);
  const streamBox = bounds(stream, streamHalf + STREAM_BANK);
  const near = (b: number[], x: number, z: number) => x > b[0] && x < b[1] && z > b[2] && z < b[3];
  /** How far down a bank: 0 on the flat ground, 1 from the waterline on. */
  const down = (x: number, z: number): number => {
    let t = 0;
    if (near(streamBox, x, z)) t = 1 + (streamHalf - lineDist(x, z, stream)) / STREAM_BANK;
    if (t < 1 && near(pondBox, x, z)) t = Math.max(t, inside(x, z, pond) ? 1 : 1 - lineDist(x, z, pond, true) / POND_BANK);
    if (t > 0 && culverts.some((c) => boxDist(c, x, z) < 0)) return 0;
    return clamp(t, 0, 1);
  };
  return {
    height: (x, z) => {
      const t = down(x, z);
      return t && WATER_Y * t ** 1.5;
    },
    wet: (x, z) => down(x, z) >= 1,
  };
}
