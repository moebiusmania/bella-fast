/** The game as an app: kept on the device, played without a network, brought up to date by itself. */

const OFTEN = 20 * 60e3; // ms between looks for a new version
const IOS = /iPad|iPhone/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

let newer: ServiceWorker | null = null;

/** Keeps a copy, and looks for new versions: on starting, on coming back to the game, on finding the network again.
 *  `tell` hears once when the first copy is complete, and whenever a newer one is ready to `renew`. */
export async function keep(tell: (what: 'offline' | 'newer') => void) {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return;
  const reg = await navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`, { updateViaCache: 'none' });
  const watch = (sw: ServiceWorker | null) => {
    if (!sw) return;
    const look = () => {
      if (sw.state === 'installed' && reg.active) {
        newer = sw;
        tell('newer');
      } else if (sw.state === 'activated' && sw !== newer) {
        void navigator.storage?.persist?.();
        tell('offline');
      }
    };
    sw.addEventListener('statechange', look);
    if (sw.state === 'installed') look();
  };
  watch(reg.waiting);
  watch(reg.installing);
  reg.addEventListener('updatefound', () => watch(reg.installing));

  let looked = Date.now();
  const look = (soon: boolean) => {
    if (!navigator.onLine || (!soon && Date.now() - looked < OFTEN)) return;
    looked = Date.now();
    reg.update().catch(() => {}); // no network after all
  };
  void look(true);
  window.addEventListener('online', () => look(true));
  document.addEventListener('visibilitychange', () => document.visibilityState === 'visible' && look(false));
}

/** Starts over with the newer version, if one is waiting. */
export function renew(): boolean {
  const sw = newer;
  if (!sw) return false;
  sw.addEventListener('statechange', () => sw.state === 'activated' && location.reload());
  sw.postMessage('go');
  return true;
}

interface Offer extends Event {
  prompt(): Promise<unknown>;
}
let offer: Offer | null = null;

/** Tells whether the game can still be put on the home screen. */
export function installable(show: (on: boolean) => void) {
  const already = matchMedia('(display-mode: standalone), (display-mode: fullscreen)').matches || (navigator as { standalone?: boolean }).standalone;
  show(IOS && !already);
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    offer = e as Offer;
    show(true);
  });
  window.addEventListener('appinstalled', () => show(false));
}

/** Installs it where a page may do so; elsewhere returns what to do by hand. */
export function install(): string | undefined {
  if (!offer) return 'Tocca Condividi, poi «Aggiungi alla schermata Home»';
  void offer.prompt();
  offer = null; // good for once
}
