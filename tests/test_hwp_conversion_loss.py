"""python-hwpx 변환 보고서: 옮기지 못한 내용을 convert_hwp.py·hwp2hwpx.py가 알린다."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'tests/fixtures/labor_template.hwp'
# 진짜 python-hwpx로 바꾸되 변환 보고서만 바꿔 끼운다
STUB = '''
import types
from hwpx.document import HwpxDocument
HwpxDocument.conversion_report = types.SimpleNamespace(**{report!r})
'''


def has_hwpx():
    from importlib.metadata import PackageNotFoundError, version      # 도식 엔진에도 hwpx 모듈이 있어 import로 보지 않는다
    try:
        return bool(version('python-hwpx'))
    except PackageNotFoundError:
        return False


@unittest.skipUnless(has_hwpx(), 'python-hwpx not installed')
class ConversionLoss(unittest.TestCase):
    def convert(self, script, report, *options):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PYTHONIOENCODING='utf-8')
            if report is not None:
                (Path(tmp) / 'sitecustomize.py').write_text(
                    'import sys\nif sys.argv[:1] == ["-c"]:\n'
                    + ''.join('    ' + line + '\n' for line in STUB.format(report=report).strip().splitlines()),
                    encoding='utf-8')
                env['PYTHONPATH'] = tmp
            args = [str(SOURCE), '-o', str(Path(tmp) / 'out.hwpx')] if script == 'convert_hwp.py' \
                else [str(SOURCE), str(Path(tmp) / 'out.hwpx')]
            run = subprocess.run([sys.executable, str(ROOT / 'scripts' / script), *args, *options],
                                 capture_output=True, encoding='utf-8', env=env, timeout=120)
            self.assertEqual(run.returncode, 0, run.stderr)
            return run.stdout

    def test_loss_is_reported(self):
        report = {'unconverted': {'master-page': 1}, 'dropped': {'range-tag-0': 49, 'memo-replies': 2}, 'damaged': {'new-kind': 1}}
        self.assertIn('옮기지 못한 내용: 바탕쪽 1, 메모 답글 2, new-kind 1\n', self.convert('hwp2hwpx.py', report))
        options = ('--engine', 'python-hwpx')
        self.assertIn('옮기지 못한 내용: 바탕쪽 1, 메모 답글 2, new-kind 1', self.convert('convert_hwp.py', report, *options))
        self.assertEqual(json.loads(self.convert('convert_hwp.py', report, *options, '--json'))['lost'], '바탕쪽 1, 메모 답글 2, new-kind 1')

    def test_no_loss_is_silent(self):
        self.assertNotIn('옮기지 못한', self.convert('hwp2hwpx.py', None))
        self.assertEqual(json.loads(self.convert('convert_hwp.py', None, '--engine', 'python-hwpx', '--json'))['lost'], '')
        unseen = {'unconverted': {}, 'dropped': {'range-tag-0': 49, 'table-name': 1}, 'damaged': {}}
        self.assertNotIn('옮기지 못한', self.convert('hwp2hwpx.py', unseen))


if __name__ == '__main__':
    unittest.main()
