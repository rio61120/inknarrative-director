"""Project-owned reusable assets. Search before creation; never certify artwork by hash alone."""
import hashlib
import json
from pathlib import Path
import re
import shutil

KINDS = {'character', 'pose', 'expression', 'part', 'motion', 'environment', 'prop', 'clip'}


def read(root):
    path = Path(root) / 'library.json'
    return json.loads(path.read_text()) if path.is_file() else {'spec':'cvp-library/1', 'assets':[]}


def asset_path(root, value):
    if not isinstance(value, str) or Path(value).is_absolute() or '..' in Path(value).parts or '\\' in value:
        raise ValueError('unsafe library asset path')
    path = (Path(root) / value).resolve()
    if not path.is_relative_to(Path(root).resolve()): raise ValueError('unsafe library asset path')
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(root, data):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    temporary=root/'library.json.part';temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');temporary.replace(root/'library.json')


def review(root, record):
    data=read(root)
    if record.get('review') not in ('APPROVED','REVIEW_REQUIRED','REJECTED','DEPRECATED') or not record.get('review_evidence'): raise ValueError('review needs a verdict and actual evidence')
    item=next((i for i in data['assets'] if i.get('id')==record.get('id')),None)
    if not item: raise ValueError('unknown asset id')
    path=asset_path(root,item['path'])
    if record.get('sha256')!=item['sha256'] or not path.is_file() or digest(path)!=item['sha256']: raise ValueError('asset changed; review must bind to current bytes')
    item.update(review=record['review'],review_evidence=record['review_evidence']);write(root,data)
    return item


def find(root, query):
    found = []
    for item in read(root)['assets']:
        if item.get('review') in ('REJECTED', 'DEPRECATED'): continue
        if any(item.get(k) != query[k] for k in ('id','kind','style_id','character_id','character_version') if k in query): continue
        if any(item.get('variants', {}).get(k) != v for k,v in query.get('variants', {}).items()): continue
        if not set(query.get('tags', [])).issubset(item.get('tags', [])): continue
        path = asset_path(root, item['path'])
        if path.is_file() and digest(path) == item['sha256']: found.append(item)
    return sorted(found, key=lambda x: (x.get('review') != 'APPROVED', x.get('id', x['path'])))


def register(root, record):
    root = Path(root).resolve(); data = read(root)
    if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,127}', record.get('id','')): raise ValueError('invalid asset id')
    if record.get('kind') not in KINDS or not record.get('style_id'): raise ValueError('kind and style_id required')
    if not isinstance(record.get('variants',{}),dict) or not isinstance(record.get('tags',[]),list): raise ValueError('variants must be an object and tags an array')
    if record.get('review', 'REVIEW_REQUIRED') not in ('APPROVED','REVIEW_REQUIRED','REJECTED','DEPRECATED'): raise ValueError('invalid review state')
    if record.get('review') == 'APPROVED' and not record.get('review_evidence'): raise ValueError('approval needs actual review evidence')
    identity = ('kind','style_id','character_id','character_version','variants')
    for old in data['assets']:
        if old.get('id') != record['id']: continue
        if any(old.get(k, {} if k=='variants' else None) != record.get(k, {} if k=='variants' else None) for k in identity): raise ValueError('asset id conflict; use the correct variant id')
        path = asset_path(root, old['path'])
        if not path.is_file() or digest(path) != old['sha256']: raise ValueError('registered asset changed; repair explicitly')
        return {'status':'REUSED', 'asset':old}
    source = Path(record['source_file']).resolve()
    extensions={'.json'} if record['kind'] in ('character','motion') else {'.mp4'} if record['kind']=='clip' else {'.png','.jpg','.jpeg','.webp','.svg'}
    if source.suffix.lower() not in extensions: raise ValueError('unsupported source type for asset kind')
    if not source.is_file(): raise ValueError('source_file missing')
    if record['kind'] in ('character','motion'):
        expected='cvp-motion/1' if record['kind']=='motion' else 'cvp-character/1'
        if json.loads(source.read_text()).get('spec')!=expected: raise ValueError('unsupported production descriptor spec')
    sha = digest(source)
    shared = next((i for i in data['assets'] if i['sha256']==sha and asset_path(root,i['path']).is_file() and digest(asset_path(root,i['path']))==sha), None)
    if shared:
        relative = shared['path']
    elif source.is_relative_to(root):
        relative = str(source.relative_to(root))
    else:
        relative = f"{record['kind']}s/{record['id']}/{sha[:16]}{source.suffix.lower()}"
        target = asset_path(root, relative); target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, target)
    item = {k:v for k,v in record.items() if k != 'source_file'}
    item.update(path=relative, sha256=sha, review=record.get('review','REVIEW_REQUIRED'))
    data['assets'].append(item); data['spec']='cvp-library/1'
    write(root,data)
    return {'status':'CONTENT_REUSED' if shared else 'REGISTERED','asset':item}
