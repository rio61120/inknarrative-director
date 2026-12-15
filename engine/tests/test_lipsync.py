"""Voice-driven mouth schedule and rig_lipsync expansion; needs ffmpeg like the rest of the audio tests."""
import array
import copy
import math
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from engine import lipsync, scene_generation as scenes

RIG = ROOT.parent / 'assets' / 'animation-library' / 'rio-v2.0' / 'rig'


def write_wav(path, parts, rate=16000):
    samples = array.array('h')
    for seconds, level in parts:
        n = int(seconds * rate)
        samples.extend(int(level * math.sin(2 * math.pi * 200 * i / rate)) for i in range(n))
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(samples.tobytes())


class Lipsync(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_silence_closes_and_loud_vowel_opens_with_a_cadence(self):
        frames = lipsync.classify(array.array('h', [0] * 8000 + [int(12000 * math.sin(2 * math.pi * 200 * i / 16000)) for i in range(16000)] + [0] * 8000), 30)
        self.assertEqual(set(frames[:12]), {'closed'}); self.assertEqual(set(frames[-12:]), {'closed'})
        voiced = frames[16:44]
        self.assertIn('wide', voiced); self.assertIn('small', voiced)          # open, then eases through small
        self.assertNotIn('wide' * 8, ''.join(voiced))

    def test_schedule_starts_at_offset_and_ends_closed(self):
        wav = self.root / 'v.wav'; write_wav(wav, [(0.5, 0), (1.0, 12000), (0.5, 0)])
        s = lipsync.schedule(wav, 2.0, 30)
        self.assertEqual(s[0], {'at': 2.0, 'state': 'closed'})
        self.assertEqual(s[-1]['state'], 'closed'); self.assertGreaterEqual(s[-1]['at'], 3.4)
        self.assertTrue(all(a['at'] < b['at'] for a, b in zip(s, s[1:])))

    def test_merge_orders_files_and_drops_repeats(self):
        a = [{'at': 0, 'state': 'wide'}, {'at': 1, 'state': 'closed'}]
        b = [{'at': 0.5, 'state': 'closed'}, {'at': 2, 'state': 'wide'}, {'at': 3, 'state': 'closed'}]
        merged = lipsync.merge([b, a])
        self.assertEqual([r['at'] for r in merged], [0, 0.5, 2, 3])


class RigLipsyncScene(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.pkg = Path(self.tmp.name)
        shutil.copytree(RIG, self.pkg / 'assets' / 'rio-rig', ignore=shutil.ignore_patterns('run.json'))
        (self.pkg / 'audio').mkdir(); write_wav(self.pkg / 'audio' / 'l1.wav', [(0.3, 0), (0.8, 12000), (0.3, 0)])
        self.scene = {'id': 's01', 'duration': 6, 'motion_intent': 'Rio talks', 'actions': [], 'layers': [
            {'id': 'rio', 'kind': 'rig', 'role': 'character', 'rig': 'assets/rio-rig', 'x': 0, 'y': 0, 'width': 800, 'height': 1200,
             'rig_tracks': [{'at': 0, 'animation': 'talk'}], 'rig_lipsync': [{'audio': 'audio/l1.wav', 'at': 1.0}]}]}

    def test_valid_scene_lists_audio_as_a_cache_input(self):
        r = scenes.validate_scene(self.scene, self.pkg)
        self.assertEqual(r['errors'], []); self.assertIn('audio/l1.wav', r['assets'])

    def test_expansion_computes_rig_mouth_on_the_scene_clock(self):
        layer = scenes.expand_lipsync(self.scene, self.pkg)['layers'][0]
        self.assertNotIn('rig_lipsync', layer)
        self.assertEqual(layer['rig_mouth'][0]['at'], 1.0)
        self.assertIn('wide', {m['state'] for m in layer['rig_mouth']})
        self.assertEqual(scenes.validate_scene({**self.scene, 'layers': [layer]}, self.pkg)['errors'], [])

    def test_bad_input_is_refused(self):
        s = copy.deepcopy(self.scene); s['layers'][0]['rig_lipsync'] = [{'audio': 'audio/none.wav', 'at': 0}]
        self.assertTrue(scenes.validate_scene(s, self.pkg)['missing'])
        s = copy.deepcopy(self.scene); s['layers'][0].pop('rig_lipsync'); s['layers'][0]['rig_mouth'] = [{'at': 0, 'state': 'grin'}]
        self.assertIn('rig_mouth state', ' '.join(scenes.validate_scene(s, self.pkg)['errors']))

    def test_changing_the_voice_changes_the_cache_key(self):
        before = scenes.fingerprint(self.scene, self.pkg)
        write_wav(self.pkg / 'audio' / 'l1.wav', [(0.3, 0), (0.5, 12000), (0.3, 0)])
        self.assertNotEqual(before, scenes.fingerprint(self.scene, self.pkg))


if __name__ == '__main__':
    unittest.main()
