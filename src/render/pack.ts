/** Reads the packed geometry and light that art/pack.py writes (layout described there). */
type Arrays = { Int8: Int8Array; Uint8: Uint8Array; Int16: Int16Array; Uint16: Uint16Array; Uint32: Uint32Array; Float32: Float32Array };
type Entry = [type: keyof Arrays, start: number, count: number, width: number];

const TYPES = { Int8: Int8Array, Uint8: Uint8Array, Int16: Int16Array, Uint16: Uint16Array, Uint32: Uint32Array, Float32: Float32Array };

export type Numbers = Arrays[keyof Arrays];

export interface Pack<Head> {
  head: Head;
  has(name: string): boolean;
  get<T extends Numbers = Numbers>(name: string): T;
  width(name: string): number;
}

export async function loadPack<Head>(url: string, progress?: (share: number) => void): Promise<Pack<Head>> {
  const res = await fetch(url);
  if (!res.ok || !res.body) throw new Error(`${url}: ${res.status}`);
  const total = Number(res.headers.get('content-length')) || 0;
  let seen = 0;
  const counted = res.body.pipeThrough(
    new TransformStream<Uint8Array<ArrayBuffer>, Uint8Array<ArrayBuffer>>({
      transform(chunk, out) {
        seen += chunk.byteLength;
        if (total) progress?.(Math.min(1, seen / total));
        out.enqueue(chunk);
      },
    }),
  );
  let data = await new Response(counted).arrayBuffer();
  // Some servers unpack a .bin themselves when they send it with a gzip encoding: look at the bytes, not at the name.
  const start = new Uint8Array(data, 0, 2);
  if (start[0] === 0x1f && start[1] === 0x8b) data = await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  progress?.(1);
  const length = new DataView(data).getUint32(0, true);
  const { arrays, ...head } = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, length))) as { arrays: Record<string, Entry> } & Head;
  const body = 4 + length;
  const entry = (name: string) => {
    const e = arrays[name];
    if (!e) throw new Error(`${url} has no ${name}`);
    return e;
  };
  return {
    head: head as Head,
    has: (name) => name in arrays,
    get: <T extends Numbers>(name: string) => {
      const [type, at, count] = entry(name);
      return new TYPES[type](data, body + at, count) as unknown as T;
    },
    width: (name) => entry(name)[3],
  };
}
