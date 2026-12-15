# Local rig-c installation

Installed in `tools/rig-animation/`, isolated from the production renderer dependencies and system Bun:

| Package | Pinned version |
| --- | --- |
| @rig-c/core | 3.13.0 |
| @rig-c/play | 1.32.0 |
| bun | 1.4.5 |

package-lock.json pins registry integrity hashes. The compiler and independent player use their own core; no @esotericsoftware/Spine runtime, paid service, model API or account is installed. Preserve upstream licence notices. Use original Rio artwork, never the upstream reference/example art as production content.

## Commands from the project root

```bash
npm run rigc --prefix tools/rig-animation -- --version
npm run rigc --prefix tools/rig-animation -- --help
npm run check --prefix tools/rig-animation
npm run skills --prefix tools/rig-animation
```

The wrapper always uses the pinned local Bun, leaving system Bun unchanged. Reinstall reproducibly with `npm ci --prefix tools/rig-animation`; the native platform Bun package supplies the binary. Skill links point into these pinned packages, not a transient npx cache.

Six project skills are linked for Codex under .agents/skills/ and Claude under .claude/skills/: rigc, rigc-rigging, rigc-motion, rigc-face, rigc-ingest, rig-play. They can be discovered on the next turn/session. Read the corresponding installed SKILL.md and core docs before authoring; use the shipped docs matching the installed version.

## Build and play

```bash
npm run rigc --prefix tools/rig-animation -- build \
  --rig /absolute/character.rig.json \
  --motion /absolute/character.motion.json \
  --images /absolute/parts \
  --out /absolute/new-build \
  --profile rig-play
```

Build gates run automatically; do not bypass failures. The independent player loads skeleton.model.json plus its actual texture dependencies, not Spine skeleton.json. Browser import source is tools/rig-animation/node_modules/@rig-c/play/dist/index.js; serve its relative JS chunks locally too. Use RigPlayer.play/seek/frame with deterministic timestamps; call draw() after seek() because seeking poses without drawing and dispose player before assets. No CDN or remote inference is needed for playback.

The published core-only CLI in this version refuses standalone `validate` despite some upstream documentation suggesting it is available: official Spine round-trip validation/preview commands need the separate runtime, which is deliberately absent. `build --profile rig-play` runs its core gate and reports official parser assertions as SKIP. Use the private player for browser previews; do not install the official runtime to silence a SKIP.

`npm run check` creates a temporary synthetic transparent test part, compiles its two-bone animation under the rig-play profile, checks the browser player moves and seeks deterministically, rejects external playback network calls and checks no official Spine runtime is installed. Test files/browser/server are cleaned up. This is installation evidence, not a Rio rig, animation-quality approval or an episode render.

## Current integration boundary

Compiler, skills and independent browser player are installed, and layered scenes accept `kind: "rig"` layers that play a built rig under HyperFrames capture. Rio's rig is a draft (see below); installation alone does not provide missing limb art or new motion presets. Keep HyperFrames required for eventual capture/final composition and never claim installation alone completes that adapter.

For future rig work: resolve the shared catalog first, prepare only missing production parts with hidden overlap art, build a reusable Rio rig and reviewed motions, and register results in assets/animation-library/. Keep original character master, historical episodes and TTS/cache/quota settings intact. No new paid model/services are authorized by this installation.

## Rio V2.0 rig (draft, REVIEW_REQUIRED)

`assets/animation-library/rio-v2.0/rig/` holds a first skeletal rig built only from Rio's existing production art; no image generation or paid service was used.

- Parts: `scripts/build_rio_rig_parts.mjs` cuts `poses/neutral-draft.png` and `parts/body.png` into pants, torso, head and, per arm, upper arm / forearm / hand. Arms are the solid regions where the two images differ; the rest is cut by line with a few pixels of overlap. At rest the stack reproduces the pose (about 4% of pixels differ, mostly thin outline noise between the two source images).
- Specs: `scripts/build_rio_rig.mjs --out <dir>` writes `rio.rig.json`, `rio.motion.json` and `images/` (parts and trimmed eye/mouth overlays). 10 bones, 11 slots. Build it with the command in "Build and play" using `--profile rig-play`; the gate was 19 measured / 0 failed / 34 skipped.
- Motions: `idle` (breathing, sway, blink), `talk` (nod, mouth cycle, blink). Arms are never keyed: bending them exposed cut edges, so they ride the torso at the original pose. Eyes and mouth are attachment swaps (`eyes_closed/half`, `mouth_*`) on the head bone.
- Playback evidence: `node tools/rig-animation/play-rio.mjs --animation talk --fps 30 --out <frames>` loads `skeleton.model.json` in the independent player and writes transparent PNG frames with no requests outside loopback. It is also handy for looking at a motion without rendering a scene.

Lip-sync: scenes can list voice files in `rig_lipsync`; the mouth then follows the recording (engine/references/scene-generation.md). A 6 s test with a real TTS clip rendered through HyperFrames showed the mouth openness per frame tracking the schedule (closed, small, round and wide averaged about 71, 242, 330 and 487 dark pixels in the mouth box). It is a loudness heuristic, so it will not match specific phonemes.

Known limits (also in `character.json` under `rig`): arms are not animated (bending them from the flat art exposed cut edges, so they stay in the original pose and move only with the torso), legs are one static piece (no gait), the hand is one part (no fingers), no eyebrow or gaze control, and fixed three-quarter facing. The rig has been looked at in stills only; motion quality and identity review are NOT_REVIEWED. Scenes can play the rig through the layered-scene adapter (`kind: "rig"`, see engine/references/scene-generation.md); a 6 s test scene with three animations rendered through HyperFrames 0.10.41 (1080x1920, CFR30, 180 frames). Motion and identity review of the result are still NOT_REVIEWED.
