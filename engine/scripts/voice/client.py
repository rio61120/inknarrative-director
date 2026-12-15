"""Direct Gemini Developer REST, without SDK, redirects or provider fallback."""
import json
import socket
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener
from .common import VoiceError, canonical, fail, redact
from .config import CATALOG


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def urlopen(request, timeout):
    return build_opener(NoRedirect).open(request, timeout=timeout)


class Client:
    def __init__(self, cfg):
        self.cfg = cfg
        self.attempts = 0

    def generate(self, body):
        request = Request(CATALOG['endpoint'], data=canonical(body).encode(),
            headers={'x-goog-api-key':self.cfg['API_KEY'], 'Content-Type':'application/json'}, method='POST')
        for attempt in range(self.cfg['MAX_RETRIES']+1):
            self.attempts = attempt+1
            try:
                with urlopen(request, timeout=self.cfg['TIMEOUT_SECONDS']) as reply:
                    raw = reply.read(64*1024*1024+1)
                if len(raw) > 64*1024*1024:
                    fail('INVALID_RESPONSE', 'Response exceeds audio response size limit', submitted=True)
                try:
                    result = json.loads(raw)
                except (ValueError, UnicodeError):
                    fail('INVALID_RESPONSE', 'Gemini returned invalid JSON; charge status unknown', submitted=True)
                if not isinstance(result, dict) or result.get('status') != 'completed':
                    fail('INVALID_RESPONSE', 'Gemini did not return a completed interaction', submitted=True)
                return result
            except HTTPError as exc:
                try:
                    error=json.loads(exc.read(65536)).get('error',{})
                    if not isinstance(error,dict): error={}
                except (ValueError,UnicodeError,AttributeError):
                    error={}
                details=canonical(error).lower()
                evidence=dict(http_status=exc.code,api_error=json.loads(redact(canonical(error))),quota_status='UNKNOWN')
                if exc.code==401 or 'api_key_invalid' in details or 'api key not valid' in details:
                    fail('AUTH_FAILED','Gemini rejected the configured credentials',**evidence)
                if exc.code==403:
                    fail('PERMISSION_DENIED','Gemini denied project permissions',**evidence)
                if exc.code==404:
                    fail('MODEL_UNAVAILABLE','Selected model or endpoint unavailable; pin unchanged',**evidence)
                if exc.code==400:
                    code='VOICE_UNSUPPORTED' if 'voice' in details else 'MODEL_UNSUPPORTED' if 'model' in details else 'INVALID_CONFIG'
                    fail(code,'Gemini rejected speech configuration; no retry',**evidence)
                if exc.code==429:
                    # Free-tier metrics can describe minute limits too: inspect the window/value.
                    daily=any(t in details for t in ('perday','per_day','per day','daily','permonth','per_month','per month','quota exhausted'))
                    zero_limit=any(t in details for t in ('"quotavalue":"0"','"quotavalue":0','limit: 0','limit 0','"limit":0'))
                    transient=any(t in details for t in ('perminute','per_minute','per minute','persecond','per_second','per second','rate limit','retrydelay'))
                    if daily or zero_limit:
                        fail('QUOTA_EXHAUSTED','Free quota exhausted; generation stopped without paid fallback',**evidence)
                    if not transient:
                        fail('QUOTA_UNKNOWN','429 quota availability is unknown; no safe automatic retry',**evidence)
                    delay=None
                    if exc.headers:
                        try: delay=float(exc.headers.get('Retry-After',''))
                        except (ValueError,TypeError): pass
                    for detail in error.get('details',[]):
                        if isinstance(detail,dict) and 'retryDelay' in detail:
                            try: delay=float(str(detail['retryDelay']).rstrip('s'))
                            except (ValueError,TypeError): pass
                    if delay is not None and delay>60:
                        fail('RATE_LIMITED','Provider retry delay exceeds bounded retry window',**evidence)
                    if attempt<self.cfg['MAX_RETRIES']:
                        time.sleep(max(1,delay) if delay is not None else min(4,2**attempt))
                        continue
                    fail('RATE_LIMITED','Rate limit reached after bounded retries',**evidence)
                # A server error can occur after generation/billing: never retry blindly.
                if exc.code >= 500:
                    fail('OUTCOME_UNCERTAIN', 'Gemini server failed after submission; reconcile request before regenerating', submitted=True, **evidence)
                fail('INVALID_RESPONSE', 'Unexpected HTTP status; request not repeated', http_status=exc.code, submitted=True)
            except URLError as exc:
                if isinstance(exc.reason,ssl.SSLCertVerificationError):
                    fail('TLS_FAILED','Gemini TLS certificate verification failed before HTTP submission',
                         transport_error=redact(str(exc.reason)),submitted=False)
                if isinstance(exc.reason,(socket.gaierror,ConnectionRefusedError)):
                    if attempt < self.cfg['MAX_RETRIES']:
                        time.sleep(min(4,2**attempt))
                        continue
                    fail('NETWORK_ERROR','Could not resolve or connect to Gemini; no speech request was submitted')
                fail('OUTCOME_UNCERTAIN', 'Network/timeout after submission; inspect ledger and provider usage before retrying', submitted=True)
            except ssl.SSLCertVerificationError as exc:
                fail('TLS_FAILED','Gemini TLS certificate verification failed before HTTP submission',
                     transport_error=redact(str(exc)),submitted=False)
            except (TimeoutError, socket.timeout, OSError):
                fail('OUTCOME_UNCERTAIN', 'Network/timeout after submission; inspect ledger and provider usage before retrying', submitted=True)
