"""Mouth schedule from a voice file: loudness and zero-crossing rate per frame, no phoneme model.

States match the rig's mouth variants: closed, small, wide, round. This is an energy heuristic, not forced alignment:
loud vowels open wide, hissing consonants stay small, quieter low-pitched vowels round, silence closes.
"""
import array
import subprocess

STATES = ('closed', 'small', 'wide', 'round')
RATE = 16000


def pcm(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-'],
                         capture_output=True, check=True).stdout
    return array.array('h', raw)


def classify(samples, fps):
    """One state per video frame."""
    rms, zcr = [], []
    for i in range(-(-len(samples) * fps // RATE)):
        seg = samples[round(i * RATE / fps):round((i + 1) * RATE / fps)]
        n = max(1, len(seg))
        rms.append((sum(x * x for x in seg) / n) ** 0.5)
        zcr.append(sum((a < 0) != (b < 0) for a, b in zip(seg, seg[1:])) / n)
    if not rms:
        return []
    ref = sorted(rms)[int(len(rms) * 0.95)] or 1
    states = []
    for r, z in zip(rms, zcr):
        e = min(1.0, r / ref)
        if e < 0.10:
            states.append('closed')
        elif e >= 0.6:
            states.append('wide')
        elif z > 0.22 or z >= 0.06:
            states.append('small')
        else:
            states.append('round')
    states = fold(states)
    # a mouth does not hold one open shape through a long phrase: after 4 frames of a held wide/round shape, ease
    # through 2 frames of small, a ~5 Hz syllable cadence
    held, prev = 0, None
    for i, st in enumerate(list(states)):
        held = held + 1 if st == prev else 0
        prev = st
        if st in ('wide', 'round') and held % 6 >= 4:
            states[i] = 'small'
    return fold(states)


def fold(states):
    """Runs shorter than two frames read as flicker: fold them into the run before."""
    runs = []
    for s in states:
        if runs and runs[-1][0] == s:
            runs[-1][1] += 1
        else:
            runs.append([s, 1])
    folded = []
    for s, n in runs:
        if folded and n < 2:
            folded[-1][1] += n
        elif folded and folded[-1][0] == s:
            folded[-1][1] += n
        else:
            folded.append([s, n])
    return [s for s, n in folded for _ in range(n)]


def schedule(path, at=0.0, fps=30):
    """[{at, state}] on the scene clock for a voice file that starts at `at` seconds; ends closed."""
    frames = classify(pcm(path), fps)
    out, last = [], None
    for i, s in enumerate(frames):
        if s != last:
            out.append({'at': round(at + i / fps, 4), 'state': s}); last = s
    if last != 'closed':
        out.append({'at': round(at + len(frames) / fps, 4), 'state': 'closed'})
    return out


def merge(parts):
    """Combine several files' schedules in time order (a later file's opening state replaces an overlapping one)."""
    rows = sorted((r for p in parts for r in p), key=lambda r: r['at'])
    out = []
    for r in rows:
        if out and out[-1]['at'] == r['at']:
            out[-1] = r
        elif not out or out[-1]['state'] != r['state']:
            out.append(r)
    return out
