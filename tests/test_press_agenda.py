"""부처 보도자료·안건 문서에서 나온 고침: 구역별 여백, 개조식 단계, 굵게 잇기, 표기 오탐, 묶음 개수, 서식 부품."""
import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import export_md  # noqa: E402
import gonmun_lint  # noqa: E402
import gov_parts  # noqa: E402
import make_hwpx_blocks as mk  # noqa: E402
import number_lint  # noqa: E402
import page_review  # noqa: E402


def build(spec, path):
    with contextlib.redirect_stdout(io.StringIO()):
        mk.Doc(spec).build(str(path))
    return path


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)


class SectionMargins(Base):
    def test_overflow_uses_the_margins_of_each_section(self):
        doc = build({'margins_mm': {'bottom': 15, 'footer': 10},
                     'blocks': ['가', {'section': {'margins_mm': {'bottom': 10}}}, '나']}, self.tmp / 'a.hwpx')
        svgs = []
        for i, mm in enumerate((275, 275, 279)):       # 칸 아래 끝(mm). 첫 구역 본문은 272, 둘째는 277에서 끝난다
            f = self.tmp / f'{i}.svg'
            f.write_text(f'<svg><defs><clipPath id="cell-clip-1"><rect x="0" y="0" width="9" '
                         f'height="{mm * page_review.PX_PER_MM:.2f}"/></clipPath></defs></svg>', encoding='utf-8')
            svgs.append(f)
        def cut(sections):
            return [f['page'] for f in page_review.review_pages(doc, svgs, sections)['findings']
                    if f['code'] == 'table_overflow']
        self.assertEqual(cut([0, 1, 1]), [1, 3])
        self.assertEqual(cut(None), [1, 2, 3])         # 구역을 모르면 첫 구역으로


class ExportLevels(Base):
    def test_uneven_hanging_indents_fall_back_to_bullets(self):
        blocks = []
        for i in range(5):                             # 문단마다 내어쓰기가 조금씩 다른 부처 문서
            blocks += [{'text': f'□ 큰 항목 {i}', 'hang': 1.5 + i / 50}, {'text': f'ㅇ 작은 항목 {i}', 'hang': 1.6 + i / 50},
                       {'text': f'* 참고 {i}', 'hang': 1.1 + i / 50}]
        md = export_md.Exporter(build({'blocks': blocks}, self.tmp / 'a.hwpx')).markdown()
        self.assertEqual(len(re.findall(r'^□ ', md, re.M)), 5)
        self.assertEqual(len(re.findall(r'^- ㅇ ', md, re.M)), 5)
        self.assertEqual(len(re.findall(r'^  - \\\* ', md, re.M)), 5)

    def test_adjacent_bold_runs_are_joined(self):
        runs = [{'text': '국정', 'bold': True}, {'text': '과제', 'bold': True, 'size': 11}, {'text': '에 반영'}]
        md = export_md.Exporter(build({'blocks': [{'text': runs}]}, self.tmp / 'a.hwpx')).markdown()
        self.assertIn('**국정과제**에 반영', md)
        self.assertNotIn('****', md)


class LintFalsePositives(Base):
    def rules(self, text):
        return [f['rule'] for f in gonmun_lint.lint_text(text)['findings']]

    def test_dash_bullet_and_explained_abbreviation(self):
        for text in ('– 기관 이전 추진', '  – 기관 이전', '| – 가<br>– 나 |'):
            self.assertNotIn('AI_EM_DASH', self.rules(text), text)
        for text in ('배치 — 결과', '—결과'):
            self.assertIn('AI_EM_DASH', self.rules(text), text)
        self.assertNotIn('FOREIGN_FIRST', self.rules('자율주행 DRT(수요응답형 버스) 확대'))
        for text in ('MOU(업무협약) 체결', '기관과 MOU(업무협약) 체결'):
            self.assertIn('FOREIGN_FIRST', self.rules(text), text)

    def test_money_unit_skips_cells_and_merges_repeats(self):
        doc = build({'blocks': ['이사비 350만원, 수당 20만원, 월 10 만원', '다시 5 만원',
                                {'table': {'rows': [['수당', '월 20 만원']]}}]}, self.tmp / 'a.hwpx')
        out = subprocess.run([sys.executable, str(SCRIPTS / 'gosu/tools/check_official.py'), str(doc)],
                             capture_output=True, encoding='utf-8').stdout
        self.assertEqual(out.count('금액 단위는'), 1, out)
        self.assertIn('(4곳)', out)


class GroupCounts(Base):
    def table(self, first='가도 (5)'):
        return {'table': {'rows': [['시도', '구분', '기관'],
                                   [{'text': first, 'rowspan': 2}, '연구(3)', 'A원, B원(가, 나), C원'], ['지원(2)', 'D원, E원'],
                                   ['나도(2)', '지원(2)', 'F원, G원'], ['다도(33)', '지원(1)', 'H원']]}}

    def test_counts_compared_with_neighbours(self):
        doc = build({'blocks': [self.table('가도(6)')]}, self.tmp / 'a.hwpx')
        got = {x['match'] for x in number_lint.check_groups(doc)['review']}
        self.assertEqual(got, {'가도(6)', '다도(33)'})

    def test_total_near_the_stated_number_is_a_question(self):
        doc = build({'blocks': ['41개 기관을 옮긴다.', '41개 기관이 대상이다.', self.table()]}, self.tmp / 'a.hwpx')
        r = number_lint.check_groups(doc)
        self.assertEqual(r['totals'], [{'address': 'S0.T0', 'groups': 3, 'sum': 40}])
        self.assertTrue(any('중복 집계인지' in x['message'] for x in r['review']))


class Parts(Base):
    def test_examples_build_and_restart_page_numbers(self):
        for name in ('press-release', 'press-agenda', 'compare'):
            spec = json.loads((ROOT / f'examples/forms/{name}.json').read_text(encoding='utf-8'))
            self.assertEqual(mk.validate_spec(spec), [], name)
            doc = build(spec, self.tmp / f'{name}.hwpx')
            r = subprocess.run([sys.executable, str(SCRIPTS / 'check_hwpx.py'), str(doc)], capture_output=True, encoding='utf-8')
            self.assertEqual(r.returncode, 0, r.stdout)
        with zipfile.ZipFile(self.tmp / 'press-agenda.hwpx') as z:
            self.assertNotIn('newNum num=', z.read('Contents/section0.xml').decode())
            self.assertIn('<hp:newNum num="1" numType="PAGE"/>', z.read('Contents/section1.xml').decode())

    def test_contacts_merges_departments_and_staff(self):
        person = {'title': '과장', 'name': '○○○'}
        rows = gov_parts.contacts({'departments': [{'name': '가과', 'head': person, 'staff': [person, person]},
                                                   {'name': '나과', 'head': person, 'staff': [person]}]})[0]['table']['rows']
        self.assertEqual([len(r) for r in rows], [6, 4, 3, 5, 4])
        self.assertEqual([rows[0][0]['rowspan'], rows[0][1]['rowspan'], rows[1][0]['rowspan']], [5, 3, 2])

    def test_compare_marks(self):
        rows = gov_parts.compare({'rows': [{'before': '가', 'after': '(삭   제)'}, {'before': '나', 'after': '(좌 동)'},
                                           {'before': '다', 'after': '2. __새 말__ 유지'}]})[0]['table']['rows']
        self.assertEqual(rows[1][1]['color'], gov_parts.RED)
        self.assertNotIn('color', rows[2][1])
        self.assertEqual([r['text'] for r in rows[3][1]['text'] if r.get('underline')], ['새 말'])

    def test_bad_parts_are_reported(self):
        def problems(b):
            return ' '.join(mk.validate_spec({'blocks': [b]}))
        self.assertIn('chapter', problems({'part': 'chaptr', 'text': 'x'}))
        self.assertIn('text', problems({'part': 'chapter', 'txt': 'x'}))
        self.assertIn('kind', problems({'part': 'callout', 'kind': 'x', 'text': 'x'}))
        self.assertIn('mm', problems({'table': {'rows': [[{'text': 'x', 'border': {'top': {'mm': 0.33}}}]]}}))
        self.assertIn('start_page', problems({'section': {'start_page': 0}}))


if __name__ == '__main__':
    unittest.main()
