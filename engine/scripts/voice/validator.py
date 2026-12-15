"""Validate actual decoded audio, including raw PCM; never assume MP3."""
import array
import base64
import binascii
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import wave
from .common import fail


def probe_audio(path):
    try:
        with wave.open(str(path),'rb') as audio:
            if audio.getnchannels()!=1 or audio.getsampwidth()!=2 or audio.getframerate() not in (24000,48000):
                fail('CORRUPT_AUDIO','Expected mono PCM16 at verified processing rate')
            frames = audio.getnframes()
            data = audio.readframes(frames)
            if not frames or len(data) != frames*2:
                fail('CORRUPT_AUDIO','Empty or truncated WAV audio')
            duration = frames/audio.getframerate()
            if duration > 660:
                fail('CORRUPT_AUDIO','Audio exceeds selected model output limit')
            return duration
    except (OSError,EOFError,wave.Error):
        fail('CORRUPT_AUDIO','Audio is not a valid complete PCM WAV file')


def audio_info(path):
    duration=probe_audio(path)
    with wave.open(str(path),'rb') as f:
        rate=f.getframerate(); samples=array.array('h',f.readframes(f.getnframes()))
    import sys
    if sys.byteorder!='little': samples.byteswap()
    peak=max((abs(s) for s in samples),default=0)
    silence=sum(abs(s)<32 for s in samples)/len(samples)
    if peak==0 or silence>.995:
        fail('CORRUPT_AUDIO','Generated audio is silent or almost entirely silent')
    return dict(duration_seconds=duration, format='wav', sample_rate=rate,
        channels=1, sample_width=2, peak_sample=peak,
        clipped_samples=sum(abs(s)>=32767 for s in samples), silence_ratio=silence)


def decode_audio(response, target):
    if not isinstance(response,dict):
        fail('INVALID_RESPONSE','Expected Gemini interaction object', submitted=True)
    parts=[p for step in response.get('steps',[]) if isinstance(step,dict) and step.get('type')=='model_output'
        for p in step.get('content',[]) if isinstance(p,dict) and p.get('type')=='audio']
    if len(parts)!=1:
        fail('MISSING_AUDIO','Expected one complete unary audio response; do not concatenate WAV containers', submitted=True)
    part=parts[0]
    try:
        raw=base64.b64decode(part.get('data',''),validate=True)
    except (ValueError,TypeError,binascii.Error):
        fail('CORRUPT_AUDIO','Invalid base64 audio data', submitted=True)
    if not raw:
        fail('MISSING_AUDIO','Gemini returned empty audio data', submitted=True)
    mime=part.get('mime_type','audio/wav').lower()
    if mime.split(';')[0].strip() not in ('audio/wav','audio/l16'):
        fail('INVALID_RESPONSE','Unsupported returned audio format', submitted=True)
    target=Path(target); target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix='.wav',dir=target.parent,delete=False) as f:
        pending=Path(f.name)
        if mime.startswith('audio/wav'):
            f.write(raw)
        else:
            rate=re.search(r'(?:rate|sample_rate)=(\d+)',mime)
            if rate and int(rate[1])!=24000 or len(raw)%2:
                pending.unlink(missing_ok=True)
                fail('CORRUPT_AUDIO','Unsupported PCM rate or incomplete 16-bit samples', submitted=True)
            with wave.open(f,'wb') as wav:
                wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(24000); wav.writeframes(raw)
    try:
        info=audio_info(pending)
        if info['sample_rate']!=24000:
            fail('CORRUPT_AUDIO','Gemini response sample rate differs from verified API contract', submitted=True)
        pending.replace(target)
        return info
    finally:
        pending.unlink(missing_ok=True)
