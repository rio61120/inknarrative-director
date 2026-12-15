import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import cvp


class DurationGate(unittest.TestCase):
    def test_outside_measured_target_blocks_before_audio_and_final_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp);(work/'state.json').write_text(json.dumps({'project_root':tmp}))
            P={'output':{'target_duration':[90,120]}}
            ready={'status':'PREPARED','validation':{'status':'VALID','errors':[],'warnings':[]},'context':{}}
            tl={'duration':130,'scenes':[],'speech_timing':'measured','notes':[]}
            with patch.object(cvp,'prepare',return_value=(work,work,P,ready)),patch.object(cvp,'make_voice',return_value={'status':'PASS','files':{}}),patch.object(cvp,'stage_timeline',return_value=tl),patch.object(cvp,'stage_audio') as mix,patch.object(cvp,'node') as render,contextlib.redirect_stdout(io.StringIO()) as output:
                code=cvp.cmd_produce(SimpleNamespace(voice='auto'))
            self.assertEqual(code,3)
            self.assertEqual(json.loads(output.getvalue())['status'],'BLOCKED_AT_TIMING')
            mix.assert_not_called();render.assert_not_called()


if __name__=='__main__':unittest.main()
