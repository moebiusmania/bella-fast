import { expect, test } from 'bun:test';

/** Stands in for the browser's audio: nodes that remember what they were wired to and told. */
class Param {
  value = 0;
  setTargetAtTime(v: number) {
    this.value = v;
  }
}
type Node = Record<string, any>;
const sources: Node[] = [];
let now = 0;
const node = (): Node => {
  const n: Node = { connect: (to: Node) => (n.to = to), start: (at: number) => (n.at = at), stop: (at: number) => (n.end = at), setPeriodicWave() {} };
  return new Proxy(n, { get: (t, k: string) => (k in t ? t[k] : (t[k] = new Param())) });
};
globalThis.AudioContext = class {
  sampleRate = 100;
  state = 'running';
  get currentTime() {
    return now;
  }
  decodeAudioData = async (data: ArrayBuffer) => ({ tune: data.byteLength });
  createBuffer = () => ({ getChannelData: () => new Float32Array(1) });
  createPeriodicWave = () => ({});
  createGain = node;
  createOscillator = node;
  createBiquadFilter = node;
  createWaveShaper = node;
  createDynamicsCompressor = node;
  createBufferSource = () => {
    const s = node();
    sources.push(s);
    return s;
  };
} as unknown as typeof AudioContext;
globalThis.localStorage ??= { getItem: () => null, setItem() {} } as unknown as Storage;

const { Sound } = await import('./audio');

test('two tunes on the radio start together and are heard 30 s each, in turns', async () => {
  const fetched = globalThis.fetch;
  globalThis.fetch = (async () => new Response('x')) as unknown as typeof fetch;
  const sound = new Sound();
  const others = sources.length; // the noises
  const radio = () => sound.music('dance', 'punk');
  const heard = () => sources.slice(others).map((s) => s.to.gain.value);
  now = 12; // it takes a while to load: the turns are counted from the first note
  radio();
  await Bun.sleep(5);
  globalThis.fetch = fetched;

  const [dance, punk] = sources.slice(others);
  expect(dance.at).toBe(punk.at);
  const at = (t: number) => {
    now = 12 + t;
    radio();
    return heard();
  };
  expect(at(0)).toEqual([1, 0]);
  expect(at(29.9)).toEqual([1, 0]);
  expect(at(30.1)).toEqual([0, 1]);
  expect(at(59.9)).toEqual([0, 1]);
  expect(at(60.1)).toEqual([1, 0]);
  expect(sources.length).toBe(others + 2); // never begun again

  sound.music();
  expect([dance.end, punk.end].every((t) => t > now)).toBe(true);
});
