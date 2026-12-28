import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { gunzipSync } from 'node:zlib';
import { defineConfig, type Plugin } from 'vite';

/** Writes sw.js, with the list of everything the build made and what public/ holds: see src/pwa/sw.js. */
function offline(): Plugin {
  let out = '';
  const digest = (b: Buffer) => createHash('sha256').update(b).digest('hex').slice(0, 16);
  return {
    name: 'offline',
    apply: 'build',
    configResolved: (c) => void (out = resolve(c.root, c.build.outDir)),
    closeBundle() {
      const paths = readdirSync(out, { recursive: true, withFileTypes: true })
        .filter((f) => f.isFile() && f.name !== 'sw.js')
        .map((f) => join(f.parentPath, f.name))
        .sort();
      const files = paths.map((p) => {
        const b = readFileSync(p);
        // Some servers unpack the .bin files on the way: then these are the bytes that arrive.
        const packed = b[0] === 0x1f && b[1] === 0x8b;
        return [p.slice(out.length + 1).replaceAll('\\', '/'), packed ? [digest(b), digest(gunzipSync(b))] : [digest(b)]];
      });
      writeFileSync(join(out, 'sw.js'), `const FILES = ${JSON.stringify(Object.fromEntries(files), null, 1)};\n${readFileSync(join(import.meta.dirname, 'src/pwa/sw.js'), 'utf8')}`);
    },
  };
}

export default defineConfig({ plugins: [offline()] });
