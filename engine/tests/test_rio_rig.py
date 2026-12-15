import json
from pathlib import Path
import unittest

RIG = Path(__file__).resolve().parents[2] / 'assets' / 'animation-library' / 'rio-v2.0' / 'rig'
BONES = {'root', 'hip', 'torso', 'head', 'arm_l_upper', 'arm_l_fore', 'arm_l_hand', 'arm_r_upper', 'arm_r_fore', 'arm_r_hand'}


class RioRig(unittest.TestCase):
    def setUp(self):
        self.rig = json.loads((RIG / 'rio.rig.json').read_text())
        self.motion = json.loads((RIG / 'rio.motion.json').read_text())

    def test_specs_pair_and_reference_real_images(self):
        self.assertEqual(self.rig['name'], self.motion['archetype'])
        self.assertEqual({b['name'] for b in self.rig['bones']}, BONES)
        for slot in self.rig['skins']['default'].values():
            for attachment in slot.values():
                self.assertTrue((RIG / 'images' / attachment['image']).is_file(), attachment['image'])

    def test_slots_use_known_bones_and_every_part_is_drawn(self):
        slots = {s['name'] for s in self.rig['slots']}
        self.assertTrue(all(s['bone'] in BONES for s in self.rig['slots']))
        self.assertEqual(slots, set(self.rig['skins']['default']))

    def test_motion_targets_exist_and_loop_closes(self):
        base = {'idle', 'talk'}
        variants = {f'{b}__{m}' for b in base for m in ('closed', 'small', 'wide', 'round', 'smile')}
        self.assertEqual(set(self.motion['animations']), base | variants)
        for v in variants:   # a lip-sync variant is its body animation with the mouth held, so durations must agree
            self.assertEqual(self.motion['animations'][v]['duration'], self.motion['animations'][v.split('__')[0]]['duration'])
        slots = {s['name'] for s in self.rig['slots']}
        for name, animation in self.motion['animations'].items():
            for track in animation['tracks']:
                self.assertTrue(track.get('bone') in BONES or track.get('slot') in slots, (name, track))
                self.assertLessEqual(track['keys'][-1]['t'], animation['duration'])
            if animation['loop']:
                for track in animation['tracks']:
                    if track['property'] != 'attachment':
                        self.assertEqual(track['keys'][0]['v'], track['keys'][-1]['v'], (name, track['bone']))

    def test_build_artifacts_match_the_specs(self):
        model = json.loads((RIG / 'build' / 'skeleton.model.json').read_text())
        self.assertEqual({b['name'] for b in model['skeleton']['bones']} if 'skeleton' in model else {b['name'] for b in model['bones']}, BONES)
        self.assertTrue((RIG / 'build' / 'skeleton.json').is_file())

    def test_descriptor_declares_limits_and_scene_adapter(self):
        c = json.loads((RIG.parent / 'character.json').read_text())
        self.assertEqual(c['rig']['status'], 'REVIEW_REQUIRED')
        self.assertIn("scene_adapter", c["rig"])
        self.assertFalse(any("adapter" in m for m in c["missing"]))


if __name__ == '__main__':
    unittest.main()
