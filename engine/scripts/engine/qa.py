"""Measured technical QA on the delivered file plus a per-scene contact sheet for visual review.
Perceptual quality (motion feel, acting, sound) is NOT judged here; it needs real viewing/listening."""
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path

from .context import render_profile


def sh(args):
    return subprocess.run(args, capture_output=True, text=True)


def check(P, work, tl, video='final.mp4'):
    work = Path(work); v = work / video
    checks, warns = {}, []
    meta = json.loads(sh(['ffprobe', '-v', 'error', '-count_frames', '-show_streams', '-show_format', '-of', 'json', str(v)]).stdout)
    vs = next(s for s in meta['streams'] if s['codec_type'] == 'video')
    a = next((s for s in meta['streams'] if s['codec_type'] == 'audio'), None)
    state = work / 'state.json'
    root = json.loads(state.read_text()).get('project_root') if state.is_file() else None
    ctx = work / 'production-context.json'
    profile = (json.loads(ctx.read_text()).get('render_profile') if ctx.is_file() else None)
    profile = profile or render_profile(root or work, P)
    expected = profile['final' if video == 'final.mp4' else 'preview']
    fps, scale = expected['fps'], expected.get('scale', 1)
    W, H = round(expected['width'] * scale), round(expected['height'] * scale)
    enc, audio = expected['video'], expected['audio']
    dur = float(meta['format']['duration'])
    checks['resolution'] = (vs['width'], vs['height']) == (W, H)
    checks['fps'] = Fraction(vs['avg_frame_rate']) == Fraction(str(fps))
    checks['constant_frame_rate'] = checks['fps'] and Fraction(vs['r_frame_rate']) == Fraction(str(fps))
    video_duration = float(vs.get('duration', dur))
    checks['frame_count'] = abs(int(vs.get('nb_read_frames') or vs.get('nb_frames') or 0) - round(video_duration * fps)) <= 1
    codec_names = {'libx264': 'h264', 'libx265': 'hevc', 'libvpx-vp9': 'vp9', 'libaom-av1': 'av1', 'libsvtav1': 'av1', 'libopus': 'opus'}
    checks['codec'] = vs['codec_name'] == codec_names.get(enc['codec'], enc['codec'])
    checks['pix_fmt'] = vs.get('pix_fmt') == enc['pix_fmt']
    checks['sdr_bt709'] = all(vs.get(key) == 'bt709' for key in ('color_space', 'color_transfer', 'color_primaries')) and vs.get('color_range') == 'tv'
    checks['audio_stream'] = bool(a) and a['codec_name'] == codec_names.get(audio['codec'], audio['codec'])
    checks['audio_sample_rate'] = bool(a) and int(a['sample_rate']) == audio['sample_rate']
    # x264 writes encoder options into its unregistered SEI; absence is inconclusive.
    with v.open('rb') as stream:
        header = stream.read(4 * 1024 * 1024)
    crf = re.search(rb'crf=([0-9.]+)', header) if enc['codec'] == 'libx264' else None
    if enc.get('bitrate'):
        if vs.get('bit_rate'):
            warns.append(f'Bitrate-target mode: measured video bitrate {int(vs["bit_rate"])} bps; target {enc["bitrate"]}, maxrate {enc.get("maxrate", "unbounded")}. Average depends on content; no minimum-rate guarantee.')
        else:
            warns.append('Video bitrate metadata unavailable; bitrate target cannot be measured')
    elif crf:
        checks['crf'] = abs(float(crf.group(1)) - enc['crf']) < 0.11
    else:
        warns.append('CRF could not be verified: no x264 SEI options found in the first 4 MiB')
    checks['duration'] = abs(dur - tl['duration']) <= max(0.1, 2 / fps)
    target_duration=(P.get('output') or {}).get('target_duration')
    if target_duration: checks['target_duration']=target_duration[0] <= dur <= target_duration[1]
    err = sh(['ffmpeg', '-hide_banner', '-i', str(v), '-af', 'loudnorm=print_format=json', '-vn', '-f', 'null', '-']).stderr
    m = json.JSONDecoder().raw_decode(err[err.rfind('{'):])[0] if '{' in err else {}
    audio_config = P.get('audio') or {}
    target = audio_config.get('master', {})
    lufs, tp = float(m.get('input_i', 'nan')), float(m.get('input_tp', 'nan'))
    silent_draft = (
        video == 'draft.mp4'
        and (audio_config.get('voice') or {}).get('mode') == 'none'
        and not audio_config.get('music')
        and not any(
            scene.get('sfx') or scene.get('ambience')
            or any('audio_gain_db' in layer for layer in scene.get('layers') or [])
            for scene in P['scenes']
        )
        and not (work / 'audio' / 'master.wav').exists()
        and lufs == tp == float('-inf')
    )
    if silent_draft:
        warns.append('Audio bitrate check skipped for an intentionally silent draft.')
    else:
        bitrate = str(audio['bitrate'])
        target_bitrate = float(bitrate[:-1]) * {'k': 1000, 'm': 1000000}[bitrate[-1].lower()] if bitrate[-1].isalpha() else float(bitrate)
        checks['audio_bitrate'] = bool(a) and abs(int(a.get('bit_rate', 0)) - target_bitrate) <= target_bitrate * 0.1
    has_sound = lufs > -60
    checks['loudness'] = (not has_sound) or abs(lufs - target.get('lufs', -14)) <= 1.5
    checks['true_peak'] = (not has_sound) or tp <= target.get('true_peak', -1.5) + 0.6
    if not has_sound and not silent_draft:
        warns.append('the video is silent')
    black = re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', sh(['ffmpeg', '-hide_banner', '-i', str(v), '-vf', 'blackdetect=d=0.4:pic_th=0.97', '-an', '-f', 'null', '-']).stderr)
    dips = {round(s['start'], 1) for s in tl['scenes']}
    for b0, b1 in black:
        if not any(abs(float(b0) - d) < 0.8 or abs(float(b1) - d) < 0.8 for d in dips):
            warns.append(f'black frames {float(b0):.2f}-{float(b1):.2f}s not at a scene boundary')
    for f0, fd in re.findall(r'freeze_start: ([\d.]+)[\s\S]*?freeze_duration: ([\d.]+)', sh(['ffmpeg', '-hide_banner', '-i', str(v), '-vf', 'freezedetect=n=0.002:d=1.5', '-an', '-f', 'null', '-']).stderr):
        warns.append(f'picture nearly frozen for {float(fd):.1f}s from {float(f0):.1f}s (static shot? add motion)')
    if not silent_draft:
        for s0, sd in re.findall(r'silence_start: ([\d.]+)[\s\S]*?silence_duration: ([\d.]+)', sh(['ffmpeg', '-hide_banner', '-i', str(v), '-af', 'silencedetect=n=-48dB:d=2', '-vn', '-f', 'null', '-']).stderr):
            warns.append(f'silence {float(sd):.1f}s from {float(s0):.1f}s (missing ambience/music?)')
    for sc in tl['scenes']:
        for ln in sc['lines']:
            for c in ln['cues']:
                d = c['t1'] - c['t0']; n = len(c['text'].replace('*', ''))
                if d < 0.5 or n / max(d, 0.01) > 22:
                    warns.append(f'caption "{c["text"][:30]}" is on screen {d:.2f}s for {n} chars (hard to read)')
    # contact sheet: start and middle of every scene
    qa = work / 'qa'; qa.mkdir(exist_ok=True)
    times = [t for s in tl['scenes'] for t in (s['start'] + 0.15, s['start'] + s['dur'] * 0.55)]
    cols = min(len(times), 8)
    rows = -(-len(times) // cols)
    tw = 240 if H > W else 320
    frames = []
    for i, t in enumerate(times):  # accurate seek per frame (a select filter drifts on long GOPs)
        f = qa / f'.cs{i}.png'
        sh(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.3f}', '-i', str(v), '-frames:v', '1', '-vf', f'scale={tw}:-2', str(f)])
        frames.append(f)
    sh(['ffmpeg', '-v', 'error', '-y', '-framerate', '1', '-i', str(qa / '.cs%d.png'), '-vf', f'tile={cols}x{rows}:padding=4:color=black', '-frames:v', '1', '-q:v', '3', str(qa / 'contact.jpg')])
    for f in frames:
        f.unlink(missing_ok=True)
    report = {'status': 'PASS' if all(checks.values()) else 'FAIL', 'video': str(v), 'measured': {'duration': round(dur, 3), 'integrated_lufs': lufs, 'true_peak_db': tp},
              'render_profile': {**profile, 'effective': expected}, 'checks': checks, 'warnings': warns, 'contact_sheet': str(qa / 'contact.jpg'), 'contact_sheet_frames': [round(t, 2) for t in times],
              'perceptual_review': 'PENDING: view the contact sheet / video and listen before calling it final'}
    (qa / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report
