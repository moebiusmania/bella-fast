import * as THREE from 'three';

const loader = new THREE.TextureLoader();

export async function picture(url: string, set: Partial<THREE.Texture> = {}): Promise<THREE.Texture> {
  const t = await loader.loadAsync(url);
  Object.assign(t, set);
  return t;
}

/** A repeating picture of a surface. */
export const tiled = (url: string, colorSpace: string = THREE.SRGBColorSpace) =>
  picture(url, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, anisotropy: 8, colorSpace });

/** Square layers stacked in one tall picture, as an array texture. */
export async function layers(url: string, anisotropy = 8): Promise<THREE.DataArrayTexture> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  const im = await createImageBitmap(await res.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
  const c = new OffscreenCanvas(im.width, im.height);
  const g = c.getContext('2d', { willReadFrequently: true })!;
  g.drawImage(im, 0, 0);
  const t = new THREE.DataArrayTexture(new Uint8Array(g.getImageData(0, 0, im.width, im.height).data.buffer), im.width, im.width, im.height / im.width);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.magFilter = THREE.LinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = anisotropy;
  t.needsUpdate = true;
  return t;
}
