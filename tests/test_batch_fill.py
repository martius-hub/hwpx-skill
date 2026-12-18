"""batch_fill: 명단 한 줄마다 양식을 채워 여러 부 만들기."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import batch_fill  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=300,
                          env=dict(os.environ, PYTHONUTF8='1'))


def body_text(path):
    """본문 글(문단마다 한 줄). 도구에 따라 글을 문자 참조(&#...;)로 쓰기도 하니 XML 로 읽는다."""
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('Contents/section0.xml'))
    hp = '{http://www.hancom.co.kr/hwpml/2011/paragraph}'
    return '\n'.join(''.join(t.text or '' for t in p.iter(hp + 't')) for p in root.iter(hp + 'p'))


class BatchFill(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        spec = self.dir / 'form.json'
        spec.write_text(json.dumps({'blocks': ['참가 신청서', {'table': {'rows': [
            ['성명', '○○'], ['학교', '○○']]}}, '신청인 ○○○ (인)']}, ensure_ascii=False), encoding='utf-8')
        self.form = self.dir / 'form.hwpx'
        self.assertEqual(run('make_hwpx_blocks.py', spec, self.form).returncode, 0)
        self.map = self.dir / 'map.json'
        self.map.write_text(json.dumps({'cells': {'S0.T0.R0.C1': '${성명}', 'S0.T0.R1.C1': '${학교}'},
                                        'replace': {'○○○': '${성명}'}}, ensure_ascii=False), encoding='utf-8')

    def batch(self, roster, *extra):
        r = run('batch_fill.py', self.form, roster, self.dir / 'out', '--map', self.map, *extra)
        return r, json.loads(r.stdout) if r.stdout.strip().startswith('{') else None

    def test_csv_roster_makes_one_file_per_row_with_qa(self):
        roster = self.dir / 'list.csv'
        roster.write_text('성명,학교\n홍길동,가나초\n김철수,다라초\n홍길동,마바초\n', encoding='utf-8')
        r, rep = self.batch(roster, '--name', '${성명}_신청서', '--qa')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(rep['ok'])
        self.assertEqual((rep['tool'], rep['total'], rep['written']), ('cells', 3, 3))
        names = sorted(Path(x['output']).name for x in rep['items'])
        self.assertEqual(names, ['김철수_신청서.hwpx', '홍길동_신청서-2.hwpx', '홍길동_신청서.hwpx'])
        self.assertTrue(all(x['qa_ok'] for x in rep['items']))
        text = body_text(self.dir / 'out' / '김철수_신청서.hwpx')
        self.assertIn('다라초', text)
        self.assertIn('신청인 김철수', text)
        self.assertIn('○○', body_text(self.form))   # 양식은 그대로

    def test_cp949_csv_and_default_names(self):
        roster = self.dir / 'excel.csv'
        roster.write_bytes('성명,학교\n이영희,사아초\n'.encode('cp949'))
        r, rep = self.batch(roster)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(rep['items'][0]['output']).name, '001.hwpx')
        self.assertIn('이영희', body_text(self.dir / 'out' / '001.hwpx'))

    def test_missing_column_writes_nothing(self):
        roster = self.dir / 'list.jsonl'
        roster.write_text('{"성명": "홍길동", "학교": "가나초"}\n{"성명": "김철수"}\n', encoding='utf-8')
        r, rep = self.batch(roster)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(rep['ok'])
        self.assertIn('2번째 줄: 명단에 없는 열 학교', rep['problems'])
        self.assertFalse((self.dir / 'out').exists())

    def test_existing_outputs_are_not_overwritten(self):
        roster = self.dir / 'list.json'
        roster.write_text(json.dumps([{'성명': '홍길동', '학교': '가나초'}], ensure_ascii=False), encoding='utf-8')
        self.assertEqual(self.batch(roster)[0].returncode, 0)
        r, rep = self.batch(roster)
        self.assertEqual(r.returncode, 2)
        self.assertIn('이미 있는 파일', rep['problems'][0])
        r, rep = self.batch(roster, '--force')
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_failed_row_is_reported_and_masked(self):
        self.map.write_text(json.dumps({'cells': {'S0.T0.R0.C0': '${성명}'}}, ensure_ascii=False),
                            encoding='utf-8')            # 라벨 칸 '성명'을 덮으려 해 덮어쓰기 가드에 걸린다
        roster = self.dir / 'list.json'
        roster.write_text(json.dumps([{'성명': '홍길동'}], ensure_ascii=False), encoding='utf-8')
        r, rep = self.batch(roster, '--mask-values')
        self.assertEqual(r.returncode, 1)
        self.assertEqual(rep['failed'], [1])
        self.assertTrue(rep['items'][0]['tool_output'].startswith('[가림 '))
        self.assertNotIn('홍길동', r.stdout)

    def test_text_tool_with_fill_hwpx(self):
        try:
            import lxml  # noqa: F401
        except ImportError:
            self.skipTest('fill_hwpx.py 는 lxml 이 필요하다')
        self.map.write_text(json.dumps([['○○○', '${성명}'], ['$$', 'x']], ensure_ascii=False),
                            encoding='utf-8')
        roster = self.dir / 'list.json'
        roster.write_text(json.dumps([{'성명': '박민수'}], ensure_ascii=False), encoding='utf-8')
        r, rep = self.batch(roster, '--allow-unmatched')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(rep['tool'], 'text')
        self.assertIn('신청인 박민수', body_text(Path(rep['items'][0]['output'])))

    def test_template_and_tool_guess(self):
        missing = set()
        got = batch_fill.fill_template({'${키}': ['${값} $$5', 3]}, {'키': '이름', '값': '홍'}, missing)
        self.assertEqual(got, {'이름': ['홍 $5', 3]})
        batch_fill.fill_template('${없음}', {}, missing)
        self.assertEqual(missing, {'없음'})
        self.assertEqual(batch_fill.guess_tool([['a', 'b']]), 'text')
        self.assertEqual(batch_fill.guess_tool({'cells': {}}), 'cells')
        self.assertEqual(batch_fill.guess_tool({'성명': '${성명}'}), 'fields')
        used = set()
        self.assertEqual(batch_fill.file_name('${a}/${b}', {'a': '가', 'b': '나'}, 1, used)[0], '가_나.hwpx')


if __name__ == '__main__':
    unittest.main()
