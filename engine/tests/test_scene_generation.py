"""Resumable scene generation, no network or real browser in unit tests."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from engine import scene_generation as scenes


class SceneGeneration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'plate.svg').write_text('<svg width="1080" height="1920"></svg>')
        (self.root / 'prop.svg').write_text('<svg width="100" height="100"></svg>')
        self.scene = {'id': 's01', 'duration': 5, 'layers': [
            {'id': 'bg', 'src': 'plate.svg', 'role': 'background', 'x': 0, 'y': 0, 'width': 1080, 'height': 1920},
            {'id': 'alarm', 'src': 'prop.svg', 'role': 'object', 'x': 200, 'y': 300, 'width': 100, 'height': 100}],
            'actions': [{'target': 'alarm', 'preset': 'ring', 'at': .2, 'duration': 1}],
            'motion_intent': 'Alarm visibly vibrates before Rio reacts'}

    def test_flat_camera_only_does_not_satisfy_acting(self):
        s = {**self.scene, 'actions': [{'target': 'bg', 'at': 0, 'duration': 3, 'to': {'x': 10}}]}
        self.assertIn('meaningful', ' '.join(scenes.validate_scene(s, self.root)['errors']))

    def test_validate_presets_paths_and_missing_assets(self):
        self.assertFalse(scenes.validate_scene(self.scene, self.root)['errors'])
        self.scene['layers'][1]['src'] = 'missing.png'
        self.assertEqual(scenes.validate_scene(self.scene, self.root)['missing'], ['missing.png'])
        self.scene['layers'][1]['src'] = '../outside.png'
        self.assertIn('unsafe', ' '.join(scenes.validate_scene(self.scene, self.root)['errors']))

    def test_action_end_and_unknown_target_block(self):
        self.scene['actions'] = [{'target': 'unknown', 'at': 4, 'duration': 2, 'to': {'x': 30}}]
        errors = ' '.join(scenes.validate_scene(self.scene, self.root)['errors'])
        self.assertIn('target', errors); self.assertIn('duration', errors)

    def test_mp4_only_scene_is_valid_and_missing_source_png_is_not_a_cache_miss(self):
        clip = self.root/'existing.mp4'; clip.write_bytes(b'clip')
        definition = {'id':'s01','clip':'existing.mp4','duration':5,'motion_intent':'Reuse inspected alarm interaction'}
        self.assertFalse(scenes.validate_scene(definition,self.root)['errors'])
        def render(scene,pkg,work):
            folder=work/'package/assets/scenes/s01';folder.mkdir(parents=True,exist_ok=True)
            (folder/'action.mp4').write_bytes(b'rendered')
            return {'status':'PASS'}
        P={'project':{'id':'test'},'scenes':[{'id':'s01'}]}
        with patch.object(scenes,'render_scene',side_effect=render) as run:
            first=scenes.generate(P,self.root,self.root/'work',{'s01':definition})
            self.assertEqual(first['scenes']['s01']['state'],'REVIEW_REQUIRED')
            scenes.generate(P,self.root,self.root/'work',{'s01':definition})
            self.assertEqual(run.call_count,1)

    def test_reusable_motion_binds_targets_and_scales_timing(self):
        (self.root/'motion.json').write_text(json.dumps({'spec':'cvp-motion/1','requires':['hand'],
            'actions':[{'target':'hand','at':.2,'duration':.5,'to':{'rotation':10}}]}))
        s={**self.scene,'actions':[], 'action_sets':[{'src':'motion.json','targets':{'hand':'alarm'},'at':1,'time_scale':2}]}
        self.assertFalse(scenes.validate_scene(s,self.root)['errors'])
        action=scenes.expand_actions(s,self.root)[0]
        self.assertEqual((action['target'],action['at'],action['duration']),('alarm',1.4,1.0))
        s['action_sets'][0]['targets']={}
        self.assertIn('binding', ' '.join(scenes.validate_scene(s,self.root)['errors']))

    def test_optional_png_is_required_only_when_explicitly_requested(self):
        s={**self.scene,'export_source':True}
        def render(scene,pkg,work):
            folder=work/'package/assets/scenes/s01';folder.mkdir(parents=True,exist_ok=True)
            (folder/'action.mp4').write_bytes(b'clip');return {'status':'PASS'}
        with patch.object(scenes,'render_scene',side_effect=render):
            report=scenes.generate({'project':{'id':'test'},'scenes':[{'id':'s01'}]},self.root,self.root/'work',{'s01':s},retries=0)
        self.assertEqual(report['scenes']['s01']['state'],'FAILED')

    def test_packaging_keeps_final_quote_overlays_and_caption_choice(self):
        work=self.root/'work';dest=work/'package';dest.mkdir(parents=True)
        for name in ('brief.md','script.md','storyboard.md','animation-direction.md','voice-direction.md','audio-cues.md','asset-register.csv','shot-list.csv'):
            (dest/name).write_text('real document')
        (work/'scene-inputs').mkdir();(work/'scene-inputs/s01.json').write_text(json.dumps(self.scene))
        (work/'checkpoint.json').write_text('{}')
        P={'output':{'captions':'both'},'scenes':[{'id':'s01','text':[{'style':'quote','value':'Who owns your time?','t':1,'dur':2}]}]}
        with patch('engine.package.validate',return_value={'status':'VALID'}):scenes.package_episode(P,work)
        final=json.loads((dest/'production.json').read_text())
        self.assertEqual(final['output']['captions'],'both')
        self.assertEqual(final['scenes'][0]['text'],P['scenes'][0]['text'])

    def test_continue_missing_and_cache_success_with_review_gate(self):
        P = {'spec': 'cvp/1', 'project': {'id': 'test', 'title': 'Test', 'language': 'vi-VN'},
             'scenes': [{'id': 's01'}, {'id': 's02'}]}
        out = self.root / 'work'
        def render(scene, pkg, work):
            path = work / 'package/assets/scenes' / scene['id']; path.mkdir(parents=True, exist_ok=True)
            (path / 'source.png').write_bytes(b'png')
            (path / 'action.mp4').write_bytes(b'mp4')
            return {'status': 'PASS', 'renderer': 'hyperframes'}
        with patch.object(scenes, 'render_scene', side_effect=render) as run:
            r = scenes.generate(P, self.root, out, {'s01': self.scene}, retries=1)
            self.assertEqual(r['scenes']['s01']['state'], 'REVIEW_REQUIRED')
            self.assertEqual(r['scenes']['s02']['state'], 'FAILED')
            self.assertFalse((out / 'production.zip').exists())
            scenes.generate(P, self.root, out, {'s01': self.scene}, retries=1)
            self.assertEqual(run.call_count, 1)
            P['scenes'][0].update(text=[{'style':'quote','value':'A final overlay'}],sfx=[{'src':'lib:tick'}])
            scenes.generate(P, self.root, out, {'s01': self.scene}, retries=1)
            self.assertEqual(run.call_count, 1, 'final overlays/sound must not recapture scene artwork')
            self.scene['actions'][0]['duration'] = 1.2
            scenes.generate(P, self.root, out, {'s01': self.scene}, retries=1)
            self.assertEqual(run.call_count, 2)

    def test_retry_is_bounded_and_other_scenes_continue(self):
        P = {'project': {'id': 'test'}, 'scenes': [{'id': 's01'}, {'id': 's02'}]}
        s2 = {**self.scene, 'id': 's02'}
        with patch.object(scenes, 'render_scene', side_effect=RuntimeError('actual render failure')) as run:
            r = scenes.generate(P, self.root, self.root/'work', {'s01': self.scene,'s02':s2}, retries=1, batch_size=1)
        self.assertEqual(run.call_count,4)
        self.assertEqual(r['scenes']['s02']['error'],'actual render failure')
        self.assertTrue((self.root/'work/checkpoint.json').is_file())


if __name__ == '__main__': unittest.main()
