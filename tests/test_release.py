import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

SPEC=importlib.util.spec_from_file_location('release',Path(__file__).resolve().parents[1]/'scripts/release.py')
release=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(release)


class Release(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'source';self.root.mkdir()
        for name in release.FILES:(self.root/name).write_text('---\nname: inknarrative-director\ndescription: test\n---' if name=='SKILL.md' else 'public source')

    def test_private_state_dependencies_and_symlinks_are_excluded(self):
        for name in ['engine/node_modules/pkg/index.js','tools/rig-animation/install-check.json','cache/voice/ledger.json','output/final.mp4','handoff/prompt.md','engine/__pycache__/code.pyc']:
            p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('private')
        (self.root/'.env').write_text('GEMINI_API_KEY=privatevalue123456789')
        (self.root/'scripts').mkdir();(self.root/'scripts/outside.py').symlink_to(self.root/'.env')
        out=Path(self.tmp.name)/'release.zip';result=release.build(self.root,out)
        with zipfile.ZipFile(out) as z:
            names=z.namelist();self.assertEqual(sum(n.endswith('/SKILL.md') for n in names),1)
            self.assertFalse(any('node_modules/' in n or 'ledger.json' in n or n.endswith('/.env') or 'outside.py' in n or '__pycache__' in n for n in names))
            self.assertIn('inknarrative-director/.env.example',names)
            report=json.loads(z.read('inknarrative-director/RELEASE.json'));self.assertEqual(report['entrypoint'],'SKILL.md')
        self.assertEqual(result['status'],'PASS');self.assertTrue(out.with_suffix('.zip.sha256').exists())

    def test_actual_private_value_in_allowed_source_blocks_release(self):
        secret='private-key-value-123456789'
        (self.root/'.env').write_text('GEMINI_API_KEY='+secret)
        (self.root/'README.md').write_text('accidental leak: '+secret)
        with self.assertRaisesRegex(ValueError,'Private value'):release.build(self.root,Path(self.tmp.name)/'bad.zip')

    def test_nested_duplicate_skill_is_rejected(self):
        p=self.root/'engine/SKILL.md';p.parent.mkdir();p.write_text('second skill')
        with self.assertRaisesRegex(ValueError,'exactly one'):release.source_files(self.root)


if __name__=='__main__':unittest.main()
