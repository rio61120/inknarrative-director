# Identify the package's style and technique

Read `style.look`, `brief.md`, scene directions and the supplied art/clips before directing. The look controls artistic treatment; the technique controls how each scene moves. Respect registered identity/style constraints. Resolve conflicting directions rather than replacing the package’s intent with a default technique.

- **Full-scene AI video / film edit:** complete clips usually need one video layer at depth 0, with no separate sprites or rigs. Default the engine camera to `static`; use only very subtle additional motion after reviewing the motion already in the clip. Cut on action, match grade across clips, and let ambience, voice, music and sound design carry continuity. Keep captions in the output safe area and clear of faces. Do not force cutout acting onto finished video scenes.
- **Layered 2.5D stills:** plates plus transparent layers or depth maps support parallax. Use supplied sprites/rigs for independent acting; request missing layers or poses only when a planned action needs them.
- **Motion comic / single illustrations:** let composition, timed holds, selective camera moves, transitions and style-matched comic effects tell the story. Characters may remain baked into the art; do not request segmentation or rigs for a deliberate illustrated sequence.
- **Kinetic typography / explainer:** text and graphics carry the beats. Direct readable reveals, hierarchy and emphasis, with a background or plate as required by the manifest; character assets are optional.
- **Mixed packages:** identify the treatment per scene from clips, layered stills, single illustrations and text-led content. Keep the look, rhythm and sound coherent across technique changes. Preserve valid supplied assets.

For requested subject acting, apply [acting-and-continuity.md](acting-and-continuity.md) before this table. Selecting from available assets must not lower an animated-documentary brief to motion comic. Walk/run presets move the whole sprite; rigs rotate provided parts; talk swaps follow loudness. None supplies missing hand-drawn gait, head turns, interactions or phoneme animation.

## 1. Choose the treatment from the assets you actually have

| What the scene has | Best treatment | Avoid |
|---|---|---|
| Full-scene video clip | One video layer at depth 0; `static` engine camera, cut on action, match grade and bridge sound | double camera moves, unnecessary sprites/rigs |
| Plate + 1–2 transparent layers | `truck_left/right`, `orbit_*`, `crane_*`: lateral moves make the parallax read. Put a near layer at depth 2.5–3.5 with `blur` 0.3–0.6 for a lens-close foreground. | `push_in` alone (it hides the depth you paid for) |
| Plate + depth map | `drift`, slow `push_in`, `orbit_*` at intensity ≤ 0.6 (depth displacement stretches pixels at high offsets) | fast pans, `intensity` > 0.7 |
| Single flat plate, actors present | Let the actors carry it: enter/move/pose changes every 1–2 s, `push_in` toward the speaker, light + particles for life | long pans over the flat image |
| Single illustration, nothing else | Time the hold to the story; use selective `push_in`, `snap_zoom`, text or style-matched effects for emphasis | long unmotivated holds; requesting layers when the brief calls for single illustrations |
| Character with `_talk` poses | Keep the speaker's face large (height ≥ 0.35 in 9:16) and near frame center while speaking | covering the mouth with text or captions |
| Rigged character | Gesture on stressed words (`rig` arm/head moves at the word's time), idle motion always on | rotating parts more than ~120° (joints break visually) |
| Text-led explainer | `kinetic` for punchlines, `counter` for numbers, `lower_third` for names, `title` for chapter cards | more than ~3 words per second |

## 2. Camera language (match the emotion)

Apply these moves where the technique needs engine camera motion. Full-scene clips default to `static`; assess their existing framing and motion before adding any.

- Tension, realization: `push_in` (slow) or `snap_zoom` (comic/shock), `dolly_zoom` for a vertigo moment (once per video at most).
- Calm, wonder: `crane_up`, `drift`, `pull_out` to reveal.
- Energy, travel: `truck_*`, `pan_*` with `whip_*` transitions, `handheld` 0.2–0.4.
- Comedy: static frame, then a hard cut or `snap_zoom` on the reaction. Stillness sells the joke.
- Impacts: `shake` (amp 0.6–1.2, 0.3–0.5 s) on the exact frame of contact, with an SFX at the same `t`.
- Vary framing across scenes; repeat static framing when the edit or clip motion calls for it. Alternate wide (actor height 0.25–0.35) and close (0.5–0.8, depth 2–3).

## 3. Pacing for short-form

- 9:16 shorts: shots of 1.5–4 s. The first frame already shows subject + situation + emotion (no fade-in on scene 1).
- Give every beat a story event: action inside a clip, an illustration reveal, a pose, a camera event, a text pop or an SFX. QA flags frozen picture ≥ 1.5 s; review deliberate illustration/text holds in context before adding motion.
- End on the payoff, then hold 1–1.5 s (`hold`) so the punchline lands before the loop.

## 4. Light and finish

- For layered stills, the light preset also tints the characters. Pick the one that matches the plate's painted light: `night` for blue plates, `golden` for warm sunsets, `neon` for magenta/cyan scenes. A wrong preset makes sprites look pasted on.
- `from` sets the light source position. Align it with the plate's sun/window/lamp.
- Particles at intensity 0.3–0.5 are atmosphere. At 0.8+ they become the subject.
- For full-scene clips, match exposure and colour across cuts; avoid relighting or particles that fight baked-in lighting. Choose a grade from the package’s look, not its technique.
- Grade examples: `vivid` for cartoons, `teal_orange` for cinematic live-action-like art, `warm` for nostalgia, `noir` for drama. Grain 0.08–0.15 unifies mixed assets.

## 5. Transitions

`cut` by default. Use `whip_*` for energy and travel, `dip_black` for time passing, `dip_white`/`flash` for revelation or memory, `iris_*` for retro comedy, `zoom` to go "into" something, `glitch` for tech/horror. One or two non-cut transitions per 30 s is plenty.

## 6. Sound design checklist

- An ambience bed for every location (room tone, city, wind, rain if `rain` VFX is used).
- SFX on contact frames: footsteps on `walk`, whoosh on `enter`/`whip`, impact on `jump` landings and `stamp` text, pops on `pop`.
- Music: `duck: true` under dialogue. Change music energy (or drop it out) at the turn/payoff.
- Delivery loudness is set by the master stage (−14 LUFS). Balance levels relative to each other: voice is king, music −18..−24 dB, ambience −22..−30 dB, SFX −4..−12 dB.

## 7. Symptom → fix (repairs)

| Seen in contact sheet / stills | Fix in production.json |
|---|---|
| Character floating above the floor | raise `at[1]` (y) toward the floor line, or lower `depth` |
| Character too small to read | bigger `height`/`scale`, or higher `depth` (closer to the camera) |
| Character looks pasted on | set the matching `light.preset`; add `vignette`/`grain`; keep the default shadow on |
| Empty edge / plate border visible | lower `camera.intensity` or move `from/to` x/y; plates need +20% margin |
| Text covers a face | change `text.at` or move the actor; captions sit at 76% height in 9:16 |
| Scene feels static | review the technique and intended hold; trim the edit, use clip action, reveal text, or add supported actor/camera motion where appropriate |
| Lip-sync missing | sprites need `<pose>_talk` or a rig part with `talk`; clips must already contain mouth motion, while voiceover needs no visible speaker |
| Voice clashes with music | lower music `gain_db` by 3–6 dB; keep `duck: true` |
| Transition feels random | use `cut`, or choose one matching the story beat (section 5) |
