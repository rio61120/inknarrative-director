"""Dialogue -> audio files. "tts" uses the bundled Gemini voice engine (FREE_ONLY policy, persistent cache, request ledger);
"files" normalises the package's recordings; "none" produces nothing."""
import re
import subprocess
from pathlib import Path

from voice.common import VoiceError
from voice.config import load_config
from voice.engine import generate_direction


def project_root(start):
    """Nearest folder holding the Gemini configuration (.env) or the persistent voice cache; else the start folder."""
    start = Path(start).resolve()
    for d in [start, *start.parents]:
        if (d / 'project.json').is_file() or (d / '.env').is_file() or (d / 'cache' / 'voice').is_dir():
            return d
    return start


def direction(P):
    chars = P.get('characters') or {}
    profiles, blocks = {}, []
    for s in P['scenes']:
        for d in s.get('dialogue') or []:
            sp = d['speaker']
            if sp not in profiles:
                v = (chars.get(sp) or {}).get('voice') or {}
                prof = {k2: v[k1] for k1, k2 in (('voice_name', 'voice_name'), ('personality', 'personality'), ('accent', 'accent'), ('age', 'age_impression'),
                                                  ('gender', 'gender_presentation'), ('pace', 'speaking_pace'), ('style', 'narrative_style'), ('model_id', 'model_id')) if v.get(k1)}
                profiles[sp] = prof
            b = dict(block_id=d['id'], scene_id=s['id'], character_id=sp, text=re.sub(r'\*', '', d['text']), gap_after=0.15)
            if d.get('emotion'):
                b['emotional_state'] = d['emotion']
            if d.get('direction'):
                b['style'] = d['direction']
            blocks.append(b)
    return dict(video_id=P['project']['id'], language=P['project']['language'], profiles=profiles, blocks=blocks)


def produce(P, pkg, work, mode_flag='auto', root=None):
    """Returns {'status', 'files': {line_id: path}, ...}. Never invents audio: a blocked TTS is reported, not faked."""
    from .context import apply_voice_policy
    apply_voice_policy(root or project_root(work), P)
    work = Path(work)
    mode = (P.get('audio') or {}).get('voice', {}).get('mode', 'tts')
    lines = [d for s in P['scenes'] for d in s.get('dialogue') or []]
    if not lines or mode == 'none' or mode_flag == 'skip':
        return {'status': 'SKIPPED', 'mode': mode, 'files': {}, 'reason': 'no dialogue' if not lines else 'voice disabled'}
    out = work / 'audio' / 'voiceover'; out.mkdir(parents=True, exist_ok=True)
    if mode == 'files':
        files = {}
        for d in lines:
            target = out / f'{d["id"]}.wav'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(Path(pkg) / d['file']), '-af', 'silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse',
                            '-ac', '1', '-ar', '48000', '-c:a', 'pcm_s16le', str(target)], check=True, capture_output=True)
            files[d['id']] = str(target)
        return {'status': 'PASS', 'mode': 'files', 'files': files, 'network_calls': 0}
    cfg = load_config(root=Path(root) if root else project_root(work))
    if mode_flag == 'offline':
        cfg['OFFLINE'] = True
    try:
        res = generate_direction(direction(P), work, cfg)
    except VoiceError as exc:
        r = exc.result()
        return {'status': 'BLOCKED', 'mode': 'tts', 'files': {}, 'code': r['code'], 'reason': r['reason'],
                'options': ['fix the Gemini configuration (see references/audio.md)', 'rerun with --voice offline to use cached takes only',
                            'ship recorded voice files (audio.voice.mode = "files")', 'ask the user before producing without voice (--voice skip)']}
    blocks = res['blocks']
    return {'status': 'PASS', 'mode': 'tts', 'files': {b['block_id']: b['audio_path'] for b in blocks},
            'cache': {b['block_id']: b.get('cache_status') for b in blocks}, 'manifest': res['manifest_path'],
            'requests_made': sum(1 for b in blocks if b.get('cache_status') in ('miss', 'regenerated')), 'listening': 'NOT_REVIEWED'}
