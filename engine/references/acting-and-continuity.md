# Acting readiness and one-performer continuity

Use this gate for explicit character/object motion, animated documentary, or one narrator. It supplements technical validation; it does not force acting into a deliberately illustrated sequence.

## Before synthesis or rendering

1. Read the user's intended motion and registered `production.motion` / `production.voice` from project.json, plus brief, storyboard and animation directions.
2. Build an action-coverage table: scene/shot ID, required subject/action, dialogue IDs, asset path/type, usable seconds, timing anchors, capability and status. Read scene art, and watch supplied clips. Camera movement, depth/parallax, light, particles, cuts and whole-sprite bobbing are not independent character acting.
3. For each acting shot, require either a finished clip containing the action, or animation-ready parts/poses plus executable actions that actually achieve it. A pointing pose can depict a point but cannot supply continuous arm motion; a rig arm rotation may supply a gesture but cannot invent fingers, a turnaround, natural gait or contact with another object. Reference-sheet crops are not production sprites.
4. If coverage fails and scene/asset generation is authorized, follow [scene-generation.md](scene-generation.md): resolve reusable production assets, use available authorized artwork capabilities for genuine gaps, author supported layers/actions, and render/review sequentially. Preserve valid source art and completed scenes; never infer a full rig from reference crops. If capability or assets remain insufficient, record the exact per-shot blocker and needed filenames/formats/directions before TTS/final assembly. Without generation authorization, return that missing-assets request. Do not purchase services or silently substitute camera-only motion.
5. For accepted footage, set full-scene engine camera to static, omit clip audio gain unless audio is intended, and review entry/action/exit continuity. Clip action must cover the usable shot duration after voice measurement; do not hide a short clip with freeze holds or loops over nonrepeating action. Request a conform/extension if measured voice exceeds coverage. Narration is never trimmed to fit.

The built-in player offers supplied pose swaps, parented part rotations, whole-sprite translation/bob and loudness-triggered mouth variants. It does not generate image-to-video, infer joints, import arbitrary animation rigs, animate PNG frame sequences directly or solve phoneme lip-sync. Complex acting requires adequate source poses/parts or a finished clip from a compatible animation tool; the internal code-driven branch can supply supported layered gestures, but cannot claim unsupported articulation. Require parts/layers only for shots that use them. Use an intentional still only when the brief approves it, recorded as a shot-level exception.

## One narrator

Choose one performer for all speech, including quoted text and visible-character aliases. A registered single-speaker profile applies across dialogue IDs; conflicting casting must be reconciled before synthesis, never silently overridden. Keep voice, model, accent, age/gender presentation and baseline delivery stable. Emotions change emphasis, not identity. Do not prompt for impersonations, dramatic voice transformations or extra speakers. Keep source clips/music free of unintended dialogue/lyrics.

Pinning TTS metadata cannot remove stochastic variation between requests. Prefer coherent narration blocks over many short sentence calls where timing allows; the existing engine has no continuous-take splitting or reference-audio conditioning. For a strict one-human sound, request one continuous recording session, its raw master and an ID/timecode map, plus pre-split per-dialogue WAVs for files mode. Do not claim a sample WAV is used as voice cloning input.

## Acceptance evidence

- Motion: watch each required action in playback; record scene ID and time range, contact/weight/continuity and reference-style comparison. A moving camera or technically valid MP4 is insufficient evidence.
- Voice: listen to consecutive scenes and repaired takes for speaker continuity, accent, timbre, pitch range, pronunciation and breathing. Record PASS / FAIL / NOT_REVIEWED independently of metadata and loudness QA.
- Missing playback/listening capability remains NOT_REVIEWED. Mark unresolved action or speaker drift FAIL; do not describe the candidate as meeting the animated documentary brief.
