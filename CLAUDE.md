# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Bella Fast: an arcade racing game in the browser (TypeScript + three.js, Vite, Bun), set in Italy's Po Valley, driving a small Fiat Panda-style car (or a Defender-style off-roader or, as a joke, a UFO). The look is that of an animated film (Pixar-like): soft luminous daylight, fat rounded shapes, pastel sheds. The first (and so far only) map is a fictional industrial zone; more Po Valley maps may follow, so keep map-specific data in `src/maps/<map>/` and out of general code. Interface text is Italian.

## Saving tokens

Use rtk and caveman as much as possible:

- **rtk** condenses shell output automatically. Batch related commands into one Bash call. Use `rtk bypass <cmd>` only when a condensed result is unusable (empty when output was expected, contradicting its exit code, or garbled).
- **caveman** (MCP): before pulling large text or tool output into context, pass it through `caveman_compress`. Re-encode uniform JSON arrays with `caveman_toon_encode`. To get back dropped detail, call `caveman_retrieve` with the `ccr_` handle, adding a query to fetch only the needed part.
- Read only the lines you need (offset/limit, `sg`, `jq`) rather than whole files. Never open `src/maps/zona/plan.json` or `trace.json` whole.

## Commands

```sh
bun run dev                     # Vite dev server
bun run build                   # tsc --noEmit + vite build (type check is part of the build)
bun test                        # headless tests: sim, session, rig, touch and tilt, pace, music
bun test -t 'nitro'             # run a single test by name pattern
bun run art                     # lists what can be rebuilt: car, protector, ufo, garage, town, light [mood], all (Blender + Python)
python3 scripts/gen_icon.py     # the app's icons, from the car's Blender file -> public/icons
bun run export:car              # models/car1_3d.blend -> models/car1.glb -> the game's car
python3 scripts/extract_map.py  # drafts/zona_industriale_map.png -> src/maps/zona/trace.json; then bun run art all
```

URL parameters: `?car=protector|ufo`, `?mode=track`, `?light=day|morning|afternoon|night|fog` (these preselect in the menu), `?quality=low|high` (tablets and phones get `low` by themselves), `?fps` (frame rate and pixels per CSS pixel). For debugging: `?drive` skips the menus, `?pose=x,z,heading` starts the car anywhere, `?eye=x,y,z,tx,ty,tz` holds the camera still. In dev, `window.stats` has draw calls, triangles, the screen and `ready`, for scripted screenshots.

## Architecture

**The town is planned once, in `art/`, and shared.** `art/plan.py` decides where every building, tree, lamp and fence stands and writes `src/maps/zona/plan.json`. The game reads it for collisions, the minimap and the instanced things; Blender reads it to model and light the town. So what the car hits is what is drawn. After changing it, rebuild `town` and `light`.

**World coordinates.** Metres on the XZ plane, x = east, z = south. Forward is `(-sin heading, -cos heading)`. Streets and circuit (`streets.json`) are hand-written in pixels of the map image (1.6 m/px, origin (900, 380)); `trace.json` and `plan.json` are **generated**, don't edit them. `src/maps/zona/index.ts` turns all that into `buildLevel(mode)`: the `Course` to drive on, the `Track` if there is one, the start.

**`src/sim/`: pure simulation, no renderer.** `Car.step(dt, drive, course)` moves a point with a heading over a `Course` (`paved`, `contact`, `height`, `wet`): `Track` (circuit and barriers, `project()` for laps and autopilot) or `OpenCourse` (streets, yards, building boxes, posts, fence, water). At the waterline the car stops 1 s, folds its wheels flat and hovers at reduced speed until it is back on flat ground. Speeds on the dial are `SHOWN_KMH` times the simulated m/s.

**`src/game/`**: `session.ts` is one drive (fixed substeps, countdown, laps, best lap in localStorage, rescue) and is tested headless; `rig.ts` springs, wheels and steering from the car's state (`drive()`), or the saucer's floating and banking (`float()`); `camera.ts` three views (close, high, cockpit) that stay out of buildings; `attract.ts` the title's film (the autopilot laps, TV cameras follow); `input.ts` keyboard, gamepad and fingers as one `Drive` plus one-shot `Press`es; `touch.ts` the stick, and the things already on screen that fingers use (dial = nitro, map = pause, car = horn, road = look around, two taps = view): add no buttons; `tilt.ts` the gyroscope, added to the stick, level = how it is held on setting off; `audio.ts` synthesises every sound, created at the first key or click, and plays the music: one tune in the menus, the radio's station from the loading picture to the end of the drive, pauses included. Its volume is set on the pause screen.

**The cars.** HOBBY-T, PROTECTOR and UFO drive the same: `src/sim/` doesn't know which one it is, and they share the best lap. They differ in `BUILDS` (`src/render/carmodel.ts`: parts, seat, lamps, exhausts, wheels and their springs, voice, how far off the camera stays; `wheels: null` is the saucer) and `CARS` in `src/ui/menu.ts` (names, words, paints, order). `Rig`, `Effects`, `Sound` and `ChaseCamera` read the build and never ask for a name. A new car: a build script, a line in `art/` and `make.sh`, an entry in each of the two tables.

**`src/main.ts`** is the state machine and the frame. Screens: `loading`, `title`, `garage`, `track`, `drive`, `pause` (`src/ui/menu.ts`: DOM in `index.html`, spatial focus with arrows or pad). The car model is one object that moves between the world and the garage scene; `world.shine()` must run after the garage has used the shared light uniforms.

**`src/render/`: how it is lit.** Indirect light (sky, bounces, street lamps) is baked in Cycles by `art/light.py`: per vertex for the town, as a picture of the ground for everything that stands on it, one bake each for day, night and fog. Live light is only the sun or moon (own cascaded shadow maps, `shadows.ts`), the headlights, tail lamps and nitro. `shade.ts` holds the shared uniforms `U` and `finish(material, surface)`, which patches three's materials to use the baked light; every material goes through it. Don't add three lights or `envMapIntensity` tweaks. Moods (sky, sun, haze, lift, grade) are in `moods.json`, read by the bake too: `lift`, `grade` and `clouds` can be tuned live, but `sun*`, `elevation`, `azimuth` and the sky values need `bun run art light`. Daylight must stay soft and luminous like the painted panoramas in `skyboxes/`.

- `world.ts` puts it together. Layers: 0 seen, 1 casts shadows, 2 mirrored in the water.
- `pack.ts` reads `public/zona/*.bin` (written by `art/pack.py`). Light packs match the town vertex by vertex: repack both together.
- `crowd.ts` draws repeated things in steps of detail; what is seen and what casts shadows are separate meshes, each culled for its own purpose; `leaves.ts`, `grass.ts`, `clouds.ts`, `water.ts` do the soft parts.
- `post.ts`: HDR with MSAA, ambient occlusion, motion blur (not on the car), depth of field (garage), bloom, sun shafts, grade, Khronos neutral tone mapping. `low` drops the costly ones.
- `pace.ts`: in `low`, the picture's sharpness follows the frame rate (0.8 to all of the screen's pixels, aiming at 50-60 fps). A tablet has no other setting: keep it automatic.
- `src/fx/`: smoke, dust, spray, skid marks, sparks, nitro flames, lamp cones.

**The app** (`src/pwa/`): `sw.js` keeps every file of the build on the device under its digest; `vite.config.ts` writes the list into `dist/sw.js`, so any changed file is a new version and only that file is downloaded. `app.ts` looks for new versions (start, coming back, network back) and applies them on the title screen only, never during a drive. Not active in `bun run dev`. Service worker and gyroscope need https (or localhost).

**Interface** (`src/ui/`): made of Italian road furniture. Direction signs are buttons, the car's name is a number plate, conditions are postcards (`scripts/postcards.sh` makes them from `?eye` screenshots). Sizes use the `--u` unit. Fonts: Lilita One for the logo and big numbers, Barlow Condensed for the rest; the other `@fontsource` packages are read by `art/glyphs.py` for the shop signs.

**Tests** encode the design invariants: circuit corners wider than the barrier offset and sections never touching; an autopilot laps without hitting barriers; braking, reverse and nitro; reversing over the line doesn't count a lap; every street connects and the start is on tarmac; the car stops at walls and the fence; hovering on the water; countdown, best lap and rescue; tunes sharing the radio take turns. Changing roads or car constants should keep these passing.

## Assets

- `models/`: `car1_3d.blend` is the car's source (`*.py` build and animate it), `car1.glb` its export, `trees/*.glb` the tree shapes. `art/car.py` and `art/trees.py` turn them into what the game loads. `ufo_build.py` builds `ufo.blend` from nothing (edit the script, not the file: `blender -b --factory-startup -P models/ufo_build.py`, then `bun run art ufo`); `art/ufo.py` bakes it. `protector_build.py` builds `protector.blend` the same way (then `bun run art protector`); the shapes both scripts are made of are in `models/shapes.py`. What the cars share in the bake, the table of materials included, is in `art/hero.py`. The game draws front faces only: a face turned inside out looks right in Blender and is a hole in the game.
- `art/build/` holds intermediate results (about 300 MB, all rebuilt by `bun run art all`); `art/pack.py` needs them.
- `scripts/gen_textures.py`, `gen_skyboxes.py`, `gen_loading.py` make ground textures, sky panoramas (PNG masters for the bake, WebP copies for the game) and loading paintings through a local ComfyUI at `localhost:8188`; `gen_asphalt.py` is procedural.
- `drafts/` holds concept art, the map image and the original loading paintings; `renders/` preview GIFs; `prompts/` music-generation prompts for the soundtrack.
- `music/` holds the soundtrack, made with Suno from `prompts/suno/` and imported by `src/game/audio.ts`. A new station: a file there, a line in `TUNES` (`src/game/audio.ts`) with where it starts again, on the beat (a new recording needs a new one), and a line in `RADIO` (`src/ui/menu.ts`).
- Modifiers ("Modificatori" on the track screen) are in `MODIFIERS` (`src/ui/menu.ts`); any number can be on, and the screen only says how many. The first, `duel`, takes the radio over: `Sound.music()` given several tunes runs them side by side and fades from one to the next every `TURN` seconds. The second, `sparks`, has `Effects.update()` strike yellow sparks from the wheels (the saucer's rim) with nitro and drifting.
