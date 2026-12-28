# AAA lighting pass — design

> Superseded in part on 2026-12-22: daylight is now soft and luminous (matching the painted sky) instead of dramatic
> and contrasty, ambient comes only from the sky environment map, and shadows use three's `SunLight` cascades. See CLAUDE.md.

## Intent
Make Bella Fast's lighting and rendering feel like a big-budget racer while keeping the Pixar art style and all
existing models. Daytime, sunny **late afternoon** (sun ~30°, long shadows; warmer than mid-afternoon but not golden hour). Night is a later, separate iteration, so the
lighting setup should be easy to swap per time of day, but nothing night-specific is built now.

## Goals
- Dramatic, contrasty daylight: a clearly directional sun, real shadow contrast, readable form on buildings and car.
- Real reflections: car paint (already has clearcoat), glass, chrome, wet/smooth surfaces reflect the Po Valley sky,
  not three's generic RoomEnvironment.
- Materials read as distinct: asphalt, concrete, painted metal, glass, plastic, rubber, grass catch light differently.
- Cinematic finish: ambient occlusion, HDR bloom on bright highlights, colour grade, vignette, clean AA.

## Non-goals / anti-goals
- No new models, no art-style change, no photoreal textures. Pixar look stays.
- No WebGPU/TSL rewrite, no new npm dependencies (three addons only).
- Must not break the water: the stencil cut of the ground over the basins and the planar reflection keep working.
- Must stay smooth on a decent desktop GPU (target 60 fps at 1080p); effects get a quality fallback, not a cliff.
- Physics/sim untouched; `bun test` keeps passing.

## Approach (picked: A)
- **A. Lighting rebuild + post-processing on the WebGLRenderer** (chosen): sky-based IBL, rebalanced lights, better
  shadows, EffectComposer chain. Reuses all existing `onBeforeCompile` shader work.
- B. WebGPU renderer + TSL post (SSR/SSGI/TRAA): most advanced, but rewrites every custom shader (ground, water,
  town) and narrows browser support. Rejected: too much rewrite for gains the Pixar style doesn't need.
- C. Lights only, no post: cheap but lacks AO/bloom, doesn't reach the AAA feel. Rejected.

## Design
1. **Image-based lighting from the sky.** Render the existing sky dome (same shader) into a PMREM env map and use
   it as `scene.environment`, replacing RoomEnvironment. Car clearcoat, glass, chrome and water pick up the real sky.
2. **Light rebalance (mid-afternoon).** Sun ~40–50° elevation, neutral-warm white, much stronger; hemisphere fill
   cut way down so shadowed sides go cool and darker (sky-blue bounce, not flat). Sun azimuth chosen to
   agree with the bright side of the panorama and to give side/back light from the default chase camera.
   Lighting values live in one place (a per-time-of-day preset object) so night can be added later.
3. **Shadows.** Bigger and sharper single sun shadow following the car (higher-res map, wider frustum,
   texel-snapped to stop shimmering when driving), softer filtering. CSM is ruled out: its `setupMaterial`
   overwrites `onBeforeCompile`, which our ground/town/water materials depend on. Far-field contact darkening
   comes from AO instead.
4. **Post chain** (EffectComposer, half-float HDR target **with stencil + depth-stencil texture**, MSAA samples):
   RenderPass → GTAOPass (fed the composer's depth texture; normals reconstructed from depth, so the stencil-cut
   ground isn't re-rendered wrongly over the water) → UnrealBloomPass (high threshold: only sun glints,
   chrome, water sparkle, lamps, nitro) → colour grade + vignette (small custom ShaderPass: lift/gamma/gain,
   saturation, slight warm highlights / cool shadows) → OutputPass (ACES tone mapping + sRGB moves here).
   Reflector water and the sky keep rendering as today.
5. **Materials pass.** Tune roughness/metalness/envMapIntensity per surface so they separate: asphalt with
   subtle roughness variation (slightly glossier, darker worn tracks), concrete matte, building walls matte with
   glossier window glass now reflecting the sky, metal signage/posts/barriers semi-metallic, curbs painted-glossy.
   Car GLB materials adjusted at load (paint clearcoat/env strength, lamp lenses, chrome) — no re-export.
6. **Atmosphere.** Fog tuned to the new grade (keeps fading into the panorama horizon); optional slight
   aerial-perspective tint so distance reads.
7. **Quality.** One switch (`?quality=low`) drops AO and bloom resolution / disables AO for weaker machines.

## Left to the builder
Exact light intensities, grade curves, bloom/AO parameters, which materials get which roughness, and sun azimuth:
judged by screenshots in both modes (open + `?mode=track`) and both camera views.
