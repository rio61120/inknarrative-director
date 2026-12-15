"""Resumable visual scene production. AI artwork is supplied by the invoking agent, never fabricated here."""
import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import time
import zipfile

from . import lipsync

SKILL = Path(__file__).resolve().parents[2]
STATES = ('PENDING', 'GENERATING', 'RENDERING', 'VALIDATING', 'PASS', 'REVIEW_REQUIRED', 'FAILED')
PRESETS = json.loads((SKILL / 'assets/animation-presets.json').read_text())

ROLES = {'background', 'environment', 'character', 'body', 'face', 'limb', 'object', 'foreground', 'light', 'camera'}
TRANSFORMS = {'x', 'y', 'rotation', 'scaleX', 'scaleY', 'opacity'}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.part')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8'); tmp.replace(path)


def file_path(pkg, value):
    if not isinstance(value, str) or Path(value).is_absolute() or '..' in Path(value).parts or '\\' in value:
        raise ValueError(f'unsafe asset path: {value}')
    p = (Path(pkg) / value).resolve()
    if not p.is_relative_to(Path(pkg).resolve()): raise ValueError(f'unsafe asset path: {value}')
    return p


def expand_actions(scene, pkg=None):
    authored = copy.deepcopy(scene.get('actions', []))
    for use in scene.get('action_sets', []):
        if pkg is None: raise ValueError('action_sets require a package root')
        path = file_path(pkg, use['src'])
        preset = json.loads(path.read_text())
        if preset.get('spec') != 'cvp-motion/1': raise ValueError('unsupported motion preset')
        bindings = use.get('targets', {})
        if set(preset.get('requires', [])) - set(bindings): raise ValueError('missing motion target binding')
        scale, offset = use.get('time_scale', 1), use.get('at', 0)
        if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in (scale,offset)) or scale<=0 or offset<0: raise ValueError('invalid motion time scale/offset')
        for action in preset.get('actions', []):
            if action['target'] not in bindings: raise ValueError('missing motion target binding')
            a=copy.deepcopy(action);a['target']=bindings[a['target']]
            a['at']=offset+a.get('at',0)*scale;a['duration']=a.get('duration',.3)*scale;authored.append(a)
    actions = []
    for action in authored:
        a = copy.deepcopy(action)
        if a.get('preset'):
            preset = PRESETS[a.pop('preset')]
            a = {**preset, **a, 'to': {**{k:v for k,v in preset.items() if k in TRANSFORMS}, **a.get('to', {})}}
            for k in TRANSFORMS: a.pop(k, None)
        actions.append(a)
    return actions


def validate_rig_layer(layer, pkg, duration, errors, missing):
    """A rig layer plays a rigc build (build/skeleton.model.json + images/) from a package folder on the scene clock."""
    lid, assets, ok = layer.get('id'), [], False
    try:
        folder = file_path(pkg, layer.get('rig') or '')
    except (ValueError, TypeError) as exc:
        errors.append(f'{lid}: {exc}'); return False, assets
    model = folder / 'build' / 'skeleton.model.json'
    if not model.is_file():
        missing.append(f"{layer['rig'].rstrip('/')}/build/skeleton.model.json"); return False, assets
    base = layer['rig'].rstrip('/')
    assets += [f'{base}/build/skeleton.model.json', *(f'{base}/images/{p.name}' for p in sorted((folder / 'images').glob('*.png')))]
    try: names = {a['name']: a['duration'] for a in json.loads(model.read_text())['animations']}
    except (ValueError, KeyError, TypeError): errors.append(f'{lid}: unreadable rig model'); return False, assets
    tracks = layer.get('rig_tracks')
    if not isinstance(tracks, list) or not tracks: errors.append(f'{lid}: rig_tracks required'); return False, assets
    last = -1
    for t in tracks:
        at = t.get('at') if isinstance(t, dict) else None
        if not isinstance(at, (int, float)) or isinstance(at, bool) or not math.isfinite(at) or at < 0 or at <= last or (isinstance(duration, (int, float)) and at >= duration):
            errors.append(f'{lid}: rig_tracks need strictly increasing "at" inside the scene'); return False, assets
        last = at
        if t.get('animation') not in names: errors.append(f"{lid}: unknown rig animation {t.get('animation')}"); return False, assets
        for key in ('speed', 'offset'):
            if key in t and (not isinstance(t[key], (int, float)) or isinstance(t[key], bool) or not math.isfinite(t[key]) or (key == 'speed' and t[key] <= 0)): errors.append(f'{lid}: invalid rig {key}')
        if 'loop' in t and not isinstance(t['loop'], bool): errors.append(f'{lid}: rig loop must be boolean')
    mouth = layer.get('rig_mouth')
    if mouth is not None:
        prev = -1
        if not isinstance(mouth, list): errors.append(f'{lid}: rig_mouth must be a list')
        else:
            for m in mouth:
                at = m.get('at') if isinstance(m, dict) else None
                if not isinstance(m, dict) or m.get('state') not in (*lipsync.STATES, 'smile'):
                    errors.append(f'{lid}: rig_mouth state must be one of {(*lipsync.STATES, "smile")}'); break
                if not isinstance(at, (int, float)) or isinstance(at, bool) or not math.isfinite(at) or at < prev:
                    errors.append(f'{lid}: rig_mouth needs non-decreasing "at"'); break
                prev = at
    for use in layer.get('rig_lipsync') or []:
        try:
            path = file_path(pkg, use['audio']); assets.append(use['audio'])
            if not path.is_file(): missing.append(use['audio'])
            if not isinstance(use.get('at', 0), (int, float)) or isinstance(use.get('at', 0), bool) or not math.isfinite(use.get('at', 0)) or use.get('at', 0) < 0: errors.append(f'{lid}: invalid rig_lipsync at')
        except (ValueError, KeyError, TypeError) as exc: errors.append(f'{lid}: rig_lipsync needs audio and at ({exc})')
    for key in ('rig_origin', 'rig_canvas'):
        v = layer.get(key)
        if v is not None and (not isinstance(v, list) or len(v) != 2 or any(not isinstance(n, (int, float)) or isinstance(n, bool) or not math.isfinite(n) or n <= 0 for n in v)): errors.append(f'{lid}: invalid {key}')
    return True, assets


def validate_scene(scene, pkg):
    errors, missing, ids, asset_paths = [], [], {}, []
    rigs_acting = False
    duration = scene.get('duration')
    if not isinstance(duration, (int,float)) or isinstance(duration,bool) or not math.isfinite(duration) or not 5 <= duration <= 8:
        errors.append('duration must be 5–8 seconds')
    if not isinstance(scene.get('export_source',False),bool): errors.append('export_source must be boolean')
    if scene.get('clip'):
        try:
            path=file_path(pkg,scene['clip']);asset_paths.append(scene['clip'])
            if path.suffix.lower()!='.mp4': errors.append('reused scene clip must be MP4')
            if not path.is_file(): missing.append(scene['clip'])
        except ValueError as exc: errors.append(str(exc))
        start=scene.get('clip_start',0)
        if not isinstance(start,(int,float)) or isinstance(start,bool) or not math.isfinite(start) or start<0: errors.append('invalid clip_start')
        if scene.get('layers') or scene.get('actions') or scene.get('action_sets'): errors.append('clip and layered composition are exclusive')
        if not scene.get('motion_intent'): errors.append('clip requires story-specific motion_intent and actual motion review')
        return {'errors':errors,'missing':missing,'assets':asset_paths}
    for use in scene.get('action_sets', []):
        try:
            path=file_path(pkg,use['src']);asset_paths.append(use['src'])
            if path.suffix.lower()!='.json': errors.append('motion preset must be JSON')
            if not path.is_file(): missing.append(use['src'])
        except (ValueError,KeyError) as exc: errors.append(str(exc))
    try: actions=expand_actions(scene,pkg)
    except (ValueError,KeyError,OSError,TypeError) as exc:
        errors.append('motion preset: '+str(exc));actions=[]
    for layer in scene.get('layers', []):
        lid = layer.get('id')
        if not isinstance(lid,str) or not lid.replace('_','').replace('-','').isalnum() or lid in ids:
            errors.append(f'invalid/duplicate layer id {lid}'); continue
        if layer.get('parent') and layer['parent'] not in ids: errors.append(f'{lid}: parent must be listed first')
        ids[lid] = layer
        if layer.get('role') not in ROLES: errors.append(f'{lid}: unsupported role')
        if layer.get('kind') == 'rig':
            rig_ok, rig_assets = validate_rig_layer(layer, pkg, duration, errors, missing)
            asset_paths.extend(rig_assets); rigs_acting = rigs_acting or rig_ok
        elif not layer.get('src') and layer.get('kind') != 'group': errors.append(f'{lid}: src required')
        for src in [layer.get('src'), *(layer.get('poses') or {}).values()]:
            if src:
                asset_paths.append(src)
                try:
                    path = file_path(pkg,src)
                    if path.suffix.lower() not in {'.png','.webp','.jpg','.jpeg','.svg'}: errors.append(f'{src}: unsupported layer image')
                    if not path.is_file(): missing.append(src)
                    elif path.suffix.lower()=='.svg':
                        import re
                        if re.search(r'<script|javascript:|href\s*=\s*[\"\'](?:https?:|file:)',path.read_text(),re.I): errors.append(f'{src}: unsafe SVG')
                except ValueError as exc: errors.append(str(exc))
        clip=layer.get('clip')
        if clip is not None and (not isinstance(clip,list) or len(clip)<3 or any(not isinstance(p,list) or len(p)!=2 or any(not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in p) for p in clip)):
            errors.append(f'{lid}: clip must be a normalized polygon')
        for key in ('x','y','width','height'):
            value = layer.get(key,0 if key in ('x','y') else None)
            if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value) or (key in ('width','height') and value<=0): errors.append(f'{lid}: invalid {key}')
    meaningful = rigs_acting
    for a in actions:
        target = ids.get(a.get('target'))
        if not target: errors.append(f'unknown action target {a.get("target")}')
        if a.get('preset') and a['preset'] not in PRESETS: errors.append(f'unknown preset {a["preset"]}')
        at, dur = a.get('at',0), a.get('duration',.3)
        if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in (at,dur)) or at<0 or dur<=0 or (isinstance(duration,(int,float)) and at+dur>duration+.001): errors.append('action duration exceeds scene or is invalid')
        for values in (a.get('to',{}),a.get('from',{})):
            if not isinstance(values,dict) or set(values)-TRANSFORMS or any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in values.values()): errors.append('unsupported/nonfinite transform')
        repeat = a.get('repeat', PRESETS.get(a.get('preset'),{}).get('repeat',0))
        if not isinstance(repeat,int) or not 0<=repeat<=100: errors.append('repeat must be 0–100')
        if a.get('pose') and (not target or a['pose'] not in target.get('poses',{})): errors.append('unknown pose')
        if target and target.get('role') in {'environment','face','limb','object'} and (a.get('preset') or a.get('to') or a.get('pose')):
            meaningful = True
        if target and a.get('pose') and target.get('role') in {'character','body'}: meaningful=True
    if not meaningful or not scene.get('motion_intent'): errors.append('meaningful subject/object action with motion_intent is required; camera/whole-character translation is insufficient')
    for c in scene.get('contacts', []):
        if not isinstance(c.get('at'),(int,float)) or not isinstance(duration,(int,float)) or not math.isfinite(c['at']) or not 0<=c['at']<=duration: errors.append('invalid contact time')
        for end in ('from','to'):
            anchor=c.get(end,{})
            if anchor.get('layer') not in ids or not isinstance(anchor.get('point'),list) or len(anchor['point'])!=2 or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in anchor.get('point',[])): errors.append('contact needs valid layer and pixel point')
    return {'errors':errors,'missing':sorted(set(missing)),'assets':sorted(set(asset_paths))}


def fingerprint(scene, pkg):
    h=hashlib.sha256(json.dumps(scene,sort_keys=True).encode())
    for src in validate_scene(scene,pkg)['assets']:
        path=file_path(pkg,src);h.update(src.encode());h.update(path.read_bytes() if path.is_file() else b'MISSING')
    for path in [Path(__file__),SKILL/'scripts/scene-render.mjs',SKILL/'scripts/engine/lipsync.py',SKILL/'scripts/scene-media.mjs',SKILL/'runtime/layered-player.html',SKILL/'runtime/layered-player.js',SKILL/'runtime/hyperframes/bridge.js',SKILL.parent/'tools/rig-animation/node_modules/@rig-c/play/package.json',SKILL/'assets/animation-presets.json']:
        if path.is_file():h.update(path.read_bytes())
    return h.hexdigest()


def media_names(scene):
    return ('action.mp4','source.png') if scene.get('export_source',False) else ('action.mp4',)


def output_hashes(work,sid,names=('action.mp4',)):
    folder=work/'package/assets/scenes'/sid
    return {name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in names if (folder/name).is_file()}


def expand_lipsync(scene,pkg,fps=30):
    """Rig layers with rig_lipsync [{audio, at}] get rig_mouth computed from those voice files (energy heuristic, deterministic)."""
    layers=[]
    for layer in scene.get('layers',[]):
        if layer.get('kind')=='rig' and layer.get('rig_lipsync'):
            parts=[lipsync.schedule(file_path(pkg,u['audio']),u.get('at',0),fps) for u in layer['rig_lipsync']]
            layer={**layer,'rig_mouth':lipsync.merge([*parts,*([layer['rig_mouth']] if layer.get('rig_mouth') else [])])}
            layer.pop('rig_lipsync')
        layers.append(layer)
    return {**scene,'layers':layers}


def render_scene(scene,pkg,work):
    scene_file=work/'scene-inputs'/(scene['id']+'.json')
    prepared={**expand_lipsync(scene,pkg),'actions':expand_actions(scene,pkg)}
    prepared.pop('action_sets',None)
    save(scene_file,prepared)
    result=subprocess.run(['node',str(SKILL/'scripts/scene-render.mjs'),'--pkg',str(pkg),'--scene',str(scene_file),'--out',str(work/'package/assets/scenes'/scene['id'])],capture_output=True,text=True)
    if result.returncode:raise RuntimeError((result.stderr or result.stdout)[-5000:])
    return json.loads(result.stdout.strip().splitlines()[-1])


def generate(P,pkg,work,definitions,retries=1,batch_size=1):
    pkg,work=Path(pkg).resolve(),Path(work).resolve()
    if not 0<=retries<=3 or not 1<=batch_size<=100:raise ValueError('retries 0–3, batch_size 1–100')
    if work==pkg or pkg.is_relative_to(work):raise ValueError('work must not contain/overwrite source package')
    work.mkdir(parents=True,exist_ok=True)
    checkpoint=work/'checkpoint.json'
    old=json.loads(checkpoint.read_text()) if checkpoint.is_file() else {}
    if old and old.get('project_id')!=P['project']['id']:raise ValueError('checkpoint belongs to another episode')
    report={'project_id':P['project']['id'],'status':'RUNNING','scenes':{},'sequential':True,'batch_size':batch_size,'retries':retries}
    dest=work/'package';dest.mkdir(exist_ok=True)
    # Preserve supplied originals; do not copy generated outputs over a resumed package.
    for path in pkg.rglob('*'):
        if path.is_file() and not path.resolve().is_relative_to(work):
            target=dest/path.relative_to(pkg)
            relative=path.relative_to(pkg)
            generated=relative.parts[:2]==('assets','scenes') and relative.name in ('source.png','action.mp4','technical-qa.json')
            if not target.exists() or (not generated and target.read_bytes()!=path.read_bytes()):
                target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    requests=[]
    for i,source_scene in enumerate(P['scenes']):
        sid=source_scene['id']
        if not isinstance(sid,str) or not sid.replace('_','').replace('-','').isalnum():raise ValueError('unsafe scene id')
        row={'state':'PENDING','attempts':0};report['scenes'][sid]=row
        definition=definitions.get(sid)
        if not definition:
            row.update(state='FAILED',error='MISSING_ANIMATION_ASSETS: no layered scene definition',missing=[f'assets/scenes/{sid}/animation.json'])
            requests.append({'scene':sid,'reason':row['error'],'direction':source_scene.get('notes'),'dialogue_ids':[d['id'] for d in source_scene.get('dialogue',[])],'source_art':[L.get('src') for L in source_scene.get('layers',[])],'required':'clean background + production character poses/parts + story-specific movable props + timed animation.json; use actual master as image reference, preserve existing art'})
            save(checkpoint,report);continue
        if not isinstance(definition,dict):
            row.update(state='FAILED',error='Animation definition must be an object');save(checkpoint,report);continue
        definition={**definition,'id':sid}
        row['state']='GENERATING';save(checkpoint,report)
        v=validate_scene(definition,pkg)
        signature=hashlib.sha256((fingerprint(definition,pkg)+json.dumps({k:v for k,v in source_scene.items() if k not in ('sfx','ambience','text')},sort_keys=True)+json.dumps(P.get('style',{}),sort_keys=True)).encode()).hexdigest() if not v['errors'] else None
        dependency=definition.get('continuity_from')
        if dependency:
            signature=hashlib.sha256((str(signature)+json.dumps(report['scenes'].get(dependency,{}).get('outputs',{}),sort_keys=True)).encode()).hexdigest()
        row['input_hash']=signature
        previous=old.get('scenes',{}).get(sid,{})
        hashes=output_hashes(work,sid,media_names(definition))
        if definition.get('continuity_from') and report['scenes'].get(definition['continuity_from'],{}).get('state') not in ('PASS','REVIEW_REQUIRED'):
            row.update(state='FAILED',error=f'CONTINUITY_BLOCKED: {definition["continuity_from"]}');save(checkpoint,report);continue
        if signature and previous.get('input_hash')==signature and hashes==previous.get('outputs') and len(hashes)==len(media_names(definition)) and previous.get('state') in ('PASS','REVIEW_REQUIRED'):
            report['scenes'][sid]={**previous,'cache':'HIT'};save(checkpoint,report);continue
        if v['errors'] or v['missing']:
            row.update(state='FAILED',error='; '.join(v['errors']) or 'MISSING_ANIMATION_ASSETS',missing=v['missing'])
            requests.append({'scene':sid,'reason':row['error'],'missing':v['missing'],'motion_intent':definition.get('motion_intent')});save(checkpoint,report);continue
        for attempt in range(retries+1):
            row.update(state='RENDERING',attempts=attempt+1);save(checkpoint,report)
            started=time.monotonic()
            for partial in (work/'package/assets/scenes'/sid).glob('*.part.*'):
                partial.unlink(missing_ok=True)
            try:
                result=render_scene(definition,pkg,work)
                row.update(state='VALIDATING',render=result);save(checkpoint,report)
                if result.get('status')!='PASS':raise RuntimeError('technical validation failed: '+json.dumps(result))
                hashes=output_hashes(work,sid,media_names(definition))
                if len(hashes)!=len(media_names(definition)):raise RuntimeError('renderer did not produce required scene media')
                row.update(state='REVIEW_REQUIRED',outputs=hashes,seconds=round(time.monotonic()-started,2),review={'visual':'NOT_REVIEWED','motion':'NOT_REVIEWED','continuity':'NOT_REVIEWED'})
                break
            except (RuntimeError,OSError,ValueError) as exc:
                row.update(state='FAILED',error=str(exc),seconds=round(time.monotonic()-started,2))
            finally:save(checkpoint,report)
        if (i+1)%batch_size==0:save(checkpoint,report)
    save(work/'missing-assets.json',requests)
    report['status']='READY_FOR_PACKAGE' if report['scenes'] and all(r['state']=='PASS' for r in report['scenes'].values()) else 'INCOMPLETE'
    save(checkpoint,report)
    if report['status']=='READY_FOR_PACKAGE':
        try:package_episode(P,work)
        except (ValueError,OSError) as exc:
            report.update(status='PACKAGE_BLOCKED',package_error=str(exc));save(checkpoint,report)
    return report


def review(work,sid,verdicts,evidence):
    work=Path(work);path=work/'checkpoint.json';data=json.loads(path.read_text());row=data['scenes'][sid]
    if row.get('state') not in ('REVIEW_REQUIRED','PASS') or row.get('outputs')!=output_hashes(work,sid,tuple(row.get('outputs',{}))):raise ValueError('rendered outputs changed or scene not reviewable')
    if not evidence.strip() or set(verdicts)!={'visual','motion','continuity'} or any(v not in ('PASS','FAIL','NOT_REVIEWED') for v in verdicts.values()):raise ValueError('review needs actual evidence and separate visual/motion/continuity verdicts')
    row.update(review=verdicts,review_evidence=evidence,state='PASS' if all(v=='PASS' for v in verdicts.values()) else 'REVIEW_REQUIRED');save(path,data)
    return row


def package_episode(P,work):
    from .package import validate
    dest=work/'package';manifest=copy.deepcopy(P)
    required=('brief.md','script.md','storyboard.md','animation-direction.md','voice-direction.md','audio-cues.md','asset-register.csv','shot-list.csv')
    missing=[name for name in required if not (dest/name).is_file()]
    if missing:raise ValueError('Missing production documentation: '+', '.join(missing))
    manifest['output']={**manifest.get('output',{}),'aspect':'9:16','resolution':[1080,1920],'fps':30,'captions':manifest.get('output',{}).get('captions','both')}
    for s in manifest['scenes']:
        definition=json.loads((work/'scene-inputs'/(s['id']+'.json')).read_text())
        s.update(duration=round(definition['duration'],6),layers=[{'src':f'assets/scenes/{s["id"]}/action.mp4','depth':0,'clip_start':0,'loop':False,'speed':1}],camera={'move':'static'},transition={'type':'cut'})
        for key in ('actors','props','vfx','light','depth_map'):s.pop(key,None)
    save(dest/'production.json',manifest)
    result=validate(dest)
    if result['status']!='VALID':raise ValueError('final cvp/1 package invalid: '+json.dumps(result['errors']))
    save(dest/'qa-scene-generation.json',json.loads((work/'checkpoint.json').read_text()))
    with zipfile.ZipFile(work/'production.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for file in sorted(dest.rglob('*')):
            if file.is_file():z.write(file,str(file.relative_to(dest)))
