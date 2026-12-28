import { CIRCLE, plan, POND, REGION, STREAM, STREAM_HALF, STREETS, type Level } from '../maps/zona';
import type { XZ } from '../sim/geom';

/** The zone as a drawn map. */
const [X0, Z0, W, H] = plan.rect;

function trace(g: OffscreenCanvasRenderingContext2D | CanvasRenderingContext2D, line: readonly XZ[], closed = false) {
  g.beginPath();
  line.forEach(([x, z], i) => (i ? g.lineTo(x, z) : g.moveTo(x, z)));
  if (closed) g.closePath();
}

function draw(level: Level): OffscreenCanvas {
  const c = new OffscreenCanvas(W, H);
  const g = c.getContext('2d')!;
  g.translate(-X0, -Z0);
  g.lineJoin = g.lineCap = 'round';
  g.fillStyle = '#8fbb5f';
  g.fillRect(X0, Z0, W, H);
  trace(g, REGION, true);
  g.fillStyle = '#b5d684';
  g.fill();
  trace(g, POND, true);
  g.fillStyle = '#5db3d6';
  g.fill();
  trace(g, STREAM);
  g.strokeStyle = '#5db3d6';
  g.lineWidth = STREAM_HALF * 2;
  g.stroke();
  const box = ([x, z, yaw, hw, hd]: readonly [number, number, number, number, number], color: string, grow = 0) => {
    g.save();
    g.translate(x, z);
    g.rotate(-yaw);
    g.fillStyle = color;
    g.fillRect(-hw - grow, -hd - grow, 2 * (hw + grow), 2 * (hd + grow));
    g.restore();
  };
  for (const y of [...plan.yards, ...plan.drives]) box(y, '#d9d3c4');
  const paved = (width: number, color: string) => {
    g.strokeStyle = color;
    for (const s of STREETS) {
      trace(g, s.line);
      g.lineWidth = s.half * 2 + width;
      g.stroke();
    }
    g.beginPath();
    g.arc(CIRCLE.x, CIRCLE.z, (CIRCLE.inner + CIRCLE.outer) / 2, 0, Math.PI * 2);
    g.lineWidth = CIRCLE.outer - CIRCLE.inner + width;
    g.stroke();
  };
  paved(8, '#fbfaf4');
  paved(1, '#6b7080');
  const large = plan.solids.boxes.filter(([, , , hw, hd]) => hw * hd > 25);
  const tones = ['#e79a8d', '#f0c98a', '#8fc7bd', '#b7a6d6', '#8fb7dc'];
  large.forEach((b, i) => {
    box([b[0] + 2, b[1] + 2, b[2], b[3], b[4]], 'rgb(27 33 64 / 0.25)');
    box(b, tones[i % tones.length]);
  });
  if (level.track) {
    trace(g, level.track.pts, true);
    g.strokeStyle = '#1b2140';
    g.lineWidth = 19;
    g.stroke();
    g.strokeStyle = '#ffc72c';
    g.lineWidth = 13;
    g.stroke();
    const [x, z] = level.track.pts[0];
    const [tx, tz] = level.track.dir[0];
    trace(g, [[x - tz * 14, z + tx * 14], [x + tz * 14, z - tx * 14]]);
    g.strokeStyle = '#e2382a';
    g.lineWidth = 7;
    g.stroke();
  }
  return c;
}

/** Turns with the car, which stays a little below the middle. */
export class Minimap {
  private g: CanvasRenderingContext2D;
  private paper: OffscreenCanvas | null = null;
  private turn = 0;

  constructor(private canvas: HTMLCanvasElement) {
    this.g = canvas.getContext('2d')!;
  }

  set(level: Level) {
    this.paper = draw(level);
  }

  update(x: number, z: number, heading: number, speed: number) {
    if (!this.paper) return;
    const { g } = this;
    const s = this.canvas.width;
    const zoom = (s / 460) * (1.25 - 0.4 * Math.min(1, Math.abs(speed) / 52));
    this.turn = heading;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.fillStyle = '#8fbb5f';
    g.fillRect(0, 0, s, s);
    g.translate(s / 2, s * 0.62);
    g.save();
    g.rotate(this.turn);
    g.scale(zoom, zoom);
    g.drawImage(this.paper, X0 - x, Z0 - z);
    g.restore();
    const k = s / 460;
    g.beginPath();
    g.moveTo(0, -24 * k);
    g.lineTo(17 * k, 18 * k);
    g.lineTo(0, 8 * k);
    g.lineTo(-17 * k, 18 * k);
    g.closePath();
    g.fillStyle = '#e2382a';
    g.strokeStyle = '#fbfaf4';
    g.lineWidth = 7 * k;
    g.lineJoin = 'round';
    g.stroke();
    g.fill();
  }

  /** The whole map, for the postcard's stamp. */
  static stamp(canvas: HTMLCanvasElement, level: Level) {
    const g = canvas.getContext('2d')!;
    const lines = level.track ? [level.track.pts] : STREETS.map((s) => s.line);
    const all = lines.flat();
    const lo = [Math.min(...all.map((p) => p[0])), Math.min(...all.map((p) => p[1]))];
    const hi = [Math.max(...all.map((p) => p[0])), Math.max(...all.map((p) => p[1]))];
    const { width: w, height: h } = canvas;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.fillStyle = level.track ? '#e2382a' : '#2f8f5b';
    g.fillRect(0, 0, w, h);
    g.fillStyle = '#fbfaf4';
    g.textAlign = 'center';
    g.font = `700 40px 'Barlow Condensed', sans-serif`;
    g.fillText('ITALIA', w / 2, 44);
    g.font = `400 40px 'Lilita One', sans-serif`;
    g.fillText('L. 400', w / 2, h - 16);
    const k = Math.min((w - 36) / (hi[0] - lo[0]), (h - 140) / (hi[1] - lo[1]));
    g.translate(w / 2, h / 2 + 2);
    g.scale(k, k);
    g.translate(-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2);
    g.lineJoin = g.lineCap = 'round';
    g.strokeStyle = '#fbfaf4';
    g.lineWidth = (level.track ? 7 : 4) / k;
    for (const l of lines) {
      trace(g, l, !!level.track);
      g.stroke();
    }
  }
}
