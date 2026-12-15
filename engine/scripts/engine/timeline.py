"""Lock the timeline from measured speech: scene starts/durations, line placement, caption cues, lip-sync envelopes, SRT."""
import array
import json
import re
import subprocess
from pathlib import Path

from .package import ASPECTS, CHARS_PER_SEC

GAP = 0.15        # silence between consecutive lines
FIRST_AT = 0.25   # default start of the first line in a scene


def duration_of(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def envelope(path, fps, exact_clock=False):
    """Per-frame loudness 0..1 of a voice file (normalised to its own 95th percentile)."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True, check=True).stdout
    pcm = array.array('h', raw)
    rms = []
    hop = max(1, int(16000 / fps))
    # Preserve legacy envelopes without a profile; profile clocks avoid fractional-hop drift.
    windows = ((round(i * 16000 / fps), round((i + 1) * 16000 / fps))
               for i in range(-(-len(pcm) * fps // 16000))) if exact_clock else (
                   (i, i + hop) for i in range(0, len(pcm), hop))
    for begin, end in windows:
        seg = pcm[begin:end]
        rms.append((sum(x * x for x in seg) / max(1, len(seg))) ** 0.5)
    if not rms:
        return []
    ref = sorted(rms)[int(len(rms) * 0.95)] or 1
    return [round(min(1.0, r / ref), 3) for r in rms]


def cues(text, dur, portrait):
    """Split a line into short readable phrases, timed proportionally to spoken characters (estimate, not forced alignment)."""
    max_words = 5 if portrait else 8
    parts = [p.strip() for p in re.split(r'(?<=[,.!?;:…])\s+', text.strip()) if p.strip()]
    phrases = []
    for p in parts:
        words = p.split()
        if len(words) <= max_words + 1:
            phrases.append(p)
        else:
            n = -(-len(words) // max_words)
            size = -(-len(words) // n)
            phrases += [' '.join(words[i:i + size]) for i in range(0, len(words), size)]
    weight = [max(1, len(re.sub(r'[*\s]', '', p))) for p in phrases]
    total, t, out = sum(weight), 0.0, []
    for p, w in zip(phrases, weight):
        d = dur * w / total
        out.append({'t0': t, 't1': t + d, 'text': p})
        t += d
    # a phrase flashing by in under 0.75 s can't be read: join it to a neighbour
    i = 0
    while len(out) > 1 and i < len(out):
        c = out[i]
        if c['t1'] - c['t0'] < 0.75:
            j = i + 1 if i + 1 < len(out) else i - 1
            a, b = sorted((i, j))
            out[a] = {'t0': out[a]['t0'], 't1': out[b]['t1'], 'text': out[a]['text'] + ' ' + out[b]['text']}
            del out[b]
            i = 0
            continue
        i += 1
    return [{'t0': round(c['t0'], 3), 't1': round(c['t1'], 3), 'text': c['text']} for c in out]


def srt_time(s):
    ms = max(0, round(s * 1000))
    return f'{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}'


def build(P, work, voice_files, estimated=False):
    """voice_files: {line_id: wav path} with measured audio, or {} (then durations are estimated from text)."""
    work = Path(work)
    out = P.get('output') or {}
    W, H = out.get('resolution') or ASPECTS[out.get('aspect', '9:16')]
    fps = out.get('fps', 30)
    ctx = work / 'production-context.json'
    profile = json.loads(ctx.read_text()).get('render_profile') if ctx.is_file() else None
    if profile:
        final = profile['final']
        W, H, fps = final['width'], final['height'], final['fps']
    cps = CHARS_PER_SEC.get(str(P['project'].get('language', 'vi')).split('-')[0].lower(), 14.0)
    scenes, notes, start = [], [], 0.0
    for s in P['scenes']:
        t, lines = None, []
        for d in s.get('dialogue') or []:
            at = d.get('at', FIRST_AT if t is None else 0)
            begin = max(at, (t + GAP) if t is not None else at)
            spoken = re.sub(r'\*', '', d['text'])
            f = voice_files.get(d['id'])
            if f:
                dur = duration_of(f)
                env = envelope(f, fps, exact_clock=bool(profile and profile['project_profile']))
            else:
                dur = round(max(0.8, len(spoken) / cps), 3)
                env = [0.6 if (i // 4) % 2 == 0 else 0.1 for i in range(int(dur * fps))] if (P.get('audio') or {}).get('voice', {}).get('mode') != 'none' else []
            lines.append({'id': d['id'], 'speaker': d['speaker'], 'start': round(begin, 3), 'dur': round(dur, 3), 'text': d['text'],
                          'caption': d.get('caption', True), 'cues': cues(d['text'], dur, H > W), 'env': env,
                          'audio': (str(Path(f).resolve().relative_to(work.resolve())) if Path(f).resolve().is_relative_to(work.resolve()) else str(Path(f).resolve())) if f else None,
                          'timing': 'measured' if f else 'estimated'})
            t = begin + dur
        need = (t + (s.get('hold') if s.get('hold') is not None else 0.4)) if t is not None else 0
        dur = s.get('duration') or max(need, 3.0 if t is None else 1.5)
        if s.get('duration') and need > s['duration'] + 0.01:
            notes.append(f'scene {s["id"]}: extended {s["duration"]}s -> {need:.2f}s to fit the dialogue')
            dur = need
        scenes.append({'id': s['id'], 'start': round(start, 3), 'dur': round(dur, 3), 'tail': 0.0, 'in': None, 'out': None, 'lines': lines})
        start += dur
    for i, s in enumerate(P['scenes'][1:], 1):
        tr = s.get('transition') or {}
        if tr.get('type') and tr['type'] != 'cut':
            d = min(tr.get('duration', 0.35), 1.5, scenes[i]['dur'] * 0.5, scenes[i - 1]['dur'] * 0.5)
            if tr['type'] == 'flash':
                d = min(d, 0.25)
            scenes[i - 1]['tail'] = round(d, 3)
            scenes[i]['in'] = scenes[i - 1]['out'] = {'type': tr['type'], 'duration': round(d, 3)}
    for source, locked in zip(P['scenes'], scenes):
        lines = {ln['id']: ln for ln in locked['lines']}
        resolve_sync(source, lines)
    timings = [ln['timing'] for sc in scenes for ln in sc['lines']]
    speech_timing = ('measured' if all(t == 'measured' for t in timings) else 'mixed') if voice_files else 'estimated'
    tl = {'spec': 'cvp-timeline/1', 'fps': fps, 'size': [W, H], 'duration': round(start, 3), 'scenes': scenes, 'notes': notes,
          'speech_timing': speech_timing, 'caption_timing': 'estimated proportional phrases'}
    (work / 'timeline.json').write_text(json.dumps(tl, ensure_ascii=False))
    # SRT (asterisk emphasis markers removed)
    rows, n = [], 0
    for sc in scenes:
        for ln in sc['lines']:
            if ln['caption'] is False:
                continue
            for c in ln['cues']:
                n += 1
                a, b = sc['start'] + ln['start'] + c['t0'], sc['start'] + ln['start'] + c['t1']
                rows.append(f'{n}\n{srt_time(a)} --> {srt_time(b)}\n{c["text"].replace("*", "")}\n')
    if rows:
        (work / 'captions.srt').write_text('\n'.join(rows), encoding='utf-8')
    else:
        (work / 'captions.srt').unlink(missing_ok=True)
    return tl


def resolve_sync(value, lines):
    """Resolve event t against a scene-local narration line; keep sync for future retiming."""
    if isinstance(value, dict):
        if 'sync' in value:
            sync = value['sync']
            if not isinstance(sync, dict) or sync.get('line') not in lines or sync.get('edge', 'start') not in ('start', 'end'):
                raise ValueError(f'invalid or unknown narration sync: {sync}')
            ln = lines[sync['line']]
            offset = sync.get('offset', 0)
            if isinstance(offset, bool) or not isinstance(offset, (int, float)):
                raise ValueError('sync.offset must be numeric')
            t = ln['start'] + (ln['dur'] if sync.get('edge') == 'end' else 0) + offset
            if not 0 <= t <= 600:
                raise ValueError(f'sync resolves outside scene time range: {sync}')
            value['t'] = round(t, 3)
        for key, child in value.items():
            if key != 'sync':
                resolve_sync(child, lines)
    elif isinstance(value, list):
        for child in value:
            resolve_sync(child, lines)
