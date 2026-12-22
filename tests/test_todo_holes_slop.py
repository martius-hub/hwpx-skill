"""실행 실패가 todo 에 나오는지, 한 글자 ○ 빈자리, 흔한 상투어 규칙. 잡아야 할 예와 잡으면 안 되는 예를 함께 둔다."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import qa_hwpx  # noqa: E402
import slop_lint  # noqa: E402
from hwpx_common import has_placeholder  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=300,
                          env=dict(os.environ, PYTHONUTF8='1'))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def make(self, text, name='doc'):
        md, out = self.dir / f'{name}.md', self.dir / f'{name}.hwpx'
        md.write_text(text, encoding='utf-8')
        r = run('make_hwpx_blocks.py', md, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def qa(self, *args):
        return json.loads(run('qa_hwpx.py', *args).stdout)


class ToolFailureTodo(Base):
    @unittest.skipUnless(shutil.which('node'), 'Node.js 필요')
    def test_second_render_into_same_folder_is_reported(self):
        doc, out = self.make('본문 한 줄\n'), self.dir / 'out'
        first = self.qa(doc, '--render', out, '--no-png')
        self.assertEqual([t for t in first['todo'] if t['source'] == 'render'], [])
        before = {p.name: p.read_bytes() for p in out.iterdir()}
        second = self.qa(doc, '--render', out, '--no-png')
        self.assertTrue(second['ok'])                               # 선택 점검은 ok 를 바꾸지 않는다
        todo = [t for t in second['todo'] if t['source'] == 'render']
        self.assertEqual([t['rule'] for t in todo], ['tool_error'])
        self.assertIn('must be new or empty', todo[0]['message'])
        self.assertIn('새 폴더나 빈 폴더를 지정', todo[0]['suggest'])
        self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)   # 있던 파일은 그대로

    @unittest.skipUnless(shutil.which('node'), 'Node.js 필요')
    def test_page_count_mismatch_is_not_a_tool_error(self):
        rep = self.qa(self.make('본문 한 줄\n'), '--render', self.dir / 'o', '--no-png', '--expected-pages', 3)
        self.assertTrue(rep['ok'])
        self.assertEqual([t['rule'] for t in rep['todo'] if t['source'] == 'render'], ['page_count'])

    def test_render_reports(self):
        def rules(report, **entry):
            todo = qa_hwpx.collect_todo([{'name': 'render', 'ok': report.get('ok'), 'exit': 2,
                                          'report': report, **entry}])
            return [t['rule'] for t in todo]
        review = {'findings': [{'page': 2, 'code': 'table_overflow', 'message': 'cut'}]}
        self.assertEqual(rules({'ok': False, 'status': 'failed', 'message': 'rhwp 실패'}), ['tool_error'])
        # PNG 만 못 만들었으면 그 사실과 쪽 검토 지적을 둘 다 낸다
        partial = {'ok': False, 'render_ok': False, 'status': 'partial', 'page_review': review,
                   'image_error': {'stage': 'chrome', 'message': 'no chrome'}}
        self.assertEqual(rules(partial), ['tool_error', 'table_overflow'])
        self.assertEqual(rules(partial, error='필요한 패키지가 없습니다: resvg_py'), ['tool_error', 'table_overflow'])
        self.assertEqual(rules({'ok': True, 'page_images_status': 'not_run', 'message': 'no PNG'}), ['tool_error'])
        self.assertEqual(rules({'ok': True, 'render_ok': True, 'page_images_status': 'skipped (--no-png)'}), [])

    def test_every_advisory_check_that_crashes_is_reported(self):
        good = self.make('본문 한 줄\n')
        broken = self.dir / 'broken.hwpx'
        with zipfile.ZipFile(good) as a, zipfile.ZipFile(broken, 'w') as b:
            for info in a.infolist():
                data = a.read(info)
                b.writestr(info, data[:len(data) // 2] if 'section0' in info.filename else data)
        rep = self.qa(broken, '--origin', good, '--official', '--review', '--writing', '--ai-friendly')
        failed = {t['source'] for t in rep['todo'] if t['rule'] == 'tool_error'}
        self.assertEqual(failed, {'form', 'drift', 'official', 'review', 'budget', 'numbers', 'ai-friendly',
                                  'slop', 'logic'})
        letter = self.qa(broken, '--official', '--letter')
        self.assertIn('official-letter', {t['source'] for t in letter['todo'] if t['rule'] == 'tool_error'})

    def test_findings_are_not_tool_errors(self):
        rep = self.qa(self.make('결론적으로 추진함\n\n| 항목 | 금액 |\n|---|---|\n| 가 | 100 |\n| 합계 | 200 |\n'),
                      '--official', '--review', '--writing', '--ai-friendly')
        self.assertIn('SLOP_PIVOT', [t['rule'] for t in rep['todo']])
        self.assertNotIn('tool_error', [t['rule'] for t in rep['todo']])


class SingleCircleHoles(Base):
    HOLES = ['- 다음 점검: 2027. ○. ○.', '2027. 3. ○.(○)', '(○)', '일시: 3. 5.(○) 14:00', '○박 ○일', '2박 ○일간',
             '○시', '14:○', '○시 ○분', '○명', '참석 ○명', '총 ○명이 참석', '예산 ○백만 원', '○월 ○일까지',
             '○일까지 제출', '제○회 대회', '계획서 ○부.  끝.', '달성률 ○%', '○요일', '○○과', '담당: ○○○', '2027-○-○']
    NOT_HOLES = ['○ 추진 배경', '○추진 배경', '  ○ 시설 점검', '○시설 점검', '○일시: 2027. 3. 5.', '○일정', '○명단 제출',
                 '○회의 개최', '○주 1회 운영', '○반 편성', '○시간 엄수', '○', ' ○ ', '○ ○', '해당 ○, 비해당 ×',
                 '해당(○), 비해당(×)', '해당란에 (○)표', '(○) 추진 배경', '해당란에 ○표', '1. ○ 추진 배경', '- 없음', '']

    def test_rule(self):
        for text in self.HOLES:
            with self.subTest(hole=text):
                self.assertTrue(has_placeholder(text))
        for text in self.NOT_HOLES:
            with self.subTest(not_hole=text):
                self.assertFalse(has_placeholder(text))

    def test_check_and_qa_agree(self):
        rep = self.qa(self.make('- 다음 점검: 2027. ○. ○.\n'))
        self.assertEqual(rep['placeholders'], ['- 다음 점검: 2027. ○. ○.'])
        self.assertEqual([(h['block'], h['text']) for h in rep['holes']], [('para', '- 다음 점검: 2027. ○. ○.')])

    def test_table_marks_and_bullets_are_not_holes(self):
        rep = self.qa(self.make('○ 추진 배경\n\n| 항목 | 해당 | 인원 |\n|---|---|---|\n| 가 | ○ | ○명 |\n| 나 | ○ | 3명 |\n'))
        self.assertEqual(rep['placeholders'], ['○명'])
        self.assertEqual([(h['address'], h['text']) for h in rep['holes']], [('S0.T0.R1.C2', '○명')])


class StockPhrases(unittest.TestCase):
    def rules(self, *lines):
        r = slop_lint.lint(list(lines))
        self.assertTrue(r['summary']['ok'])                          # warning 만: error 로 올리지 않는다
        return [f['rule'] for f in r['findings']]

    def test_reproduction_sentence(self):
        rules = self.rules('이에 다양한 활동을 통해 체계적인 운영을 도모하고자 함')
        self.assertEqual(rules.count('SLOP_FILLER'), 4)
        self.assertEqual(rules.count('SLOP_STOCK_PHRASE'), 1)

    def test_once_is_enough(self):
        for text in ('협력을 도모하고자 함', '혁신적인 방안', '중요한 역할을 함'):
            self.assertEqual(self.rules(text), ['SLOP_STOCK_PHRASE'], text)

    def test_filler_needs_three_in_document(self):
        self.assertEqual(self.rules('다양한 활동', '적극적으로 홍보'), [])
        self.assertEqual(self.rules('다양한 활동', '적극적으로 홍보', '한층 강화'), ['SLOP_FILLER'] * 3)
        self.assertEqual(self.rules('이와 더불어 추진', '학생, 나아가 학부모까지', '- 효과적으로 운영'), ['SLOP_FILLER'] * 3)
        self.assertEqual(self.rules('어린이를 통해 전달', '회의를 통해 결정', '협의를 통하여 정함'), ['SLOP_FILLER'] * 3)

    def test_proper_nouns_and_verbs_are_skipped(self):
        for text in ('더불어민주당 방문', '더불어 사는 사회', '앞으로 나아가다', '앞으로 나아가 목표를 이룸',
                     '미래를 향해 나아가는 학교', '이에 대한 조치', '이에 따른 조치', '회의실이 지하 한층에 있음'):
            self.assertEqual(self.rules(*[text] * 3), [], text)

    def test_no_double_report_with_meta_lead(self):
        self.assertEqual(self.rules('이에 따라 추진함', '이를 통해 개선함', '이를 통해 확대함'), ['SLOP_META_LEAD'] * 3)
        self.assertEqual(self.rules('이를 통해 개선함', '다양한 활동', '한층 강화'), [])   # 한 번뿐이어도 상투어로 세지 않는다


if __name__ == '__main__':
    unittest.main()
