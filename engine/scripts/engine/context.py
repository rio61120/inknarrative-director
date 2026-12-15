"""Resolve local project defaults and inventory episode directions. No AI/network calls."""
import copy
import json
import os
import re
import shutil
from pathlib import Path


def project_file(start):
    start = Path(start).resolve()
    return next((p / 'project.json' for p in (start, *start.parents) if (p / 'project.json').is_file()), None)


def locate_hyperframes():
    explicit = os.environ.get('HYPERFRAMES_DIR')
    pinned = Path(__file__).resolve().parents[2] / 'node_modules' / 'hyperframes'  # installed with the skill (package.json)
    if explicit:
        candidates = [Path(explicit).expanduser()]
    elif (pinned / 'bin' / 'hyperframes.mjs').is_file():
        candidates = [pinned]
    else:
        candidates = (Path.home() / '.npm/_npx').glob('*/node_modules/hyperframes')
    found = []
    for root in candidates:
        try:
            info = json.loads((root / 'package.json').read_text())
            if info.get('name') == 'hyperframes' and (root / 'bin/hyperframes.mjs').is_file():
                found.append({'path': str(root.resolve()), 'version': info['version']})
        except (OSError, ValueError, KeyError):
            continue
    return max(found, key=lambda p: (tuple(int(n) for n in re.findall(r'\d+', p['version'])), Path(p['path']).stat().st_mtime), default=None)


def select_renderer(root, choice='auto'):
    if choice not in ('auto', 'hyperframes', 'builtin'):
        raise ValueError('renderer must be auto, hyperframes or builtin')
    path = project_file(root)
    policy = (json.loads(path.read_text()).get('production', {}).get('renderer') or {}) if path else {}
    required = policy.get('required', 'builtin')
    backend = {'threejs': 'builtin', 'Three.js/GSAP + FFmpeg': 'builtin', 'HyperFrames': 'hyperframes'}.get(required, required)
    selected = backend if choice == 'auto' else choice
    if choice != 'auto' and selected != backend and policy.get('silent_fallback_allowed') is False:
        raise ValueError(f'Project requires {required}; --renderer {choice} is not allowed by its renderer policy')
    engine = locate_hyperframes() if selected == 'hyperframes' else None
    supported = selected == 'builtin' or (selected == 'hyperframes' and engine is not None)
    return {'required': required, 'selected': selected, 'supported': supported, 'hyperframes': engine,
            'error': None if supported else ('HyperFrames is not installed locally; set HYPERFRAMES_DIR to an existing package (no installation attempted)' if selected == 'hyperframes' else f'Unsupported renderer: {selected}')}


def merge(defaults, explicit):
    result = copy.deepcopy(defaults)
    for key, value in explicit.items():
        result[key] = merge(result[key], value) if isinstance(result.get(key), dict) and isinstance(value, dict) else copy.deepcopy(value)
    return result


def render_profile(root, P):
    """Resolve project constraints without changing the supplied package."""
    from .package import ASPECTS
    path = project_file(root)
    profile = (json.loads(path.read_text()).get('production', {}).get('render') or {}) if path else {}
    if not isinstance(profile, dict):
        raise ValueError('production.render must be an object')
    for tier in ('final', 'preview'):
        settings = profile.get(tier, {})
        if not isinstance(settings, dict):
            raise ValueError(f'production.render.{tier} must be an object')
        for key in ('video', 'audio'):
            if key in settings and not isinstance(settings[key], dict):
                raise ValueError(f'production.render.{tier}.{key} must be an object')
    output = P.get('output') or {}
    width, height = output.get('resolution') or ASPECTS[output.get('aspect', '9:16')]
    final = merge({'width': width, 'height': height, 'fps': output.get('fps', 30),
                   'video': {'codec': 'libx264', 'crf': 17, 'preset': 'slow', 'pix_fmt': 'yuv420p'},
                   'audio': {'codec': 'aac', 'bitrate': '192k', 'sample_rate': 48000}}, profile.get('final', {}))
    preview = merge({**final, 'fps': min(15, final['fps']), 'scale': 0.5,
                     'video': merge(final['video'], {'crf': 26, 'preset': 'veryfast'})}, profile.get('preview', {}))
    overrides = {}
    for tier, settings in (('final', final), ('preview', preview)):
        for key in ('width', 'height', 'fps'):
            value = settings[key]
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f'production.render.{tier}.{key} must be a positive integer')
        for key in ('codec', 'preset', 'pix_fmt'):
            if not isinstance(settings['video'][key], str) or not settings['video'][key]:
                raise ValueError(f'production.render.{tier}.video.{key} must be a nonempty string')
        crf = settings['video']['crf']
        if isinstance(crf, bool) or not isinstance(crf, (int, float)) or not 0 <= crf <= 51:
            raise ValueError(f'production.render.{tier}.video.crf must be between 0 and 51')
        rates = {}
        for key in ('bitrate', 'maxrate', 'bufsize'):
            value = settings['video'].get(key)
            if value is not None:
                if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]*(?:[kKmM])?', value):
                    raise ValueError(f'production.render.{tier}.video.{key} must be a positive FFmpeg rate such as 15M')
                rates[key] = int(value[:-1]) * {'k': 1000, 'm': 1000000}[value[-1].lower()] if value[-1].isalpha() else int(value)
        if ('maxrate' in rates) != ('bufsize' in rates):
            raise ValueError(f'production.render.{tier}.video: maxrate and bufsize must be supplied together')
        if 'bitrate' in rates and 'maxrate' in rates and rates['maxrate'] < rates['bitrate']:
            raise ValueError(f'production.render.{tier}.video.maxrate must be at least bitrate')
        audio = settings['audio']
        if (not isinstance(audio['codec'], str) or not audio['codec'] or
                not re.fullmatch(r'[1-9][0-9]*(?:[kKmM])?', str(audio['bitrate'])) or
                isinstance(audio['sample_rate'], bool) or not isinstance(audio['sample_rate'], int) or audio['sample_rate'] <= 0):
            raise ValueError(f'production.render.{tier}.audio has invalid codec, bitrate or sample_rate')
    scale = preview['scale']
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0 < scale <= 1:
        raise ValueError('production.render.preview.scale must be greater than 0 and at most 1')
    # Profiles constrain the canvas; preview only changes sampling, scale and encoding.
    preview['width'], preview['height'] = final['width'], final['height']
    aw, ah = map(int, output.get('aspect', '9:16').split(':'))
    if profile and final['width'] * ah != final['height'] * aw:
        raise ValueError(f'Project render profile {final["width"]}x{final["height"]} conflicts with package aspect {aw}:{ah}; correct the package aspect before voice/render')
    for key, before, after in (('fps', output.get('fps', 30), final['fps']),
                               ('resolution', [width, height], [final['width'], final['height']])):
        if before != after:
            overrides['output.' + key] = {'package': before, 'effective': after}
    return {'project_profile': bool(profile), 'final': final, 'preview': preview, 'overrides': overrides}


def local_file(root, value, field):
    if not isinstance(value, str) or Path(value).is_absolute() or '..' in Path(value).parts or '\\' in value:
        raise ValueError(f'{field}: missing or unsafe file {value}')
    p = (root / value).resolve()
    if not p.is_relative_to(root.resolve()) or not p.is_file():
        raise ValueError(f'{field}: missing or unsafe file {value}')
    return str(p)


def apply_voice_policy(root, P):
    """One performer across visual speaker IDs; explicit casting conflicts stop intake."""
    path = project_file(root)
    policy = (json.loads(path.read_text()).get('production', {}).get('voice') or {}) if path else {}
    if not policy.get('single_speaker'):
        return
    profile = policy.get('profile')
    if not isinstance(profile, dict) or not profile.get('voice_name') or any(not isinstance(v, str) or not v.strip() for v in profile.values()):
        raise ValueError('production.voice.profile: single_speaker requires a fixed voice_name and nonempty string profile values')
    for speaker in dict.fromkeys(d['speaker'] for scene in P.get('scenes', []) for d in scene.get('dialogue') or []):
        character = P.setdefault('characters', {}).setdefault(speaker, {})
        incoming = character.get('voice') or {}
        for key, value in profile.items():
            if key in incoming and incoming[key] != value:
                raise ValueError(f'characters.{speaker}.voice.{key}: conflicts with project single_speaker profile; correct casting before voice/render')
        character['voice'] = merge(incoming, profile)


def resolve(root, P, renderer='auto'):
    path = project_file(root)
    if not path:
        return {'project_config': None, 'renderer': select_renderer(root, renderer), 'render_profile': render_profile(root, P)}
    cfg = json.loads(path.read_text(encoding='utf-8'))
    prod = cfg.get('production') or {}
    defaults = prod.get('defaults') or {}
    if not isinstance(defaults, dict) or set(defaults) - {'project', 'output', 'style', 'audio', 'characters'}:
        raise ValueError('production.defaults: use only project, output, style, audio or characters')
    base = {}
    if cfg.get('language'):
        base['project'] = {'language': cfg['language']}
    if (cfg.get('visual_style') or {}).get('name'):
        base['style'] = {'look': cfg['visual_style']['name']}
    effective = merge(merge(base, defaults), P)
    P.clear(); P.update(effective)
    apply_voice_policy(root, P)
    character = copy.deepcopy(cfg.get('active_character') or {})
    for key in ('metadata', 'guidelines', 'canonical_reference'):
        if character.get(key):
            character[key] = local_file(path.parent, character[key], f'active_character.{key}')
    if character.get('metadata'):
        metadata = json.loads(Path(character['metadata']).read_text(encoding='utf-8'))
        for key in ('id', 'version'):
            if character.get(key) and character[key] != metadata.get(key):
                raise ValueError(f'active_character.{key}: registered identity does not match metadata')
        character['metadata'] = metadata
    return {'project_config': str(path), 'character': character, 'visual_style': cfg.get('visual_style') or {},
            'production_policy': {k: copy.deepcopy(prod[k]) for k in ('voice', 'motion', 'episode', 'scene_generation') if k in prod},
            'renderer': select_renderer(root, renderer), 'render_profile': render_profile(root, P),
            'review': 'PENDING: agent must read directions and visually compare assets with registered references'}


def inventory(pkg, P):
    """Explicit instruction map plus conventional supplemental documents; content is read by the invoking agent."""
    declared = P.get('instructions') or {}
    if not isinstance(declared, dict) or any(not isinstance(v, str) for v in declared.values()):
        raise ValueError('instructions: must map document roles to package-relative file paths')
    docs = {role: local_file(pkg, path, f'instructions.{role}') for role, path in declared.items()}
    conventional = ('brief.md', 'instructions.md', 'script.md', 'script.json', 'storyboard.md', 'storyboard.json',
                    'scene-manifest.json', 'voice-direction.json', 'animation-direction.json', 'audio-cues.json')
    for name in conventional:
        if (pkg / name).is_file():
            docs.setdefault(name, str((pkg / name).resolve()))
    images = sorted(str(p.relative_to(pkg)) for p in pkg.rglob('*') if p.is_file() and p.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.svg'})
    return {'instructions': docs, 'images': images, 'scene_manifest': str((pkg / 'production.json').resolve())}


def runtime_check(renderer=None):
    skill = Path(__file__).resolve().parents[2]
    missing = [name for name in ('node', 'ffmpeg', 'ffprobe') if not shutil.which(name)]
    browser = os.environ.get('CHROME_PATH', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    if (renderer or {}).get('selected') == 'hyperframes':
        browser = os.environ.get('HYPERFRAMES_BROWSER_PATH') or browser
    chrome = Path(browser)
    if not chrome.is_file():
        missing.append('Chrome (set CHROME_PATH to an installed executable)')
    for name in ('three', 'gsap', 'sharp'):
        if not (skill / 'node_modules' / name / 'package.json').is_file():
            missing.append('Node dependency: ' + name)
    return {'status': 'BLOCKED' if missing else 'AVAILABLE', 'missing': missing}
