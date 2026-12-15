"""Rig layers: validation and cache fingerprint, no browser."""
import copy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from engine import scene_generation as scenes

RIG = ROOT.parent / 'assets' / 'animation-library' / 'rio-v2.0' / 'rig'


class RigLayer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.pkg = Path(self.tmp.name)
        shutil.copytree(RIG, self.pkg / 'assets' / 'rio-rig', ignore=shutil.ignore_patterns('run.json'))
        self.scene = {'id': 's01', 'duration': 6, 'motion_intent': 'Rio talks then waves', 'layers': [
            {'id': 'rio', 'kind': 'rig', 'role': 'character', 'rig': 'assets/rio-rig', 'x': 0, 'y': 0, 'width': 800, 'height': 1200,
             'rig_tracks': [{'at': 0, 'animation': 'talk'}, {'at': 2.5, 'animation': 'idle', 'loop': False}]}], 'actions': []}

    def check(self, scene=None):
        return scenes.validate_scene(scene or self.scene, self.pkg)

    def test_rig_alone_is_meaningful_acting_and_lists_its_files(self):
        r = self.check()
        self.assertEqual(r['errors'], [])
        self.assertIn('assets/rio-rig/build/skeleton.model.json', r['assets'])
        self.assertIn('assets/rio-rig/images/head.png', r['assets'])

    def test_bad_tracks_are_refused(self):
        for tracks, text in [([], 'rig_tracks'), ([{'at': 0, 'animation': 'dance'}], 'unknown rig animation'),
                             ([{'at': 1, 'animation': 'talk'}, {'at': 1, 'animation': 'idle'}], 'increasing'),
                             ([{'at': 6, 'animation': 'talk'}], 'increasing'), ([{'at': 0, 'animation': 'talk', 'speed': 0}], 'speed')]:
            s = copy.deepcopy(self.scene); s['layers'][0]['rig_tracks'] = tracks
            self.assertIn(text, ' '.join(self.check(s)['errors']), tracks)

    def test_missing_or_unsafe_rig_folder(self):
        s = copy.deepcopy(self.scene); s['layers'][0]['rig'] = 'assets/nowhere'
        self.assertTrue(self.check(s)['missing'])
        s['layers'][0]['rig'] = '../outside'
        self.assertIn('unsafe', ' '.join(self.check(s)['errors']))

    def test_changing_a_rig_image_changes_the_cache_key(self):
        before = scenes.fingerprint(self.scene, self.pkg)
        (self.pkg / 'assets/rio-rig/images/head.png').write_bytes(b'changed')
        self.assertNotEqual(before, scenes.fingerprint(self.scene, self.pkg))


if __name__ == '__main__':
    unittest.main()
