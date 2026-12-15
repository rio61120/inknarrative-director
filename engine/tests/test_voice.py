"""Non-billable behavior tests; API transport is always mocked."""
import base64
import hashlib
import copy
import importlib.util
import io
import json
import math
import os
import subprocess
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
AVAILABLE = importlib.util.find_spec('voice') is not None
if AVAILABLE:
    from voice.common import VoiceError, digest, canonical
    from voice.config import load_config, validate_config
    from voice.profile import validate_direction, request_for
    from voice.client import Client
    from voice.validator import decode_audio, probe_audio
    from voice.engine import generate_voice, generate_direction
    from voice.budget import Ledger, estimate


def wav_bytes(seconds=.3):
    b = io.BytesIO()
    with wave.open(b, 'wb') as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
        f.writeframes(b''.join(struct.pack('<h', int(1000*math.sin(i*.08))) for i in range(round(seconds*24000))))
    return b.getvalue()


def response(data=None, mime='audio/wav'):
    return {'status':'completed','steps':[{'type':'model_output','content':[{'type':'audio',
        'mime_type':mime,'data':base64.b64encode(wav_bytes() if data is None else data).decode()}]}],
        'usage':{'total_input_tokens':20,'total_output_tokens':8}}


class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(AVAILABLE, 'Gemini-only voice package must exist')
        network_guard=patch('voice.client.urlopen',side_effect=AssertionError('Unmocked network forbidden in tests'))
        network_guard.start(); self.addCleanup(network_guard.stop)
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.env = {'GEMINI_API_KEY':'mock-key-never-live','GEMINI_TTS_ENABLED':'true'}
        self.cfg = load_config(environ=self.env, root=self.work)
        self.evidence = self.work/'quota.json'
        self.evidence.write_text(json.dumps({'verified_at':time.time(),'source':'AI Studio project dashboard',
            'api_key_sha256':hashlib.sha256(self.env['GEMINI_API_KEY'].encode()).hexdigest(),'project_id':'mock-project','model_id':self.cfg['MODEL_ID'],'tier':'free',
            'billing_enabled':False,'remaining_requests':100}))
        self.cfg.update(USAGE_MODE='FREE_ONLY', FREE_PROJECT_CONFIRMED=True, PROJECT_ID='',
            FREE_PROJECT_FINGERPRINT=hashlib.sha256(canonical({'api_key':self.env['GEMINI_API_KEY'],'project_id':''}).encode()).hexdigest())
        self.req = {'text':'Xin chào bạn!','language':'vi-VN','voice_name':'Zubenelgenubi',
            'voice_direction':{'style':'Warm storytelling'},'character_id':'narrator','scene_id':'s1',
            'video_id':'v1','output_path':str(self.work/'take.wav')}
        self.direction = {'schema_version':'2.3','video_id':'v1','language':'vi-VN',
            'profiles':{'narrator':{'voice_name':'Zubenelgenubi','personality':'warm'}},
            'blocks':[{'block_id':'b1','scene_id':'s1','character_id':'narrator','text':'Xin chào bạn!'}]}

    def error(self, code, fn, *args, **kwargs):
        with self.assertRaises(VoiceError) as e: fn(*args, **kwargs)
        self.assertEqual(e.exception.code,'GEMINI_TTS_'+code)

    def test_missing_api_key(self):
        self.cfg['API_KEY']=''; self.error('NOT_CONFIGURED',validate_config,self.cfg,live=True)
    def test_disabled(self):
        self.cfg['ENABLED']=False; self.error('DISABLED',validate_config,self.cfg,live=True)
    def test_valid_config_and_vietnamese(self):
        self.assertEqual(validate_config(self.cfg,live=True)['MODEL_ID'],'gemini-3.8-flash-tts')
    def test_unsupported_model(self):
        self.cfg['MODEL_ID']='gemini-text-only'; self.error('MODEL_UNSUPPORTED',validate_config,self.cfg)
    def test_unsupported_voice(self):
        self.req['voice_name']='invented'; self.error('VOICE_UNSUPPORTED',request_for,self.cfg,self.req)
    def test_unsupported_language(self):
        self.req['language']='xx-XX'; self.error('LANGUAGE_UNSUPPORTED',request_for,self.cfg,self.req)
    def test_lite_language_restriction(self):
        self.cfg['MODEL_ID']='gemini-3.8-flash-lite-tts'; self.req['language']='th-TH'
        self.error('LANGUAGE_UNSUPPORTED',request_for,self.cfg,self.req)
    def test_single_separates_direction_from_text(self):
        body=request_for(self.cfg,self.req)
        text=body['input'][0]['content'][0]
        self.assertEqual(text['text'],self.req['text'])
        self.assertIn('Warm',text['annotations'][0]['style'])
        self.assertEqual(body['generation_config']['speech_config'],[{'voice':'Zubenelgenubi'}])
    def test_multi_speaker(self):
        self.req['speakers']={'A':'Puck','B':'Kore'}
        self.req['turns']=[{'speaker':'A','text':'Xin chào'},{'speaker':'B','text':'Chào bạn'}]
        body=request_for(self.cfg,self.req)
        self.assertEqual(len(body['generation_config']['speech_config']['speakers']),2)
        self.assertEqual(body['input'][0]['content'][1]['annotations'][0]['speaker'],'B')
    def test_multi_rejects_unmapped_speaker(self):
        self.req.update(speakers={'A':'Puck'},turns=[{'speaker':'B','text':'Hi'}])
        self.error('INVALID_CONFIG',request_for,self.cfg,self.req)
    def test_wav_response_and_duration(self):
        path=self.work/'a.wav'; decode_audio(response(),path)
        self.assertAlmostEqual(probe_audio(path),.3,places=3)
    def test_pcm_decoding(self):
        path=self.work/'a.wav'; decode_audio(response(b'\xe8\x03\x18\xfc'*12000,'audio/l16;rate=24000'),path)
        self.assertEqual(probe_audio(path),1)
    def test_corrupt_and_missing_audio(self):
        self.error('CORRUPT_AUDIO',decode_audio,response(b'broken'),self.work/'bad.wav')
        self.error('MISSING_AUDIO',decode_audio,{'steps':[]},self.work/'missing.wav')
    def test_generation_cache_and_changed_direction(self):
        with patch.object(Client,'generate',return_value=response()) as api:
            a=generate_voice(self.req,self.cfg); b=generate_voice(self.req,self.cfg)
            self.assertEqual(api.call_count,1); self.assertEqual(b['cache_status'],'hit')
            self.req['voice_direction']['style']='sad'
            c=generate_voice(self.req,self.cfg)
            self.assertEqual(api.call_count,2); self.assertNotEqual(a['cache_key'],c['cache_key'])
            self.assertIsNone(a['confirmed_charge_usd'])
            self.assertNotIn(self.env['GEMINI_API_KEY'],json.dumps(a))
    def test_cache_corruption_regenerates_only_entry(self):
        with patch.object(Client,'generate',return_value=response()) as api:
            a=generate_voice(self.req,self.cfg)
            Path(a['cache_audio_path']).write_bytes(b'broken')
            b=generate_voice(self.req,self.cfg)
            self.assertEqual(api.call_count,2); self.assertEqual(b['cache_status'],'regenerated')
    def test_concurrent_same_request_deduplicated(self):
        with patch.object(Client,'generate',return_value=response()) as api:
            with ThreadPoolExecutor(2) as pool:
                rows=list(pool.map(lambda _:generate_voice(self.req,self.cfg),range(2)))
            self.assertEqual(api.call_count,1)
            self.assertEqual(sorted(r['cache_status'] for r in rows),['hit','miss'])
    def test_free_zero_caps_without_quota_evidence(self):
        self.cfg.update(MAX_USD_PER_VIDEO=0,MAX_USD_PER_MONTH=0)
        self.evidence.unlink()
        with patch.object(Client,'generate',return_value=response()):
            self.assertEqual(generate_voice(self.req,self.cfg)['quota_status'],'UNKNOWN')

    def test_unconfirmed_project(self):
        self.cfg['FREE_PROJECT_CONFIRMED']=False
        self.error('FREE_PROJECT_UNCONFIRMED',generate_voice,self.req,self.cfg)

    def test_changed_key_or_project(self):
        for field in ('API_KEY','PROJECT_ID'):
            self.error('FREE_PROJECT_UNCONFIRMED',generate_voice,self.req,{**self.cfg,field:'changed'})

    def test_free_mode_rejects_paid_authorization(self):
        self.error('PAID_DISABLED',generate_voice,self.req,{**self.cfg,'ALLOW_PAID_USAGE':True})

    def test_expired_catalog_free_only(self):
        from voice.config import CATALOG
        with patch.dict(CATALOG,pricing_valid_until='2000-01-01'):
            self.assertEqual(estimate(self.cfg,request_for(self.cfg,self.req))['reservation_usd'],0)
            self.error('PRICING_UNVERIFIED',estimate,{**self.cfg,'USAGE_MODE':'PAID'},request_for(self.cfg,self.req))

    def test_timeout_keeps_reservation_and_no_resubmit(self):
        with patch.object(Client,'generate',side_effect=VoiceError('OUTCOME_UNCERTAIN','Timeout')) as api:
            self.error('OUTCOME_UNCERTAIN',generate_voice,self.req,self.cfg)
            self.error('OUTCOME_UNCERTAIN',generate_voice,self.req,self.cfg)
            self.assertEqual(api.call_count,1)
    def test_http_auth_no_retry(self):
        from urllib.error import HTTPError
        with patch('voice.client.urlopen',side_effect=HTTPError('https://mock',403,'denied',{},None)) as api:
            self.error('PERMISSION_DENIED',Client(self.cfg).generate,request_for(self.cfg,self.req))
            self.assertEqual(api.call_count,1)
    def test_http_rate_limit_bounded_retry(self):
        from urllib.error import HTTPError
        with patch('voice.client.urlopen',side_effect=[HTTPError('https://mock',429,'quota',{},io.BytesIO(b'{"error":{"message":"Requests per minute exceeded","details":[{"quotaId":"RequestsPerMinute"}]}}')) for _ in range(3)]) as api, patch('time.sleep'):
            self.error('RATE_LIMITED',Client(self.cfg).generate,request_for(self.cfg,self.req))
            self.assertEqual(api.call_count,3)
    def test_network_uncertain_not_retried(self):
        from urllib.error import URLError
        with patch('voice.client.urlopen',side_effect=URLError('connection lost')) as api:
            self.error('OUTCOME_UNCERTAIN',Client(self.cfg).generate,request_for(self.cfg,self.req))
            self.assertEqual(api.call_count,1)
    def test_paid_reservation_ceiling_and_monthly_budget(self):
        evidence=json.loads(self.evidence.read_text()); evidence.update(tier='paid',billing_enabled=True)
        self.evidence.write_text(json.dumps(evidence))
        self.cfg.update(USAGE_MODE='PAID',ALLOW_PAID_USAGE=True,MAX_USD_PER_VIDEO=.2,MAX_USD_PER_MONTH=.2)
        with patch.object(Client,'generate',return_value={k:v for k,v in response().items() if k!='usage'}):
            first=generate_voice(self.req,self.cfg)
            self.assertGreater(first['reservation_usd'],.14)
            self.req.update(video_id='v2',text='Another block')
            self.error('BUDGET_EXCEEDED',generate_voice,self.req,self.cfg)

    def test_http_daily_quota_no_retry(self):
        from urllib.error import HTTPError
        error={'error':{'message':'Quota exceeded','details':[{'quotaId':'RequestsPerDay','quotaValue':'0'}]}}
        with patch('voice.client.urlopen',side_effect=HTTPError('https://mock',429,'quota',{},io.BytesIO(json.dumps(error).encode()))) as api:
            self.error('QUOTA_EXHAUSTED',Client(self.cfg).generate,request_for(self.cfg,self.req))
            self.assertEqual(api.call_count,1)

    def test_http_unknown_quota_no_retry(self):
        from urllib.error import HTTPError
        with patch('voice.client.urlopen',side_effect=HTTPError('https://mock',429,'quota',{},io.BytesIO(b'{}'))) as api:
            self.error('QUOTA_UNKNOWN',Client(self.cfg).generate,request_for(self.cfg,self.req))
            self.assertEqual(api.call_count,1)

    def test_confirmation_survives_reload_but_invalidates_identity_change(self):
        env={**self.env,'GEMINI_TTS_FREE_PROJECT_CONFIRMED':'true',
             'GEMINI_TTS_FREE_PROJECT_FINGERPRINT':self.cfg['FREE_PROJECT_FINGERPRINT']}
        cfg=load_config(root=self.work,environ=env)
        self.assertTrue(validate_config(cfg,live=True)['FREE_PROJECT_CONFIRMED'])
        for change in ({'GEMINI_API_KEY':'new-key'},{'GEMINI_TTS_PROJECT_ID':'other-project'}):
            cfg=load_config(root=self.work,environ={**env,**change})
            self.assertFalse(cfg['FREE_PROJECT_CONFIRMED'])
            self.error('FREE_PROJECT_UNCONFIRMED',validate_config,cfg,live=True)

    def test_runtime_errors_include_redacted_actual_error(self):
        from urllib.error import HTTPError
        error={'error':{'message':'API key not valid '+self.env['GEMINI_API_KEY'],'status':'INVALID_ARGUMENT'}}
        with patch('voice.client.urlopen',side_effect=HTTPError('https://mock',400,'bad',{},io.BytesIO(json.dumps(error).encode()))) as api:
            with self.assertRaises(VoiceError) as caught: Client(self.cfg).generate(request_for(self.cfg,self.req))
            result=caught.exception.result()
            self.assertEqual(result['code'],'GEMINI_TTS_AUTH_FAILED')
            self.assertEqual(result['http_status'],400)
            self.assertNotIn(self.env['GEMINI_API_KEY'],json.dumps(result))
            self.assertEqual(api.call_count,1)

    def test_http_free_tier_minute_is_transient_but_zero_limit_is_exhausted(self):
        from urllib.error import HTTPError
        for quota,code,attempts in (({'quotaId':'FreeTierRequestsPerMinute'},'RATE_LIMITED',3),
                ({'quotaId':'FreeTierRequestsPerMinute','quotaValue':'0'},'QUOTA_EXHAUSTED',1)):
            payload=json.dumps({'error':{'details':[quota]}}).encode()
            with patch('voice.client.urlopen',side_effect=[HTTPError('https://mock',429,'quota',{},io.BytesIO(payload)) for _ in range(3)]) as api, patch('time.sleep'):
                self.error(code,Client(self.cfg).generate,request_for(self.cfg,self.req))
                self.assertEqual(api.call_count,attempts)

    def test_paid_mode_cannot_bypass_disabled_usage(self):
        self.error('PAID_DISABLED',generate_voice,self.req,{**self.cfg,'USAGE_MODE':'PAID'})

    def test_permanent_and_service_errors_do_not_retry(self):
        from urllib.error import HTTPError
        for status,detail,code in ((401,'bad credentials','AUTH_FAILED'),(404,'model missing','MODEL_UNAVAILABLE'),
                (400,'unsupported voice','VOICE_UNSUPPORTED'),(503,'temporarily unavailable','OUTCOME_UNCERTAIN')):
            payload=json.dumps({'error':{'message':detail}}).encode()
            with patch('voice.client.urlopen',side_effect=HTTPError('https://mock',status,'error',{},io.BytesIO(payload))) as api:
                self.error(code,Client(self.cfg).generate,request_for(self.cfg,self.req))
                self.assertEqual(api.call_count,1)

    def test_tls_verification_failure_is_not_submitted_or_retried(self):
        from urllib.error import URLError
        from ssl import SSLCertVerificationError
        with patch('voice.client.urlopen',side_effect=URLError(SSLCertVerificationError('unable to get local issuer certificate'))) as api:
            self.error('TLS_FAILED',Client(self.cfg).generate,request_for(self.cfg,self.req))
            self.assertEqual(api.call_count,1)

    def test_content_aware_and_explicit_pin(self):
        from voice.config import select_model
        self.cfg['MODEL_POLICY']='CONTENT_AWARE'
        req={**self.req,'narrative_context':{'delivery':'simple_informational'}}
        self.assertEqual(select_model(self.cfg,req)['MODEL_ID'],'gemini-3.8-flash-lite-tts')
        req['model_id']='gemini-3.8-flash-tts'
        self.assertEqual(select_model(self.cfg,req)['MODEL_ID'],'gemini-3.8-flash-tts')

    def test_persistent_cache_across_config_reload(self):
        with patch.object(Client,'generate',return_value=response()) as api:
            generate_voice(self.req,self.cfg)
            cfg=load_config(environ=self.env,root=self.work)
            row=generate_voice(self.req,cfg)
            self.assertEqual(row['cache_status'],'hit'); self.assertEqual(api.call_count,1)

    def test_project_profile_prevents_silent_recasting(self):
        self.cfg['PROJECT_PROFILES']={'narrator':{'voice_name':'Kore','model_id':self.cfg['MODEL_ID']}}
        self.error('CONTINUITY_CONFLICT',generate_direction,self.direction,self.work/'video',self.cfg)

    def test_failed_repair_preserves_unaffected_manifest_blocks(self):
        self.direction['blocks'].append(dict(block_id='b2',scene_id='s2',character_id='narrator',text='Tiếp theo.'))
        video=self.work/'video'
        with patch.object(Client,'generate',return_value=response()): generate_direction(self.direction,video,self.cfg)
        self.direction['blocks'][0]['text']='Đổi câu đầu.'
        self.direction['blocks'][1]['text']='Đổi câu sau.'
        with patch.object(Client,'generate',side_effect=[response(),VoiceError('RATE_LIMITED','mock rejection')]):
            self.error('RATE_LIMITED',generate_direction,self.direction,video,self.cfg)
        saved=json.loads((video/'audio/voice-manifest.json').read_text())
        self.assertEqual(len(saved['blocks']),2)
        self.assertEqual(saved['validation_status'],'PARTIAL')
        with patch.object(Client,'generate',return_value=response()):
            fixed=generate_direction(self.direction,video,self.cfg,only=['b2'])
            self.assertEqual(len(fixed['blocks']),2)

    def test_postproduction_gap_edit_reuses_speech(self):
        video=self.work/'video'
        with patch.object(Client,'generate',return_value=response()) as api:
            generate_direction(self.direction,video,self.cfg)
            self.direction['blocks'][0]['gap_after']=1
            generate_direction(self.direction,video,self.cfg)
            self.assertEqual(api.call_count,1)

    def test_non_narrator_not_assigned_male_by_default(self):
        from voice.engine import profile_request
        self.direction['profiles']['narrator']['gender_presentation']='female'
        req=profile_request(self.direction,self.direction['blocks'][0],self.cfg,self.work)
        body=request_for(self.cfg,req)
        self.assertNotIn('young adult male',body['input'][0]['content'][0]['annotations'][0]['style'])

    def test_concurrent_budget_reservations(self):
        evidence=json.loads(self.evidence.read_text()); evidence.update(tier='paid',billing_enabled=True)
        self.evidence.write_text(json.dumps(evidence)); self.cfg.update(USAGE_MODE='PAID',ALLOW_PAID_USAGE=True,MAX_USD_PER_VIDEO=.2,MAX_USD_PER_MONTH=.2)
        costs=estimate(self.cfg,request_for(self.cfg,self.req))
        def reserve(key):
            try: return Ledger(self.cfg['CACHE_DIR']).reserve(self.cfg,key,'v1',costs)
            except VoiceError as exc: return exc.code
        with ThreadPoolExecutor(2) as pool: result=list(pool.map(reserve,['key1','key2']))
        self.assertEqual(result.count('GEMINI_TTS_BUDGET_EXCEEDED'),1)

    def test_uncertain_reconciliation_requires_dated_evidence(self):
        ledger=Ledger(self.cfg['CACHE_DIR']); cost=estimate(self.cfg,request_for(self.cfg,self.req))
        token=ledger.reserve(self.cfg,'key1','v1',cost); ledger.finish(token,'uncertain')
        evidence=self.work/'reconcile.json'
        evidence.write_text(json.dumps(dict(reservation_id=token,outcome='rejected',verified_at=time.time(),source='Provider project usage investigation')))
        ledger.reconcile(token,evidence)
        self.assertEqual(ledger.load()['entries'][token]['state'],'released')

    def test_processes_cannot_overspend_shared_monthly_cap(self):
        evidence=json.loads(self.evidence.read_text()); evidence.update(tier='paid',billing_enabled=True)
        self.evidence.write_text(json.dumps(evidence)); self.cfg.update(USAGE_MODE='PAID',ALLOW_PAID_USAGE=True,MAX_USD_PER_VIDEO=.2,MAX_USD_PER_MONTH=.2)
        costs=estimate(self.cfg,request_for(self.cfg,self.req))
        code="""import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from voice.budget import Ledger
from voice.common import VoiceError
cfg=json.loads(sys.argv[2]); costs=json.loads(sys.argv[3])
try:
 Ledger(cfg['CACHE_DIR']).reserve(cfg,sys.argv[4],sys.argv[4],costs)
 print('RESERVED')
except VoiceError as exc: print(exc.code)
"""
        cfg=json.dumps({**self.cfg,'CACHE_DIR':str(self.cfg['CACHE_DIR'])})
        jobs=[subprocess.Popen([sys.executable,'-B','-c',code,str(ROOT/'scripts'),cfg,json.dumps(costs),key],stdout=subprocess.PIPE,text=True) for key in ('p1','p2')]
        outcomes=[job.communicate(timeout=15)[0].strip() for job in jobs]
        self.assertEqual(sorted(outcomes),['GEMINI_TTS_BUDGET_EXCEEDED','RESERVED'])

    def test_block_override_cannot_bypass_project_voice(self):
        self.cfg['PROJECT_PROFILES']={'narrator':{'voice_name':'Zubenelgenubi','model_id':self.cfg['MODEL_ID']}}
        self.direction['blocks'][0]['requested_voice_name']='Kore'
        self.error('CONTINUITY_CONFLICT',generate_direction,self.direction,self.work/'video',self.cfg)

    def test_direction_validation(self):
        self.assertEqual(validate_direction(self.direction)['video_id'],'v1')
        self.direction['blocks'][0]['block_id']='../../unsafe'
        self.error('INVALID_CONFIG',validate_direction,self.direction)
    def test_character_continuity(self):
        video=self.work/'video'
        with patch.object(Client,'generate',return_value=response()):
            generate_direction(self.direction,video,self.cfg)
            self.direction['profiles']['narrator']['voice_name']='Kore'
            self.error('CONTINUITY_CONFLICT',generate_direction,self.direction,video,self.cfg)

if __name__=='__main__': unittest.main()
