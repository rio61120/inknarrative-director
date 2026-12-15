# Renderers

`cvp.py produce`, `render`, `stills`, and `scripts/render.mjs` accept
`--renderer auto|hyperframes|builtin` (default `auto`). Auto reads the working
project's `project.json` renderer requirement; without a project it uses builtin.
The saved work state's project root is used for subsequent render/stills runs.
A project that forbids fallback also rejects an explicit conflicting renderer.
Missing or failing HyperFrames stops rendering; it never retries with builtin.

- **builtin:** the existing Chrome/CDP frame capture and FFmpeg segment encoder.
- **hyperframes:** the installed HyperFrames CLI captures and encodes each scene
  from a generated HTML composition. Its awaited `registerFrameSource` drives
  the existing player in a loopback iframe through scene-local `__seek(t)`.
  Clip frames finish decoding before capture. Without a project render profile, draft retains half-size output
  and at most 15 fps. Scene durations include transition tails.

The wrapper registers a frame-source readiness promise before navigating the
iframe. The player announces `cvp:ready` after scene textures, initial clip
frames and fonts have loaded and the first frame has drawn; the wrapper then
awaits a seek to zero. HyperFrames owns `window.__renderReady`: its frame-source
adapter waits for this promise before setting that flag and exposing a positive
`__hf.duration`. Do not set the flag manually or use iframe `load` as boot readiness.
The `#root[data-composition-id="cvp"]` and clip declare `data-duration` as the
scene's `dur + tail` from `timeline.json` (a one-second scene legitimately declares
1). Root `data-width`/`data-height` match the scaled output size; `data-fps` and
the CLI `--fps` match the selected draft/full frame rate.

Discovery checks `HYPERFRAMES_DIR` first (the package directory containing
`package.json` and `bin/hyperframes.mjs`), otherwise the newest installed version
under `~/.npm/_npx/*/node_modules/hyperframes`. Nothing is installed. Set
`HYPERFRAMES_BROWSER_PATH` or `CHROME_PATH` to an existing Chrome executable;
browser downloads, CLI update checks and telemetry are disabled by the adapter.
Render JSON reports the selected renderer and HyperFrames version; both enter
segment cache keys. Timeline, clip preparation, audio mastering, FFmpeg joins
and QA share the effective render profile. HyperFrames stills render one frame then decode it.

Known limits: the bridge targets the HyperFrames 0.10.41 frame-source API and
requires local browser launches and loopback servers. The wrapper is generated
for rendering, not a portable Studio project; it depends on the running CVP
asset server. Each scene uses one HyperFrames worker; CVP `--workers` controls
scene concurrency. This adds no animation capabilities or asset segmentation.
Technical success does not establish perceptual quality. Existing `google:`
fonts still need network access; package local fonts for offline production.


## Installation

HyperFrames 0.10.41 is pinned in the skill's `package.json` and installed in `engine/node_modules/hyperframes`. Lookup order: `HYPERFRAMES_DIR` > the pinned skill copy > `~/.npm/_npx/*/node_modules/hyperframes` (a temporary npx cache, last resort). Run `npm ci --prefix engine` from the project root to restore it.

## Render profiles

Set optional `production.render` in the registered `project.json`:

```json
{
  "final": {"width": 1080, "height": 1920, "fps": 30,
            "video": {"codec": "libx264", "bitrate": "15M", "maxrate": "20M", "bufsize": "40M", "preset": "slow", "pix_fmt": "yuv420p"},
            "audio": {"codec": "aac", "bitrate": "320k", "sample_rate": 48000}},
  "preview": {"fps": 30, "scale": 0.5, "video": {"crf": 23, "preset": "veryfast", "bitrate": null, "maxrate": null, "bufsize": null}}
}
```

All fields are optional. Project final fps/size override package `output.fps`
and `output.resolution`; a conflicting package aspect blocks before voice/render.
The supplied package keeps its values. Effective settings and overrides are
recorded in `production-context.json` and render step JSON under `render_profile`.
Changing final fps/size requires rebuilding the timeline before rendering.

Missing final values retain package resolution/aspect and fps (default 30),
libx264 CRF 17 / slow / yuv420p, and AAC 192k / 48000 Hz. Missing preview
values retain at most 15 fps, scale 0.5, CRF 26 / veryfast; codec, pixel format
and audio inherit final settings. With no profile these are the existing defaults.

Timeline, lip-sync envelopes and caption cues use final fps. Builtin and
HyperFrames capture native samples at `i / rendered_fps`; preview samples the
same timeline at preview fps. Final mux uses CFR at that same fps, with no
upsampling or interpolation. Clip sequences are extracted at the fps actually
rendered; their motion cadence remains limited by the source file. Intermediate
segments retain the existing high-quality encoder approach. Effective fps,
scale and encoding settings enter segment cache keys. QA checks effective
size, CFR/frame count, codecs, pixel format, audio bitrate (within 10%) and
sample rate, plus best-effort x264 SEI CRF (warns when unavailable).

### Bitrate and SDR

Optional video `bitrate` selects FFmpeg average bitrate mode (`-b:v`) instead of `-crf`; `maxrate` and `bufsize` must be specified together and maxrate must not be below bitrate. Positive integer strings accept k/M suffixes, e.g. 15M, 20M, 40M. Explicit null clears inherited rate settings for previews. With no bitrate, existing CRF behaviour remains. A 15 Mbps target and 20 Mbps VBV cap are encoding targets, not a guaranteed 10 Mbps floor; simple scenes may average lower. QA reports measured video bitrate in bitrate mode instead of asserting CRF.

The current renderer writes MP4/H.264 SDR with BT.709 matrix/primaries/transfer, limited range, and 8-bit yuv420p for the registered profile. QA checks SDR tags and pixel format. Native frame sampling stays at the selected project fps; there is no automatic motion interpolation. An SDR output tag does not prove HDR source images were tone-mapped correctly: inspect input clips, request a real SDR export for PQ/HLG sources, and perform visual review. Project-specific delivery requirements belong in project.json and its creation prompt, not universal cvp/1 scene fields.
