# Audio: voice, mix, master, licences

## Gemini TTS (`audio.voice.mode = "tts"`)

The bundled engine (`scripts/voice/`) calls the Gemini Interactions API directly (no SDK) and is built to never spend money silently:

- **Configuration** comes from the project's `.env` (found by walking up from the working folder): `GEMINI_API_KEY`, `GEMINI_TTS_ENABLED=true`, `GEMINI_TTS_MODEL_ID` (default `gemini-3.8-flash-tts`), `GEMINI_TTS_VOICE_NAME` (default voice for `narrator`), `GEMINI_TTS_LANGUAGE`.
- **FREE_ONLY policy:** `GEMINI_TTS_USAGE_MODE=FREE_ONLY` requires the one-time user confirmation `GEMINI_TTS_FREE_PROJECT_CONFIRMED=true` + `GEMINI_TTS_FREE_PROJECT_FINGERPRINT` (it becomes invalid when the key or project changes), with paid usage disabled and zero USD caps. Changing these is the user's decision only.
- **Cache:** `cache/voice/<sha256>.wav|.json`. The key covers model, voice, language, character, direction and text, so an identical line is reused with zero network calls. Never delete the cache or `budget-ledger.json`.
- **Ledger:** every request is reserved and settled in `cache/voice/budget-ledger.json`. Outcomes that may have been charged are recorded as `uncertain`. Don't retry those blindly.
- **Errors** come back as codes: `NOT_CONFIGURED`, `DISABLED`, `FREE_PROJECT_UNCONFIRMED`, `QUOTA_EXHAUSTED`, `RATE_LIMITED`, `OUTCOME_UNCERTAIN`, `OFFLINE_MISSING_AUDIO`... Report the code and the options. Don't work around them.
- `--voice offline` makes zero network requests (cache only). `--voice skip` renders without speech. Use it only after the user agrees.
- Only blocks whose text, voice or direction changed are regenerated. Others reuse the manifest/cache (`audio/voice-manifest.json`).

Voice direction that works: one `voice` profile per character (`voice_name`, `personality`, `age`, `gender`, `pace`, `accent`). Each line's `emotion` holds the performance ("whispering, scared", "laughing while talking"). Keep the spoken `text` clean: no brackets, no stage directions. Asterisk emphasis is stripped before synthesis.

Voices: Zephyr, Puck, Charon, Kore, Fenrir, Leda, Orus, Aoede, Callirrhoe, Autonoe, Enceladus, Iapetus, Umbriel, Algieba, Despina, Erinome, Algenib, Rasalgethi, Laomedeia, Achernar, Alnilam, Schedar, Gacrux, Pulcherrima, Achird, Zubenelgenubi, Vindemiatrix, Sadachbia, Sadaltager, Sulafat. Verified facts and prices are in `config/gemini-tts.json` (re-verify after its `pricing_valid_until`).

## One performer for the episode

When requested, follow [acting-and-continuity.md](acting-and-continuity.md). Register `production.voice.single_speaker: true` and a `production.voice.profile` object in project.json. Use cvp character voice field names (`voice_name`, `model_id`, `age`, `gender`, `accent`, `pace`, `style`, `personality`). Intake and the standalone voice stage fill that profile for **every dialogue speaker ID**, including visual-character aliases; explicit conflicting fields block before synthesis or recording normalization. Projects without this policy retain per-character casting. Keep language consistent in the episode manifest; pin one model in the profile to avoid content-aware model changes.

Use the same moderate storyteller direction throughout. Line emotions may change emphasis and pace slightly; directions must not introduce a different person, accent, age or caricature voice. Group text into coherent narration blocks, not one request per sentence when avoidable. This engine still synthesizes blocks separately: it does not provide audio-reference conditioning or guarantee identical timbre across takes. Listen to consecutive scenes for timbre, accent, pitch range and delivery; repair only incompatible takes. A valid cache key is not a listening PASS. Preserve existing caches/ledger and historical manifests when changing the casting for new work.

For stricter continuity, request a continuous recording/session from one narrator plus line IDs and timecodes, then externally split into per-line WAV files for `mode: files`. A full-take WAV alone is not automatically segmented by this engine. Declare speaker/session provenance and review the audio; `files` mode and profile metadata cannot certify who actually spoke. Keep spoken audio out of scene clips by default; omitted `audio_gain_db` leaves it silent. Ambient voices/lyrics/quotes must not introduce extra speakers under a one-person requirement.

## Recorded voice (`"files"`)

Each line's `file` is normalized to 48 kHz mono, with leading and trailing silence trimmed. Its measured length drives the timeline and lip-sync.

## Timeline

Speech is measured first, and the picture is timed to it. Lines start at `at` (default 0.25 s) and follow each other with a 0.15 s gap. A scene lasts until its last line plus `hold`, unless a longer `duration` is set. Caption phrases are split at punctuation and short word groups, timed proportionally (`speech_timing` says `measured` or `estimated`). Phrases under 0.75 s are merged.

## Mix and master (`scripts/engine/audio.py`)

- Every source is resampled to 48 kHz stereo and placed on the absolute timeline with `adelay`.
- Music with `duck: true` passes through a sidechain compressor keyed by the dialogue (threshold 0.03, ratio 6, attack 25 ms, release 350 ms).
- Ambience beds fade 0.35 s in / 0.45 s out around their scene. Music fades in/out per `fade_in`/`fade_out`.
- A limiter at −1 dBFS protects the bus. Then a **two-pass linear loudnorm** to the package target (default −14 LUFS integrated, −1.5 dBTP). The result is **measured again**. If linear gain can't reach the target, a dynamic loudnorm pass is used and noted.
- QA re-measures the delivered MP4 (integrated loudness, true peak) and flags long silences.

## Licences

Package audio needs a `license` value. The built-in library (`lib:*`) is either generated in-house (CC0) or CC0/CC-BY with credits in `assets/sfx/CREDITS.md`. `lib:music_carefree` needs the CC BY 4.0 credit, which `delivery.md` includes automatically. Regenerate the procedural SFX with `python3 scripts/foley.py` (deterministic, identical bytes).
