"""Open (safely unzip) and validate a cvp/1 production package. Pure local checks: no network, no AI."""
import json
import math
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
LIB = SKILL / 'assets' / 'sfx'
SAFE_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')
IMG = {'.png', '.jpg', '.jpeg', '.webp', '.svg'}
ALPHA_IMG = {'.png', '.webp', '.svg'}
AUD = {'.wav', '.mp3', '.ogg', '.m4a', '.flac', '.aac'}
VID = {'.mp4', '.mov', '.m4v', '.webm'}
FONT = {'.ttf', '.otf', '.woff2'}
ASPECTS = {'9:16': (1080, 1920), '16:9': (1920, 1080), '1:1': (1080, 1080), '4:5': (1080, 1350)}
ACTIONS = {'enter', 'exit', 'move', 'pose', 'flip', 'hop', 'jump', 'squash', 'stretch', 'shake', 'nod', 'sway', 'pop', 'spin', 'tilt', 'float', 'fade', 'rig'}
CAMERA = {'static', 'push_in', 'pull_out', 'pan_left', 'pan_right', 'tilt_up', 'tilt_down', 'truck_left', 'truck_right', 'crane_up', 'crane_down',
          'orbit_left', 'orbit_right', 'dolly_zoom', 'snap_zoom', 'drift'}
LIGHT = {'none', 'golden', 'sunrays', 'night', 'neon', 'flicker', 'lightning', 'spotlight', 'firelight', 'underwater'}
VFX = {'dust', 'rain', 'snow', 'embers', 'sparkles', 'bokeh', 'fog', 'smoke', 'confetti', 'petals', 'speedlines', 'flash', 'glitch', 'light_leak', 'chromatic'}
TEXT = {'title', 'subtitle', 'kinetic', 'typewriter', 'stamp', 'label', 'lower_third', 'quote', 'counter'}
TRANS = {'cut', 'fade', 'dissolve', 'dip_black', 'dip_white', 'flash', 'whip_left', 'whip_right', 'slide_left', 'slide_right', 'slide_up', 'wipe_left',
         'wipe_right', 'iris_open', 'iris_close', 'zoom', 'blur', 'glitch', 'radial'}
GRADES = {'neutral', 'warm', 'cool', 'teal_orange', 'noir', 'vintage', 'vivid', 'dreamy'}
KNOWN = {
    '': {'spec', 'project', 'output', 'style', 'characters', 'props', 'audio', 'scenes', 'credits', 'instructions'},
    'project': {'id', 'title', 'language', 'logline', 'tone', 'audience'},
    'output': {'aspect', 'fps', 'resolution', 'target_duration', 'captions', 'safe_area'},
    'style': {'look', 'palette', 'grade', 'grain', 'vignette', 'fonts', 'caption'},
    'character': {'name', 'description', 'reference', 'height', 'facing', 'poses', 'rig', 'voice', 'voice_only'},
    'scene': {'id', 'purpose', 'notes', 'duration', 'hold', 'layers', 'depth_map', 'background', 'camera', 'light', 'vfx', 'actors', 'props',
              'dialogue', 'text', 'sfx', 'ambience', 'transition'},
    'actor': {'character', 'prop', 'pose', 'at', 'depth', 'scale', 'height', 'facing', 'actions', 'shadow'},
}
CHARS_PER_SEC = {'vi': 14.0, 'en': 15.0, 'zh': 5.0, 'ja': 8.0, 'ko': 8.0}


def lib_file(name):
    hits = sorted(LIB.glob(name + '.*'))
    return hits[0] if hits else None


def lib_names():
    return sorted(p.stem for p in LIB.iterdir() if p.suffix.lower() in AUD)


def open_package(src, dest=None):
    """Return the package root directory. A ZIP is checked member by member, then extracted to dest (or a temp dir)."""
    src = Path(src).resolve()
    if src.is_dir():
        root = src
    else:
        if not zipfile.is_zipfile(src):
            raise PackageError('ZIP_UNREADABLE', f'{src.name} is not a readable ZIP or folder')
        dest = Path(dest or tempfile.mkdtemp(prefix='cvp-pkg-'))
        with zipfile.ZipFile(src) as z:
            total = 0
            names = [i for i in z.infolist() if not i.filename.startswith('__MACOSX/') and not Path(i.filename).name.startswith('._') and Path(i.filename).name != '.DS_Store']
            if len(names) > 400:
                raise PackageError('ZIP_TOO_MANY_FILES', f'{len(names)} files (limit 400)')
            for info in names:
                name = info.filename
                mode = info.external_attr >> 16
                if name.startswith('/') or '..' in Path(name).parts or re.match(r'^[A-Za-z]:', name):
                    raise PackageError('ZIP_UNSAFE_PATH', f'unsafe path in ZIP: {name}')
                if stat.S_ISLNK(mode):
                    raise PackageError('ZIP_SYMLINK', f'symlink in ZIP: {name}')
                if Path(name).suffix.lower() in {'.exe', '.sh', '.bat', '.cmd', '.app', '.dmg', '.js', '.py', '.html'}:
                    raise PackageError('ZIP_EXECUTABLE', f'executable/script file not allowed: {name}')
                total += info.file_size
            if total > 2 * 1024 ** 3:
                raise PackageError('ZIP_TOO_LARGE', 'uncompressed size exceeds 2 GB')
            if dest.exists():
                shutil.rmtree(dest)
            dest.mkdir(parents=True)
            for info in names:
                z.extract(info, dest)
        root = dest
    if not (root / 'production.json').is_file():
        subs = [p for p in root.iterdir() if p.is_dir() and (p / 'production.json').is_file()]
        if len(subs) != 1:
            raise PackageError('NO_MANIFEST', 'production.json not found at the package root or in a single top-level folder')
        root = subs[0]
    return root


class PackageError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(f'{code}: {message}')


def probe(path):
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,width,height,pix_fmt,sample_rate,channels,duration:stream_tags=alpha_mode:format=duration',
                              '-of', 'json', str(path)], capture_output=True, text=True, timeout=30)
        data = json.loads(out.stdout or '{}')
        return data if out.returncode == 0 and data.get('streams') else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def svg_info(path):
    try:
        text = Path(path).read_text(errors='replace')[:200000]
    except OSError:
        return None
    if re.search(r'<script|javascript:|href\s*=\s*["\']https?:', text, re.I):
        return {'error': 'SVG contains scripts or external links'}
    tag = re.search(r'<svg\b[^>]*>', text, re.S)
    if not tag:
        return None
    attrs = dict(re.findall(r'([\w:-]+)\s*=\s*["\']([^"\']*)["\']', tag.group(0)))
    num = lambda v: float(re.match(r'[\d.]+', v).group(0)) if v and re.match(r'[\d.]+', v) else None
    w, h = num(attrs.get('width')), num(attrs.get('height'))
    if (not w or not h) and attrs.get('viewBox'):
        parts = re.split(r'[\s,]+', attrs['viewBox'].strip())
        if len(parts) == 4:
            w, h = float(parts[2]), float(parts[3])
    return {'width': w, 'height': h, 'alpha': True} if w and h else {'error': 'SVG needs width/height or viewBox'}


def image_info(path):
    ext = path.suffix.lower()
    if ext == '.svg':
        return svg_info(path)
    data = probe(path)
    if not data:
        return None
    s = next((x for x in data['streams'] if x.get('codec_type') == 'video'), None)
    if not s:
        return None
    pf = s.get('pix_fmt', '')
    alpha = 'a' in pf.replace('gray', 'grey') and pf not in ('gray', 'grey') or pf.startswith('ya')
    if pf == 'pal8' and ext == '.png':
        alpha = b'tRNS' in path.read_bytes()[:65536]
    if alpha:  # an alpha channel that is fully opaque is not transparency: look at the pixels
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vf', 'format=rgba,alphaextract,scale=160:-2:flags=neighbor,format=gray', '-f', 'rawvideo', '-'],
                             capture_output=True, timeout=30).stdout
        alpha = bool(raw) and min(raw) < 250
    return {'width': s.get('width'), 'height': s.get('height'), 'alpha': bool(alpha), 'pix_fmt': pf}


def video_info(path):
    data = probe(path)
    if not data:
        return None
    s = next((s for s in data['streams'] if s.get('codec_type') == 'video'), None)
    if not s:
        return None
    try:
        duration = float(s.get('duration') or data.get('format', {}).get('duration') or 0)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(duration) or duration <= 0 or not s.get('width') or not s.get('height'):
        return None
    pf = s.get('pix_fmt', '')
    alpha = pf.startswith(('yuva', 'gbrap', 'rgba', 'bgra', 'argb', 'abgr', 'ya', 'ayuv', 'vuya'))
    tags = {k.lower(): str(v) for k, v in s.get('tags', {}).items()}
    return {'width': s['width'], 'height': s['height'], 'alpha': alpha or tags.get('alpha_mode') == '1',
            'duration': duration, 'has_audio': any(x.get('codec_type') == 'audio' for x in data['streams']), 'codec': s.get('codec_name')}


def validate(root, lib_ok=True):
    """Validate the package at root. Returns {'status','errors','warnings','summary'}. Never raises on content problems."""
    root = Path(root)
    E, Wn = [], []
    err = lambda where, msg: E.append(f'{where}: {msg}')
    warn = lambda where, msg: Wn.append(f'{where}: {msg}')
    try:
        P = json.loads((root / 'production.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return {'status': 'INVALID', 'errors': [f'production.json: cannot parse ({exc})'], 'warnings': [], 'summary': {}}
    if not isinstance(P, dict):
        return {'status': 'INVALID', 'errors': ['production.json: must be an object'], 'warnings': [], 'summary': {}}

    from .context import inventory
    try:
        inventory(root, P)
    except (ValueError, TypeError) as exc:
        err('instructions', str(exc))

    def check_sync(value, lines, where):
        if isinstance(value, dict):
            if 'sync' in value:
                sync = value['sync']
                if not isinstance(sync, dict) or sync.get('line') not in lines or sync.get('edge', 'start') not in ('start', 'end'):
                    err(where + '.sync', 'requires a scene-local dialogue line and edge start|end')
                elif isinstance(sync.get('offset', 0), bool) or not isinstance(sync.get('offset', 0), (int, float)) or not -600 <= sync.get('offset', 0) <= 600:
                    err(where + '.sync.offset', 'must be a finite number in [-600, 600]')
            for k, child in value.items():
                if k != 'sync':
                    check_sync(child, lines, where + '.' + k)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                check_sync(child, lines, f'{where}[{i}]')

    for scene in P.get('scenes') or []:
        check_sync(scene, {d.get('id') for d in scene.get('dialogue') or []}, 'scene ' + str(scene.get('id')))

    def unknown(obj, kind, where):
        if isinstance(obj, dict):
            for k in obj:
                if k not in KNOWN[kind]:
                    warn(where, f'unknown field "{k}" (typo?)')

    def num(v, where, lo, hi, required=False):
        if v is None:
            if required:
                err(where, 'required number missing')
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            err(where, f'must be a number in [{lo}, {hi}], got {v!r}')
            return None
        return v

    images = {}

    def file_ref(p, where, kinds, need_alpha=False, required=True):
        if p is None:
            if required:
                err(where, 'file path missing')
            return None
        if not isinstance(p, str) or p.startswith('/') or '..' in Path(p).parts or '\\' in p:
            err(where, f'unsafe or invalid path {p!r}')
            return None
        if p.startswith('lib:'):
            if not lib_ok or not lib_file(p[4:]):
                err(where, f'unknown built-in "{p}" (available: {", ".join("lib:" + n for n in lib_names())})')
            return None
        f = root / p
        ext = f.suffix.lower()
        if ext not in kinds:
            err(where, f'{p}: unsupported format {ext or "(none)"}; use {", ".join(sorted(kinds))}')
            return None
        if not f.is_file():
            err(where, f'{p}: file not found in package')
            return None
        if kinds is IMG or kinds is ALPHA_IMG:
            info = images.get(p) or image_info(f)
            images[p] = info
            if not info or info.get('error'):
                err(where, f'{p}: unreadable image' + (f' ({info["error"]})' if info and info.get('error') else ''))
                return None
            if need_alpha and not info.get('alpha'):
                err(where, f'{p}: needs a transparent background (alpha channel); this image is opaque ({info.get("pix_fmt")})')
            return info
        if kinds is AUD:
            data = probe(f)
            if not data or not any(s.get('codec_type') == 'audio' for s in data['streams']):
                err(where, f'{p}: unreadable audio')
                return None
            return {'duration': float(data.get('format', {}).get('duration') or 0)}
        if kinds is VID:
            info = images.get(p) or video_info(f)
            images[p] = info
            if not info:
                err(where, f'{p}: unreadable video or no video stream')
                return None
            if info['duration'] > 60:
                err(where, f'{p}: video is longer than 60 s')
            if need_alpha and not info['alpha']:
                err(where, f'{p}: video at depth > 0 needs alpha')
            return info
        return {}

    if P.get('spec') != 'cvp/1':
        err('spec', f'must be "cvp/1", got {P.get("spec")!r}')
    unknown(P, '', 'production.json')
    pr = P.get('project') or {}
    unknown(pr, 'project', 'project')
    for k in ('id', 'title', 'language'):
        if not pr.get(k):
            err(f'project.{k}', 'required')
    if pr.get('id') and not SAFE_ID.match(str(pr['id'])):
        err('project.id', 'use letters, digits, - and _ only (max 64)')
    lang = str(pr.get('language') or '').split('-')[0].lower()

    out = P.get('output') or {}
    unknown(out, 'output', 'output')
    if out.get('aspect') not in ASPECTS:
        err('output.aspect', f'must be one of {", ".join(ASPECTS)}')
    if out.get('fps', 30) not in (24, 25, 30, 60):
        err('output.fps', 'must be 24, 25, 30 or 60')
    res = out.get('resolution') or ASPECTS.get(out.get('aspect'), (1080, 1920))
    if not (isinstance(res, (list, tuple)) and len(res) == 2 and all(isinstance(v, int) and 240 <= v <= 4096 and v % 2 == 0 for v in res)):
        err('output.resolution', 'must be [width, height], even integers 240..4096')
        res = (1080, 1920)
    elif out.get('aspect') in ASPECTS:
        a, b = ASPECTS[out['aspect']]
        if abs(res[0] / res[1] - a / b) > 0.01:
            err('output.resolution', f'{res} does not match aspect {out["aspect"]}')
    if out.get('captions', 'both') not in ('burned', 'srt', 'both', 'none'):
        err('output.captions', 'must be burned, srt, both or none')
    if out.get('safe_area', 'social') not in ('social', 'broadcast', 'none'):
        err('output.safe_area', 'must be social, broadcast or none')

    st = P.get('style') or {}
    unknown(st, 'style', 'style')
    if st.get('grade') and st['grade'] not in GRADES:
        err('style.grade', f'one of {", ".join(sorted(GRADES))}')
    num(st.get('grain'), 'style.grain', 0, 1); num(st.get('vignette'), 'style.vignette', 0, 1)
    for role, f in (st.get('fonts') or {}).items():
        if not (isinstance(f, str) and f.startswith('google:')):
            file_ref(f, f'style.fonts.{role}', FONT)

    chars = P.get('characters') or {}
    if not isinstance(chars, dict):
        err('characters', 'must be an object keyed by character id'); chars = {}
    for cid, c in chars.items():
        w = f'characters.{cid}'
        if not SAFE_ID.match(cid):
            err(w, 'unsafe character id')
        unknown(c, 'character', w)
        num(c.get('height'), f'{w}.height', 0.02, 1.5)
        if not c.get('voice_only') and not c.get('poses') and not c.get('rig'):
            err(w, 'needs poses (or a rig), or "voice_only": true')
        for pn, p in (c.get('poses') or {}).items():
            file_ref(p, f'{w}.poses.{pn}', ALPHA_IMG, need_alpha=True)
        if c.get('reference'):
            file_ref(c['reference'], f'{w}.reference', IMG)
        if c.get('rig'):
            r = c['rig']
            if not (isinstance(r.get('canvas'), list) and len(r['canvas']) == 2):
                err(f'{w}.rig.canvas', 'required [width, height]')
            ids = set()
            for i, part in enumerate(r.get('parts') or []):
                pw = f'{w}.rig.parts[{i}]'
                if part.get('parent') and part['parent'] not in ids:
                    err(pw, f'parent "{part.get("parent")}" must be listed before this part')
                ids.add(part.get('id'))
                for k in ('src', 'talk', 'blink'):
                    if part.get(k) or k == 'src':
                        file_ref(part.get(k), f'{pw}.{k}', ALPHA_IMG, need_alpha=True)
                if not (isinstance(part.get('pivot'), list) and len(part['pivot']) == 2):
                    err(pw, 'pivot [x, y] required')
        v = c.get('voice') or {}
        if v.get('voice_name'):
            from voice.config import CATALOG
            if v['voice_name'] not in CATALOG['voices']:
                err(f'{w}.voice.voice_name', f'unknown voice; choose one of {", ".join(CATALOG["voices"])}')
    props = P.get('props') or {}
    for pid, p in props.items():
        file_ref((p or {}).get('src'), f'props.{pid}.src', ALPHA_IMG, need_alpha=True)

    au = P.get('audio') or {}
    vmode = (au.get('voice') or {}).get('mode', 'tts')
    if vmode not in ('tts', 'files', 'none'):
        err('audio.voice.mode', 'tts, files or none')
    for i, m in enumerate(au.get('music') or []):
        w = f'audio.music[{i}]'
        file_ref(m.get('src'), f'{w}.src', AUD)
        if not str(m.get('src', '')).startswith('lib:') and not m.get('license'):
            err(w, 'license required (e.g. "original", "CC0", "CC BY 4.0 — credit")')
        num(m.get('gain_db'), f'{w}.gain_db', -60, 6)

    scenes = P.get('scenes')
    if not isinstance(scenes, list) or not scenes:
        err('scenes', 'required non-empty list'); scenes = []
    seen, line_ids, total_est, speakers = set(), set(), 0.0, set()
    cps = CHARS_PER_SEC.get(lang, 14.0)
    if vmode == 'tts' and any(s.get('dialogue') for s in scenes if isinstance(s, dict)):
        from voice.config import CATALOG
        if lang not in CATALOG['models']['gemini-3.8-flash-tts']['languages']:
            err('project.language', f'"{lang}" is not supported by the TTS voices; use audio.voice.mode "files"')
    for si, s in enumerate(scenes):
        w = f'scenes[{si}]'
        if not isinstance(s, dict):
            err(w, 'must be an object'); continue
        sid = s.get('id')
        w = f'scenes[{si}:{sid}]'
        unknown(s, 'scene', w)
        if not sid or not SAFE_ID.match(str(sid)):
            err(w, 'id required (letters, digits, -, _)')
        elif sid in seen:
            err(w, 'duplicate scene id')
        seen.add(sid)
        dur = num(s.get('duration'), f'{w}.duration', 0.3, 600)
        num(s.get('hold'), f'{w}.hold', 0, 10)
        layers = s.get('layers') or []
        if not layers and not s.get('background'):
            err(w, 'needs layers or background')
        for li, L in enumerate(layers):
            lw = f'{w}.layers[{li}]'
            d = num(L.get('depth', 0), f'{lw}.depth', 0, 5) or 0
            clip = Path(str(L.get('src', ''))).suffix.lower() in VID
            info = file_ref(L.get('src'), f'{lw}.src', VID if clip else (ALPHA_IMG if d > 0 else IMG), need_alpha=d > 0)
            if clip:
                num(L.get('speed', 1), f'{lw}.speed', 0.25, 4, required=True)
                num(L.get('clip_start', 0), f'{lw}.clip_start', 0, 600, required=True)
                if not isinstance(L.get('loop', True), bool):
                    err(f'{lw}.loop', 'must be a boolean')
                if 'audio_gain_db' in L:
                    num(L['audio_gain_db'], f'{lw}.audio_gain_db', -60, 6, required=True)
                    if info and not info['has_audio']:
                        err(lw, 'audio_gain_db requires a clip with audio')
                    if L.get('speed', 1) != 1:
                        err(lw, 'audio_gain_db requires speed == 1')
                if 'depth_map' in L or 'blur' in L or (li == 0 and s.get('depth_map')):
                    warn(lw, 'depth_map and blur are ignored on clip layers')
            else:
                num(L.get('blur'), f'{lw}.blur', 0, 1)
            if info and (li == 0 or clip) and info.get('width') and Path(L['src']).suffix.lower() != '.svg':
                if info['width'] < res[0] or info['height'] < res[1]:
                    warn(lw, f'{info["width"]}x{info["height"]} is smaller than output {res[0]}x{res[1]} (soft upscaling)')
                if abs(info['width'] / info['height'] - res[0] / res[1]) > 0.08:
                    warn(f'{w}.layers[0]', 'aspect differs from output; it will be cropped to cover the frame')
        if s.get('depth_map'):
            file_ref(s['depth_map'], f'{w}.depth_map', IMG)
        cam = s.get('camera') or {}
        if cam.get('move') and cam['move'] not in CAMERA:
            err(f'{w}.camera.move', f'one of {", ".join(sorted(CAMERA))}')
        num(cam.get('intensity'), f'{w}.camera.intensity', 0, 1); num(cam.get('handheld'), f'{w}.camera.handheld', 0, 1)
        for k in ('from', 'to'):
            if cam.get(k) and cam[k].get('zoom') is not None:
                num(cam[k]['zoom'], f'{w}.camera.{k}.zoom', 0.8, 3)
        lt = s.get('light') or {}
        if lt.get('preset') and lt['preset'] not in LIGHT:
            err(f'{w}.light.preset', f'one of {", ".join(sorted(LIGHT))}')
        num(lt.get('intensity'), f'{w}.light.intensity', 0, 1)
        for vi, v in enumerate(s.get('vfx') or []):
            if v.get('type') not in VFX:
                err(f'{w}.vfx[{vi}].type', f'one of {", ".join(sorted(VFX))}')
            num(v.get('intensity'), f'{w}.vfx[{vi}].intensity', 0, 1)
        for kind in ('actors', 'props'):
            for ai, a in enumerate(s.get(kind) or []):
                aw = f'{w}.{kind}[{ai}]'
                unknown(a, 'actor', aw)
                num(a.get('depth', 1), f'{aw}.depth', 0, 4.5)
                if kind == 'actors':
                    c = chars.get(a.get('character'))
                    if not c:
                        err(aw, f'unknown character "{a.get("character")}"'); continue
                    poses = set((c.get('poses') or {}).keys()) | ({'rig'} if c.get('rig') else set())
                    used = [a.get('pose')] + [x.get('pose') for x in a.get('actions') or [] if x.get('do') == 'pose']
                    for p in used:
                        if p and p not in poses:
                            err(aw, f'pose "{p}" not defined for {a["character"]} (has: {", ".join(sorted(poses))})')
                elif a.get('prop') not in props:
                    err(aw, f'unknown prop "{a.get("prop")}"')
                if not (isinstance(a.get('at'), list) and len(a['at']) == 2):
                    err(aw, 'at [x, y] required (frame fractions, feet position)')
                for xi, x in enumerate(a.get('actions') or []):
                    if x.get('do') not in ACTIONS:
                        err(f'{aw}.actions[{xi}]', f'unknown do "{x.get("do")}"; one of {", ".join(sorted(ACTIONS))}')
                    num(x.get('t', 0), f'{aw}.actions[{xi}].t', 0, 600)
                    if dur and (x.get('t') or 0) > dur:
                        warn(f'{aw}.actions[{xi}]', f't={x.get("t")} is after the scene ends ({dur}s)')
        speech = 0.0
        for di, d in enumerate(s.get('dialogue') or []):
            dw = f'{w}.dialogue[{di}]'
            if not d.get('id') or not SAFE_ID.match(str(d['id'])):
                err(dw, 'id required');
            elif d['id'] in line_ids:
                err(dw, 'duplicate dialogue id')
            line_ids.add(d.get('id'))
            sp = d.get('speaker')
            if sp != 'narrator' and sp not in chars:
                err(dw, f'unknown speaker "{sp}" (use a character id or "narrator")')
            speakers.add(sp)
            txt = str(d.get('text') or '')
            if not txt.strip():
                err(dw, 'text required')
            if re.search(r'[<>\[\]]', txt):
                err(dw, 'no brackets/stage directions inside text; put performance in "emotion"')
            if vmode == 'files':
                file_ref(d.get('file'), f'{dw}.file', AUD)
            spoken = len(re.sub(r'[*\s]+', ' ', txt).strip())
            speech = max(speech, (d.get('at') or 0)) + spoken / cps + 0.15
            if sp in chars and not chars[sp].get('voice_only'):
                c = chars[sp]
                if c.get('poses') and not any(k.endswith('_talk') for k in c['poses']) and not c.get('rig'):
                    warn(dw, f'{sp} speaks but has no *_talk pose (no lip-sync)')
        est = max(dur or 0, speech + (s.get('hold') or 0.4) if speech else (dur or 3.0))
        if dur and speech and speech + 0.2 > dur:
            warn(w, f'dialogue needs about {speech:.1f}s but duration is {dur}s (scene will be extended)')
        total_est += est
        for li, L in enumerate(layers):
            info = images.get(L.get('src'))
            if info and 'duration' in info and L.get('loop', True) is False:
                speed, begin = L.get('speed', 1), L.get('clip_start', 0)
                if isinstance(speed, (int, float)) and isinstance(begin, (int, float)) and speed > 0 and info['duration'] - begin < est * speed:
                    warn(f'{w}.layers[{li}]', 'clip is shorter than its scene with loop=false; it will hold the last frame')
        for ti, t in enumerate(s.get('text') or []):
            if t.get('style', 'subtitle') not in TEXT:
                err(f'{w}.text[{ti}].style', f'one of {", ".join(sorted(TEXT))}')
            words = len(str(t.get('text', '')).split())
            if words / max(0.3, t.get('dur', 1.6)) > 3.2:
                warn(f'{w}.text[{ti}]', f'{words} words in {t.get("dur", 1.6)}s is hard to read on a phone')
        for xi, x in enumerate(s.get('sfx') or []):
            file_ref(x.get('src'), f'{w}.sfx[{xi}].src', AUD)
            if not str(x.get('src', '')).startswith('lib:') and not x.get('license'):
                err(f'{w}.sfx[{xi}]', 'license required')
            num(x.get('gain_db'), f'{w}.sfx[{xi}].gain_db', -60, 6)
            if dur and (x.get('t') or 0) > dur:
                warn(f'{w}.sfx[{xi}]', 't is after the scene ends')
        if s.get('ambience'):
            amb = s['ambience']
            file_ref(amb.get('src'), f'{w}.ambience.src', AUD)
            if not str(amb.get('src', '')).startswith('lib:') and not amb.get('license'):
                err(f'{w}.ambience', 'license required')
        tr = s.get('transition') or {}
        if tr.get('type') and tr['type'] not in TRANS:
            err(f'{w}.transition.type', f'one of {", ".join(sorted(TRANS))}')
        num(tr.get('duration'), f'{w}.transition.duration', 0.05, 1.5)
        flat = len(layers) <= 1 and not any(Path(str(L.get('src', ''))).suffix.lower() in VID for L in layers) and not s.get('depth_map') and not s.get('actors') and not s.get('props')
        if flat:
            warn(w, 'single flat plate with no depth map and no actors: risk of a slideshow shot; review against the motion brief and supply acting assets if required')

    td = out.get('target_duration')
    if isinstance(td, list) and len(td) == 2 and scenes and not (td[0] - 0.5 <= total_est <= td[1] + 0.5):
        warn('output.target_duration', f'estimated length {total_est:.1f}s is outside {td} (estimate uses ~{cps:.0f} chars/s speech)')
    summary = dict(project=pr.get('id'), title=pr.get('title'), aspect=out.get('aspect'), resolution=list(res), scenes=len(scenes),
                   characters=len(chars), dialogue_lines=len(line_ids), voice_mode=vmode, estimated_duration=round(total_est, 1))
    return {'status': 'INVALID' if E else 'VALID', 'errors': E, 'warnings': Wn, 'summary': summary}
