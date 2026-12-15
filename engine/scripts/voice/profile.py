"""Universal character profiles and transcript/performance separation."""
from .common import canonical, fail, number, safe_id
from .config import CATALOG, validate_config

DEFAULT_PROFILE = dict(narrative_style='Natural storytelling; expressive realistic emotions, dynamic intonation, natural breathing and pauses; avoid announcer delivery')
DIRECTION_FIELDS = ('accent','gender_presentation','age_impression','personality','emotional_range',
    'narrative_style','emotional_state','emotional_transitions','speaking_pace','pace','emphasis',
    'pauses','pronunciation_notes','comedic_timing','continuity_requirements','style','narrative_context')


def voice_supported(name):
    if name not in CATALOG['voices']:
        fail('VOICE_UNSUPPORTED', 'Select a verified prebuilt voice; no silent substitution', supported_voices=CATALOG['voices'])


def validate_direction(data):
    if not isinstance(data, dict):
        fail('INVALID_CONFIG', 'Voice direction must be an object')
    safe_id(data.get('video_id'))
    if not isinstance(data.get('profiles'), dict) or not data['profiles']:
        fail('INVALID_CONFIG', 'Voice direction needs character profiles')
    if not isinstance(data.get('blocks'), list) or not data['blocks']:
        fail('INVALID_CONFIG', 'Voice direction needs coherent dialogue blocks')
    ids = set()
    for character, profile in data['profiles'].items():
        safe_id(character)
        if not isinstance(profile, dict):
            fail('INVALID_CONFIG', 'Profile must be an object')
        if profile.get('voice_name'):
            voice_supported(profile['voice_name'])
    for block in data['blocks']:
        if not isinstance(block, dict):
            fail('INVALID_CONFIG', 'Block must be an object')
        bid = safe_id(block.get('block_id')); safe_id(block.get('scene_id'))
        if bid in ids:
            fail('INVALID_CONFIG', 'Duplicate block_id')
        ids.add(bid)
        if block.get('character_id') not in data['profiles']:
            fail('INVALID_CONFIG', 'Block character has no profile')
        if not isinstance(block.get('text'), str) or not block['text'].strip():
            fail('INVALID_CONFIG', 'Dialogue text must be non-empty')
        number(block.get('gap_after', .15), 'gap_after', 0, 30)
        for pause in block.get('pauses', []):
            if not isinstance(pause, dict) or not isinstance(pause.get('after'), (str,int)):
                fail('INVALID_CONFIG', 'Pause needs after and seconds')
            number(pause.get('seconds'), 'pause.seconds', 0, 30)
    return data


def request_for(cfg, request):
    validate_config(cfg)
    model = CATALOG['models'][cfg['MODEL_ID']]
    language = request.get('language') or cfg['LANGUAGE']
    if not isinstance(language, str) or language.split('-')[0].lower() not in model['languages']:
        fail('LANGUAGE_UNSUPPORTED', 'Language not in the verified subset for selected model', model_id=cfg['MODEL_ID'])
    name = request.get('voice_name') or cfg['VOICE_NAME']; voice_supported(name)
    direction = request.get('voice_direction') or {}
    if not isinstance(direction, dict):
        fail('INVALID_CONFIG', 'voice_direction must be an object')
    style = ['Speak naturally in '+language+'.']
    for field in DIRECTION_FIELDS:
        if direction.get(field):
            value = direction[field]
            style.append(field.replace('_',' ')+': '+(value if isinstance(value,str) else canonical(value)))
    if request.get('narrative_context'):
        style.append('Narrative context: '+canonical(request['narrative_context']))
    speakers = request.get('speakers') or {}
    turns = request.get('turns')
    if speakers:
        if not isinstance(speakers, dict) or not 1 <= len(speakers) <= model['max_speakers'] or not turns:
            fail('INVALID_CONFIG', 'Multi-speaker blocks require 1-2 mapped speakers and turns')
        for speaker, voice in speakers.items():
            safe_id(speaker); voice_supported(voice)
        speech = {'speakers':[{'speaker':s,'voice':v} for s,v in speakers.items()]}
    else:
        if turns:
            fail('INVALID_CONFIG', 'Turns require explicit speaker mapping')
        turns = [{'text':request.get('text')}]
        speech = [{'voice':name}]
    content = []
    for turn in turns:
        if not isinstance(turn, dict) or not isinstance(turn.get('text'),str) or not turn['text'].strip():
            fail('INVALID_CONFIG', 'Each turn requires spoken text')
        if '<' in turn['text'] or '>' in turn['text']:
            fail('INVALID_CONFIG', 'Use natural spoken text; put performance direction in annotations')
        annotation = {'type':'speech_metadata','style':' '.join(style)}
        if speakers:
            if turn.get('speaker') not in speakers:
                fail('INVALID_CONFIG', 'Turn speaker has no voice mapping')
            annotation['speaker'] = turn['speaker']
        if turn.get('style'):
            if not isinstance(turn['style'],str):
                fail('INVALID_CONFIG', 'Turn style must be natural language')
            annotation['style'] += ' '+turn['style']
        content.append({'type':'text','text':turn['text'],'annotations':[annotation]})
    body = dict(model=cfg['MODEL_ID'], input=[{'type':'user_input','content':content}],
        response_format={'type':'audio','mime_type':'audio/wav'}, generation_config={'speech_config':speech})
    # UTF-8 bytes conservatively bound text tokens without requiring a tokenizer dependency.
    if len(canonical(body).encode()) > model['input_token_limit']:
        fail('INVALID_CONFIG', 'Dialogue/direction exceeds conservative input bound; split at a coherent scene boundary')
    return body
