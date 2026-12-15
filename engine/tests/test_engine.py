"""Engine regression tests (local only, no network). Full render: CVP_E2E=1 python3 -B -m unittest tests.test_engine"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from engine import package, timeline, audio  # noqa: E402

SAMPLE = ROOT / 'examples' / 'sample-package'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='cvp-test-'))
        self.pkg = self.tmp / 'pkg'
        shutil.copytree(SAMPLE, self.pkg)
        self.P = json.loads((self.pkg / 'production.json').read_text())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, mutate):
        P = copy.deepcopy(self.P); mutate(P)
        (self.pkg / 'production.json').write_text(json.dumps(P))
        return package.validate(self.pkg)


class Validation(Base):
    def test_sample_is_valid(self):
        r = package.validate(self.pkg)
        self.assertEqual(r['status'], 'VALID', r['errors'])
        self.assertEqual(r['summary']['scenes'], 3)

    def test_sample_zip_is_valid(self):
        r = package.validate(package.open_package(ROOT / 'examples' / 'sample-package.zip'))
        self.assertEqual(r['status'], 'VALID', r['errors'])

    def test_errors_are_specific(self):
        cases = {
            'pose "dance" not defined': lambda P: P['scenes'][0]['actors'][0].__setitem__('pose', 'dance'),
            'camera.move': lambda P: P['scenes'][1]['camera'].__setitem__('move', 'zoomzoom'),
            'file not found': lambda P: P['scenes'][2]['sfx'].append({'src': 'audio/sfx/none.wav', 't': 1, 'license': 'CC0'}),
            'license required': lambda P: P['scenes'][2]['sfx'].append({'src': 'audio/voice/l1.wav', 't': 1}),
            'transparent background': lambda P: P['scenes'][0]['layers'][1].__setitem__('src', 'assets/scenes/s1/plate.png'),
            'no brackets': lambda P: P['scenes'][0]['dialogue'][0].__setitem__('text', 'Hi [laughs]'),
            'unknown speaker': lambda P: P['scenes'][0]['dialogue'][0].__setitem__('speaker', 'ghost'),
            'unknown built-in': lambda P: P['scenes'][0]['sfx'].append({'src': 'lib:nope', 't': 0}),
            'duplicate scene id': lambda P: P['scenes'][1].__setitem__('id', 's1'),
            'must be "cvp/1"': lambda P: P.__setitem__('spec', 'cvp/0'),
            'unsafe or invalid path': lambda P: P['scenes'][0]['layers'][0].__setitem__('src', '../etc/passwd.png'),
        }
        for needle, mut in cases.items():
            with self.subTest(needle):
                r = self.check(mut)
                self.assertEqual(r['status'], 'INVALID')
                self.assertTrue(any(needle in e for e in r['errors']), r['errors'])

    def test_warnings_do_not_block(self):
        r = self.check(lambda P: P['scenes'][0].__setitem__('colour', 'red'))
        self.assertEqual(r['status'], 'VALID')
        self.assertTrue(any('unknown field "colour"' in w for w in r['warnings']))

    def test_zip_traversal_rejected(self):
        z = self.tmp / 'evil.zip'
        with zipfile.ZipFile(z, 'w') as f:
            f.writestr('production.json', '{}')
            f.writestr('../escape.txt', 'x')
        with self.assertRaises(package.PackageError) as cm:
            package.open_package(z)
        self.assertEqual(cm.exception.code, 'ZIP_UNSAFE_PATH')

    def test_zip_scripts_rejected(self):
        z = self.tmp / 'evil.zip'
        with zipfile.ZipFile(z, 'w') as f:
            f.writestr('production.json', '{}')
            f.writestr('assets/run.sh', 'echo')
        with self.assertRaises(package.PackageError):
            package.open_package(z)


class TimelineAndAudio(Base):
    def test_timeline_measured_and_captions(self):
        work = self.tmp / 'work'; work.mkdir()
        files = {d['id']: str(self.pkg / d['file']) for s in self.P['scenes'] for d in s['dialogue']}
        tl = timeline.build(self.P, work, files)
        self.assertEqual(tl['speech_timing'], 'measured')
        s = tl['scenes']
        self.assertAlmostEqual(s[1]['start'], s[0]['dur'], places=3)
        self.assertEqual(s[0]['tail'], 0.35)                      # whip into s2
        self.assertEqual(s[1]['in']['type'], 'whip_right')
        for sc in s:
            for ln in sc['lines']:
                self.assertGreaterEqual(sc['dur'], ln['start'] + ln['dur'])
                self.assertTrue(ln['env'])
                for c in ln['cues']:
                    self.assertGreaterEqual(c['t1'] - c['t0'], 0.75 - 1e-6)
        self.assertIn('-->', (work / 'captions.srt').read_text())
        self.assertNotIn('*', (work / 'captions.srt').read_text())

    def test_fixed_duration_extended_for_speech(self):
        work = self.tmp / 'work'; work.mkdir()
        self.P['scenes'][0]['duration'] = 1.0
        files = {d['id']: str(self.pkg / d['file']) for s in self.P['scenes'] for d in s['dialogue']}
        tl = timeline.build(self.P, work, files)
        self.assertGreater(tl['scenes'][0]['dur'], 1.0)
        self.assertTrue(tl['notes'])

    def test_mix_and_master_hit_target(self):
        work = self.tmp / 'work'; (work / 'audio').mkdir(parents=True)
        files = {d['id']: str(self.pkg / d['file']) for s in self.P['scenes'] for d in s['dialogue']}
        # place voice files inside work as the voice stage would
        vo = work / 'audio' / 'voiceover'; vo.mkdir()
        for k, f in files.items():
            shutil.copy(f, vo / f'{k}.wav'); files[k] = str(vo / f'{k}.wav')
        tl = timeline.build(self.P, work, files)
        m = audio.mix(self.P, self.pkg, work, tl)
        self.assertEqual(m['ducking'], 'sidechain')
        dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(work / 'audio' / 'mix.wav')], capture_output=True, text=True).stdout)
        self.assertAlmostEqual(dur, tl['duration'], delta=0.05)
        r = audio.master(work)
        self.assertEqual(r['status'], 'PASS', r)
        self.assertLessEqual(abs(r['integrated_lufs'] + 14), 1.0)


@unittest.skipUnless(os.environ.get('CVP_E2E'), 'set CVP_E2E=1 for the full render test (~1 min)')
class EndToEnd(Base):
    def test_produce_sample(self):
        out = self.tmp / 'out'
        source = self.tmp / 'episode.zip'
        shutil.copyfile(ROOT / 'examples' / 'sample-package.zip', source)
        p = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts' / 'cvp.py'), 'produce', str(source), '--out', str(out)], cwd=self.tmp, capture_output=True, text=True)
        r = json.loads(p.stdout)
        self.assertEqual(r['status'], 'RENDERED', p.stdout[-2000:])
        self.assertTrue(all(r['steps']['qa']['checks'].values()))
        p2 = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts' / 'cvp.py'), 'render', str(out)], capture_output=True, text=True)
        self.assertEqual(sorted(json.loads(p2.stdout)['reused']), ['s1', 's2', 's3'])


if __name__ == '__main__':
    unittest.main()
