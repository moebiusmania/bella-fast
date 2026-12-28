# AAA Lighting Pass Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Big-budget mid-afternoon lighting for Bella Fast (sky IBL, contrasty sun, stable shadows, AO/bloom/grade post chain, per-surface material tuning) without changing the Pixar models or art style.

**Architecture:** Lighting values live in one preset object in a new `src/lighting.ts`, which also builds the lights and a PMREM environment from the existing sky dome. A new `src/post.ts` owns the EffectComposer chain (HDR target with depth-stencil so the water stencil cut keeps working). `main.ts` renders through `Post` instead of `renderer.render`.

**Tech Stack:** TypeScript, three.js 0.187 (WebGLRenderer + `three/addons/postprocessing`), Vite, Bun tests.

**Spec:** `docs/superpowers/specs/2026-12-12-aaa-lighting-design.md`

## Global Constraints

- Keep the Pixar look and all models; no new models, no photoreal textures.
- No new npm dependencies; three addons only. No WebGPU/TSL.
- The stencil cut of the ground over the basins and the planar water reflection must keep working.
- Target 60 fps at 1080p on a decent desktop GPU; `?quality=low` fallback.
- Physics/sim untouched; `bun test` and `bun run build` pass.
- Mid-afternoon: sun elevation 40–50°. Night is out of scope, but lighting values sit in one preset so it can be added.
- Not a git repo: "commit" steps are replaced by running `bun test && bun run build`.

## Review Focus

1. Water basins: the ground must stay cut over the pond/stream with the composer on (stencil in the HDR target), and AO must not draw a dark band over the water. → Task 3 screenshot check at the pond.
2. Window resize: the composer, GTAO and bloom resize with the window. → Task 3 step resizes and re-screenshots.
3. Shadow shimmer while driving: the sun-follow snaps to shadow texels. → `snapToTexel` test in Task 1.
4. Track mode (`?mode=track`) and both camera views look right, not only the open map. → Task 5 screenshot set.
5. `?quality=low` actually runs without GTAO. → `parseQuality` test in Task 3 and a low-quality screenshot.

## File Structure

- Create `src/lighting.ts`: preset, sun direction, lights, shadow follow, sky environment.
- Create `src/post.ts`: composer chain, grade/vignette shader, quality switch.
- Create `src/carlook.ts`: car GLB material tuning at load.
- Modify `src/world.ts`: use `lighting.ts`; export the sky mesh; tune circuit/scenery materials.
- Modify `src/town.ts`: building, glass, sign, yard material tuning.
- Modify `src/paint.ts`: `groundMaterial` gains roughness variation.
- Modify `src/main.ts`: wiring (env, post, sun follow, resize).
- Create `src/render.test.ts`: pure-function tests.
- Screenshot helper (scratchpad, not repo): `chrome-headless-shell` at `~/.cache/ms-playwright/chromium_headless_shell-1255/*/chrome-headless-shell --headless --use-gl=angle --enable-unsafe-swiftshader --window-size=1600,900 --virtual-time-budget=15000 --screenshot=<out.png> <url>` against `bun run dev`. Add `?shot=x,z,heading` handling only if a fixed pose is needed (debug-only URL param in `main.ts`, placing the car via `car.place`).

---

### Task 1: Lighting preset, lights and shadow follow

**Files:**
- Create: `src/lighting.ts`
- Modify: `src/world.ts:57-69` (replace hemisphere + sun setup), `src/main.ts:56,131-132` (sun follow)
- Test: `src/render.test.ts`

**Interfaces:**
- Produces:
  - `interface LightingPreset { sunColor: string; sunIntensity: number; sunElevationDeg: number; sunAzimuthDeg: number; hemiSky: string; hemiGround: string; hemiIntensity: number; envIntensity: number; exposure: number; fog: { color: string; near: number; far: number } }`
  - `const AFTERNOON: LightingPreset`
  - `sunDirection(p: LightingPreset): THREE.Vector3` — unit vector toward the sun (azimuth measured from north = −z, clockwise toward east = +x).
  - `snapToTexel(v: number, texel: number): number` — `Math.round(v / texel) * texel`.
  - `buildLights(scene: THREE.Scene, p: LightingPreset): SunRig` where `class SunRig { readonly light: THREE.DirectionalLight; follow(x: number, z: number): void }`. Shadow: mapSize 4096, ortho half-extent 45 m, near 1, far 200, `PCFSoftShadowMap` (set in main), radius ignored. `follow` positions sun at `target + dir * 100` with the target snapped to the shadow texel (`2 * 45 / 4096`) in light space.
- Consumes: nothing.

- [ ] **Step 1: Write failing tests** in `src/render.test.ts`:
  - `sunDirection(AFTERNOON)` has length 1 (±1e-6) and `asin(y)` in degrees between 40 and 50.
  - `snapToTexel(1.234, 0.1)` ≈ 1.2; `snapToTexel(-0.06, 0.1)` ≈ -0.1; `snapToTexel(5, 0.25)` === 5.
- [ ] **Step 2:** `bun test src/render.test.ts` → FAIL (module not found).
- [ ] **Step 3: Implement `src/lighting.ts`.** Starting values (tune in Task 5): sun `#fff4e2` intensity 4.2, elevation 45°, azimuth chosen so the sun is behind-left of the default start heading (side/back light) and matches the panorama's brighter side; hemi sky `#bcd8f2`, ground `#5d7a45`, intensity 0.45; envIntensity 0.9; exposure 1.0; fog = current `HORIZON`, 260, 900. Snap in light space: project the target onto the light's right/up axes, snap each, rebuild.
- [ ] **Step 4:** Wire it: `buildWorld` calls `buildLights(scene, AFTERNOON)` and returns `sun: SunRig`; fog from preset; `main.ts` replaces the `SUN_DIR` lines with `sun.follow(car.x, car.z)`, sets `renderer.shadowMap.type = THREE.PCFSoftShadowMap`, `renderer.toneMappingExposure = AFTERNOON.exposure`.
- [ ] **Step 5:** `bun test && bun run build` → all pass.

### Task 2: Sky environment (IBL) and car materials

**Files:**
- Modify: `src/world.ts:29-55` (extract `skyDome(): THREE.Mesh`, exported), `src/main.ts:41-43`
- Create: `src/carlook.ts`
- Modify: `src/lighting.ts`

**Interfaces:**
- Consumes: `AFTERNOON.envIntensity` (Task 1).
- Produces:
  - `skyDome(): THREE.Mesh` in `world.ts` (the existing sphere + shader, unchanged behaviour).
  - `skyEnvironment(renderer: THREE.WebGLRenderer, sky: THREE.Mesh): THREE.Texture` in `lighting.ts`: puts a *clone* of the dome in a temporary scene and returns `new PMREMGenerator(renderer).fromScene(tmp, 0, 0.1, 2000).texture` (far must exceed the dome's 1500 m radius); disposes the generator. Must be called after the sky texture has loaded (await `TextureLoader.loadAsync` in `skyDome`'s caller, so `buildWorld` becomes async or the texture is passed in — implementer's choice, keep `main.ts` top-level await).
  - `tuneCarLook(root: THREE.Object3D): void` in `carlook.ts`: by material name — `Paint`: clearcoat 1, clearcoatRoughness 0.08, envMapIntensity 1.2; `Chrome`/`Mirror`: metalness 1, envMapIntensity 1.4; `Hubcap`: metalness 0.85; `Glass`: roughness 0.02, envMapIntensity 1.5; `Lamp`/`TailLight`/`Indicator`: roughness 0.05; `Tire`/`Rubber`: roughness 0.85; `Black`/`Bumper`/`Plastic_*`: leave base, roughness +0.05 cap 1. Called in `main.ts` right after the GLB loads.

- [ ] **Step 1:** Implement `skyDome`, `skyEnvironment`; in `main.ts` replace RoomEnvironment with `scene.environment = skyEnvironment(renderer, sky)`, `scene.environmentIntensity = AFTERNOON.envIntensity`; remove the RoomEnvironment import.
- [ ] **Step 2:** Implement `tuneCarLook` and call it.
- [ ] **Step 3:** `bun test && bun run build` → pass. Screenshot open mode: car paint shows sky reflection (blue top, horizon band), not grey room panels.

### Task 3: Post-processing chain

**Files:**
- Create: `src/post.ts`
- Modify: `src/main.ts` (render + resize), `index.html`/`style.css` only if the CSS speed-blur must stay above the canvas (it should, unchanged)
- Test: `src/render.test.ts`

**Interfaces:**
- Consumes: renderer, scene, camera from `main.ts`.
- Produces:
  - `type Quality = 'high' | 'low'`; `parseQuality(search: string): Quality` (`'low'` only for `quality=low`).
  - `class Post { constructor(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: THREE.PerspectiveCamera, quality: Quality); setSize(w: number, h: number): void; render(dt: number): void }`.
- Chain, in order:
  1. Composer target: `new THREE.WebGLRenderTarget(w*dpr, h*dpr, { type: HalfFloatType, samples: quality === 'high' ? 4 : 0, stencilBuffer: true, depthTexture })` with `depthTexture.format = DepthStencilFormat`, `type = UnsignedInt248Type`. Pass it to `new EffectComposer(renderer, target)`.
  2. `RenderPass(scene, camera)`.
  3. `GTAOPass(scene, camera, w, h, { depthTexture: target.depthTexture })` (no normal texture → normals reconstructed from depth; the ground isn't re-rendered without its stencil cut). High only. Radius ~0.6, `blendIntensity` ~0.8; tune in Task 5.
  4. `UnrealBloomPass(size/2, strength 0.35, radius 0.5, threshold 1.0)` — threshold above 1 in linear HDR so only glints/lamps/nitro bloom.
  5. Grade `ShaderPass`: uniforms `lift`, `gamma`, `gain` (vec3), `saturation`, `vignette`; slight cool lift, warm gain, saturation 1.08, vignette 0.25. Operates pre-tone-map in linear.
  6. `OutputPass` (does ACES + sRGB; the renderer's own `toneMapping` stays set, OutputPass reads it).
- Pitfall to verify: renderer MSAA (`antialias: true`) no longer applies to the composer target — the `samples` above replaces it; set `antialias: false` on the renderer.

- [ ] **Step 1: Failing test:** `parseQuality('?quality=low') === 'low'`, `parseQuality('?mode=track') === 'high'`, `parseQuality('') === 'high'`.
- [ ] **Step 2:** `bun test src/render.test.ts` → FAIL.
- [ ] **Step 3:** Implement `src/post.ts`; in `main.ts` create `post`, call `post.render(dt)` instead of `renderer.render`, `post.setSize` in the resize handler; `compileAsync` stays.
- [ ] **Step 4:** `bun test && bun run build` → pass.
- [ ] **Step 5: Visual check** (screenshots): (a) open mode default view, (b) car placed beside the pond — ground still cut over water, no dark AO band on the water, reflection visible, (c) after resizing the window to 1000×700, image fills and isn't blurry/offset, (d) `?quality=low` renders without AO.

### Task 4: Surface materials

**Files:**
- Modify: `src/paint.ts:63-81` (`groundMaterial`), `src/town.ts:52-60,441-460`, `src/world.ts` (circuit, gantry, barriers, trees, clouds)

**Interfaces:**
- Consumes: nothing new.
- Produces: `groundMaterial(map, tile, dry, params, gloss = 0)` — new optional `gloss` (0..1): in the shader, `roughnessFactor *= 1 - gloss * smoothstep(.4, .8, bfFbm(vWorldP.xz * .05))` so patches of the surface catch the sun (worn asphalt). Existing callers unchanged except the asphalt (gloss 0.35, roughness 0.8, color slightly darker for contrast with lines/curbs).

Targets (tune visually):
- Buildings: walls roughness 0.85, envMapIntensity 0.5. Glass: roughness 0.05, metalness 0.6, emissive intensity 0.1 (was 0.35 — now the sky reflection carries it), envMapIntensity 1.5. Sign faces roughness 0.4.
- Yards/concrete: roughness 0.95. Mud verge: unchanged.
- Circuit: curbs roughness 0.35 (painted gloss), edge lines 0.45, barriers roughness 0.4 metalness 0.3 (painted steel), gantry posts metalness 0.5 roughness 0.35.
- Trees: crowns roughness 0.9 + envMapIntensity 0.3 so they don't go plasticky; clouds keep `fog:false`, emissive lowered to 0.15 if they bloom.

- [ ] **Step 1:** Implement `gloss` in `groundMaterial` and apply the targets.
- [ ] **Step 2:** `bun test && bun run build` → pass.
- [ ] **Step 3:** Screenshots open + track: asphalt, concrete, glass, curbs, barriers distinguishable; glass shows sky; no surface blown out by bloom.

### Task 5: Tune and verify

**Files:** values in `src/lighting.ts`, `src/post.ts`, materials touched above.

- [ ] **Step 1:** Screenshot set: open/track × chase/low camera (Tab view via `?cam=1` debug param if needed) × high/low quality, plus the pond. Adjust sun azimuth/intensity, hemi, exposure, AO, bloom, grade until: shadow sides clearly darker and cool, sunlit sides warm but not orange (mid-afternoon), no crushed blacks, fog still melts into the panorama horizon.
- [ ] **Step 2:** Frame-time check: open `bun run dev` in the user's browser; HUD fps (`#hud-fps`) ≥ 60 at 1080p high. If not, reduce GTAO to half resolution or bloom levels first. (Headless swiftshader fps is not representative — ask the user to confirm.)
- [ ] **Step 3:** `bun test && bun run build` → pass. Update `CLAUDE.md` Architecture "Scene building" paragraph with `lighting.ts`/`post.ts` in one or two sentences.
