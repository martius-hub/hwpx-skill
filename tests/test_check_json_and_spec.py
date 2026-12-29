"""check_hwpx --json, qa_hwpx 의 JSON 직결, make_hwpx_blocks 명세 키 검사."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=120,
                          env=dict(os.environ, PYTHONUTF8='1'))


class CheckJson(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def make(self, spec, name='doc.hwpx'):
        src, out = self.dir / 'spec.json', self.dir / name
        src.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
        r = run('make_hwpx_blocks.py', src, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def test_json_report_matches_text(self):
        doc = self.make({'blocks': ['신청인 ○○', {'table': {'rows': [['성명', '○○']]}}]})
        text = run('check_hwpx.py', doc)
        self.assertEqual(text.returncode, 0, text.stdout)
        self.assertIn('확인 통과', text.stdout)
        r = run('check_hwpx.py', doc, '--json')
        self.assertEqual(r.returncode, 0, r.stdout)
        report = json.loads(r.stdout)
        self.assertTrue(report['ok'])
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['placeholders'], ['신청인 ○○', '○○'])
        self.assertGreater(report['paragraphs'], 0)

    def test_json_reports_errors_with_exit_1(self):
        bad = self.dir / 'bad.hwpx'
        bad.write_text('zip 아님', encoding='utf-8')
        r = run('check_hwpx.py', '--json', bad)
        self.assertEqual(r.returncode, 1)
        report = json.loads(r.stdout)
        self.assertFalse(report['ok'])
        self.assertTrue(report['errors'])

    def test_json_reports_template_slots(self):
        doc = self.make({'blocks': ['제목 {{제목}}']})
        report = json.loads(run('check_hwpx.py', doc, '--json').stdout)
        self.assertFalse(report['ok'])
        self.assertIn('{{제목}}', report['errors'][0])

    def test_unknown_option_rejected(self):
        doc = self.make({'blocks': ['가']})
        r = run('check_hwpx.py', doc, '--jsno')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('--jsno', r.stderr)

    def test_qa_reads_check_json(self):
        doc = self.make({'blocks': ['제목 {{제목}}', '담당 ○○']})
        r = run('qa_hwpx.py', doc)
        self.assertEqual(r.returncode, 1)
        report = json.loads(r.stdout)
        self.assertFalse(report['ok'])
        self.assertEqual([h['text'] for h in report['holes']], ['담당 ○○'])
        self.assertTrue(any('{{제목}}' in e for e in report['errors']))
        check = next(e for e in report['required'] if e['name'] == 'check')
        self.assertIn('report', check)


class SpecKeys(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def build(self, spec):
        src, out = self.dir / 'spec.json', self.dir / 'out.hwpx'
        src.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
        return run('make_hwpx_blocks.py', src, out), out

    def test_typos_are_rejected_with_suggestion(self):
        r, out = self.build({'fnot': '바탕', 'margins_mm': {'lft': 10},
                             'blocks': [{'txet': '제목', 'alignn': 'center'},
                                        {'table': {'rowz': [['a']]}},
                                        {'table': {'rows': [[{'text': 'a', 'colspn': 2}]]}}]})
        self.assertEqual(r.returncode, 2)
        self.assertFalse(out.exists())
        for expect in ('"fnot" (혹시 "font"?)', '"lft" (혹시 "left"?)', '"txet" (혹시 "text"?)',
                       '"alignn" (혹시 "align"?)', '"rowz" (혹시 "rows"?)', '"colspn" (혹시 "colspan"?)',
                       '표 rows 가 비었습니다'):
            self.assertIn(expect, r.stderr)
        self.assertNotIn('Traceback', r.stderr)

    def test_valid_spec_and_memo_keys_pass(self):
        r, out = self.build({'_memo': '검토용', 'title': '제목', '요지': '요지', 'page_number': True,
                             'blocks': ['본문', {'text': [{'text': '굵게', 'bold': True}], 'level': 1},
                                        {'blank': 1}, {'page_break': True},
                                        {'table': {'widths': [1, 2], 'header_row': True, 'lines': 'form',
                                                   'rows': [['가', {'text': '나', 'fill': True}]]}}]})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(out.exists())

    def test_bundled_form_examples_are_valid(self):
        sys.path.insert(0, str(SCRIPTS))
        try:
            import make_hwpx_blocks
        finally:
            sys.path.pop(0)
        checked = 0
        for f in sorted((SCRIPTS.parent / 'examples' / 'forms').glob('*.json')):
            spec = json.loads(f.read_text(encoding='utf-8-sig'))
            if not isinstance(spec.get('blocks'), list):      # 다른 생성기(make_hwpx 등)용 명세
                continue
            checked += 1
            self.assertEqual(make_hwpx_blocks.validate_spec(spec), [], f.name)
        self.assertGreater(checked, 10)


if __name__ == '__main__':
    unittest.main()
