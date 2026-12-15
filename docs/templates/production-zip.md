# Minimal Rio Verse production package

Use the [fixed production prompt](../prompts/fixed-story-to-zip.md) and live project.json. The default goal is a narrated 90–120 second, 1080×1920, 30 fps episode. A ZIP is useful for transfer/archive; a video request continues to final.mp4.

```text
production.json
script.md
storyboard.md
animation-direction.md
voice-direction.md              # internal performer plan, not audio delivery
audio-cues.md                  # internal plan only
shot-list.csv
asset-register.csv
qa-report.json
character/                      # actual master + needed original references
assets/scenes/s01/action.mp4
assets/scenes/s02/action.mp4     # continue only for actual planned scenes
assets/library/                 # selected dependencies only, when needed
animation-scenes.json           # needed for regeneration, not mandatory for finished clips
```

source.png per scene is optional. Keep an existing useful PNG; do not generate one merely because a completed MP4 exists. Character/body/face/background layers remain legitimate raster source assets when animation needs them. Do not duplicate the whole library in each episode.

Source clips: 1080×1920, CFR30, H.264 MP4, target15Mbps/range10–20, yuv420p, SDR BT.709, no audio/subtitles/watermark. Typical scene duration5–8s; scene count follows the story/runtime rather than a fixed20 quota. Cover measured narration/pauses and transitions; provisional source timing remains labelled until TTS conform. Existing complete clip layers use a static engine camera.

Executable manifest: cvp/1, output aspect9:16/resolution[1080,1920]/fps30/target_duration[90,120]/captions both; audio.voice.mode tts; clean dialogue IDs/text and one project-locked speaker. Highlight words via *...* in dialogue; short final quotes via scene.text style quote/kinetic, with timing/sync. Keep overlays editable, not baked into reusable art. Generic spec examples describe capabilities, not extra assets every episode must contain.

Validate referenced files, hashes/licences, clip coverage and profile. Review actual character identity, articulation/contact, emotional and location continuity, motion, listening and quote readability. PASS requires actual evidence; a technical package can still be REVIEW_REQUIRED. Preserve source/original/historical media. External suppliers need only provide requested visual assets; no recordings/music/SFX/cue sheet/mix obligations.
