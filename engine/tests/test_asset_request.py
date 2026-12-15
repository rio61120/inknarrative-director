import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('create_asset_request', ROOT / 'scripts/create_asset_request.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class AssetRequest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / 'req'
        self.text = (ROOT / 'docs/prompts/requests/pyramid-walk.md').read_text(encoding='utf-8')

    def test_exports_prompt_and_real_references_without_media(self):
        result = module.create_request(ROOT, self.out, self.text)
        self.assertFalse(result['media_generated'])
        prompt = (self.out / 'prompt.md').read_text(encoding='utf-8')
        self.assertIn('walk_08_up_left.png', prompt); self.assertNotIn('REQUEST_INPUT', prompt)
        inventory = json.loads((self.out / 'attachment-list.json').read_text())
        with zipfile.ZipFile(self.out / 'asset-request.zip') as z:
            self.assertEqual(set(z.namelist()), set(inventory) | {'attachment-list.json'})
            self.assertIn('references/turnaround/right_profile.png', z.namelist())

    def test_existing_folder_is_preserved_and_empty_request_refused(self):
        module.create_request(ROOT, self.out, self.text)
        with self.assertRaises(FileExistsError): module.create_request(ROOT, self.out, self.text)
        with self.assertRaises(ValueError): module.create_request(ROOT, Path(self.tmp.name) / 'other', '  ')


if __name__ == '__main__':
    unittest.main()
