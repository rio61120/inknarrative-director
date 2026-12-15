"""Shared local I/O, validation and safe error reporting."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

SECRETS = {os.environ['GEMINI_API_KEY']} if os.environ.get('GEMINI_API_KEY') else set()


def redact(value):
    value = str(value)
    for secret in sorted(SECRETS, key=len, reverse=True):
        if secret:
            value = value.replace(secret, '[REDACTED]')
    return value


class VoiceError(Exception):
    def __init__(self, code, message, **details):
        self.code = code if code.startswith('GEMINI_TTS_') else 'GEMINI_TTS_' + code
        self.details = details
        super().__init__(redact(message))

    @property
    def exit_code(self):
        return 3 if self.code.rsplit('TTS_', 1)[-1] in {
            'OUTCOME_UNCERTAIN', 'INVALID_RESPONSE', 'MISSING_AUDIO', 'CORRUPT_AUDIO',
            'CACHE_CORRUPT', 'NETWORK_ERROR', 'ALIGNMENT_FAILED'} else 2

    def result(self):
        return json.loads(redact(json.dumps(dict(status='BLOCKED', code=self.code,
                                                reason=str(self), **self.details))))


def fail(code, message, **details):
    raise VoiceError(code, message, **details)


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def atomic_json(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.'+path.name)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(redact(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))+'\n')
            f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def locked(path):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def number(value, name, low=0, high=float('inf')):
    try:
        n = float(value)
    except (ValueError, TypeError):
        fail('INVALID_CONFIG', 'Numeric value required: '+name)
    if isinstance(value, bool) or not math.isfinite(n) or not low <= n <= high:
        fail('INVALID_CONFIG', 'Out-of-range value: '+name)
    return n


def boolean(value, name):
    if str(value).lower() not in ('true', 'false'):
        fail('INVALID_CONFIG', 'Use true or false: '+name)
    return str(value).lower() == 'true'


def read_env(path):
    result = {}
    if not Path(path).is_file():
        return result
    for line in Path(path).read_text().splitlines():
        key, sep, value = line.strip().removeprefix('export ').partition('=')
        key = key.strip()
        if sep and re.fullmatch('GEMINI_[A-Z_]+', key):
            value = value.strip()
            if value[:1] in ('"', "'") and value[-1:] == value[:1]:
                value = value[1:-1]
            else:
                value = value.split(' #', 1)[0].rstrip()
            result[key] = value
    if result.get('GEMINI_API_KEY'):
        SECRETS.add(result['GEMINI_API_KEY'])
    return result


def safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value):
        fail('INVALID_CONFIG', 'IDs must be single safe path components')
    return value


class JSONParser(argparse.ArgumentParser):
    def error(self, message):
        fail('INVALID_CONFIG', message)
