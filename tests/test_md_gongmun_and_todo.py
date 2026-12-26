"""Markdown 원고의 공문 꼴 보정(숫자 열 정렬·'- 항목' 깊이·'끝.'·물결표)과 qa_hwpx 의 todo·holes."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from make_hwpx_blocks import markdown_to_spec  # noqa: E402
from gonmun_lint import fix_dates  # noqa: E402
import qa_hwpx  # noqa: E402

PLAN = """# 2027년 독서교육 계획

## 1. 추진 배경
- 독서량 감소(연 ○○권)

## 2. 추진 내용
가. 아침 독서
  1) 기간: 2027. 3. 2. ~ 2027. 12. 31.
  - 시간 09:00 ~ 09:10

| 학년 | 권수 | 예산(원) | 비고 |
|---|---|---|:---|
| 1 | 20 | 400,000 | 12 |
| 2 | 20명 | 400,000 | - |
| 합계 | 40 | 900,000 | |

| 담당 | 연락처 |
|---|---|
| ○○○ | ○○ |

- 담당: ○○○

끝.
"""


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=300,
                          env=dict(os.environ, PYTHONUTF8='1'))


class MarkdownGongmun(unittest.TestCase):
    def setUp(self):
        self.blocks = markdown_to_spec(PLAN)['blocks']

    def find(self, start):
        return next(b for b in self.blocks if isinstance(b, dict) and str(b.get('text', '')).startswith(start))

    def test_bullet_goes_under_numbered_item(self):
        self.assertEqual(self.find('- 독서량')['level'], 1)        # '## 1. …' 소제목 아래
        self.assertEqual(self.find('- 시간')['level'], 1)          # 소제목이 아닌 번호 문단 뒤는 들여쓴 만큼
        nested = markdown_to_spec('## 2. 현황\n- 문제점\n  - 세부')['blocks']
        self.assertEqual([b['level'] for b in nested[-2:]], [1, 2])

    def test_body_paragraph_ends_heading_list(self):
        spec = markdown_to_spec('## 1. 배경\n- 가\n\n본문 문단\n- 맨 바깥\n\n## 개요\n- 번호 없는 소제목')['blocks']
        level = {b['text']: b['level'] for b in spec if isinstance(b, dict) and 'level' in b}
        self.assertEqual(level['- 가'], 1)
        self.assertEqual(level['- 맨 바깥'], 0)                       # 본문 문단 뒤는 맨 바깥
        self.assertEqual(spec[-1]['level'], 0)                      # 번호 없는 소제목 아래는 그대로

    def test_tilde_between_dates_and_times(self):
        self.assertEqual(self.find('1) 기간')['text'], '1) 기간: 2027. 3. 2.∼2027. 12. 31.')
        self.assertIn('09:00∼09:10', self.find('- 시간')['text'])
        self.assertEqual(markdown_to_spec('범위 A ~ B')['blocks'][0], '범위 A ~ B')   # 날짜·시각이 아니면 그대로

    def test_tilde_before_single_month_or_day(self):
        cases = {'2027. 4.~11.': '2027. 4.∼11.', '2027. 4. ~ 11.': '2027. 4.∼11.', '2027. 4. 1.~5.': '2027. 4. 1.∼5.',
                 '2027. 4. 1.(목)~5.(월)': '2027. 4. 1.(목)∼5.(월)', '2027. 11.~2028. 2.': '2027. 11.∼2028. 2.',
                 # 연도가 없으면 항목 번호·수 범위일 수 있어 그대로
                 '1.~3. 항목': '1.~3. 항목', '4.~11.': '4.~11.'}
        for src, want in cases.items():
            self.assertEqual(markdown_to_spec(f'가 {src}')['blocks'][0], f'가 {want}', src)
            self.assertEqual(fix_dates(src)[0], want, src)
        table = markdown_to_spec('| 시기 |\n|---|\n| 2027. 4.~11. |')['blocks'][0]['table']
        self.assertIn('2027. 4.∼11.', json.dumps(table, ensure_ascii=False))

    def test_numeric_columns_right_aligned(self):
        tables = [b['table'] for b in self.blocks if isinstance(b, dict) and 'table' in b]
        # 학년(합계 글자) 왼쪽, 권수(20명 단위)·예산 오른쪽, 비고는 :--- 로 직접 왼쪽
        self.assertEqual(tables[0]['align'], ['left', 'right', 'right', 'left'])
        self.assertEqual(tables[1]['align'], ['left', 'left'])

    def test_end_mark_joins_last_paragraph(self):
        self.assertEqual(self.blocks[-1], {'text': '- 담당: ○○○  끝.', 'level': 0})
        after_table = markdown_to_spec('본문\n\n| 가 | 나 |\n|---|---|\n| 1 | 2 |\n\n끝.')['blocks']
        self.assertEqual(after_table[-1], '끝.')                    # 표 뒤면 따로 한 줄


class QaTodoHoles(unittest.TestCase):
    def test_todo_lifts_errors_and_holes_have_addresses(self):
        with tempfile.TemporaryDirectory() as d:
            md, out = Path(d) / 'plan.md', Path(d) / 'plan.hwpx'
            md.write_text(PLAN, encoding='utf-8')
            r = run('make_hwpx_blocks.py', md, out)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run('qa_hwpx.py', out, '--review')
            rep = json.loads(r.stdout)
        self.assertTrue(rep['ok'])                                  # todo 는 ok 를 바꾸지 않는다
        mismatch = [t for t in rep['todo'] if t['rule'] == 'BUDGET_TOTAL_MISMATCH']
        self.assertEqual(len(mismatch), 1)
        self.assertEqual(mismatch[0]['source'], 'budget')
        self.assertTrue(mismatch[0]['address'].startswith('S0.T0.R3'))
        self.assertIn('800,000', mismatch[0]['suggest'])
        addrs = [h['address'] for h in rep['holes']]
        self.assertIn('S0.T1.R1.C0', addrs)                         # 표 칸 ○○ 는 칸마다
        self.assertIn('S0.T1.R1.C1', addrs)
        self.assertTrue(any(h['block'] == 'para' and '독서량' in h['text'] for h in rep['holes']))

    def test_budget_total_checked_by_any_review_option(self):
        with tempfile.TemporaryDirectory() as d:
            md, out = Path(d) / 'plan.md', Path(d) / 'plan.hwpx'
            md.write_text(PLAN, encoding='utf-8')
            self.assertEqual(run('make_hwpx_blocks.py', md, out).returncode, 0)
            for opts in (['--writing'], ['--official'], ['--official', '--review', '--writing']):
                rep = json.loads(run('qa_hwpx.py', out, *opts).stdout)
                self.assertEqual([a['name'] for a in rep['advisory']].count('budget'), 1, opts)
                self.assertIn('BUDGET_TOTAL_MISMATCH', [t['rule'] for t in rep['todo']], opts)

    def test_collect_todo_sources(self):
        advisory = [
            {'name': 'official', 'ok': True, 'report': {'findings': [
                {'rule': 'A', 'severity': 'warning', 'message': 'w'},
                {'rule': 'B', 'severity': 'error', 'message': 'e', 'address': 'S0.P1'}]}},
            {'name': 'form', 'ok': False, 'report': {'required': [{'address': 'S0.T0.R1.C1', 'label': '성명'}],
                                                    'personal_filled': []}},
            {'name': 'drift', 'ok': False, 'report': {'page_spill': True, 'total_added_mm': 12.0,
                                                     'last_page_slack_mm': 5.0}},
            {'name': 'render', 'ok': True, 'report': {'page_review': {'findings': [
                {'page': 2, 'code': 'table_overflow', 'message': 'cut'},
                {'page': 1, 'code': 'page_tight', 'message': 'tight'}]}}},
            {'name': 'slop', 'ok': False, 'exit': None, 'error': '필요한 패키지가 없습니다: lxml'},
        ]
        todo = qa_hwpx.collect_todo(advisory)
        self.assertEqual([t['rule'] for t in todo],
                         ['B', 'form_required', 'page_spill', 'table_overflow', 'tool_error'])
        self.assertEqual(todo[3]['address'], '2쪽')


if __name__ == '__main__':
    unittest.main()
