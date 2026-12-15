"""Project discovery and ZIP-only preparation; never calls Gemini or renders."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from engine import context, timeline


class Context(unittest.TestCase):
    def test_missing_runtime_is_reported_locally(self):
        from unittest.mock import patch
        with patch.object(context.shutil, 'which', return_value=None):
            result = context.runtime_check()
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertTrue({'node', 'ffmpeg', 'ffprobe'}.issubset(result['missing']))

    def test_tts_keeps_configured_root_with_external_output(self):
        from unittest.mock import patch
        from engine import voice_bridge
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'project'
            work = Path(tmp) / 'external-output'
            P = {'project': {'id': 'episode', 'language': 'vi-VN'}, 'audio': {'voice': {'mode': 'tts'}},
                 'characters': {'narrator': {'voice': {'voice_name': 'Puck'}}},
                 'scenes': [{'id': 's1', 'dialogue': [{'id': 'l1', 'speaker': 'narrator', 'text': 'Xin chào', 'direction': 'Warm and curious'}]}]}
            generated = {'blocks': [{'block_id': 'l1', 'audio_path': str(work / 'l1.wav'), 'cache_status': 'hit'}], 'manifest_path': 'manifest.json'}
            with patch.object(voice_bridge, 'load_config', return_value={}) as load, patch.object(voice_bridge, 'generate_direction', return_value=generated) as generate:
                result = voice_bridge.produce(P, Path(tmp), work, root=root)
            load.assert_called_once_with(root=root)
            self.assertEqual(generate.call_args.args[0]['blocks'][0]['style'], 'Warm and curious')
            self.assertEqual(result['requests_made'], 0)

    def test_defaults_do_not_replace_episode_choices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'sheet.png').write_bytes(b'reference')
            (root / 'character.json').write_text('{"id":"hero","version":"2.0"}')
            (root / 'project.json').write_text(json.dumps({
                'language': 'vi-VN', 'active_character': {'id': 'hero', 'version': '2.0', 'metadata': 'character.json', 'canonical_reference': 'sheet.png'},
                'visual_style': {'name': 'Ink'},
                'production': {'defaults': {'output': {'fps': 24}, 'audio': {'voice': {'mode': 'tts'}}}}
            }))
            P = {'project': {'id': 'episode', 'language': 'en'}, 'output': {'fps': 30}, 'style': {'grade': 'warm'}}
            result = context.resolve(root, P)
            self.assertEqual(P['project']['language'], 'en')
            self.assertEqual(P['output']['fps'], 30)
            self.assertEqual(P['style'], {'look': 'Ink', 'grade': 'warm'})
            self.assertEqual(P['audio']['voice']['mode'], 'tts')
            self.assertEqual(result['character']['metadata']['version'], '2.0')
            self.assertEqual(result['character']['canonical_reference'], str((root / 'sheet.png').resolve()))

    def test_single_speaker_policy_applies_to_all_speaker_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profile = {'voice_name': 'Puck', 'model_id': 'gemini-3.8-flash-tts', 'accent': 'Vietnamese'}
            (root / 'project.json').write_text(json.dumps({'production': {'voice': {
                'single_speaker': True, 'profile': profile}}}))
            P = {'project': {'id': 'ep'}, 'characters': {'rio': {}, 'narrator': {}},
                 'scenes': [{'id': 's1', 'dialogue': [{'speaker': 'rio'}, {'speaker': 'narrator'}]}]}
            context.resolve(root, P)
            self.assertEqual(P['characters']['rio']['voice'], profile)
            self.assertEqual(P['characters']['narrator']['voice'], profile)

    def test_single_speaker_conflict_blocks_before_voice_output(self):
        from engine import voice_bridge
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'project.json').write_text(json.dumps({'production': {'voice': {
                'single_speaker': True, 'profile': {'voice_name': 'Puck'}}}}))
            P = {'project': {'id': 'ep', 'language': 'vi-VN'}, 'audio': {'voice': {'mode': 'files'}},
                 'characters': {'rio': {'voice': {'voice_name': 'Kore'}}},
                 'scenes': [{'id': 's1', 'dialogue': [{'id': 'l1', 'speaker': 'rio', 'file': 'missing.wav'}]}]}
            with self.assertRaisesRegex(ValueError, r'characters.rio.voice.voice_name'):
                context.resolve(root, copy.deepcopy(P))
            with self.assertRaisesRegex(ValueError, r'characters.rio.voice.voice_name'):
                voice_bridge.produce(P, root, root / 'work', root=root)
            self.assertFalse((root / 'work' / 'audio').exists())

    def test_invalid_video_bitrate_blocks_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for video in ({'bitrate': 'fast'}, {'bitrate': '15M', 'maxrate': '10M', 'bufsize': '40M'},
                          {'maxrate': '20M'}):
                (root / 'project.json').write_text(json.dumps({'production': {'render': {'final': {'video': video}}}}))
                with self.subTest(video=video), self.assertRaisesRegex(ValueError, 'video'):
                    context.render_profile(root, {'output': {'aspect': '9:16'}})

    def test_video_rate_args_choose_bitrate_or_crf(self):
        script = ROOT / 'scripts/encoding.mjs'
        result = subprocess.run(['node', '--input-type=module', '-e',
            "import {videoRateArgs} from " + json.dumps(script.as_uri()) +
            "; console.log(JSON.stringify([videoRateArgs({crf:18,bitrate:'15M',maxrate:'20M',bufsize:'40M'}),videoRateArgs({crf:23,bitrate:null})]));"],
            capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), [
            ['-b:v', '15M', '-maxrate', '20M', '-bufsize', '40M'], ['-crf', '23']])

    def test_missing_reference_is_a_blocker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'project.json').write_text('{"active_character":{"canonical_reference":"missing.png"}}')
            with self.assertRaisesRegex(ValueError, 'missing.png'):
                context.resolve(root, {})

    def test_zip_only_invocation_checks_renderer_before_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'project.json').write_text('{"production":{"renderer":{"required":"unavailable"}}}')
            p = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/cvp.py'), 'produce', str(ROOT / 'examples/sample-package.zip')], cwd=root, text=True, capture_output=True)
            result = json.loads(p.stdout)
            self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
            self.assertEqual(result['status'], 'BLOCKED_AT_RENDERER')
            work = Path(result['work'])
            self.assertTrue((work / 'production-context.json').is_file())
            self.assertFalse((work / 'audio').exists())

    def test_instruction_paths_cannot_escape_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'instructions'):
                context.inventory(Path(tmp), {'instructions': {'script': '../secret.md'}})

    def test_instruction_inventory_reads_declared_and_conventional_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'brief.md').write_text('Intent')
            (root / 'performance.json').write_text('{"emotion":"curious"}')
            result = context.inventory(root, {'instructions': {'voice': 'performance.json'}})
            self.assertEqual(set(result['instructions']), {'voice', 'brief.md'})

    def test_sync_validation_rejects_unknown_line_before_production(self):
        from engine import package
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'pkg'
            shutil.copytree(ROOT / 'examples/sample-package', root)
            p = root / 'production.json'
            P = json.loads(p.read_text())
            P['scenes'][0]['camera']['sync'] = {'line': 'unknown'}
            p.write_text(json.dumps(P))
            result = package.validate(root)
            self.assertEqual(result['status'], 'INVALID')
            self.assertTrue(any('scene-local dialogue line' in e for e in result['errors']))

    def test_cues_follow_measured_line_end(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            P = {'project': {'language': 'vi'}, 'scenes': [{'id': 's1', 'dialogue': [{'id': 'l1', 'speaker': 'narrator', 'text': 'Hello'}],
                 'camera': {'move': 'snap_zoom', 'sync': {'line': 'l1', 'edge': 'end', 'offset': -0.1}},
                 'sfx': [{'src': 'lib:whoosh', 'sync': {'line': 'l1', 'edge': 'end', 'offset': -0.1}}]}]}
            with patch.object(timeline, 'duration_of', return_value=4.0), patch.object(timeline, 'envelope', return_value=[0.5]):
                tl = timeline.build(P, Path(tmp), {'l1': str(Path(tmp) / 'line.wav')})
            self.assertAlmostEqual(P['scenes'][0]['camera']['t'], 4.15)
            self.assertEqual(P['scenes'][0]['camera']['t'], P['scenes'][0]['sfx'][0]['t'])
            self.assertEqual(tl['speech_timing'], 'measured')
            bad = copy.deepcopy(P)
            bad['scenes'][0]['camera']['sync']['line'] = 'unknown'
            with self.assertRaisesRegex(ValueError, 'unknown'):
                timeline.build(bad, Path(tmp), {})
