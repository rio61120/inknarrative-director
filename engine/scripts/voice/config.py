"""Configuration is local application policy, never forwarded as API parameters."""
import hashlib
import json
import os
from pathlib import Path
from .common import SECRETS, boolean, canonical, fail, number, read_env

ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((ROOT/'config/gemini-tts.json').read_text())
DEFAULTS = dict(API_KEY='', ENABLED='false', MODEL_ID='gemini-3.8-flash-tts',
    ECONOMY_MODEL_ID='gemini-3.8-flash-lite-tts', MODEL_POLICY='QUALITY_FIRST',
    VOICE_NAME='Zubenelgenubi', LANGUAGE='vi-VN', VOICE_PROFILE='natural_storyteller',
    CACHE_ENABLED='true', MAX_RETRIES='2', TIMEOUT_SECONDS='120', ALLOW_PAID_USAGE='false',
    MAX_USD_PER_VIDEO='0', MAX_USD_PER_MONTH='0', USAGE_MODE='FREE_ONLY',
    FREE_PROJECT_CONFIRMED='false', FREE_PROJECT_FINGERPRINT='', PROJECT_ID='', OFFLINE='false')


def load_config(env_path=None, *, environ=None, root=None):
    root = Path(root or Path.cwd()).resolve()
    cfg = dict(DEFAULTS)
    values = read_env(root/'.env')
    if env_path:
        values.update(read_env(env_path))
    values.update(os.environ if environ is None else environ)
    for key, value in values.items():
        if key.startswith('GEMINI_TTS_'):
            cfg[key.removeprefix('GEMINI_TTS_')] = value
    cfg['API_KEY'] = values.get('GEMINI_API_KEY', '')
    if cfg['API_KEY']:
        SECRETS.add(cfg['API_KEY'])
    for key in ('ENABLED','CACHE_ENABLED','ALLOW_PAID_USAGE','FREE_PROJECT_CONFIRMED','OFFLINE'):
        cfg[key] = boolean(cfg[key], key)
    cfg['MAX_RETRIES'] = int(number(cfg['MAX_RETRIES'],'MAX_RETRIES',0,2))
    cfg['TIMEOUT_SECONDS'] = number(cfg['TIMEOUT_SECONDS'],'TIMEOUT_SECONDS',1,600)
    cfg['CACHE_DIR'] = (root/'cache/voice').resolve()
    # A changed key or declared project invalidates the user's persistent assertion.
    cfg['FREE_PROJECT_CONFIRMED'] = cfg['FREE_PROJECT_CONFIRMED'] and cfg['FREE_PROJECT_FINGERPRINT'] == project_fingerprint(cfg)
    profiles = root/'config/voice-profiles.json'
    cfg['PROJECT_PROFILES'] = json.loads(profiles.read_text()) if profiles.exists() else {}
    if not isinstance(cfg['PROJECT_PROFILES'], dict):
        fail('INVALID_CONFIG', 'config/voice-profiles.json must map character IDs to profiles')
    return cfg


def project_fingerprint(cfg):
    return hashlib.sha256(canonical({'api_key':cfg.get('API_KEY',''),
        'project_id':cfg.get('PROJECT_ID','')}).encode()).hexdigest()


def validate_usage(cfg):
    mode=cfg.get('USAGE_MODE','FREE_ONLY')
    if mode not in ('FREE_ONLY','PAID'):
        fail('INVALID_CONFIG','USAGE_MODE must be FREE_ONLY or PAID')
    if mode=='FREE_ONLY':
        if cfg.get('ALLOW_PAID_USAGE'):
            fail('PAID_DISABLED','FREE_ONLY never authorizes paid usage')
        for cap in ('MAX_USD_PER_VIDEO','MAX_USD_PER_MONTH'):
            if number(cfg[cap],cap,0)!=0:
                fail('INVALID_CONFIG','FREE_ONLY requires zero USD caps')
        if (not cfg.get('FREE_PROJECT_CONFIRMED') or
                cfg.get('FREE_PROJECT_FINGERPRINT')!=project_fingerprint(cfg)):
            fail('FREE_PROJECT_UNCONFIRMED','Confirm once that billing is disabled for the project associated with the configured API key; this is a user assertion, not Google billing verification',quota_status='UNKNOWN')
    elif not cfg.get('ALLOW_PAID_USAGE'):
        fail('PAID_DISABLED','Paid usage is disabled')
    return mode


def validate_config(cfg, live=False):
    if cfg.get('MODEL_ID') not in CATALOG['models']:
        fail('MODEL_UNSUPPORTED', 'Configure a verified TTS model; pinned models are never substituted',
             supported_models=list(CATALOG['models']))
    if cfg.get('MODEL_POLICY') not in ('QUALITY_FIRST','ECONOMY','CONTENT_AWARE'):
        fail('INVALID_CONFIG', 'MODEL_POLICY must be QUALITY_FIRST, ECONOMY or CONTENT_AWARE')
    if live:
        if not cfg.get('API_KEY'):
            fail('NOT_CONFIGURED', 'Set GEMINI_API_KEY locally; see docs/GEMINI_SETUP.md', missing=['GEMINI_API_KEY'])
        if not cfg.get('ENABLED'):
            fail('DISABLED', 'Complete configuration before setting GEMINI_TTS_ENABLED=true')
        validate_usage(cfg)
    return cfg


def select_model(cfg, request):
    selected = dict(cfg)
    context=request.get('narrative_context') or {}
    delivery=context.get('delivery') if isinstance(context,dict) else None
    # A per-block or CLI explicit model pin takes precedence over content-aware routing.
    if request.get('model_id'):
        selected['MODEL_ID'] = request['model_id']
    elif cfg['MODEL_POLICY'] == 'ECONOMY' or (cfg['MODEL_POLICY'] == 'CONTENT_AWARE'
            and delivery == 'simple_informational'):
        selected['MODEL_ID'] = cfg['ECONOMY_MODEL_ID']
    validate_config(selected)
    return selected
