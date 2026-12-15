"""Deterministic persistent voice cache; locks also prevent duplicate submissions."""
import hashlib
import json
from pathlib import Path
import shutil
from .common import VoiceError, atomic_json, canonical, digest
from .validator import audio_info


def cache_key(cfg, request, body):
    identity=dict(provider='gemini',engine_version='2.3',model_id=cfg['MODEL_ID'],
        voice_name=request.get('voice_name') or cfg['VOICE_NAME'],
        language=request.get('language') or cfg['LANGUAGE'],
        character_id=request.get('character_id'),voice_profile=request.get('voice_profile'),
        voice_direction=request.get('voice_direction'), speakers=request.get('speakers'),
        narrative_context=request.get('narrative_context'),request=body,
        audio_format={'format':'wav','sample_rate':24000,'sample_width':2,'channels':1})
    return hashlib.sha256(canonical(identity).encode()).hexdigest()


def read(cache, key):
    meta=Path(cache)/(key+'.json'); audio=Path(cache)/(key+'.wav')
    exists=meta.exists() or audio.exists()
    if not exists:
        return None,False
    try:
        data=json.loads(meta.read_text())
        info=audio_info(audio)
        if data['sha256']!=digest(audio) or data['cache_key']!=key or abs(info['duration_seconds']-data['duration_seconds'])>.001:
            return None,True
        return data,False
    except (OSError,ValueError,KeyError,TypeError,VoiceError):
        return None,True


def copy_audio(source, target):
    target=Path(target); target.parent.mkdir(parents=True,exist_ok=True)
    if Path(source).resolve()==target.resolve():
        return
    import tempfile,os
    fd,name=tempfile.mkstemp(suffix='.wav',dir=target.parent); os.close(fd)
    try:
        shutil.copyfile(source,name); Path(name).replace(target)
    finally:
        Path(name).unlink(missing_ok=True)
