"""Local prompt/reference export only; no synthesis or rendering."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/create_prompt.py'
spec = importlib.util.spec_from_file_location('create_prompt', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Handoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'rio'
        self.root.mkdir()
        self.files = {
            'docs/prompts/fixed-story-to-zip.md': '# Fixed contract\n<!-- STORY_INPUT -->',
            'UNIVERSAL_ZIP_CREATION_PROMPT.md': 'Rio universal instructions',
            'engine/references/package-spec.md': 'cvp/1',
            'docs/templates/production-zip.md': 'Design contract',
            'assets/rio/rio_character_sheet.png': b'actual-master-bytes',
            'assets/rio/CHARACTER.md': 'Rio identity',
            'assets/rio/references/front.png': b'actual-crop-bytes',
            'assets/rio/character.json': json.dumps({'id': 'rio', 'version': '2.0', 'assets': [
                {'path': 'references/front.png', 'type': 'reference_crop'}]}),
        }
        for name, value in self.files.items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(value if isinstance(value, bytes) else value.encode())
        cfg = {'id': 'rio-verse', 'language': 'vi-VN', 'active_character': {
            'id': 'rio', 'version': '2.0', 'canonical_reference': 'assets/rio/rio_character_sheet.png',
            'metadata': 'assets/rio/character.json', 'guidelines': 'assets/rio/CHARACTER.md'},
            'production': {'design_handoff': {'scene_count': 20, 'clip_duration_seconds': [5, 8]}}}
        (self.root / 'project.json').write_text(json.dumps(cfg))
        (self.root / '.env').write_text('SHOULD_NEVER_BE_EXPORTED=secret')
        self.out = Path(self.tmp.name) / 'handoff'

    def test_story_and_actual_references_are_exported_without_secrets(self):
        story = ' \nNếu con người không cần ngủ nữa thì sao?\nGiữ nguyên câu chuyện.\n\n'
        result = module.create_handoff(self.root, self.out, story)
        self.assertIn(story, Path(result['prompt']).read_text())
        with zipfile.ZipFile(result['handoff_zip']) as z:
            self.assertEqual(z.read('character-pack/rio_character_sheet.png'), b'actual-master-bytes')
            self.assertEqual(z.read('character-pack/references/front.png'), b'actual-crop-bytes')
            self.assertEqual(z.read('prompt.md'), Path(result['prompt']).read_bytes())
            self.assertNotIn('production.json', z.namelist())
            self.assertFalse(any('.env' in name for name in z.namelist()))
        self.assertEqual(result['kind'], 'DESIGN_HANDOFF_NOT_PRODUCTION_PACKAGE')
        self.assertEqual(result['scene_count'], 20)
        self.assertEqual(result['clip_duration_seconds'], [5, 8])
        self.assertFalse((self.root / 'output').exists())

    def test_bundled_settings_and_document_links_are_portable(self):
        cfg_path = self.root / 'project.json'
        cfg = json.loads(cfg_path.read_text())
        cfg['visual_style'] = {'source_of_truth': 'assets/rio/rio_character_sheet.png'}
        cfg_path.write_text(json.dumps(cfg))
        (self.root / 'UNIVERSAL_ZIP_CREATION_PROMPT.md').write_text('[Fixed](docs/prompts/fixed-story-to-zip.md)')
        (self.root / 'docs/templates/production-zip.md').write_text('[Fixed](../prompts/fixed-story-to-zip.md)')
        result = module.create_handoff(self.root, self.out)
        with zipfile.ZipFile(result['handoff_zip']) as z:
            settings = json.loads(z.read('project-settings.json'))
            self.assertIn(settings['visual_style']['source_of_truth'], z.namelist())
            self.assertIn('[Fixed](prompt.md)', z.read('UNIVERSAL_ZIP_CREATION_PROMPT.md').decode())
            self.assertIn('[Fixed](prompt.md)', z.read('production-zip-template.md').decode())
            import hashlib
            for name, info in json.loads(z.read('attachment-list.json')).items():
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), info['sha256'])

    def test_missing_master_blocks_before_writing_output(self):
        (self.root / 'assets/rio/rio_character_sheet.png').unlink()
        with self.assertRaisesRegex(ValueError, 'canonical_reference'):
            module.create_handoff(self.root, self.out)
        self.assertFalse(self.out.exists())

    def test_export_does_not_overwrite_previous_handoff(self):
        self.out.mkdir()
        (self.out / 'keep.txt').write_text('preserve')
        with self.assertRaises(FileExistsError):
            module.create_handoff(self.root, self.out)
        self.assertEqual((self.out / 'keep.txt').read_text(), 'preserve')

    def test_fixed_handoff_can_refresh_only_its_three_export_files(self):
        module.create_handoff(self.root, self.out, 'Câu chuyện cũ')
        result = module.create_handoff(self.root, self.out, 'Câu chuyện mới', replace=True)
        self.assertIn('Câu chuyện mới', Path(result['prompt']).read_text())
        self.assertEqual({p.name for p in self.out.iterdir()},
                         {'prompt.md', 'design-handoff.zip', 'attachment-list.json'})
        (self.out / 'user-note.md').write_text('keep')
        with self.assertRaises(FileExistsError):
            module.create_handoff(self.root, self.out, 'Do not replace', replace=True)
        self.assertEqual((self.out / 'user-note.md').read_text(), 'keep')
        self.assertIn('Câu chuyện mới', Path(result['prompt']).read_text())

    def test_unsafe_reference_path_blocks(self):
        meta = self.root / 'assets/rio/character.json'
        d = json.loads(meta.read_text())
        d['assets'][0]['path'] = '../../outside.png'
        meta.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError, 'reference'):
            module.create_handoff(self.root, self.out)
        self.assertFalse(self.out.exists())

    def test_adaptive_mp4_contract_bundles_only_selected_library_media(self):
        cfg_path=self.root/'project.json';cfg=json.loads(cfg_path.read_text())
        cfg['production'].update(episode={'duration_seconds':[90,120]},scene_generation={'animation_library':'library/library.json'})
        cfg['production']['design_handoff']={'preferred_scene_count':18,'scene_count_policy':'adaptive','clip_duration_seconds':[5,8],'required_scene_assets':['action.mp4']}
        cfg_path.write_text(json.dumps(cfg))
        for name,data in {'library/library.json':json.dumps({'assets':[{'id':'city-day','path':'city.png','kind':'environment'},{'id':'unused','path':'unused.png','kind':'environment'}]}),'library/city.png':'chosen','library/unused.png':'not chosen','engine/references/scene-generation.md':'schema','engine/references/asset-library.md':'lookup','engine/assets/animation-presets.json':'{}'}.items():
            f=self.root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(data)
        result=module.create_handoff(self.root,self.out,asset_ids=['city-day'])
        self.assertEqual(result['scene_count'],18)
        self.assertEqual(result['target_duration_seconds'],[90,120])
        with zipfile.ZipFile(result['handoff_zip']) as z:
            self.assertIn('animation-library/city.png',z.namelist())
            self.assertNotIn('animation-library/unused.png',z.namelist())

    def test_selected_character_includes_real_layer_dependencies_and_rejects_escape(self):
        cfg=json.loads((self.root/'project.json').read_text())
        cfg['production']['scene_generation']={'animation_library':'library/library.json'}
        (self.root/'project.json').write_text(json.dumps(cfg))
        descriptor={'layers':[{'src':'body.png','poses':{'happy':'face.png'}}]}
        for name,data in {'library/library.json':json.dumps({'assets':[{'id':'rio-template','kind':'character','path':'character.json'}]}),'library/character.json':json.dumps(descriptor),'library/body.png':'body','library/face.png':'face','engine/references/scene-generation.md':'schema','engine/references/asset-library.md':'lookup','engine/assets/animation-presets.json':'{}'}.items():
            file=self.root/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_text(data)
        result=module.create_handoff(self.root,self.out,asset_ids=['rio-template'])
        with zipfile.ZipFile(result['handoff_zip']) as z:
            self.assertEqual(z.read('animation-library/body.png'),b'body')
            self.assertEqual(z.read('animation-library/face.png'),b'face')
        descriptor['layers'][0]['src']='../.env'
        (self.root/'library/character.json').write_text(json.dumps(descriptor))
        with self.assertRaisesRegex(ValueError,'unsafe'):
            module.create_handoff(self.root,self.out.with_name('unsafe'),asset_ids=['rio-template'])


if __name__ == '__main__':
    unittest.main()
