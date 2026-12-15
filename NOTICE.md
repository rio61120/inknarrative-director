# Rights and third-party notices

Rio's supplied master, reference assets and project artwork remain their owners' property. This GitHub-ready bundle does not invent a licence or confirm ownership on their behalf. Public hosting and granting reuse rights are separate decisions; the project LICENSE grants no new blanket rights.

npm dependencies are installed from pinned manifests/lockfiles, not vendored into the release. Their upstream notices/terms remain applicable: rig-c core/player and Bun have their own MIT notices; GSAP, HyperFrames, Three.js, sharp and transitive packages retain their published terms. No official Spine runtime is installed. Do not copy upstream rig-c benchmark/reference art into Rio productions.

Bundled sound files have attribution/licence records in [engine/assets/sfx/CREDITS.md](engine/assets/sfx/CREDITS.md), with licence texts alongside them. Keep required credits in final deliveries. Test examples are regression fixtures, not Rio production defaults.

No API keys, local .env, TTS quota ledger, voice cache, historical productions or node_modules belong in the published release. scripts/release.py uses an explicit allowlist and checks these exclusions.
