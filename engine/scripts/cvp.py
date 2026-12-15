#!/usr/bin/env python3
"""Cinematic Video Producer CLI.

  cvp.py validate <package.zip|dir> [--json]          check a package, render nothing
  cvp.py produce <package.zip|dir> [--out DIR] [--draft] [--voice auto|offline|skip] [--force s1,s2] [--workers N]
  cvp.py voice|timeline|audio|qa <work-dir>           rerun one stage (work dir = output/<project-id>)
  cvp.py render <work-dir> [--draft] [--force s2]     re-render (unchanged scenes come from cache)
  cvp.py stills <work-dir> [--at 1.5,7.2]             one contact image to look at, no full render
  cvp.py serve <work-dir>                             live preview in a browser
"""
import sys
sys.dont_write_bytecode = True
import argparse
import hashlib
import json
import shutil
import subprocess
import time
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from engine import package, timeline, audio, qa, context, clips, scene_generation, asset_library  # noqa: E402
from engine.voice_bridge import produce as make_voice, project_root  # noqa: E402

SKILL = HERE.parent


def out(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    return code


def load(work):
    work = Path(work).resolve()
    state = json.loads((work / 'state.json').read_text())
    pkg = Path(state['package'])
    P = json.loads((pkg / 'production.json').read_text(encoding='utf-8'))
    root = state.get('project_root') or work
    profile = context.render_profile(root, P)  # also blocks aspect conflicts before standalone voice
    ctx = work / 'production-context.json'
    resolved = json.loads(ctx.read_text()) if ctx.is_file() else {}
    resolved['render_profile'] = profile
    ctx.write_text(json.dumps(resolved, ensure_ascii=False, indent=2))
    return work, pkg, P


def node(args):
    p = subprocess.run(['node', str(SKILL / 'scripts' / 'render.mjs'), *args], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[-2000:] or 'render failed')
    return json.loads(p.stdout.strip().splitlines()[-1])


def stage_timeline(P, pkg, work, voice):
    files = {k: v for k, v in (voice.get('files') or {}).items()}
    result = timeline.build(P, work, files)
    (pkg / 'production.json').write_text(json.dumps(P, ensure_ascii=False, indent=2))
    return result


def stage_audio(P, pkg, work, tl):
    m = audio.mix(P, pkg, work, tl)
    if not m['sources']:
        (work / 'audio' / 'master.wav').unlink(missing_ok=True)
        return {'status': 'SKIPPED', 'reason': 'no voice, music, ambience or sfx in the package'}
    tgt = (P.get('audio') or {}).get('master', {})
    return {**audio.master(work, tgt.get('lufs', -14), tgt.get('true_peak', -1.5)), 'sources': m['sources'], 'ducking': m['ducking']}


def stage_clips(P, pkg, work, tl, draft=False):
    profile = json.loads((work / 'production-context.json').read_text())['render_profile']
    final = profile['final']
    if tl['fps'] != final['fps'] or tl['size'] != [final['width'], final['height']]:
        raise ValueError('Render profile changed; rebuild timeline before rendering')
    settings = profile['preview' if draft else 'final']
    scale = settings.get('scale', 1)
    prepared = clips.prepare(P, pkg, work, settings['fps'], [round(n * scale) for n in tl['size']])
    return {'clips': len(prepared), 'frames': sum(c['frames'] for c in prepared.values())}


def delivery_notes(P, work, tl, report):
    credits = list(P.get('credits') or [])
    for m in (P.get('audio') or {}).get('music') or []:
        if m.get('attribution'):
            credits.append(m['attribution'])
        elif str(m.get('src', '')).startswith('lib:music_carefree'):
            credits.append('"Carefree" Kevin MacLeod (incompetech.com), Licensed under Creative Commons: By Attribution 4.0 License, http://creativecommons.org/licenses/by/4.0/')
    lines = [f'# {P["project"]["title"]}', '', f'- File: final.mp4 ({tl["size"][0]}x{tl["size"][1]}, {tl["fps"]} fps, {tl["duration"]:.1f} s)',
             f'- Captions: {"captions.srt" if (work / "captions.srt").exists() else "none"}', f'- Speech timing: {tl["speech_timing"]}', '']
    if credits:
        lines += ['## Credits (paste into the description)', *[f'- {c}' for c in dict.fromkeys(credits)], '']
    (work / 'delivery.md').write_text('\n'.join(lines), encoding='utf-8')


def prepare(a):
    """Local-only working copy, project defaults, instruction inventory and validation."""
    src = Path(a.src).resolve()
    config = context.project_file(Path.cwd()) or context.project_file(src.parent)
    root = config.parent if config else project_root(Path.cwd())
    pkg = package.open_package(src)  # a ZIP is checked and extracted to a temp folder
    P = json.loads((pkg / 'production.json').read_text(encoding='utf-8'))
    episode_id = (P.get('project') or {}).get('id') if isinstance(P, dict) else None
    if not isinstance(episode_id, str) or not package.SAFE_ID.fullmatch(episode_id):
        raise package.PackageError('INVALID_ID', 'project.id must be a safe episode id before creating outputs')
    work = Path(a.out).resolve() if a.out else root / 'output' / episode_id
    if src.is_dir() and (work == src or src.is_relative_to(work / 'package')):
        raise ValueError('output location must not replace or contain the source package')
    work.mkdir(parents=True, exist_ok=True)
    if not src.is_dir():  # keep an immutable copy of the delivered package next to the outputs
        tmp_top = next(p for p in [pkg, *pkg.parents] if p.name.startswith('cvp-pkg-'))
        dest, stamp = work / 'package', work / '.package-sha256'
        digest = hashlib.sha256(src.read_bytes()).hexdigest()
        if not (dest.is_dir() and stamp.exists() and stamp.read_text() == digest):
            shutil.rmtree(dest, ignore_errors=True)
            shutil.move(str(pkg), dest)
            stamp.write_text(digest)
        shutil.rmtree(tmp_top, ignore_errors=True)
        pkg = dest
    if src.is_dir() and pkg != work / 'package':
        dest = work / 'package'
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(pkg, dest, ignore=lambda directory, names: [n for n in names if work.is_relative_to((Path(directory) / n).resolve())])
        pkg = dest
    P = json.loads((pkg / 'production.json').read_text(encoding='utf-8'))
    resolved = context.resolve(root, P, getattr(a, 'renderer', 'auto'))
    resolved.update(context.inventory(pkg, P))
    resolved['runtime'] = context.runtime_check(resolved['renderer'])
    (pkg / 'production.json').write_text(json.dumps(P, ensure_ascii=False, indent=2))
    (work / 'state.json').write_text(json.dumps({'package': str(pkg), 'source': str(src), 'project_root': str(root)}))
    (work / 'production-context.json').write_text(json.dumps(resolved, ensure_ascii=False, indent=2))
    v = package.validate(pkg)
    status = 'PREPARED' if v['status'] == 'VALID' else 'INVALID_PACKAGE'
    if status == 'PREPARED' and not resolved['renderer']['supported']:
        status = 'BLOCKED_AT_RENDERER'
    if status == 'PREPARED' and resolved['runtime']['status'] == 'BLOCKED':
        status = 'BLOCKED_AT_RUNTIME'
    result = {'status': status, 'work': str(work), 'context': resolved, 'validation': v}
    return work, pkg, P, result


def cmd_produce(a):
    t0 = time.time(); steps = {}
    work, pkg, P, prepared = prepare(a)
    if prepared['status'] != 'PREPARED':
        return out(prepared, 2 if prepared['status'] == 'INVALID_PACKAGE' else 3)
    v = prepared['validation']
    steps['validate'] = {'status': v['status'], 'errors': len(v['errors']), 'warnings': v['warnings']}
    steps['context'] = prepared['context']
    voice_root = json.loads((work / 'state.json').read_text())['project_root']
    s = time.time(); voice = make_voice(P, pkg, work, a.voice, root=voice_root); steps['voice'] = {**{k: v2 for k, v2 in voice.items() if k != 'files'}, 'seconds': round(time.time() - s, 1)}
    if voice['status'] == 'BLOCKED':
        return out({'status': 'BLOCKED_AT_VOICE', 'work': str(work), 'steps': steps}, 3)
    s = time.time(); tl = stage_timeline(P, pkg, work, voice); steps['timeline'] = {'duration': tl['duration'], 'scenes': len(tl['scenes']), 'speech_timing': tl['speech_timing'], 'notes': tl['notes'], 'seconds': round(time.time() - s, 1)}
    target=(P.get('output') or {}).get('target_duration')
    if target and not target[0] <= tl['duration'] <= target[1]:
        return out({'status':'BLOCKED_AT_TIMING','work':str(work),'duration':tl['duration'],'target_duration':target,'next':'Revise narration/shot timing to fit the measured target, preserve meaning, and rerun voice/timeline before scene conform. Never trim narration or hide missing footage with freezes.'},3)
    s = time.time(); steps['audio'] = {**stage_audio(P, pkg, work, tl), 'seconds': round(time.time() - s, 1)}
    s = time.time(); steps['clips'] = {**stage_clips(P, pkg, work, tl, getattr(a, 'draft', False)), 'seconds': round(time.time() - s, 1)}
    s = time.time(); r = node(['--pkg', str(pkg), '--work', str(work), '--renderer', a.renderer, *(['--draft'] if a.draft else []), *(['--force', a.force] if a.force else []), '--workers', str(a.workers)])
    steps['render'] = {**r, 'seconds': round(time.time() - s, 1)}
    s = time.time(); q = qa.check(P, work, tl, 'draft.mp4' if a.draft else 'final.mp4'); steps['qa'] = {**q, 'seconds': round(time.time() - s, 1)}
    delivery_notes(P, work, tl, steps)
    report = {'status': 'RENDERED' if q['status'] == 'PASS' else 'RENDERED_WITH_QA_FAILURES', 'work': str(work), 'video': r['output'],
              'contact_sheet': q['contact_sheet'], 'total_seconds': round(time.time() - t0, 1), 'steps': steps,
              'next': 'Look at qa/contact.jpg (and the video), fix only the scenes that need it, then `cvp.py render <work> --force <ids>`.'}
    (work / 'production-report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return out(report, 0 if q['status'] == 'PASS' else 4)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('assets'); p.add_argument('library'); g=p.add_mutually_exclusive_group(required=True); g.add_argument('--query'); g.add_argument('--register'); g.add_argument('--review')
    p = sub.add_parser('lipsync'); p.add_argument('audio', nargs='+'); p.add_argument('--at', type=float, nargs='+', help='scene start time of each audio file, default 0'); p.add_argument('--fps', type=int, default=30)
    p = sub.add_parser('generate-scenes'); p.add_argument('src'); p.add_argument('--out', required=True); p.add_argument('--directions'); p.add_argument('--retries', type=int, default=1); p.add_argument('--batch-size', type=int, default=1)
    p = sub.add_parser('review-scene'); p.add_argument('work'); p.add_argument('scene'); p.add_argument('--visual', choices=['PASS','FAIL','NOT_REVIEWED'], required=True); p.add_argument('--motion', choices=['PASS','FAIL','NOT_REVIEWED'], required=True); p.add_argument('--continuity', choices=['PASS','FAIL','NOT_REVIEWED'], required=True); p.add_argument('--evidence', required=True)
    p = sub.add_parser('validate'); p.add_argument('src'); p.add_argument('--json', action='store_true')
    p = sub.add_parser('prepare'); p.add_argument('src'); p.add_argument('--out')
    p = sub.add_parser('produce'); p.add_argument('src'); p.add_argument('--out'); p.add_argument('--draft', action='store_true')
    p.add_argument('--voice', choices=['auto', 'offline', 'skip'], default='auto'); p.add_argument('--force'); p.add_argument('--workers', type=int, default=1)
    for c in ('voice', 'timeline', 'audio', 'qa', 'serve'):
        p = sub.add_parser(c); p.add_argument('work')
        if c == 'voice':
            p.add_argument('--voice', choices=['auto', 'offline', 'skip'], default='auto')
        if c == 'qa':
            p.add_argument('--draft', action='store_true')
    p = sub.add_parser('render'); p.add_argument('work'); p.add_argument('--draft', action='store_true'); p.add_argument('--force'); p.add_argument('--workers', type=int, default=1)
    p = sub.add_parser('stills'); p.add_argument('work'); p.add_argument('--at')
    for name in ('produce', 'render', 'stills'):
        sub.choices[name].add_argument('--renderer', choices=['auto', 'hyperframes', 'builtin'], default='auto')
    a = ap.parse_args()
    try:
        if a.cmd == 'assets':
            record=json.loads(Path(a.query or a.register or a.review).read_text())
            return out({'matches':asset_library.find(a.library,record)} if a.query else asset_library.review(a.library,record) if a.review else asset_library.register(a.library,record))
        if a.cmd == 'lipsync':
            from engine import lipsync
            starts = a.at or [0.0] * len(a.audio)
            if len(starts) != len(a.audio): raise ValueError('--at needs one start time per audio file')
            return out({'rig_mouth': lipsync.merge([lipsync.schedule(f, t, a.fps) for f, t in zip(a.audio, starts)])})
        if a.cmd == 'generate-scenes':
            with tempfile.TemporaryDirectory(prefix='cvp-scenes-') as extracted:
                pkg = package.open_package(a.src, extracted)
                P = json.loads((pkg / 'production.json').read_text(encoding='utf-8'))
                directions = Path(a.directions) if a.directions else pkg / 'animation-scenes.json'
                definitions = json.loads(directions.read_text(encoding='utf-8')) if directions.is_file() else {}
                if not isinstance(definitions, dict): raise ValueError('animation-scenes.json must map scene IDs to definitions')
                r = scene_generation.generate(P, pkg, Path(a.out), definitions, a.retries, a.batch_size)
                return out(r, 0 if r['status'] == 'READY_FOR_PACKAGE' else 3)
        if a.cmd == 'review-scene':
            return out(scene_generation.review(a.work, a.scene, {k:getattr(a,k) for k in ('visual','motion','continuity')}, a.evidence))
        if a.cmd == 'validate':
            root = package.open_package(a.src)
            r = package.validate(root)
            if not a.json:
                print(f'{r["status"]}: {r["summary"]}')
                for e in r['errors']:
                    print('  ERROR  ' + e)
                for w in r['warnings']:
                    print('  warn   ' + w)
                return 0 if r['status'] == 'VALID' else 2
            return out(r, 0 if r['status'] == 'VALID' else 2)
        if a.cmd == 'prepare':
            result = prepare(a)[3]
            return out(result, 0 if result['status'] == 'PREPARED' else (2 if result['status'] == 'INVALID_PACKAGE' else 3))
        if a.cmd == 'produce':
            return cmd_produce(a)
        work, pkg, P = load(a.work)
        if a.cmd == 'voice':
            voice_root = json.loads((work / 'state.json').read_text()).get('project_root')
            return out(make_voice(P, pkg, work, a.voice, root=voice_root))
        if a.cmd == 'timeline':
            files = {p.stem: str(p) for p in (work / 'audio' / 'voiceover').glob('*.wav')} if (P.get('audio') or {}).get('voice', {}).get('mode', 'tts') != 'none' else {}
            tl = stage_timeline(P, pkg, work, {'files': files})
            return out({'duration': tl['duration'], 'scenes': [(s['id'], s['start'], s['dur']) for s in tl['scenes']], 'notes': tl['notes']})
        tl = json.loads((work / 'timeline.json').read_text())
        if a.cmd == 'audio':
            return out(stage_audio(P, pkg, work, tl))
        if a.cmd == 'render':
            prepared = stage_clips(P, pkg, work, tl, getattr(a, 'draft', False))
            return out({**node(['--pkg', str(pkg), '--work', str(work), '--renderer', a.renderer, *(['--draft'] if a.draft else []), *(['--force', a.force] if a.force else []), '--workers', str(a.workers)]), 'clips': prepared})
        if a.cmd == 'stills':
            prepared = stage_clips(P, pkg, work, tl, getattr(a, 'draft', False))
            return out({**node(['--pkg', str(pkg), '--work', str(work), '--renderer', a.renderer, '--stills', *([a.at] if a.at else [])]), 'clips': prepared})
        if a.cmd == 'qa':
            return out(qa.check(P, work, tl, 'draft.mp4' if a.draft else 'final.mp4'))
        if a.cmd == 'serve':
            return subprocess.call(['node', str(SKILL / 'scripts' / 'render.mjs'), '--pkg', str(pkg), '--work', str(work), '--serve'])
    except package.PackageError as e:
        return out({'status': 'INVALID_PACKAGE', 'errors': [str(e)]}, 2)
    except (RuntimeError, ValueError, subprocess.CalledProcessError, FileNotFoundError) as e:
        return out({'status': 'FAILED', 'error': str(e)}, 1)


if __name__ == '__main__':
    sys.exit(main())
