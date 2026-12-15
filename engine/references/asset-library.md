# Reusable project asset library

The project registers one library root and its library.json catalog outside this universal skill. Keep imported character masters immutable. Catalog entries identify original physical files; they are not automatic visual approval.

## Resolve before generating

Search kind, style_id, character_id/version, exact variants and tags. Kinds: character, pose, expression, part, motion, environment, prop, clip. Environment variants include place, time (day/dawn/dusk/night), weather and framing; missing daytime city art must not silently resolve to dusk. Character states must match the intended character version, outfit, canvas and supported articulation. Inspect existing REVIEW_REQUIRED candidates before deciding a state is missing. APPROVED sorts first; REJECTED/DEPRECATED/corrupt files never resolve.

`cvp.py assets <root> --query request.json`:

```json
{"kind":"environment","style_id":"your-style","variants":{"place":"city","time":"day"}}
```

If missing, first check whether existing layers plus an animation/light preset can truthfully achieve the requested scene. Otherwise use the authorized image tool to create only the missing production asset. Save a distinct meaningful variant, not another copy of the same neutral character or environment.

`cvp.py assets <root> --register record.json`:

```json
{"id":"city-day-clear","kind":"environment","style_id":"your-style","variants":{"place":"city","time":"day","weather":"clear"},"tags":["city"],"source_file":"/absolute/generated/plate.png","review":"REVIEW_REQUIRED","provenance":{"tool":"available authorized image tool","prompt":"actual prompt or explicitly labelled summary","references":["canonical master"]}}
```

Registration reuses an existing matching semantic id, detects incompatible id variants and shares identical physical bytes across logical records. It never overwrites registered artwork. A targeted repair uses an explicit new revision id and retires the old failed entry; it is not permission for untracked duplicates. APPROVED registration requires actual review_evidence. After inspecting a stored asset, `cvp.py assets <root> --review review.json` updates its state using id, current sha256, review and review_evidence; changed bytes cannot inherit approval. Library-relative paths cannot escape the library. Source files outside the library are copied once into a content-addressed kind/id folder. Future operations read catalog paths, not hard-coded assumptions about file placement.

## Character and motion templates

A project character JSON describes real production layers, source paths relative to the library, pivots, canvas, pose/expression mappings, capabilities and missing states. Use it to instantiate each scene at a new position/scale; do not rebuild its geometry from scratch. Register new expressions/parts and update the descriptor when actually available. A whole-head expression overlay is not independent eye/mouth articulation. A partial shoulder template is not a complete rig. Create a grip or finger state only when the action needs it; match its original wrist anchor and review actual contact.

Motion presets contain data, not executable code:

```json
{"spec":"cvp-motion/1","requires":["arm"],"actions":[{"target":"arm","at":0.2,"duration":0.8,"to":{"rotation":-25},"ease":"power2.inOut"}]}
```

A scene references the preset via `action_sets: [{"src":"assets/library/motions/reach.json","targets":{"arm":"right_arm"},"at":0.4,"time_scale":1}]`. Bind every required target to an actual compatible layer. The runner expands actions deterministically and validates total timing; source bytes participate in cache hashes. Prefer target/time/parameter reuse over copying entire timelines. Existing primitive GSAP presets remain available for simple operations.

Keep reusable art and motion independent of episode wording. After rendering a genuinely reusable silent clip, register it once as kind clip with location/time/action variants, character version where applicable, input fingerprint/provenance and its actual review state. Keep episode-specific clips only in episode checkpoints unless they have real reuse value. Cache reusable clips only when their actual story action/style/location can be reused; a filename or file count does not establish relevance. Local episode checkpoints already cache unchanged scene renders. Materialize only the selected assets and transitive source dependencies into a portable production package; do not ship the entire growing library each time.
