"""Export a Rio design-team prompt and actual references; never generates media."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def source(root, relative, field):
    if not isinstance(relative, str) or Path(relative).is_absolute() or '..' in Path(relative).parts or '\\' in relative:
        raise ValueError(f'{field}: unsafe reference path')
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f'{field}: missing or unsafe reference {relative}')
    return path


def create_handoff(root, out, story=None, replace=False, asset_ids=None):
    root, out = Path(root).resolve(), Path(out).resolve()
    if out.exists():
        known = {'prompt.md', 'attachment-list.json', 'design-handoff.zip'}
        if not replace or not out.is_dir() or any(p.name not in known or not p.is_file() or p.is_symlink() for p in out.iterdir()):
            raise FileExistsError(f'Preserve existing handoff: {out}; choose a new output directory')
    cfg = json.loads((root / 'project.json').read_text(encoding='utf-8'))
    if cfg.get('id') != 'rio-verse':
        raise ValueError('This skill requires the registered Rio Verse project')
    char = cfg['active_character']
    master = source(root, char['canonical_reference'], 'active_character.canonical_reference')
    metadata = source(root, char['metadata'], 'active_character.metadata')
    guidelines = source(root, char['guidelines'], 'active_character.guidelines')
    data = json.loads(metadata.read_text(encoding='utf-8'))
    if any(data.get(key) != char.get(key) for key in ('id', 'version')):
        raise ValueError('Character metadata conflicts with registered identity')
    files = {'character-pack/' + master.name: master,
             'character-pack/character.json': metadata, 'character-pack/CHARACTER.md': guidelines}
    for entry in data.get('assets', []):
        if entry.get('type') == 'reference_crop':
            files['character-pack/' + entry['path']] = source(metadata.parent, entry['path'], 'character reference')
    for target, relative in {
        'package-spec.md': str(Path(cfg.get('production', {}).get('engine', 'engine')) / 'references/package-spec.md'),
        'UNIVERSAL_ZIP_CREATION_PROMPT.md': 'UNIVERSAL_ZIP_CREATION_PROMPT.md',
        'production-zip-template.md': 'docs/templates/production-zip.md',
    }.items():
        files[target] = source(root, relative, target)
    production = cfg.get('production', {})
    if production.get('scene_generation'):
        producer = Path(production.get('engine','engine'))
        files['scene-generation.md'] = source(root, str(producer / 'references/scene-generation.md'), 'scene generation spec')
        files['animation-presets.json'] = source(root, str(producer / 'assets/animation-presets.json'), 'animation presets')
        toolchain=production['scene_generation'].get('rig_toolchain') or {}
        if toolchain.get('documentation'):
            files['rigging-toolchain.md']=source(root,toolchain['documentation'],'local rig toolchain guide')
        library_path = source(root, production['scene_generation']['animation_library'], 'animation library')
        files['animation-library/library.json'] = library_path
        library = json.loads(library_path.read_text())
        files['asset-library.md'] = source(root, str(producer / 'references/asset-library.md'), 'asset library spec')
        selected=set(asset_ids or [])
        entries={item.get('id'):item for item in library.get('assets', [])}
        if selected-set(entries): raise ValueError('Unknown selected library assets: '+', '.join(sorted(selected-set(entries))))
        paths=set()
        for aid in selected:
            item=entries[aid]
            if item.get('review') in ('REJECTED','DEPRECATED'): raise ValueError('Selected asset is not production-eligible: '+aid)
            paths.add(item['path'])
            if item.get('kind')=='character':
                descriptor=json.loads(source(library_path.parent,item['path'],'character template').read_text())
                for layer in descriptor.get('layers',[]):
                    paths.update(p for p in [layer.get('src'),*(layer.get('poses') or {}).values()] if p)
        for path in sorted(paths):
            file=source(library_path.parent,path,'selected animation asset')
            expected=next((item.get('sha256') for item in library.get('assets',[]) if item['path']==path),None)
            if expected and hashlib.sha256(file.read_bytes()).hexdigest()!=expected: raise ValueError('Selected asset changed: '+path)
            files['animation-library/'+path]=file
        for reference in (cfg.get('visual_style') or {}).get('approved_motion_references', []):
            files['motion-reference/' + Path(reference).name] = source(root, reference, 'motion reference')
    template = source(root, 'docs/prompts/fixed-story-to-zip.md', 'fixed prompt').read_text(encoding='utf-8')
    if template.count('<!-- STORY_INPUT -->') != 1:
        raise ValueError('Fixed prompt requires exactly one STORY_INPUT marker')
    prompt = template.replace('<!-- STORY_INPUT -->', story if story and story.strip() else
                              '<Dán câu chuyện hoặc kịch bản tại đây; giữ nguyên phần prompt phía trên.>')
    prod = cfg.get('production', {})
    contract = prod.get('design_handoff') or {}
    count=contract.get('preferred_scene_count',contract.get('scene_count',20))
    duration=contract.get('clip_duration_seconds',[5,8])
    if not isinstance(count,int) or isinstance(count,bool) or count<1 or duration != [5,8]:
        raise ValueError('Invalid preferred scene count or supported scene duration')
    # Export selected creative settings only, never credentials, billing assertions or caches.
    settings = {key: cfg[key] for key in ('id', 'language', 'visual_style') if key in cfg}
    if 'visual_style' in settings:
        settings['visual_style'] = {**settings['visual_style'], 'source_of_truth': 'character-pack/' + master.name}
    settings['active_character'] = {'id': char['id'], 'version': char['version'],
                                    'reference': 'character-pack/' + master.name}
    settings['production'] = {key: prod[key] for key in ('design_handoff', 'voice', 'motion', 'render', 'scene_generation', 'episode') if key in prod}
    settings_text = json.dumps(settings, ensure_ascii=False, indent=2) + '\n'
    payloads = {target: path.read_bytes() for target, path in files.items()}
    for target, old_link in (('UNIVERSAL_ZIP_CREATION_PROMPT.md', 'docs/prompts/fixed-story-to-zip.md'),
                             ('production-zip-template.md', '../prompts/fixed-story-to-zip.md')):
        payloads[target] = payloads[target].decode('utf-8').replace('](' + old_link + ')', '](prompt.md)').encode('utf-8')
    payloads['UNIVERSAL_ZIP_CREATION_PROMPT.md']=payloads['UNIVERSAL_ZIP_CREATION_PROMPT.md'].replace(b'](docs/templates/production-zip.md)',b'](production-zip-template.md)')
    payloads.update({'prompt.md':prompt.encode('utf-8'),'project-settings.json':settings_text.encode('utf-8')})
    inventory = {target: {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
                 for target, data in payloads.items()}
    inventory_text = json.dumps(inventory, ensure_ascii=False, indent=2) + '\n'
    out.mkdir(parents=True, exist_ok=replace)
    (out / 'prompt.md').write_text(prompt, encoding='utf-8')
    (out / 'attachment-list.json').write_text(inventory_text, encoding='utf-8')
    archive = out / 'design-handoff.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('attachment-list.json', inventory_text)
        for target, data in payloads.items():
            z.writestr(target, data)
    return {'kind': 'DESIGN_HANDOFF_NOT_PRODUCTION_PACKAGE', 'prompt': str(out / 'prompt.md'),
            'handoff_zip': str(archive), 'attachment_inventory': str(out / 'attachment-list.json'),
            'scene_count':count,'scene_count_policy':contract.get('scene_count_policy','fixed'),'target_duration_seconds':prod.get('episode',{}).get('duration_seconds',[90,120]),'clip_duration_seconds':duration,'reference_files':len(files),'selected_asset_ids':sorted(asset_ids or []),
            'story': 'FILLED' if story and story.strip() else 'REUSABLE_TEMPLATE', 'media_generated': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', type=Path)
    parser.add_argument('--story-file', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--asset-ids', nargs='*', default=[])
    args = parser.parse_args()
    root = args.project_root
    if root is None:
        root = next((p for p in (Path.cwd(), *Path.cwd().parents) if (p / 'project.json').is_file()),
                    Path(__file__).resolve().parents[1])
    out = args.out or Path(__file__).resolve().parents[1] / 'handoff'
    story = args.story_file.read_text(encoding='utf-8') if args.story_file else None
    try:
        result = create_handoff(root, out, story, replace=args.out is None, asset_ids=args.asset_ids)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f'BLOCKED: {exc}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
