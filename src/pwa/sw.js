/* The service worker: keeps the whole game on the device. The build (vite.config.ts) puts `const FILES = {...}` above
 * this: every file of this version with the digests of its contents, so one changed byte anywhere makes a new worker,
 * and that is how browsers notice a new version. */

const CACHE = 'bella-fast';
const BASE = new URL('./', self.location.href).pathname;
/** Kept under their contents' digest: what a new version shares with the old one is not downloaded again, a download
 *  cut short goes on where it stopped, and both versions live side by side until the old one is let go. */
const key = (path) => new URL(`${BASE}${path}?${FILES[path][0]}`, self.location.origin).href;

async function download() {
  const cache = await caches.open(CACHE);
  const missing = [];
  for (const path of Object.keys(FILES)) if (!(await cache.match(key(path)))) missing.push(path);
  const some = async () => {
    for (let path = missing.pop(); path; path = missing.pop()) {
      const res = await fetch(BASE + (path === 'index.html' ? '' : path), { cache: 'no-cache' });
      if (!res.ok) throw new Error(`${path}: ${res.status}`);
      const body = await res.arrayBuffer();
      // Not a hotel's login page, nor a file of the version that went live a second ago.
      const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256', body))].map((b) => b.toString(16).padStart(2, '0')).join('');
      if (!FILES[path].includes(digest.slice(0, 16))) throw new Error(`${path} is not the file of this version`);
      const headers = { 'content-type': res.headers.get('content-type') ?? 'application/octet-stream', 'content-length': String(body.byteLength) };
      await cache.put(key(path), new Response(body, { headers }));
    }
  };
  await Promise.all([some(), some(), some(), some()]);
}

async function tidy() {
  const cache = await caches.open(CACHE);
  const mine = new Set(Object.keys(FILES).map(key));
  for (const r of await cache.keys()) if (!mine.has(r.url)) await cache.delete(r);
}

self.addEventListener('install', (e) => e.waitUntil(download()));
// Takes over once no page uses the old version, or when the page says that now is a good time.
self.addEventListener('message', (e) => e.data === 'go' && self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(tidy()));

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== self.location.origin || !url.pathname.startsWith(BASE)) return;
  const path = e.request.mode === 'navigate' ? 'index.html' : url.pathname.slice(BASE.length);
  if (!Object.hasOwn(FILES, path)) return;
  e.respondWith(caches.open(CACHE).then((c) => c.match(key(path))).then((kept) => kept ?? fetch(e.request)));
});
