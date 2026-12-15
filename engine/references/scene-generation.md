# Scene generation: reuse first, optional source PNG

Use this branch for code-driven subject/object animation or reusing a suitable silent scene MP4. It outputs visual clips; a story-to-final request continues through measured TTS, timeline, overlays, audio and final assembly using workflow.md.

## Authoring

Read the project contract, character production descriptor, library catalog and relevant story/reference art. The invoking agent interprets prose, resolves assets and uses available authorized image tools only for missing parts/states/backgrounds. The CLI does not generate images or infer a rig from a flattened PNG. See [asset-library.md](asset-library.md).

Write animation-scenes.json keyed by scene id. A definition has duration (5–8 seconds for this branch), motion_intent and either layers/actions or a clip. Scene ids/count follow the manifest, not a hard-coded quota. PNG export is **off by default**; add export_source:true only for a real source-still requirement.

Existing compatible clip:

```json
{"id":"s01","duration":5,"clip":"assets/library/clips/city-day.mp4","clip_start":0,"motion_intent":"Reviewed traffic crosses the daytime street"}
```

The runner checks coverage/profile. An exact compliant clip is copied without recapture or re-encoding; a compatible SDR segment can be trimmed/encoded. Insufficient coverage blocks, never freezes/loops. Unknown/HDR colour requires proper review/conversion before use, not metadata relabelling. Actual action and relevance remain perceptual checks.

Layered composition uses parent-first layers: id, role, src (PNG/JPG/WebP/SVG), x/y/width/height, optional parent/origin/rotation/opacity/fit/poses/clip polygon/z. Groups use kind:group. Child coordinates are local. Roles: background/environment/character/body/face/limb/object/foreground/light/camera. Set explicit z where foreground occlusion matters; default order follows the layer list. Reference crops are not sprites.

Actions use target, at, duration (total including repeats), to/from (x/y/rotation/scaleX/scaleY/opacity), ease/repeat/yoyo, a primitive preset or pose variant. `action_sets` binds reusable cvp-motion/1 presets from the project library; see [asset-library.md](asset-library.md). Use installed GSAP and existing presets before creating raster variants. Independent limbs, faces or story objects must act; camera/parallax/whole-body translation alone cannot satisfy acting.

Contacts specify at, from/to {layer,point:[pixel-x,pixel-y]} and tolerance in output pixels. This checks authored geometry near captured timestamps, not automatic physics, grasp or IK. Actually inspect the hand/object contact. continuity_from names an earlier dependent scene: use its real final state in the next initial state. Upstream output hashes invalidate dependent caches.

## Execution

`cvp.py generate-scenes <package.zip|dir> --out <work> --retries 1 --batch-size 1`

All scenes run sequentially. States: PENDING, GENERATING, RENDERING, VALIDATING, PASS, REVIEW_REQUIRED, FAILED. Checkpoints and missing-assets.json persist; the invoking agent resolves real asset gaps then resumes. Batch size never means waiting for approval.

Mandatory output: package/assets/scenes/sXX/action.mp4 and technical-qa.json. Optional source.png only with export_source:true. Keep character/background raster sources when the animation actually needs them; do not generate a full scene PNG first when a layered composition or clip suffices. Existing historical PNGs/productions remain intact.

New layered scenes use exact GSAP seeks and actual HyperFrames capture; FFmpeg encodes silent 1080×1920, CFR30, H.264, 10–20 Mbps (15M target), yuv420p SDR BT.709. Clip reuse can bypass HyperFrames scene capture; final episode assembly still obeys the project renderer. Missing required capture capability blocks without fallback or paid installation. FFprobe validates profile/duration/frame count and full FFmpeg decode checks integrity. No audio, baked captions, watermark or unrelated duplicate footage in reusable clips.

Cache hashes cover definitions, referenced art/preset bytes, relevant story direction, style, continuity outputs and rendering code. Changing final sound cues or quote overlays alone does not require recapturing the scene. Optional PNG absence is not a cache miss. Keep successful scenes, retry bounded failures, remove owned temporary render files, and repair only affected assets/actions.

## Review and packaging

Inspect representative frames and actual motion for identity, expression, contact, clipping, weight and continuity. Record PASS/FAIL/NOT_REVIEWED separately, bound to actual output hashes:

`cvp.py review-scene <work> s01 --visual PASS --motion PASS --continuity PASS --evidence "actual reviewed time ranges"`

Only all-PASS scenes plus valid cvp/1 and required docs produce production.zip on resume. MP4-only packages are valid; no PNG quota. Preserve editable final text/quote overlays and chosen caption mode in the executable manifest. Internal voice/audio direction can be text plans; do not leave nonexistent recording paths in the manifest. A source ZIP is optional for story-to-final work, not an excuse to stop before the requested narrated film.
