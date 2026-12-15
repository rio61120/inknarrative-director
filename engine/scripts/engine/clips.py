"""Extract whole video layers at the rendered fps; source cadence remains source-limited."""
import hashlib
import json
import subprocess
from pathlib import Path

from .package import VID, video_info


def prepare(P, pkg, work, fps, size):
    work, pkg = Path(work), Path(pkg)
    max_edge = int(1.35 * max(size))
    result = {}
    for scene in P['scenes']:
        for layer in scene.get('layers') or []:
            src = layer['src']
            if Path(src).suffix.lower() not in VID or src in result:
                continue
            path = pkg / src
            info = video_info(path)
            if not info or info['duration'] > 60:
                raise ValueError(f'{src}: unreadable video or duration exceeds 60 s')
            digest = hashlib.sha1()
            with path.open('rb') as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b''):
                    digest.update(chunk)
            key = f'{digest.hexdigest()[:16]}-{fps}-{max_edge}'
            directory = f'cache/clips/{key}'
            dest = work / directory
            scale = min(1, max_edge / max(info['width'], info['height']))
            width, height = max(1, int(info['width'] * scale)), max(1, int(info['height'] * scale))
            ext = 'png' if info['alpha'] else 'jpg'
            expected = {'dir': directory, 'fps': fps, 'ext': ext, 'width': width, 'height': height,
                        'alpha': info['alpha'], 'duration': info['duration'], 'has_audio': info['has_audio']}
            meta = dest / 'meta.json'
            try:
                cached = json.loads(meta.read_text())
            except (OSError, ValueError):
                cached = {}
            if (all(cached.get(k) == v for k, v in expected.items()) and cached.get('frames', 0) > 0
                    and all((dest / f'f{i:05d}.{ext}').is_file() for i in range(cached['frames']))):
                result[src] = cached
                continue
            dest.mkdir(parents=True, exist_ok=True)
            meta.unlink(missing_ok=True)
            for frame in dest.glob(f'f*.{ext}'):
                frame.unlink()
            decoder = []
            if path.suffix.lower() == '.webm' and info['codec'] in ('vp8', 'vp9'):
                decoder = ['-c:v', 'libvpx-vp9' if info['codec'] == 'vp9' else 'libvpx']
            p = subprocess.run(['ffmpeg', '-v', 'error', '-y', *decoder, '-i', str(path), '-map', '0:v:0', '-an',
                                '-vf', f'fps={fps},scale={width}:{height}', '-pix_fmt', 'rgba' if info['alpha'] else 'yuvj420p',
                                *([] if info['alpha'] else ['-q:v', '2']), '-start_number', '0', str(dest / f'f%05d.{ext}')],
                               capture_output=True, text=True, timeout=900)
            if p.returncode:
                raise RuntimeError(f'clip extraction failed ({src}): ' + p.stderr[-800:])
            frames = len(list(dest.glob(f'f*.{ext}')))
            if not frames:
                raise RuntimeError(f'clip extraction produced no frames: {src}')
            result[src] = {**expected, 'frames': frames}
            meta.write_text(json.dumps(result[src]))
    work.mkdir(parents=True, exist_ok=True)
    (work / 'clips.json').write_text(json.dumps(result))
    return result
