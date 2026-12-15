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

Compiler, skills and independent browser player are installed. Rio's existing partial-shoulder production descriptor is preserved; this installation does not magically provide missing limb art, a full character rig or new motion presets. The existing producer still renders DOM/GSAP layers; a rig-c model-to-HyperFrames scene adapter is not wired yet. Keep HyperFrames required for eventual capture/final composition and never claim installation alone completes that adapter.

For future rig work: resolve the shared catalog first, prepare only missing production parts with hidden overlap art, build a reusable Rio rig and reviewed motions, and register results in assets/animation-library/. Keep original character master, historical episodes and TTS/cache/quota settings intact. No new paid model/services are authorized by this installation.
