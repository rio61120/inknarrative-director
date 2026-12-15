import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from engine import asset_library


class Library(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source.png'; self.source.write_bytes(b'original-art')
        self.library = self.root / 'library'
        self.record = {'id': 'city-dusk', 'kind': 'environment', 'style_id': 'comic',
                       'variants': {'place': 'city', 'time': 'dusk'}, 'tags': ['city'],
                       'source_file': str(self.source), 'review': 'REVIEW_REQUIRED'}

    def test_semantic_and_content_dedup_and_variant_search(self):
        first = asset_library.register(self.library, self.record)
        again = asset_library.register(self.library, self.record)
        self.assertEqual(first['asset']['path'], again['asset']['path'])
        alias = asset_library.register(self.library, {**self.record, 'id': 'city-evening'})
        self.assertEqual(alias['asset']['path'], first['asset']['path'])
        self.assertEqual(len(list(self.library.rglob('*.png'))), 1)
        self.assertEqual(len(asset_library.find(self.library, {'kind':'environment', 'style_id':'comic', 'variants':{'time':'day'}})), 0)
        self.assertEqual(len(asset_library.find(self.library, {'kind':'environment', 'style_id':'comic', 'variants':{'time':'dusk'}})), 2)

    def test_conflicting_id_and_corrupt_cached_file_do_not_get_reused(self):
        result = asset_library.register(self.library, self.record)
        with self.assertRaisesRegex(ValueError, 'conflict'):
            asset_library.register(self.library, {**self.record, 'variants': {'time':'day'}})
        (self.library / result['asset']['path']).write_bytes(b'corrupt')
        self.assertEqual(asset_library.find(self.library, {'id':'city-dusk'}), [])
        with self.assertRaisesRegex(ValueError, 'changed'):
            asset_library.register(self.library, self.record)

    def test_rejected_assets_and_unsafe_paths_are_not_reused(self):
        asset_library.register(self.library, {**self.record, 'review':'REJECTED'})
        self.assertEqual(asset_library.find(self.library, {'kind':'environment'}), [])
        with self.assertRaises(ValueError):
            asset_library.register(self.library, {**self.record, 'id':'../bad'})

    def test_review_is_bound_to_the_actual_file_hash(self):
        asset=asset_library.register(self.library,self.record)['asset']
        with self.assertRaisesRegex(ValueError,'changed'):
            asset_library.review(self.library,{'id':asset['id'],'sha256':'wrong','review':'APPROVED','review_evidence':'viewed'})
        reviewed=asset_library.review(self.library,{'id':asset['id'],'sha256':asset['sha256'],'review':'APPROVED','review_evidence':'actual source view'})
        self.assertEqual(reviewed['review'],'APPROVED')


if __name__ == '__main__': unittest.main()
