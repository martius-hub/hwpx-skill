"""source_check: 계획서 근거 번호(REF-n, D-n)와 근거 기록 대조, 근거 표시 지우기."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from source_check import check, strip  # noqa: E402

RECORD = '''| 번호 | 자료 | 받은 날 | 쓴 내용 |
|---|---|---|---|
| REF-1 | 운영 결과 | 2026. 9. 2. | 수강생 수 |
| REF-2 | 설문 | 2026. 9. 4. | 요청 과목 |
| REF-3 | 장비 목록 | 2026. 9. 5. | 노트북 |

| 번호 | 결정할 것 | 결과 | 근거 |
|---|---|---|---|
| D-1 | 과목 수 | 6과목으로 늘림 | REF-2 |
| D-2 | 저녁반 | 미정 | |
| D-3 | 교체 범위 | 8대만 교체 | REF-9 |
'''


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / 'source_check.py'), *map(str, args)],
                          capture_output=True, encoding='utf-8', env=dict(os.environ, PYTHONUTF8='1'))


class SourceCheck(unittest.TestCase):
    def codes(self, report, key):
        return sorted((x['code'], x.get('id')) for x in report[key])

    def test_errors_and_notes(self):
        plan = ('- 수강생 486명(REF-1)\n- 과목을 늘림(D-1)\n- 저녁반을 엶(D-2)\n- 강사 7명(REF-4)\n'
                '- 노트북 20대를 씀\n- 2027. 1. 5.(화) 모집\n')
        r = check(plan, RECORD)
        self.assertFalse(r['ok'])
        self.assertEqual(self.codes(r, 'errors'), [('decision_basis', 'D-3'), ('missing_ref', 'REF-4'),
                                                    ('undecided', 'D-2')])
        notes = [n['code'] for n in r['notes']]
        self.assertIn('unused_ref', notes)                       # REF-3
        self.assertEqual([n['line'] for n in r['notes'] if n['code'] == 'uncited_numbers'], [5])   # 날짜 줄은 아님

    def test_table_cited_by_note_below(self):
        plan = '| 요청 | 응답 |\n|---|---|\n| 사진 | 128명 |\n\n※ 응답 312명(REF-2)\n'
        r = check(plan, RECORD)
        self.assertNotIn('uncited_numbers', [n['code'] for n in r['notes']])

    def test_escaped_pipe_stays_in_cell(self):
        record = ('| REF-1 | 자료 | 2026. 1. 2. | - |\n| D-1 | 가 \\| 나 가운데 선택 | 미정 | |\n'
                  '| D-2 | 가 \\| 나 가운데 선택 | 나 | REF-1 |\n')
        r = check('한다(D-1). 또 한다(D-2).', record)
        self.assertEqual([(e['code'], e['id']) for e in r['errors']], [('undecided', 'D-1')])

    def test_strip_markers_only(self):
        text = '- 486명(REF-1)\n- 늘림(REF-2, D-1)\n※ 응답 312명, 여러 개 고를 수 있음(응답 기준, REF-2)\n'
        self.assertEqual(strip(text), '- 486명\n- 늘림\n※ 응답 312명, 여러 개 고를 수 있음(응답 기준)\n')

    def test_example_files_pass(self):
        r = run('check', ROOT / 'examples/plan/plan.md', ROOT / 'examples/plan/sources.md', '--json')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = json.loads(r.stdout)
        self.assertEqual([n['code'] for n in report['notes']], ['open_decision'])

    def test_strip_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'p.md'
            src.write_text('a(REF-1)\n', encoding='utf-8')
            self.assertNotEqual(run('strip', src, src).returncode, 0)
            out = Path(d) / 'q.md'
            self.assertEqual(run('strip', src, out).returncode, 0)
            self.assertEqual(out.read_text(encoding='utf-8'), 'a\n')


class LikeTable(unittest.TestCase):
    def test_escaped_pipe_stays_in_cell(self):
        code = ('import json, sys; sys.path.insert(0, sys.argv[1]); from like import parse; '
                'print(json.dumps(parse(["| 가 | 나 |", "|---|---|", "| a \\\\| b | 3 |", "| x | |"])))')
        r = subprocess.run([sys.executable, '-c', code, str(ROOT / 'scripts/gosu/tools')], capture_output=True, encoding='utf-8')
        self.assertEqual(json.loads(r.stdout), [['table', [['가', '나'], ['a | b', '3'], ['x', '']]]], r.stderr)


if __name__ == '__main__':
    unittest.main()
