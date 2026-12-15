"""Sound mix from the locked timeline (voice, ducked music, ambience beds, SFX) and measured two-pass loudness mastering.
FFmpeg only. Ducking and mastering logic come from the earlier production pipeline (sidechain + EBU R128 loudnorm)."""
import json
import math
import subprocess
from pathlib import Path

from .package import VID, lib_file, video_info

RATE = 48000


def src_path(pkg, src):
    return lib_file(src[4:]) if src.startswith('lib:') else Path(pkg) / src


def run(args, timeout=900):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError('ffmpeg failed: ' + p.stderr[-800:])
    return p


def mix(P, pkg, work, tl):
    """Write work/audio/mix.wav (48 kHz stereo float-safe PCM24). Returns a description of every source used."""
    work = Path(work); (work / 'audio').mkdir(exist_ok=True)
    T = tl['duration']
    scenes = {s['id']: s for s in tl['scenes']}
    order = [s['id'] for s in tl['scenes']]
    inputs, chains, voice, beds_duck, beds, fx, used = [], [], [], [], [], [], []

    def idx():
        return sum(1 for a in inputs if a == '-i') - 1

    ST = 'aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo'
    for sc in tl['scenes']:
        for ln in sc['lines']:
            if ln.get('audio'):
                inputs.extend(['-i', str(work / ln['audio'])]); i = idx()
                ms = round((sc['start'] + ln['start']) * 1000)
                chains.append(f'[{i}:a]{ST},adelay={ms}:all=1[v{i}]'); voice.append(f'[v{i}]')
                used.append({'kind': 'voice', 'line': ln['id'], 'at': round(sc['start'] + ln['start'], 3)})
    au = P.get('audio') or {}
    for m in au.get('music') or []:
        a = scenes.get(m.get('from_scene'), tl['scenes'][0])['start']
        last = scenes.get(m.get('to_scene'), tl['scenes'][-1])
        b = min(T, last['start'] + last['dur'] + (last['tail'] if last['id'] == order[-1] else 0))
        length = max(0.1, b - a)
        fi, fo = m.get('fade_in', 0.4), m.get('fade_out', 1.5 if b >= T - 0.01 else 0.6)
        inputs.extend(['-stream_loop', '-1', '-i', str(src_path(pkg, m['src']))]); i = idx()
        chains.append(f'[{i}:a]{ST},atrim=0:{length:.3f},afade=t=in:d={fi},afade=t=out:st={max(0, length - fo):.3f}:d={fo},volume={m.get("gain_db", -18)}dB,adelay={round(a * 1000)}:all=1[m{i}]')
        (beds_duck if m.get('duck', True) else beds).append(f'[m{i}]')
        used.append({'kind': 'music', 'src': m['src'], 'license': m.get('license', 'built-in library'), 'from': round(a, 3), 'to': round(b, 3)})
    for s in P['scenes']:
        sc = scenes[s['id']]
        for layer in s.get('layers') or []:
            if 'audio_gain_db' not in layer or Path(layer['src']).suffix.lower() not in VID or layer.get('speed', 1) != 1:
                continue
            path = Path(pkg) / layer['src']
            info = video_info(path)
            if not info or not info['has_audio']:
                continue
            loop = layer.get('loop', True)
            begin = layer.get('clip_start', 0)
            if loop:
                begin %= info['duration']
            length = sc['dur'] + sc['tail']
            if not loop:
                length = min(length, max(0, info['duration'] - begin))
            if length <= 0:
                continue
            inputs.extend([*(['-stream_loop', '-1'] if loop else []), '-i', str(path)]); i = idx()
            chains.append(f'[{i}:a]{ST},atrim=start={begin}:duration={length:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.15,afade=t=out:st={max(0, length - 0.15):.3f}:d=0.15,volume={layer["audio_gain_db"]}dB,adelay={round(sc["start"] * 1000)}:all=1[c{i}]')
            beds.append(f'[c{i}]')
            used.append({'kind': 'clip_audio', 'scene': s['id'], 'src': layer['src'], 'at': sc['start'],
                         'clip_start': begin, 'to': round(sc['start'] + length, 3), 'gain_db': layer['audio_gain_db']})
        if s.get('ambience'):
            amb = s['ambience']
            a = max(0, sc['start'] - 0.25); length = sc['dur'] + sc['tail'] + 0.5
            inputs.extend(['-stream_loop', '-1', '-i', str(src_path(pkg, amb['src']))]); i = idx()
            chains.append(f'[{i}:a]{ST},atrim=0:{length:.3f},afade=t=in:d=0.35,afade=t=out:st={max(0, length - 0.45):.3f}:d=0.45,volume={amb.get("gain_db", -24)}dB,adelay={round(a * 1000)}:all=1[b{i}]')
            beds.append(f'[b{i}]')
            used.append({'kind': 'ambience', 'scene': s['id'], 'src': amb['src'], 'license': amb.get('license', 'built-in library')})
        for x in s.get('sfx') or []:
            inputs.extend(['-i', str(src_path(pkg, x['src']))]); i = idx()
            at = sc['start'] + (x.get('t') or 0)
            chains.append(f'[{i}:a]{ST},volume={x.get("gain_db", -6)}dB,adelay={round(at * 1000)}:all=1[x{i}]'); fx.append(f'[x{i}]')
            used.append({'kind': 'sfx', 'scene': s['id'], 'src': x['src'], 'at': round(at, 3), 'license': x.get('license', 'built-in library')})
    # silent base fixes the exact length
    inputs.extend(['-f', 'lavfi', '-t', f'{T:.3f}', '-i', f'anullsrc=r={RATE}:cl=stereo']); base = idx()
    final = [f'[{base}:a]']
    if voice:
        chains.append(''.join(voice) + f'amix=inputs={len(voice)}:normalize=0[voice]')
        if beds_duck:
            chains.append('[voice]asplit=2[vo][vc]')
            chains.append(''.join(beds_duck) + f'amix=inputs={len(beds_duck)}:normalize=0[dm]')
            chains.append('[dm][vc]sidechaincompress=threshold=0.03:ratio=6:attack=25:release=350:makeup=1[ducked]')
            final += ['[vo]', '[ducked]']
        else:
            final.append('[voice]')
    elif beds_duck:
        final += beds_duck
    final += beds + fx
    chains.append(''.join(final) + f'amix=inputs={len(final)}:normalize=0:duration=first,alimiter=limit=0.89:level=false[out]')
    target = work / 'audio' / 'mix.wav'
    run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains), '-map', '[out]', '-t', f'{T:.3f}', '-ar', str(RATE), '-ac', '2', '-c:a', 'pcm_s24le', str(target)])
    return {'mix': str(target), 'sources': used, 'ducking': 'sidechain' if voice and beds_duck else 'none'}


def measure(path, lufs, tp):
    p = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(path), '-af', f'loudnorm=I={lufs}:TP={tp}:LRA=9:print_format=json', '-f', 'null', '-'], capture_output=True, text=True, check=True)
    data = json.JSONDecoder().raw_decode(p.stderr[p.stderr.rfind('{'):])[0]
    if not all(math.isfinite(float(data[k])) for k in ('input_i', 'input_tp', 'input_lra', 'input_thresh', 'target_offset')):
        raise RuntimeError('loudness measurement failed (silent mix?)')
    return data


def master(work, lufs=-14, tp=-1.5):
    """Two-pass linear loudnorm to the delivery target; verifies the result instead of assuming it."""
    work = Path(work); src = work / 'audio' / 'mix.wav'; out = work / 'audio' / 'master.wav'
    first = measure(src, lufs, tp)
    chain = (f'loudnorm=I={lufs}:TP={tp}:LRA=9:measured_I={first["input_i"]}:measured_TP={first["input_tp"]}:measured_LRA={first["input_lra"]}'
             f':measured_thresh={first["input_thresh"]}:offset={first["target_offset"]}:linear=true,aresample={RATE}')
    run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-af', chain, '-ar', str(RATE), '-ac', '2', '-c:a', 'pcm_s24le', str(out)])
    final = measure(out, lufs, tp)
    ok = abs(float(final['input_i']) - lufs) <= 1.0 and float(final['input_tp']) <= tp + 0.5
    note = None
    if not ok and float(final['input_i']) < lufs - 1:
        # linear mode cannot raise a very dynamic mix without clipping: fall back to dynamic loudnorm (still measured)
        run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-af', f'loudnorm=I={lufs}:TP={tp}:LRA=11,aresample={RATE}', '-ar', str(RATE), '-ac', '2', '-c:a', 'pcm_s24le', str(out)])
        final = measure(out, lufs, tp)
        ok = abs(float(final['input_i']) - lufs) <= 1.0 and float(final['input_tp']) <= tp + 0.5
        note = 'dynamic loudnorm fallback (linear pass could not reach target)'
    return {'status': 'PASS' if ok else 'WARN', 'master': str(out), 'integrated_lufs': float(final['input_i']), 'true_peak_db': float(final['input_tp']),
            'lra': float(final['input_lra']), 'target': {'lufs': lufs, 'true_peak': tp}, 'method': 'FFmpeg two-pass EBU R128 loudnorm', 'note': note,
            'listening': 'NOT_REVIEWED (measurements only)'}
