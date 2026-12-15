---
name: inknarrative-director
description: Direct cinematic comic animated videos from stories, scripts or cvp/1 packages using reusable character/environment/motion assets, local animation, a consistent TTS narrator and timed quote highlights. Ships with the Rio Verse project and canonical Rio V2.0 references. Also exports the fixed prompt and validates production packages; setup and prompt export do not generate an episode.
---

# InkNarrative Director

This folder is one portable skill and its runtime. Resolve `<skill-root>` from this file, not a remembered path or the current working directory. Read [project.json](project.json) and [production guidance](docs/production.md); they own Rio's style, voice, renderer and output contract. Use the actual canonical master, metadata/guidelines and relevant story art. A story plus a video request invokes production; a setup, skill edit, prompt export or validation request does not authorize media generation.

## Default outcome

A narrated 90–120 second portrait episode, 1080×1920, CFR30, H.264/SDR BT.709, one configured Vietnamese TTS performer, captions and short quote highlights. Scene count follows measured narration/actions rather than a file quota. A suitable MP4 suffices; scene PNG is optional. Preserve imported masters, valid supplied media, completed episodes and private configuration/cache/quota ledger.

## Run from this skill

- Setup dependencies once: `python3 <skill-root>/scripts/setup.py --install`. Verify local tools with `--check`. No image/TTS APIs run during setup. Do not install paid services or the official Spine runtime to hide unavailable capabilities.
- Prompt only: `python3 <skill-root>/scripts/create_prompt.py --project-root <skill-root> [--story-file <story.txt>]`. The single current generated handoff/ is an input brief, not production media. Use `--asset-ids` to attach selected production dependencies instead of the whole library. Refresh this export after contract/reference changes and verify hashes; preserve a filled story on refresh.
- Engine: `python3 <skill-root>/engine/scripts/cvp.py --help`. Use fresh episode ids and explicit absolute --out directories for new work; resume the same workspace for repairs. Never use historical episodes as current defaults.

## Story to final

1. Shape narration, beats, emotions, actions and a few meaningful quotes. Include pauses and transitions in the target runtime. Keep final text as editable metadata, not painted into reusable assets.
2. Search the [shared catalog](assets/animation-library/library.json) before generation. Read [asset-library.md](engine/references/asset-library.md) for stable ids, style/version/variants, content dedup and review state. Reuse suitable clips, parts, expressions, motion presets and place/time/weather backgrounds; inspect REVIEW_REQUIRED candidates before creating duplicates. Generate/register only genuinely missing compatible states with actual available authorized tools, never a whole character per scene.
3. For skeletal work, read [rigging.md](docs/rigging.md) and the pinned upstream rigc/rigging/motion/face/player skills installed by setup. Use the project-local Bun wrapper. Compile parts and motion with --profile rig-play, inspect real renders and keep build gates. Independent player loads skeleton.model.json, not the official Spine export. Installation alone does not supply Rio's missing parts/full skeleton or a rig-player scene adapter; record those implementation gaps before claiming production readiness.
4. The existing [character descriptor](assets/animation-library/rio-v2.0/character.json) is a partial shoulder cutout with head-state overlays, not full elbow/wrist/finger/gait articulation. Reuse it within those capabilities; when extending it, preserve shared canvas/pivots and identity. Reference-sheet crops are not sprites or rig parts. Do not replace requested acting with camera/parallax/whole-body motion.
5. Follow [workflow.md](engine/references/workflow.md) for action coverage, configured TTS, measured timing, internal mix and final assembly. Lock one performer, obey FREE_ONLY, reuse compatible cache and stop on quota/configuration/uncertain-charge errors. Never change billing, recast, cut speech or hide insufficient footage with freezes.
6. Follow [scene-generation.md](engine/references/scene-generation.md) for sequential layer/action_sets/clip generation, checkpoints, cache and bounded retries. Agent-side prose/art authoring precedes the deterministic CLI. HyperFrames captures actual supported scenes; GSAP/Three.js alone is not HyperFrames. Clip reuse may bypass scene capture, not final renderer policy.
7. Highlight dialogue *keywords* with existing caption emphasis; short quote/kinetic overlays use scene.text timing/sync. Read [package-spec.md](engine/references/package-spec.md), [audio.md](engine/references/audio.md) and [renderers.md](engine/references/renderers.md) only for the stages needed. Keep source clips silent; final audio, captions and quotes are internal assembly work.
8. Validate actual technical output and target duration, then view/listen for identity, motion, contact, continuity, single-person voice, timing and readability. Record PASS/FAIL/NOT_REVIEWED truthfully. Apply targeted bounded repairs, preserve successes, and deliver final.mp4, captions/credits/QA. Export a source ZIP when useful/requested, with selected real dependencies; do not stop at a ZIP when asked for the finished film.

Use one agent and sequential scenes unless explicitly directed otherwise. Do not publish, push to GitHub, send messages or spend on new services merely because this skill is installed. Never expose private .env/cache/budget data in media packages or releases.
