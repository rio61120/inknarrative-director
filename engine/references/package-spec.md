# Cinematic Production Package — spec `cvp/1`

A production package is one ZIP that contains everything needed to produce one finished video: the creative intent, the visual assets, the timing and the sound design. A production engine renders it deterministically. It does not invent story, art or dialogue. Everything you put in the package is what the audience will see and hear. Choose the visual style through `style.look`, `brief.md` and the supplied art/clips, and choose the production technique per package or scene: full video scenes, layered 2.5D stills, motion comic, kinetic typography or a mix. Supply only the assets needed by that technique; full video scenes do not require separate layers, poses or rigs. For full-scene clips, keep the engine camera `static`; the locked-off clip advice in section 3.5 applies when adding engine camera movement.

## 1. ZIP layout

```
<project-id>.zip
├── production.json            REQUIRED  the manifest (section 3)
├── instructions.md           optional  episode production directions (or declare paths in instructions)
├── brief.md                   optional  creative brief: audience, tone, references, intent
├── script.md                  optional  human-readable script / storyboard
├── assets/
│   ├── scenes/<scene-id>/     background plates and depth layers for each scene
│   ├── characters/<char-id>/  pose sprites, talk/blink variants, rig parts, reference sheet
│   ├── props/                 independent objects (RGBA)
│   ├── overlays/              optional full-frame RGBA overlays (light leaks, frames)
│   └── fonts/                 optional .ttf/.otf/.woff2 (must allow embedding)
└── audio/
    ├── voice/                 optional pre-recorded dialogue (voice.mode = "files")
    ├── music/                 optional music beds
    ├── sfx/                   optional sound effects
    └── ambience/              optional room tones / environments
```

- `production.json` sits at the ZIP root, or inside a single top-level folder.
- Paths in the manifest are relative to the package root, use `/`, never start with `/` and never contain `..`.
- File and id names: letters, digits, `-`, `_` (ids up to 64 characters). Avoid spaces and accents in file names. Accents are fine inside text fields.
- Limits: ≤ 2 GB total, ≤ 400 files, no symlinks, no executables.

## 2. Asset formats

| Kind | Formats | Requirements |
|---|---|---|
| Background plate (depth 0) | PNG, JPG, WebP, SVG | Opaque, same aspect as the output, at least the output resolution (ideally +20% for camera moves). No characters baked in if they will be animated. |
| Depth layer (depth > 0) | PNG, WebP, SVG | **Transparent background (alpha)**. Same canvas size as its plate, objects drawn where they sit in the frame, everything else transparent. |
| Depth map (optional) | PNG, JPG (grayscale) | Same aspect as its plate. White = near, black = far. Enables real 2.5D parallax on a single flat plate. |
| Character pose / prop | PNG, WebP, SVG | Transparent background, tightly cropped, **feet / base touching the bottom edge**, the same scale and lighting across all poses of one character. ≥ 600 px tall for a figure that fills 40% of a 1920 px frame. |
| Talk / blink variants | same as pose | `<pose>_talk` = mouth open, `<pose>_blink` = eyes closed. Identical in every other pixel to `<pose>`. |
| Rig parts (optional) | PNG, WebP, SVG | Transparent, one body part per file, drawn on a shared canvas (see `rig`). |
| Voice | WAV (preferred), MP3, M4A, FLAC, OGG | Mono or stereo, ≥ 24 kHz, no music under it, trimmed silence. One file per dialogue line. |
| Music / SFX / ambience | WAV, MP3, OGG, M4A, FLAC | Licence or "original" stated in the manifest. |
| Fonts | TTF, OTF, WOFF2 | Must cover the project language's characters. |
| Video clip layer (optional) | MP4/MOV (H.264, HEVC, ProRes), WebM (VP8/VP9) | A moving plate or layer (see 3.5). Depth 0: opaque. Depth > 0: **must carry alpha** (WebM VP9 with alpha, or MOV ProRes 4444 / QuickTime Animation). ≤ 60 s, ideally the output aspect and resolution or larger. |

SVG is fully supported, so an AI that writes code instead of painting can still deliver every visual asset as clean vector art. Give each SVG an explicit `width`/`height` or a `viewBox`, embed no external links or scripts, and use `fill="none"` areas for transparency.

## 3. `production.json`

```jsonc
{
  "spec": "cvp/1",                                     // REQUIRED, exactly this
  "project": {                                          // REQUIRED
    "id": "my-video-01",                                // safe id; becomes the output folder name
    "title": "Human title",
    "language": "vi-VN",                                // BCP-47 code of the dialogue/captions
    "logline": "One sentence: what happens and why it matters",
    "tone": "playful, warm, a bit absurd"               // optional
  },
  "output": {                                           // REQUIRED
    "aspect": "9:16",                                   // "9:16" | "16:9" | "1:1" | "4:5"
    "fps": 30,                                          // 24 | 25 | 30 | 60 (default 30)
    "resolution": [1080, 1920],                         // optional; default from aspect
    "target_duration": [20, 40],                        // optional [min, max] seconds
    "captions": "burned",                               // "burned" | "srt" | "both" | "none" (default "both" when there is dialogue)
    "safe_area": "social"                               // "social" (TikTok/Shorts UI) | "broadcast" | "none"
  },
  "style": {                                            // optional, all fields optional
    "look": "stylized 3D animated feature film, soft light",
    "palette": ["#1d1830", "#e98a5d", "#ffe3a3"],
    "grade": "warm",                                    // neutral|warm|cool|teal_orange|noir|vintage|vivid|dreamy
    "grain": 0.15, "vignette": 0.35,                    // 0..1
    "fonts": { "display": "assets/fonts/Display.ttf", "caption": "google:Be Vietnam Pro" },
    "caption": { "color": "#FFFFFF", "stroke": "#111111", "highlight": "#FFD23F", "position": "bottom", "case": "as_is" }
  },
  "characters": { "<char-id>": { /* section 3.1 */ } },
  "props": { "<prop-id>": { "src": "assets/props/phone.png", "height": 0.08 } },
  "audio": {                                            // optional
    "voice": { "mode": "tts" },                         // "tts" (engine synthesizes) | "files" (audio/voice/*) | "none"
    "music": [ { /* section 3.4 */ } ],
    "master": { "lufs": -14, "true_peak": -1.5 }        // defaults suit TikTok/Shorts/YouTube
  },
  "scenes": [ { /* section 3.2 */ } ],                  // REQUIRED, ≥ 1, in playback order
  "credits": ["Music: \"Title\" by Artist (CC BY 4.0)"] // optional; copied to the delivery notes
}
```

### 3.1 Characters

```jsonc
"rio": {
  "name": "Rio",
  "description": "22-year-old Vietnamese guy, black bomber jacket with orange lining, orange headphones",
  "reference": "assets/characters/rio/sheet.png",      // optional model sheet (not rendered)
  "height": 0.42,                                      // default on-screen height, fraction of frame height
  "facing": "right",                                   // the direction the sprites face as drawn
  "poses": {                                           // ≥ 1 unless voice_only
    "neutral": "assets/characters/rio/neutral.png",
    "neutral_talk": "assets/characters/rio/neutral_talk.png",   // optional lip-sync variant
    "neutral_blink": "assets/characters/rio/neutral_blink.png", // optional blink variant
    "shocked": "assets/characters/rio/shocked.png"
  },
  "rig": null,                                          // optional puppet rig, see below
  "voice": {                                            // used when audio.voice.mode = "tts"
    "voice_name": "Puck",                               // one of the TTS voices in section 5
    "personality": "confident, dry humor",
    "age": "young adult", "gender": "male",
    "pace": "brisk", "accent": "Southern Vietnamese"
  },
  "voice_only": false                                   // true for an off-screen narrator (no poses needed)
}
```

**Lip-sync and blinking:** when a character speaks and a `<pose>_talk` sprite exists, the engine switches between `<pose>` and `<pose>_talk` following the loudness of the actual voice audio. `<pose>_blink` is shown for about 0.12 s every 2.5–5 s. Without the variants, speech is shown through body motion only.

**Puppet rig** (optional, for arm/head motion instead of whole-pose swaps):

```jsonc
"rig": {
  "canvas": [800, 1600],                     // the shared pixel canvas every part is drawn on
  "parts": [                                 // listed parent-first
    { "id": "body",  "src": ".../body.png",  "pivot": [400, 1500] },
    { "id": "head",  "src": ".../head.png",  "pivot": [400, 620],  "parent": "body" },
    { "id": "arm_r", "src": ".../arm_r.png", "pivot": [520, 760],  "parent": "body" },
    { "id": "eyes",  "src": ".../eyes_open.png", "blink": ".../eyes_closed.png", "pivot": [400, 470], "parent": "head" },
    { "id": "mouth", "src": ".../mouth_closed.png", "talk": ".../mouth_open.png", "pivot": [400, 520], "parent": "head" }
  ],
  "idle": [ { "part": "head", "rot": 2, "period": 3.2 }, { "part": "arm_r", "rot": 3, "period": 2.6 } ]
}
```

Each part PNG covers the full `canvas` size, with the part drawn in its correct place and everything else transparent. `pivot` is the joint in canvas pixels. Parts are drawn in list order (later parts are on top). A part with `talk` swaps to it while the character speaks; a part with `blink` swaps briefly every few seconds. A rigged character uses `"pose": "rig"` in scenes and is animated with `rig` actions plus the automatic `idle` motion.

### 3.2 Scenes

```jsonc
{
  "id": "s1",                                   // REQUIRED, unique
  "purpose": "hook",                            // hook|setup|build|turn|climax|payoff|cta|other (helps pacing decisions)
  "notes": "Rio wakes up late; the alarm explodes into frame",   // director's intent, free text
  "duration": 4.0,                              // seconds; optional when the scene has dialogue (then = speech + hold)
  "hold": 0.4,                                  // extra seconds after the last line (default 0.4)

  "layers": [                                   // back to front; ≥ 1 unless "background" color is given
    { "src": "assets/scenes/s1/plate.png", "depth": 0 },
    { "src": "assets/scenes/s1/mid.png",   "depth": 1.0 },
    { "src": "assets/scenes/s1/near.png",  "depth": 3.0, "blur": 0.4 }     // blur 0..1 = out-of-focus foreground
    // a layer may also be a video clip: { "src": "assets/scenes/s1/rain.mp4", "depth": 0, "loop": true }  (see 3.5)
  ],
  "depth_map": "assets/scenes/s1/plate_depth.png",   // optional, parallax inside the flat plate
  "background": "#101018",                      // optional solid colour (or "linear:#top,#bottom")

  "camera": {                                   // see 3.3
    "move": "push_in", "intensity": 0.6, "target": [0.45, 0.55], "ease": "sine.inOut",
    "shake": [ { "t": 2.0, "dur": 0.4, "amp": 1.0 } ],
    "handheld": 0.2,
    "focus": [ { "t": 0, "depth": 1.2 }, { "t": 2.5, "depth": 3.0 } ]   // rack focus between depths
  },
  "light": { "preset": "golden", "intensity": 0.7, "from": [0.9, 0.1] },   // see 3.3
  "vfx": [ { "type": "dust", "intensity": 0.4 }, { "type": "flash", "t": 2.0 } ],

  "actors": [
    {
      "character": "rio", "pose": "neutral",
      "at": [0.42, 0.88],                       // frame fraction of the point between the feet
      "depth": 1.2,                             // 0 = plate; 0.5–2 typical for characters
      "scale": 1.0, "facing": "right",
      "actions": [
        { "t": 0.0, "do": "enter", "from": "left" },
        { "t": 1.6, "do": "pose", "pose": "shocked" },
        { "t": 1.6, "do": "jump" },
        { "t": 2.4, "do": "move", "to": [0.6, 0.88], "dur": 0.8, "walk": true }
      ]
    }
  ],
  "props": [ { "prop": "phone", "at": [0.55, 0.7], "depth": 1.3, "actions": [ { "t": 1.0, "do": "pop" } ] } ],

  "dialogue": [                                 // spoken lines in order
    { "id": "l1", "speaker": "rio", "text": "Trời ơi, trễ giờ rồi!",
      "emotion": "panicked, breathless", "at": 0.3, "caption": true,
      "file": "audio/voice/l1.wav" }            // file only with voice.mode = "files"
  ],
  "text": [ { "text": "6:00 SÁNG", "t": 0.2, "dur": 1.4, "style": "stamp", "at": "top" } ],
  "sfx": [ { "src": "lib:comedic_impact", "t": 1.6, "gain_db": -3 },
           { "src": "audio/sfx/alarm.wav", "t": 0.0, "gain_db": -8, "license": "CC0 (freesound #1234)" } ],
  "ambience": { "src": "audio/ambience/room.wav", "gain_db": -26, "license": "original" },
  "transition": { "type": "dip_black", "duration": 0.4 }   // transition INTO this scene (ignored on scene 1)
}
```

**Coordinates:** `at` and `target` are fractions of the frame (x 0 = left, y 0 = top). Actors and props are anchored at the bottom-center of their sprite. **Depth:** 0 is the plate. Bigger means closer to the lens, so it moves faster when the camera moves. Keep everything below 5.

**Actions** (`t` = seconds from scene start; `dur` optional):

| `do` | parameters | effect |
|---|---|---|
| `enter` / `exit` | `from` / `to`: left, right, bottom, top | slide in/out with anticipation and overshoot |
| `move` | `to` [x,y], `walk` true, `run` true, `ease` | travel; walk/run add a step bounce |
| `pose` | `pose` | switch sprite (a small "take" squash plays automatically) |
| `flip` | — | face the other way |
| `hop`, `jump` | — | small / big jump with squash on take-off and landing |
| `squash`, `stretch`, `shake`, `nod`, `sway` | `amp` | quick physical accents |
| `pop` | — | scale in from 0 with overshoot |
| `spin`, `tilt` | `deg` | rotation |
| `float` | — | slow hovering until scene end |
| `fade` | `to` 0..1 | opacity |
| `rig` | `part`, `rot` deg, `repeat`, `yoyo` | rotate one rig part (rigged characters) |

Breathing, blinking and talking are automatic. Don't list them.

**Caption emphasis:** wrap a key word in asterisks (`"It's a *message*!"`). The burned-in caption highlights it, and the asterisks are never spoken.

**Dialogue timing:** lines play in order. `at` is the earliest start (seconds from scene start). Each next line starts after the previous one ends, plus 0.15 s. When `duration` is missing, the scene lasts until the last line ends plus `hold`. When `duration` is given and the speech is longer, the scene is extended and the validator warns.

### 3.3 Camera, light, VFX, text, transitions vocabulary

- **camera.move:** `static`, `push_in`, `pull_out`, `pan_left`, `pan_right`, `tilt_up`, `tilt_down`, `truck_left`, `truck_right` (lateral move with strong parallax), `crane_up`, `crane_down`, `orbit_left`, `orbit_right`, `dolly_zoom` (vertigo), `snap_zoom` (fast punch-in at `t`), `drift` (slow organic float). `intensity` 0..1 (default 0.5). For full control use `"from": {"x":0,"y":0,"zoom":1,"rot":0}` and `"to": {...}` (x/y offsets in frame fractions, zoom ≥ 0.8). `handheld` 0..1 adds organic noise. `shake` adds impacts. `focus` racks depth-of-field.
- **light.preset:** `none`, `golden` (warm low sun shafts), `sunrays`, `night` (cool moonlight), `neon` (magenta/cyan glow), `flicker` (unstable bulb), `lightning` (flashes at `t` list), `spotlight` (pool of light at `from`), `firelight` (warm pulsing), `underwater`. `intensity` 0..1, `color` hex to override, `from` [x,y] light source position, `t` list for lightning.
- **vfx.type:** `dust`, `rain`, `snow`, `embers`, `sparkles`, `bokeh`, `fog`, `smoke`, `confetti`, `petals`, `speedlines`, `flash` (at `t`), `glitch` (at `t`, `dur`), `light_leak`, `chromatic` (at `t`). Each has `intensity` 0..1, optional `t`/`dur` (default the whole scene), and `color`.
- **text.style:** `title` (cinematic reveal), `subtitle`, `kinetic` (word-by-word punch), `typewriter`, `stamp` (slams in with impact), `label` (small tag), `lower_third`, `quote`, `counter` (animates a number: `"from": 0, "to": 100`). `at`: `top`, `center`, `bottom` or [x,y]. `size`: `s`, `m`, `l`, `xl`. `color` optional. Keep on-screen words short: they must be readable on a phone in 1–2 s.
- **transition.type:** `cut`, `fade`, `dissolve`, `dip_black`, `dip_white`, `flash`, `whip_left`, `whip_right`, `slide_left`, `slide_right`, `slide_up`, `wipe_left`, `wipe_right`, `iris_open`, `iris_close`, `zoom`, `blur`, `glitch`, `radial`. `duration` 0.1–1.5 s (default 0.35). Use `cut` most of the time. A transition should mean something: a time jump, a place change, or energy.

### 3.4 Sound

- **Music:** `{ "id": "bgm", "src": "audio/music/theme.mp3" | "lib:music_carefree", "license": "CC BY 4.0", "attribution": "...", "gain_db": -18, "from_scene": "s1", "to_scene": "s4", "fade_in": 0.5, "fade_out": 1.5, "duck": true }`. `duck` lowers the music automatically under dialogue.
- **SFX:** `{ "src": "...", "t": 1.2, "gain_db": -6, "license": "..." }`, timed to the picture (impacts land on the frame of contact).
- **Ambience:** one bed per scene (`src`, `gain_db`, `license`). It fades at scene boundaries.
- **Built-in library** (no licence needed in the package): `lib:whoosh`, `lib:comedic_impact`, `lib:rimshot`, `lib:record_scratch`, `lib:ui_pop`, `lib:phone_ping`, `lib:footstep_soft`, `lib:sigh_air`, `lib:cup_clink`, `lib:page_flip`, `lib:coins`, `lib:dumbbell_clank`, `lib:music_carefree` (CC BY 4.0, credit "Carefree" Kevin MacLeod, incompetech.com).
- **Licence values:** `"original"` (made for this project), `"CC0"`, `"CC BY 4.0 — <credit>"`, `"royalty-free — <source/licence id>"`, or another commercial-use licence with its source. A file without a licence is rejected.

### 3.5 Video clip layers (AI video, live action, stock footage)

Any entry in `layers` may be a video instead of an image. Use it for things stills cannot do: real fluid motion (a character running, water, fire, crowds, weather) generated with an image-to-video model or filmed. The engine still adds its camera moves, parallax between layers, light, particles, text and transitions on top, so the clip becomes one plane of the 2.5D shot.

```jsonc
{ "src": "assets/scenes/s2/run.mp4", "depth": 0,      // video plate (opaque)
  "loop": false,          // default true: repeat while the scene lasts; false: play once then hold the last frame
  "clip_start": 1.5,      // seconds into the file where playback starts (default 0)
  "speed": 1.0,           // 0.25..4 playback speed (default 1)
  "audio_gain_db": -12 }  // optional: mix the clip's own sound (speed must be 1); omit to keep the clip silent
{ "src": "assets/scenes/s2/neon_sign.webm", "depth": 2.5 }  // transparent foreground clip (VP9 alpha / ProRes 4444)
```

- Clip time follows scene time: frame shown at scene time t = `clip_start + t × speed` (wrapped when `loop`, clamped otherwise). It is frame-exact and repeatable, so caching and repairs stay deterministic.
- **Generate clips that suit the engine:** a locked-off camera (no zoom/pan inside the clip, because the engine moves the camera and a double move looks wrong), the subject's action fully inside the frame, 5–10 s, no burned-in text or subtitles, no watermark. For looping ambience (rain, fire, flags, water) make the first and last frame match.
- Image-to-video from the scene's own plate or character art keeps the style consistent: start the clip from the exact still you would otherwise use.
- A clip replaces the still for that layer; `depth_map` and `blur` are ignored on clip layers. Lip-sync is not driven inside a clip (the speaking character should be a sprite/rig, or the clip must already contain the mouth motion).
- State the clip's licence/source in `brief.md` (e.g. "generated with <tool> under the user's account" or the stock licence).

## 4. Validation rules

The engine checks these before producing anything. **Errors** block production; **warnings** are reported.

Errors:
1. The ZIP is unreadable, contains absolute or `..` paths, symlinks or executables, or has no `production.json`.
2. `spec` ≠ `cvp/1`; JSON is invalid; a required field is missing (`project.id`, `project.title`, `project.language`, `output.aspect`, `scenes`).
3. An id is unsafe or duplicated (scene ids, dialogue ids, character ids).
4. A referenced file is missing, has an unsupported format, or is unreadable.
5. A depth layer (depth > 0), pose, prop or rig part has no transparency (alpha channel), or is SVG without size. A video layer with depth > 0 has no alpha; a video is unreadable, has no video stream or is longer than 60 s; `speed` is outside 0.25–4; `audio_gain_db` is set on a clip with no audio or with `speed` ≠ 1.
6. An actor references an unknown character or pose; a dialogue speaker is unknown; a `lib:` name is unknown.
7. A scene has neither `layers` nor `background`.
8. `voice.mode = "files"` but a dialogue line has no readable `file`; `voice.mode = "tts"` but the language or a `voice_name` is unsupported.
9. Music, SFX or ambience from the package has no `license`.
10. Numbers out of range: fps, aspect, depth (0–5), gain (−60..+6 dB), intensity (0–1), times < 0.

Warnings:
- The plate is smaller than the output resolution (upscaling = softer image), or its aspect is different (it gets cropped).
- Action, text or SFX times exceed the scene duration; dialogue is longer than a fixed `duration`.
- Total duration is outside `target_duration`.
- A scene has a single flat plate, no depth map, and no actors (risk of a "slideshow" shot).
- A character speaks but has no `_talk` variant (no lip-sync).
- Text is too long to read (more than about 3 words per second on screen).
- Unknown fields (possible typo).

## 5. Text-to-speech voices (`voice.mode = "tts"`)

Voices are Gemini prebuilt voices. Pick by character: Zephyr (bright), Puck (upbeat), Charon (informative), Kore (firm), Fenrir (excitable), Leda (youthful), Orus (firm), Aoede (breezy), Callirrhoe (easy-going), Autonoe (bright), Enceladus (breathy), Iapetus (clear), Umbriel (easy-going), Algieba (smooth), Despina (smooth), Erinome (clear), Algenib (gravelly), Rasalgethi (informative), Laomedeia (upbeat), Achernar (soft), Alnilam (firm), Schedar (even), Gacrux (mature), Pulcherrima (forward), Achird (friendly), Zubenelgenubi (casual), Vindemiatrix (gentle), Sadachbia (lively), Sadaltager (knowledgeable), Sulafat (warm).

Supported dialogue languages: vi, en, ja, ko, de, fr, es, it, pt, ru, ar, hi, id, tr, th, sv, fi, lt, sl, nl, pl, uk, zh, bn, ta, te, ms, ur, fa.

Write dialogue as natural spoken text. Put the performance in `emotion` ("whispering, scared", "laughing while talking"), not inside the text. Don't use brackets or stage directions in `text`.

## 6. What makes a package produce a *cinematic* result

- **Choose the treatment:** let the brief, `style.look` and scene assets decide the look and technique. A package can be a full AI film/edit, layered 2.5D animation, motion comic, text-led explainer or a mix.
- **Full video scenes:** use a complete clip as a video layer at depth 0. Default the engine camera to `static` to avoid doubling motion; cut on action, match grade and bridge clips with sound. Separate sprites/rigs are unnecessary when acting is already in the clip.
- **Depth and acting where needed:** for layered 2.5D scenes, separate foregrounds and sprites or supply a depth map. Reusable poses/rigs help independent acting; single-illustration motion comics can use framing and timed holds instead. Request only assets the planned technique needs.
- **Hook in the first second:** scene 1 starts mid-action, with a clear subject and situation.
- **Shot variety:** alternate wide, medium and close framing through the clips, illustrations, camera or actors. Choose motion and holds for the beat; text-led scenes need readable reveals and emphasis.
- **Sound tells half the story:** an ambience bed for each location, SFX on meaningful impacts and movement accents, music that changes energy at the turn. Sound carries continuity across cuts and technique changes.
- **Readable on a phone:** big faces where present, short text, captions inside the safe area.


## 7. Autonomous production contract

The ZIP is the complete episode handoff. Invoking production with this ZIP requires no separate production prompt. Reusable production/QA procedures live in the skill; persistent identity, artistic rules, language, voice defaults and renderer requirements live in the project's registered configuration, not repeated technical prompts. The receiving agent resolves project configuration, reads the package, makes missing technical directing choices, generates configured voice, synchronizes, mixes/masters, renders, inspects, repairs and delivers. Invalid assets, unavailable rendering techniques, quota/configuration failures or missing review capability are reported rather than hidden.

### Episode instructions and precedence

`production.json` remains the executable scene manifest. Add an optional top-level `instructions` map to explicitly locate supplemental episode files:

```json
"instructions": {
  "production": "instructions.md",
  "script": "script.md",
  "storyboard": "storyboard.json",
  "scenes": "scene-manifest.json",
  "voice": "voice-direction.json",
  "animation": "animation-direction.json",
  "audio": "audio-cues.json"
}
```

These role names are descriptive; values are existing package-relative paths with no traversal. Only include files actually delivered. Conventional root names above plus brief.md, script.json and storyboard.md are discovered even without the map. Supplemental JSON has no engine-specific schema: the receiving agent reads it and maps explicit directions into the working production manifest before rendering. Include scene/dialogue/asset IDs so the mapping is unambiguous. State precedence if documents disagree; unresolved creative contradictions block rather than triggering invented content. The CLI inventories these documents; it does not interpret prose or independently inspect images.

Include spoken text, scene/illustration mapping, performance/emotion/voice directions, animation/camera intent and audio cue/license details in the manifest or declared documents. Use natural dialogue and keep stage directions outside spoken text. Existing packages containing all intent in production.json remain valid. Approximately any illustration count is acceptable if it serves the episode; deliver separate layers/poses/rigs only where needed by planned animation. Do not substitute model-sheet crops for animation-ready assets.

### Project registration (outside the ZIP)

The receiving project may register `project.json` in its root. Discovery uses the nearest project configuration from the invoking folder, then ZIP ancestors if none exists there. `language` and `visual_style.name` fill missing project language/style look; `active_character` registers `id`, `version`, `metadata`, `guidelines` and `canonical_reference` (paths relative to the project root). The receiving agent reads those actual files and visually compares assets with references. Missing references or mismatched metadata block; artistic matching is a visual review, not a JSON certification.

`production.defaults` may supply cvp/1 `project`, `output`, `style`, `audio` and `characters` fields. Merge is recursive, with explicit episode values taking precedence. Defaults are self-contained JSON values; file paths in effective manifests must still resolve inside the episode package. Do not put credentials or ledger data here or in the ZIP. TTS credentials/model/cache policy remain in local voice configuration. `production.renderer.required` selects a required backend; this engine supports `threejs`/`builtin` (Three.js/GSAP + FFmpeg) and the HyperFrames capture/encode adapter when installed; see renderers.md for prerequisites. Unavailable required backends block instead of silently falling back. Do not change a locked identity/style through episode overrides.

### Narration-relative event timing

For actor/prop actions, camera accents (`snap_zoom`), camera shake/focus events, text, VFX and SFX, an optional `sync` object resolves the event's `t` after actual narration is measured:

```json
{"src": "lib:whoosh", "sync": {"line": "l1", "edge": "end", "offset": -0.1}, "gain_db": -8}
```

`line` is a dialogue ID in the same scene, `edge` is start (default) or end, and `offset` is a finite number of seconds (default 0). `sync` takes precedence over `t`, and the resolved time must be nonnegative. Identical anchors on camera/action/SFX synchronize those events. Keep anchors when retiming, so revised narration updates them. `dur` stays an explicit duration, not a narration-relative value. Whole-scene camera travel already follows the measured scene duration; scene transitions occur at measured boundaries. Lightning time arrays remain absolute seconds.

Captions and lip-sync use actual line placement/duration and voice loudness envelopes. Caption phrases within a line use estimated proportional timing, not forced word alignment. Word-specific performance cues require supplied alignment or listening-based correction; do not promise automatic word recognition. Absolute `t` events remain scene-relative seconds and must be reviewed after narration changes.

### Artistic preservation and delivery QA

Use the project's actual approved reference images during asset generation, not text-only recollections, when registered. Match the artistic language across characters, supporting cast, environments, props, outlines, shading and textures. Preserve valid supplied illustrations and recordings. New graphics, camera/animation treatments, effects, grades and transitions must remain consistent with that art. Do not redesign characters or regenerate valid art to satisfy an engine feature. If image-reference input or required assets are unavailable, report the gap rather than switch styles.

Document the visual references actually used and asset limitations in brief.md. Delivery requires measured technical QA plus actual visual, motion, synchronization and listening review, with bounded repairs. The receiving agent records review evidence and any missing capability; a technical PASS alone is not a production-quality approval.

## 7. Acting and one-performer requirements

If the brief/user/project requires subject acting, document every shot's subject action, asset path, usable duration, dialogue IDs, sync cue and fallback status in a declared animation document. Flat images plus camera/parallax/FX do not establish subject motion. Supply finished action clips or supported sprites/rig parts with explicit action timing; mark missing assets as blockers rather than claiming render readiness. Finished clips need no separate rig. Full-scene clips use `camera.move: "static"`, `loop: false`, normally `speed: 1` and no `audio_gain_db`. Usable clip time must cover measured narration plus holds/transitions; a held last frame is not completed acting. Rig actions rotate supplied parts; walk/run presets are whole-sprite translation/bobbing; talk swaps are loudness based, not phoneme lip-sync. PSD/Spine/Live2D/Blender files and frame sequences are upstream sources, not directly playable assets in this engine; export supported clips or cvp/1 parts/actions.

A registered project can enforce one performer across all speaker IDs using `production.voice.single_speaker: true` plus `production.voice.profile` (cvp character voice fields). This fills missing locked fields on dialogue characters and rejects explicit conflicts in prepare and voice, before API calls. Other defaults retain episode precedence. Fixed voice/model/profile reduces casting drift; listening is still required for perceived consistency. A pre-recorded continuous session must be split upstream into dialogue-ID files and mapped with `audio.voice.mode: "files"`. The engine does not certify the identity of recorded speakers. No subtitle or sound-effect lettering should be baked into supplied art/clips unless explicitly requested.
