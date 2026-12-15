import hashlib
import json
from pathlib import Path
import struct
import unittest

LIB = Path(__file__).resolve().parents[2] / 'assets' / 'animation-library'
FACE = {'eyes': {'open', 'closed', 'half'}, 'mouth': {'neutral', 'open_small', 'open_wide', 'round', 'smile'}}


def png_size(path):
    head = path.read_bytes()[:24]
    return struct.unpack('>II', head[16:24])


class RioFaceParts(unittest.TestCase):
    def setUp(self):
        self.character = json.loads((LIB / 'rio-v2.0' / 'character.json').read_text())
        self.assets = {a['path']: a for a in json.loads((LIB / 'library.json').read_text())['assets']}
        self.layers = {layer['id']: layer for layer in self.character['layers']}

    def test_eye_and_mouth_layers_expose_expected_states(self):
        for layer_id, states in FACE.items():
            self.assertEqual(set(self.layers[layer_id]['poses']), states)
            self.assertEqual(self.layers[layer_id]['parent'], 'rio')

    def test_every_face_overlay_is_registered_review_required_and_on_the_pose_canvas(self):
        pose = png_size(LIB / 'rio-v2.0' / 'poses' / 'neutral-draft.png')
        for layer_id in FACE:
            layer = self.layers[layer_id]
            for src in [layer['src'], *layer['poses'].values()]:
                file = LIB / src
                self.assertTrue(file.is_file(), src)
                self.assertEqual(png_size(file), pose, src)
                asset = self.assets[src]
                self.assertEqual(asset['sha256'], hashlib.sha256(file.read_bytes()).hexdigest())
                self.assertEqual(asset['review'], 'REVIEW_REQUIRED')
                self.assertEqual(asset['character_version'], '2.0')

    def test_descriptor_does_not_claim_brow_support(self):
        self.assertTrue(any('eyebrow' in m for m in self.character['missing']))
        self.assertFalse(any('eyebrow' in c for c in self.character['capabilities']))


if __name__ == '__main__':
    unittest.main()
