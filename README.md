# InkNarrative Director

One self-contained agent skill for Rio Verse cinematic comic animation. Give it a story; it plans reusable assets/acting, uses the configured Vietnamese narrator, and assembles a 90–120 second portrait video at 1080×1920/CFR30 with captions and quote highlights.

## Install

Clone/download this repository into a folder named `inknarrative-director`, or install its root folder with your agent's GitHub skill installer. The root [SKILL.md](SKILL.md) is the only project skill entry point.

Requirements: Python3.11+, Node22+, npm, FFmpeg/FFprobe and installed Chrome/Chromium. Set CHROME_PATH when Chrome is not in its default location. Bun is installed project-locally; the system Bun is untouched.

```bash
python3 scripts/setup.py --install
python3 scripts/setup.py --check
```

Setup restores pinned runtime/compiler/player dependencies and links this skill plus the upstream rig-c skills for local agent discovery. Invoke `$inknarrative-director` on the next turn/session. From an installed skill, resolve commands relative to its actual root path.

Copy .env.example to .env in a new installation and configure your own TTS credentials only when needed. Preserve an existing .env. FREE_ONLY and zero spending caps are the defaults; setup never calls TTS/image services or changes billing. No keys or voice quota confirmations are shipped.

## Use

```text
$inknarrative-director Tạo video từ câu chuyện sau: ...
```

For a prompt/reference brief without producing an episode:

```bash
python3 scripts/create_prompt.py --story-file /absolute/story.txt
```

The generated handoff/ contains one current prompt, attachment inventory and input brief ZIP. It is ignored by Git and is not a finished production package. Add --asset-ids only for selected assets needed outside this workspace.

## Source layout

```text
SKILL.md + agents/        one discoverable project skill
project.json              live identity/style/output/voice contract
assets/characters/        original master and reference metadata/crops
assets/animation-library/ reusable production art, character descriptor and motions
engine/                   local animation/TTS/mix/capture/QA code and regression fixtures
tools/rig-animation/      pinned rig-c + independent player and installation check
scripts/                  setup, brief export and release packaging
docs/                    project production/rigging guidance and fixed prompt
tests/                   export/release tests
```

Shared assets resolve by style/character/version/place/time variants before generation. Reuse compatible clips or animate real independent parts; generate/register only missing states. Scene PNGs are optional. Finished productions, caches, generated archives and node_modules do not belong in Git.

## Verify and package

```bash
python3 -B -m unittest discover -s engine/tests
python3 -B -m unittest discover -s tests
npm run check --prefix tools/rig-animation
python3 scripts/release.py
```

Release writes dist/inknarrative-director.zip and a SHA256 file using an explicit source allowlist. CI checks source/tests/archive exclusions. No upload or GitHub repository creation is performed by packaging.

## Current limits

The original DOM/GSAP scene pipeline and real HyperFrames capture work. Rig-c compiler and independent browser player are installed/tested separately; Rio still has a partial shoulder character template. A full skeletal Rio rig and rig-player-to-HyperFrames adapter are **not implemented**. No rigging or production-quality approval follows from installation or technical tests alone.

See [production guidance](docs/production.md), [local rigging guide](docs/rigging.md), [NOTICE.md](NOTICE.md) and [LICENSE](LICENSE). This distribution does not grant blanket rights to Rio artwork or third-party assets.
