"""convert_hwp.py: 변환 결과를 check_hwpx.py 참조 검사로 거른다.

validate·verify는 통과하지만 없는 borderFill을 가리키는 결과(rhwp가 실제로 만든 적 있음)는 쓰지 않고,
auto면 다음 엔진으로 넘어간다. 원본에 든 {{…}} 자리는 변환 잘못이 아니므로 막지 않는다.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / 'scripts'
HWP = TESTS / 'fixtures' / 'labor_template.hwp'
sys.path.insert(0, str(SCRIPTS))
import convert_hwp  # noqa: E402


def rewrite(src, dst, edit):
    """zip 안 section0.xml만 고쳐 다시 묶는다(mimetype은 맨 앞·무압축 그대로)."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w') as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename == 'Contents/section0.xml':
                data = edit(data.decode('utf-8')).encode('utf-8')
            zout.writestr(info, data, compress_type=info.compress_type)


class ConvertReferenceGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        spec = self.dir / 'spec.json'
        spec.write_text(json.dumps({'blocks': ['변환 검사 시험 {{기관명}}', {'table': {'rows': [['갑', '을']]}}]},
                                   ensure_ascii=False), encoding='utf-8')
        self.good = self.dir / 'good.hwpx'
        done = subprocess.run([sys.executable, str(SCRIPTS / 'make_hwpx_blocks.py'), str(spec), str(self.good)],
                              capture_output=True, encoding='utf-8')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.bad = self.dir / 'bad.hwpx'
        rewrite(self.good, self.bad, lambda x: re.sub(r'borderFillIDRef="\d+"', 'borderFillIDRef="0"', x, count=1))

    def exporter(self, made):
        def export(source, staging):
            out = Path(staging) / 'out.hwpx'
            shutil.copyfile(made, out)
            return out
        return export

    def only(self, **engines):
        """주어진 엔진만 쓸 수 있게 하고 그 엔진은 주어진 파일을 내게 한다."""
        unavailable = {n: (lambda n=n: f'test: no {n}') for n in convert_hwp.ENGINES if n not in engines}
        unavailable.update({n: (lambda: None) for n in engines})
        exporters = {n: self.exporter(f) for n, f in engines.items()}
        return patch.dict(convert_hwp.UNAVAILABLE, unavailable), patch.dict(convert_hwp.EXPORTERS, exporters)

    def test_bad_reference_passes_old_checks_but_not_gate(self):
        for checker in (convert_hwp.VALIDATOR, convert_hwp.STRICT_CHECKER):
            done = subprocess.run([sys.executable, str(checker), str(self.bad)], capture_output=True, encoding='utf-8')
            self.assertEqual(done.returncode, 0, f'{checker.name} already rejects it: {done.stdout}{done.stderr}')
        with self.assertRaises(convert_hwp.ConversionError) as caught:
            convert_hwp._check_references(self.bad)
        self.assertIn('borderFillIDRef=0', str(caught.exception))

    def test_template_slots_from_the_source_do_not_block(self):
        convert_hwp._check_references(self.good)            # {{기관명}}이 남아 있어도 통과

    def test_auto_skips_engine_whose_output_fails_the_gate(self):
        a, b = self.only(**{'python-hwpx': self.bad, 'rhwp': self.good})
        with a, b:
            report = convert_hwp.convert_report(HWP, self.dir / 'auto.hwpx')
        self.assertEqual(report['engine'], 'rhwp')
        reasons = dict(report['skipped'])
        self.assertIn('check_hwpx', reasons['python-hwpx'])
        self.assertIn('borderFillIDRef=0', reasons['python-hwpx'])

    def test_explicit_engine_fails_and_writes_nothing(self):
        out = self.dir / 'explicit.hwpx'
        a, b = self.only(rhwp=self.bad)
        with a, b, self.assertRaises(convert_hwp.ConversionError) as caught:
            convert_hwp.convert_report(HWP, out, engine='rhwp')
        self.assertIn('check_hwpx', str(caught.exception))
        self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
