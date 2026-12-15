"""Block-level Gemini speech generation, reuse and character continuity."""
import json
from pathlib import Path
import tempfile
from . import cache
from .budget import Ledger, estimate
from .client import Client
from .common import VoiceError, atomic_json, digest, fail, locked, safe_id
from .config import DEFAULTS, select_model, validate_config
from .profile import DEFAULT_PROFILE, request_for, validate_direction
from .validator import decode_audio


def clean_usage(response):
    # Never persist arbitrary provider strings that could contain request data or secrets.
    usage=response.get('usage') or {}
    if not isinstance(usage,dict): return {}
    result={k:v for k,v in usage.items() if isinstance(k,str) and type(v) is int and v>=0 and 'token' in k}
    for source,target in [('input_tokens','total_input_tokens'),('output_tokens','total_output_tokens')]:
        if source in result and target not in result: result[target]=result[source]
    return result


def generate_voice(request,cfg):
    cfg=select_model(cfg,request)
    body=request_for(cfg,request)
    safe_id(request.get('video_id','standalone'))
    key=cache.cache_key(cfg,request,body)
    directory=Path(cfg['CACHE_DIR']); directory.mkdir(parents=True,exist_ok=True)
    target=Path(request['output_path']).resolve()
    with locked(directory/(key+'.lock')):
        saved,corrupt=cache.read(directory,key) if cfg['CACHE_ENABLED'] else (None,False)
        if saved:
            cache.copy_audio(directory/(key+'.wav'),target)
            return {**saved,'audio_path':str(target),'cache_status':'hit',
                    'generation_attempts':0,'request_estimated_usd':0,'quota_status':'UNKNOWN'}
        if cfg.get('OFFLINE', False):
            fail('OFFLINE_MISSING_AUDIO','Offline mode requires a valid compatible local take',
                 cache_key=key, output_path=str(target), network_calls=0)
        validate_config(cfg,live=True)
        cost=estimate(cfg,body)
        ledger=Ledger(directory)
        token=ledger.reserve(cfg,key,request.get('video_id','standalone'),cost)
        client=Client(cfg); response=None
        try:
            response=client.generate(body)
            usage=clean_usage(response)
            with tempfile.TemporaryDirectory(prefix='.gemini-',dir=directory) as tmp:
                pending=Path(tmp)/'audio.wav'
                info=decode_audio(response,pending)
                if info['clipped_samples']:
                    fail('CORRUPT_AUDIO','Generated source clips; review and regenerate affected block only', submitted=True)
                row=dict(status='PASS',provider='gemini',model_id=cfg['MODEL_ID'],
                    voice_name=request.get('voice_name') or cfg['VOICE_NAME'],
                    speaker_mapping=request.get('speakers') or {},language=request.get('language') or cfg['LANGUAGE'],
                    character_id=request.get('character_id'),scene_id=request.get('scene_id'),
                    cache_key=key,cache_audio_path=str(directory/(key+'.wav')),
                    sha256=digest(pending),**info,cache_status='regenerated' if corrupt else 'miss',
                    generation_attempts=client.attempts or 1,estimated_cost_usd=cost['estimated_usd'],
                    request_estimated_usd=cost['estimated_usd'],reservation_usd=cost['reservation_usd'],
                    confirmed_charge_usd=None,usage_metadata=usage,validation_status='PASS',
                    listening_status='NOT_TESTED',alignment=None,quota_status='UNKNOWN',
                    billing_status='USER_CONFIRMED_NOT_INDEPENDENTLY_VERIFIED' if cfg.get('USAGE_MODE')=='FREE_ONLY' else 'UNKNOWN')
                ledger.finish(token,'succeeded',usage,cfg)
                if cfg['CACHE_ENABLED']:
                    cache.copy_audio(pending,directory/(key+'.wav'))
                    atomic_json(directory/(key+'.json'),row)
                cache.copy_audio(pending,target)
            return {**row,'audio_path':str(target)}
        except VoiceError as exc:
            # Accepted malformed audio may still be billed; retain a conservative accounting entry.
            if response is not None:
                ledger.finish(token,'invalid_audio',clean_usage(response),cfg)
            elif exc.code=='GEMINI_TTS_OUTCOME_UNCERTAIN' or exc.details.get('submitted'):
                ledger.finish(token,'uncertain')
            else:
                ledger.finish(token,'released')
            raise
        except (OSError,ValueError,KeyError,TypeError):
            ledger.finish(token,'uncertain')
            fail('OUTCOME_UNCERTAIN','Local save failed after submission; reconcile ledger/cache before retrying')


def profile_request(data,block,cfg,video):
    profile=data['profiles'][block['character_id']]
    language=profile.get('language') or data.get('language') or cfg['LANGUAGE']
    # These preferences apply only to an explicitly suitable natural Vietnamese storyteller.
    suitable=(profile.get('voice_profile')=='natural_storyteller' or
              (block['character_id'] in ('narrator','narration') and cfg['VOICE_PROFILE']=='natural_storyteller'))
    defaults=DEFAULT_PROFILE if suitable and language.startswith('vi') else {}
    direction={**defaults,**profile,**block}
    for field in ('text','display_text','turns','speakers','block_id','scene_id','character_id','voice_name','model_id',
                  'gap_after','pauses'):
        direction.pop(field,None)
    return dict(video_id=data['video_id'],text=block['text'],language=language,
        voice_name=block.get('requested_voice_name') or profile.get('voice_name') or cfg['VOICE_NAME'],
        voice_profile=profile.get('voice_profile',cfg['VOICE_PROFILE']),
        model_id=block.get('model_id') or profile.get('model_id'),voice_direction=direction,
        character_id=block['character_id'],scene_id=block['scene_id'],
        narrative_context=block.get('narrative_context',data.get('narrative_context',{})),
        speakers=block.get('speakers',block.get('speaker_mapping')),
        turns=block.get('turns'),output_path=str(video/'audio/voiceover'/(block['block_id']+'.wav')))


def generate_direction(data,video,cfg,only=None):
    import copy
    import hashlib
    from .common import canonical
    source_hash=hashlib.sha256(canonical(data).encode()).hexdigest()
    data=copy.deepcopy(data)
    for cid, established in cfg.get('PROJECT_PROFILES',{}).items():
        if cid not in data.get('profiles',{}):
            continue
        incoming=data['profiles'][cid]
        if not isinstance(established,dict):
            fail('INVALID_CONFIG','Project voice profiles must be objects')
        for field in ('voice_name','model_id','language','accent','gender_presentation','age_impression'):
            if field in established and field in incoming and established[field]!=incoming[field]:
                fail('CONTINUITY_CONFLICT','Direction conflicts with established project character profile')
        data['profiles'][cid]={**established,**incoming}
    validate_direction(data)
    video=Path(video).resolve()
    if not video.name: fail('INVALID_CONFIG','Video output directory required')
    manifest_path=video/'audio/voice-manifest.json'
    selected=set(only) if only else {b['block_id'] for b in data['blocks']}
    known={b['block_id'] for b in data['blocks']}
    if selected-known: fail('INVALID_CONFIG','Unknown --only block IDs')
    with locked(video/'audio/.voice-manifest.lock'):
        old=json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        if old and old.get('video_id')!=data['video_id']:
            fail('CONTINUITY_CONFLICT','Existing audio manifest belongs to another video')
        previous={b['block_id']:b for b in old.get('blocks',[])}
        requests={b['block_id']:profile_request(data,b,cfg,video) for b in data['blocks']}
        # Validate the entire contract and continuity before generating any audio.
        voices={}
        for block in data['blocks']:
            req=requests[block['block_id']]; chosen=select_model(cfg,req); request_for(chosen,req)
            identity=dict(voice_name=req['voice_name'],model_id=chosen['MODEL_ID'],
                          language=req['language'],speaker_mapping=req.get('speakers') or {})
            cid=block['character_id']
            established=cfg.get('PROJECT_PROFILES',{}).get(cid,{})
            if any(field in established and established[field]!=identity[field]
                   for field in ('voice_name','model_id','language','speaker_mapping')):
                fail('CONTINUITY_CONFLICT','Block casting/model conflicts with established project character')
            if cid in voices and voices[cid]!=identity:
                fail('CONTINUITY_CONFLICT','Character voice changes within direction contract')
            voices[cid]=identity
            if cid in old.get('character_voices',{}) and old['character_voices'][cid]!=identity:
                fail('CONTINUITY_CONFLICT','Established character voice changed; explicitly revise the project continuity contract first')
        result=[]
        saved_blocks={k:v for k,v in previous.items() if k in known}
        manifest=dict(schema_version='2.3',video_id=data['video_id'],provider='gemini',
            character_voices=voices,blocks=list(saved_blocks.values()),validation_status='PARTIAL',
            known_limitations=['Listening, emotion and pronunciation NOT_TESTED','Subtitle phrase timing estimated without external alignment'])
        (video/'timeline-lock.json').unlink(missing_ok=True)
        atomic_json(manifest_path,manifest)
        for block in data['blocks']:
            bid=block['block_id']; req=requests[bid]; chosen=select_model(cfg,req)
            if bid not in selected:
                saved=previous.get(bid)
                expected=cache.cache_key(chosen,req,request_for(chosen,req))
                if not saved or saved.get('cache_key')!=expected:
                    fail('CACHE_CORRUPT','Unselected block changed or is missing; select affected blocks explicitly')
                from .validator import audio_info
                audio_info(saved['audio_path'])
                if digest(saved['audio_path'])!=saved['sha256']:
                    fail('CACHE_CORRUPT','Unselected block is corrupted; select it for targeted repair')
                take=saved
            else:
                saved=previous.get(bid)
                expected=cache.cache_key(chosen,req,request_for(chosen,req))
                take=None
                if saved and saved.get('cache_key')==expected and saved.get('validation_status')=='PASS':
                    from .validator import audio_info
                    try:
                        info=audio_info(saved['audio_path'])
                        if digest(saved['audio_path'])==saved['sha256'] and not info['clipped_samples']:
                            target=Path(req['output_path'])
                            cache.copy_audio(saved['audio_path'],target)
                            take={**saved,'audio_path':str(target),'cache_status':'manifest-hit',
                                  'generation_attempts':0,'request_estimated_usd':0}
                    except (OSError, KeyError, VoiceError):
                        pass
                if take is None:
                    take=generate_voice(req,cfg)
            take.update(block_id=bid,source_block_id=bid,scene_id=block['scene_id'],
                character_id=block['character_id'],text=block['text'],display_text=block.get('display_text',block['text']),
                pauses=block.get('pauses',[]),gap_after=block.get('gap_after',.15))
            result.append(take)
            saved_blocks[bid]=take
            manifest['blocks']=[saved_blocks[b['block_id']] for b in data['blocks'] if b['block_id'] in saved_blocks]
            atomic_json(manifest_path,manifest)
        manifest.update(validation_status='PASS',voice_direction_sha256=None)
        manifest['voice_direction_sha256']=source_hash
        atomic_json(manifest_path,manifest)
        return dict(status='PASS',manifest_path=str(manifest_path),blocks=result)
