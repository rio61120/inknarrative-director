"""Export an image-asset request (not a video prompt) with the real Rio references; never generates media."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

REFERENCES = {
    'rio_character_sheet.png': 'assets/characters/rio/v2.0/rio_character_sheet.png',
    'turnaround/front.png': 'assets/characters/rio/v2.0/references/turnaround/front.png',
    'turnaround/three_quarter.png': 'assets/characters/rio/v2.0/references/turnaround/three_quarter.png',
    'turnaround/right_profile.png': 'assets/characters/rio/v2.0/references/turnaround/right_profile.png',
    'turnaround/left_profile.png': 'assets/characters/rio/v2.0/references/turnaround/left_profile.png',
    'turnaround/back.png': 'assets/characters/rio/v2.0/references/turnaround/back.png',
    'poses/running.png': 'assets/characters/rio/v2.0/references/poses/running.png',
    'environment-style.png': 'assets/animation-library/environments/city-evening.png',
    'pose-canvas-neutral.png': 'assets/animation-library/rio-v2.0/poses/neutral-draft.png',
}


def create_request(root, out, request_text, replace=False):
    root, out = Path(root).resolve(), Path(out).resolve()
    known = {'prompt.md', 'attachment-list.json', 'asset-request.zip'}
    if out.exists() and (not replace or not out.is_dir() or any(p.name not in known or not p.is_file() for p in out.iterdir())):
        raise FileExistsError(f'Preserve existing folder: {out}; choose a new output directory')
    template = (root / 'docs/prompts/asset-request.md').read_text(encoding='utf-8')
    if template.count('<!-- REQUEST_INPUT -->') != 1:
        raise ValueError('Template requires exactly one REQUEST_INPUT marker')
    if not request_text.strip():
        raise ValueError('Empty request')
    prompt = template.replace('<!-- REQUEST_INPUT -->', request_text.strip())
    payloads = {}
    for target, relative in REFERENCES.items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f'Missing reference {relative}')
        payloads['references/' + target] = path.read_bytes()
    payloads['prompt.md'] = prompt.encode('utf-8')
    inventory = {t: {'sha256': hashlib.sha256(d).hexdigest(), 'bytes': len(d)} for t, d in payloads.items()}
    text = json.dumps(inventory, ensure_ascii=False, indent=2) + '\n'
    out.mkdir(parents=True, exist_ok=replace)
    (out / 'prompt.md').write_text(prompt, encoding='utf-8')
    (out / 'attachment-list.json').write_text(text, encoding='utf-8')
    with zipfile.ZipFile(out / 'asset-request.zip', 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('attachment-list.json', text)
        for target, data in payloads.items():
            z.writestr(target, data)
    return {'kind': 'ASSET_REQUEST_NOT_PRODUCTION_PACKAGE', 'prompt': str(out / 'prompt.md'), 'zip': str(out / 'asset-request.zip'),
            'references': sorted(payloads), 'media_generated': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--request-file', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--replace', action='store_true')
    args = parser.parse_args()
    try:
        result = create_request(args.project_root, args.out, args.request_file.read_text(encoding='utf-8'), args.replace)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'BLOCKED: {exc}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
