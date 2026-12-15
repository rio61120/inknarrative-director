"""Video layer validation, cached extraction and audio tests; FFmpeg only, no browser."""
import array
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from engine import audio, clips, package, timeline  # noqa: E402
import cvp  # noqa: E402


class Clips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='test-clips-'))
        try:
            cls.ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=160x96:rate=24:duration=1',
                       '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=1',
                       '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', str(cls.tmp / 'opaque.mp4'))
            cls.ffmpeg('-f', 'lavfi', '-i', 'color=red@0.5:size=160x96:rate=24:duration=1,format=yuva420p',
                       '-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-auto-alt-ref', '0', str(cls.tmp / 'alpha.webm'))
        except Exception:
            shutil.rmtree(cls.tmp)
            raise

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    @staticmethod
    def ffmpeg(*args):
        return subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], capture_output=True, check=True).stdout

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix='work-', dir=self.tmp))
        self.P = {'spec': 'cvp/1', 'project': {'id': 'clips', 'title': 'Clips', 'language': 'en'},
                  'output': {'aspect': '16:9', 'fps': 24, 'resolution': [480, 270]},
                  'audio': {'voice': {'mode': 'none'}},
                  'scenes': [{'id': 's1', 'duration': 2, 'layers': [{'src': 'opaque.mp4', 'depth': 0}]}]}
        self.layer = self.P['scenes'][0]['layers'][0]

    def tearDown(self):
        shutil.rmtree(self.work)

    def validate(self):
        (self.tmp / 'production.json').write_text(json.dumps(self.P))
        return package.validate(self.tmp)

    def prepare(self, fps=24, size=(480, 270)):
        return clips.prepare(self.P, self.tmp, self.work, fps, size)

    def test_opaque_plate_and_alpha_foreground_valid(self):
        self.P['scenes'][0]['layers'].append({'src': 'alpha.webm', 'depth': 2})
        self.layer['audio_gain_db'] = -12
        r = self.validate()
        self.assertEqual(r['status'], 'VALID', r['errors'])
        self.assertTrue(any('smaller than output' in w for w in r['warnings']))

    def test_opaque_foreground_requires_alpha(self):
        self.layer['depth'] = 1
        self.assertTrue(any('needs alpha' in e for e in self.validate()['errors']))

    def test_invalid_layer_fields(self):
        cases = [('speed', 0.1), ('speed', 5), ('speed', True), ('speed', None),
                 ('clip_start', -1), ('clip_start', 'bad'), ('loop', 1), ('audio_gain_db', 7)]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.layer.clear(); self.layer.update(src='opaque.mp4', depth=0)
                self.layer[key] = value
                r = self.validate()
                self.assertEqual(r['status'], 'INVALID', r)
                self.assertTrue(any(key in e for e in r['errors']), r['errors'])

    def test_audio_requires_audio_stream_and_normal_speed(self):
        self.layer.update(src='alpha.webm', audio_gain_db=-12)
        self.assertTrue(any('clip with audio' in e for e in self.validate()['errors']))
        self.layer.update(src='opaque.mp4', speed=2)
        self.assertTrue(any('speed == 1' in e for e in self.validate()['errors']))

    def test_unreadable_missing_stream_and_long_clip(self):
        info = package.video_info(self.tmp / 'opaque.mp4')
        for metadata, needle in [(None, 'unreadable video'), ({**info, 'duration': 61}, 'longer than 60')]:
            with self.subTest(needle=needle), patch.object(package, 'video_info', return_value=metadata):
                self.assertTrue(any(needle in e for e in self.validate()['errors']))
        with patch.object(package, 'probe', return_value={'streams': [{'codec_type': 'audio'}]}):
            self.assertIsNone(package.video_info(self.tmp / 'opaque.mp4'))

    def test_full_scene_clip_is_not_reported_as_flat_illustration(self):
        self.assertFalse(any('single flat plate' in w for w in self.validate()['warnings']))

    def test_clip_warnings_and_playback_duration(self):
        self.layer.update(loop=False, clip_start=0.5, speed=0.5, blur=0.4, depth_map='ignored.png')
        warnings = self.validate()['warnings']
        self.assertTrue(any('hold the last frame' in w for w in warnings))
        self.assertTrue(any('ignored on clip layers' in w for w in warnings))
        self.layer.update(loop=True)
        self.assertFalse(any('hold the last frame' in w for w in self.validate()['warnings']))

    def test_whole_clip_extracted_at_output_fps_without_upscaling(self):
        self.layer.update(clip_start=0.7, speed=2, loop=False)
        result = self.prepare()
        meta = result['opaque.mp4']
        self.assertAlmostEqual(meta['frames'], meta['duration'] * 24, delta=1)
        self.assertEqual((meta['width'], meta['height'], meta['ext'], meta['alpha']), (160, 96, 'jpg', False))
        dest = self.work / meta['dir']
        self.assertTrue((dest / 'f00000.jpg').is_file())
        self.assertTrue((dest / f'f{meta["frames"] - 1:05d}.jpg').is_file())
        self.assertEqual(json.loads((self.work / 'clips.json').read_text()), result)

    def test_real_webm_alpha_survives_png_extraction(self):
        self.layer.update(src='alpha.webm', depth=1)
        meta = self.prepare()['alpha.webm']
        self.assertTrue(meta['alpha'])
        self.assertFalse(meta['has_audio'])
        self.assertEqual(meta['ext'], 'png')
        frame = self.work / meta['dir'] / 'f00000.png'
        raw = self.ffmpeg('-i', str(frame), '-vf', 'alphaextract', '-f', 'rawvideo', '-pix_fmt', 'gray', '-')
        self.assertTrue(raw)
        self.assertGreater(min(raw), 100)
        self.assertLess(max(raw), 150)

    def test_cache_reuse_and_fps_invalidation(self):
        first = self.prepare()
        meta = first['opaque.mp4']
        frame = self.work / meta['dir'] / 'f00000.jpg'
        stamp = frame.stat().st_mtime_ns
        info = package.video_info(self.tmp / 'opaque.mp4')
        with patch.object(clips, 'video_info', return_value=info), patch.object(clips.subprocess, 'run', side_effect=AssertionError('cache re-extracted')):
            self.assertEqual(self.prepare(), first)
        self.assertEqual(frame.stat().st_mtime_ns, stamp)
        second = self.prepare(fps=30)['opaque.mp4']
        self.assertNotEqual(second['dir'], meta['dir'])
        self.assertEqual(second['frames'], 30)

    def test_downscale_and_empty_manifest(self):
        meta = self.prepare(size=(64, 64))['opaque.mp4']
        self.assertLessEqual(max(meta['width'], meta['height']), int(1.35 * 64))
        self.P['scenes'][0]['layers'] = []
        self.assertEqual(self.prepare(), {})
        self.assertEqual(json.loads((self.work / 'clips.json').read_text()), {})

    def test_mix_places_looped_clip_audio_at_scene_start(self):
        self.layer.update(clip_start=0.25, audio_gain_db=-6, loop=True)
        self.P['scenes'] = [{'id': 'intro', 'background': '#000000', 'duration': 0.5},
                            {**self.P['scenes'][0], 'duration': 1.5},
                            {'id': 'end', 'background': '#000000', 'duration': 0.5,
                             'transition': {'type': 'fade', 'duration': 0.2}}]
        tl = timeline.build(self.P, self.work, {})
        with patch.object(audio, 'run', wraps=audio.run) as run:
            result = audio.mix(self.P, self.tmp, self.work, tl)
        source = result['sources'][0]
        self.assertEqual(source['kind'], 'clip_audio')
        self.assertEqual((source['at'], source['clip_start'], source['to']), (0.5, 0.25, 2.2))
        self.assertEqual(result['ducking'], 'none')
        command = run.call_args.args[0]
        chain = command[command.index('-filter_complex') + 1]
        self.assertIn('atrim=start=0.25:duration=1.700', chain)
        self.assertIn('volume=-6dB,adelay=500:all=1', chain)
        raw = self.ffmpeg('-i', str(self.work / 'audio' / 'mix.wav'), '-ac', '1', '-ar', '8000', '-f', 's16le', '-')
        samples = array.array('h', raw)
        self.assertLess(max(abs(x) for x in samples[:3200]), 5)
        self.assertGreater(max(abs(x) for x in samples[14400:15200]), 100)  # after one full clip loop
        self.assertLess(max(abs(x) for x in samples[18400:]), 5)  # after scene tail

    def test_mix_nonloop_and_ineligible_clip_audio(self):
        self.layer.update(clip_start=0.25, audio_gain_db=-6, loop=False)
        tl = timeline.build(self.P, self.work, {})
        result = audio.mix(self.P, self.tmp, self.work, tl)
        self.assertEqual(result['sources'][0]['to'], 0.75)
        self.layer['speed'] = 2
        self.assertEqual(audio.mix(self.P, self.tmp, self.work, tl)['sources'], [])
        self.layer.update(src='alpha.webm', speed=1)
        self.assertEqual(audio.mix(self.P, self.tmp, self.work, tl)['sources'], [])

    def test_render_and_stills_prepare_before_node(self):
        tl = timeline.build(self.P, self.work, {})
        (self.work / 'state.json').write_text(json.dumps({'package': str(self.tmp)}))
        (self.tmp / 'production.json').write_text(json.dumps(self.P))
        def node(args):
            meta = json.loads((self.work / 'clips.json').read_text())
            self.assertEqual(meta['opaque.mp4']['fps'], tl['fps'])
            return {'status': 'test'}
        for cmd in ('render', 'stills'):
            with self.subTest(cmd=cmd), patch.object(sys, 'argv', ['cvp.py', cmd, str(self.work)]), patch.object(cvp, 'node', side_effect=node), patch.object(cvp, 'out', side_effect=lambda obj: obj):
                (self.work / 'clips.json').unlink(missing_ok=True)
                self.assertEqual(cvp.main()['clips']['clips'], 1)


if __name__ == '__main__':
    unittest.main()
