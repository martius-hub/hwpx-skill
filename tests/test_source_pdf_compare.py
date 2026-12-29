"""PDF 원본 대조 검사(pdf_compare.py, qa_hwpx.py --source-pdf). PDF 는 PyMuPDF 로 가상 내용을 그 자리에서 만든다."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / 'scripts'
sys.path.insert(0, str(SCRIPTS))

HAS_PYMUPDF = bool(importlib.util.find_spec('pymupdf'))
CAN_RENDER = bool(shutil.which('node')) and (SCRIPTS / 'vendor' / 'rhwp').is_dir()
BODY = ['가상 도서관 운영 계획', '1. 목적: 주민 누구나 책을 빌리게 한다.', '2. 기간: 2027. 3. 2.부터 12. 20.까지', '3. 예산: 1,200천원  끝.']


def tool(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=180)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def hwpx(self, blocks, **spec):
        path = self.dir / '명세.json'
        path.write_text(json.dumps({'blocks': blocks, **spec}, ensure_ascii=False), encoding='utf-8')
        out = self.dir / '결과.hwpx'
        done = tool('make_hwpx_blocks.py', path, out)
        self.assertEqual(done.returncode, 0, done.stderr)
        return out


@unittest.skipUnless(HAS_PYMUPDF, 'requires PyMuPDF')
class SourcePdf(Base):
    def pdf(self, *pages, extra=None):
        """쪽마다 [줄] 또는 [(x, y, 글)]. extra(doc) 로 그림 등을 더한다."""
        import pymupdf
        doc = pymupdf.open()
        for lines in pages:
            page = doc.new_page()
            for k, line in enumerate(lines):
                x, y, s = line if isinstance(line, tuple) else (60, 120 + 24 * k, line)
                page.insert_text((x, y), s, fontname='korea', fontsize=11)
        if extra:
            extra(doc)
        path = self.dir / '원본.pdf'
        doc.save(path)
        return path

    def compare(self, hwpx, pdf, *args):
        done = tool('pdf_compare.py', hwpx, pdf, *args)
        report = json.loads(done.stdout)
        self.assertEqual(done.returncode, 0 if report['ok'] else 1, done.stderr)
        return report

    def test_same_text_passes_whatever_the_spacing_and_line_breaks(self):
        r = self.compare(self.hwpx([' '.join(BODY[:2]), *BODY[2:]]), self.pdf(BODY[:3], BODY[3:]))
        self.assertEqual((r['ok'], r['missing_total'], r['extra_total'], r['missing'], r['extra']), (True, 0, 0, [], []))
        self.assertEqual(r['pages'], {'source': 2, 'result': None})

    def test_one_missing_and_one_added_character(self):
        pdf = self.pdf(BODY)
        cut = [BODY[0], BODY[1].replace('주민', '주'), *BODY[2:]]
        r = self.compare(self.hwpx(cut), pdf)
        (m,) = r['missing']
        self.assertEqual((m['page'], m['chars'], m['text'].replace(' ', ''), r['extra']), (1, '민', BODY[1].replace(' ', ''), []))
        more = [*BODY[:3], BODY[3].replace('1,200', '1,2005')]
        r = self.compare(self.hwpx(more), pdf)
        self.assertEqual((r['missing'], r['extra']), ([], [{'address': 'S0.P3', 'chars': '5', 'text': more[3].replace('  ', ' ')}]))

    def test_table_cells_header_and_equivalent_marks(self):
        pdf = self.pdf([(60, 60, '머리말 글'), '구분', (200, 120, '금액'), '인건비 ㆍ운영', (200, 144, '1,200'), '3. 2. ~ 3. 6.'])
        table = {'table': {'rows': [['구분', '금액'], ['인건비 · 운영', '1,200']]}}
        r = self.compare(self.hwpx([table, '3. 2.∼3. 6.'], header='머리말 글'), pdf)
        self.assertTrue(r['ok'], r)
        r = self.compare(self.hwpx([{'table': {'rows': [['구분', '금액'], ['인건비 · 운영', '1,200원']]}}, '3. 2.∼3. 6.'],
                                   header='머리말 글'), pdf)
        self.assertEqual([(e['address'], e['chars']) for e in r['extra']], [('S0.T0.R1.C1', '원')])

    def test_page_numbers_leaders_and_running_heads_are_not_missing(self):
        pages = [[(60, 40, '가상 기관 안내'), f'{n}째 쪽 글', '차례 ' + '.' * 30 + ' 7', (280, 810, f'- {n} -')] for n in (1, 2, 3, 4)]
        r = self.compare(self.hwpx([x for n in (1, 2, 3, 4) for x in (f'{n}째 쪽 글', '차례 7')],
                                   header='가상 기관 안내', page_number=True), self.pdf(*pages))
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['excluded']['page_numbers'], 12)
        self.assertEqual(r['excluded']['leaders'], 120)
        self.assertEqual(r['excluded']['repeated'], 3 * 6)
        self.assertEqual(r['excluded']['repeated_text'], ['가상기관안내'])
        # 머리글이 결과에 아예 없으면 한 번은 빠진 글로 센다
        r = self.compare(self.hwpx([x for n in (1, 2, 3, 4) for x in (f'{n}째 쪽 글', '차례 7')]), self.pdf(*pages))
        self.assertEqual([m['text'] for m in r['missing']], ['가상 기관 안내'])

    def test_running_foot_with_number_and_plain_numbers_stay_apart(self):
        pages = [[f'본문 {n * 7}', (60, 810, f'가상 기관 {n}쪽')] for n in (3, 4, 5)]
        body = [f'본문 {n * 7}' for n in (3, 4, 5)]
        r = self.compare(self.hwpx([*body, '가상 기관 쪽']), self.pdf(*pages))
        self.assertTrue(r['ok'], r)
        r = self.compare(self.hwpx([*body[:2], '본문 3', '가상 기관 쪽']), self.pdf(*pages))
        self.assertEqual([m['chars'] for m in r['missing']], ['5'])

    def test_same_heading_on_many_pages_is_neither_missing_nor_added(self):
        pages = [[(60, 60, '구분'), f'{n}째 표 글'] for n in (1, 2, 3, 4)]
        r = self.compare(self.hwpx([x for n in (1, 2, 3, 4) for x in ('구분', f'{n}째 표 글')]), self.pdf(*pages))
        self.assertTrue(r['ok'], r)
        r = self.compare(self.hwpx([x for n in (1, 2, 3, 4) for x in ('구분', f'{n}째 표 글')] + ['구분']), self.pdf(*pages))
        self.assertEqual((r['missing'], [e['chars'] for e in r['extra']]), ([], ['구분']))

    def test_numbered_heading_on_top_of_each_page_is_text(self):
        pages = [[(60, 60, f'붙임 {n}'), f'{n * 7}째 자료'] for n in (1, 2, 3, 4)]
        body = [x for n in (1, 2, 3, 4) for x in (f'붙임 {n}', f'{n * 7}째 자료')]
        r = self.compare(self.hwpx(body), self.pdf(*pages))
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['excluded']['page_numbers'], 0)
        r = self.compare(self.hwpx(body[2:]), self.pdf(*pages))
        self.assertFalse(r['ok'])

    def test_page_number_of_a_one_page_document(self):
        r = self.compare(self.hwpx(BODY), self.pdf([*BODY, (290, 810, '1')]))
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['excluded']['page_numbers'], 1)
        r = self.compare(self.hwpx(BODY), self.pdf([*BODY, (290, 810, '7')]))
        self.assertEqual([m['chars'] for m in r['missing']], ['7'])

    def test_repeated_table_head_on_the_next_page(self):
        table = {'table': {'header_row': True, 'rows': [['구분', '금액'], ['가', '1'], ['나', '2']]}}
        head = [(60, 120, '구분'), (200, 120, '금액')]
        pdf = self.pdf([*head, (60, 150, '가'), (200, 150, '1')], [*head, (60, 150, '나'), (200, 150, '2')])
        r = self.compare(self.hwpx([table]), pdf)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['excluded']['repeated'], 4)

    def test_covered_text_is_listed_apart(self):
        from PIL import Image
        import pymupdf
        buf = io.BytesIO()
        Image.new('RGB', (20, 20), (220, 230, 240)).save(buf, 'PNG')

        def cover(doc):
            doc[0].insert_image(pymupdf.Rect(50, 300, 400, 330), stream=buf.getvalue(), keep_proportion=False)
        pdf = self.pdf([*BODY, (60, 320, '옛 초안 글')], extra=cover)
        r = self.compare(self.hwpx(BODY), pdf)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['excluded']['covered'], [{'page': 1, 'text': '옛 초안 글', 'in_result': False}])
        r = self.compare(self.hwpx([*BODY, '옛 초안 글']), pdf)
        self.assertEqual([e['text'] for e in r['extra']], ['옛 초안 글'])
        self.assertTrue(r['excluded']['covered'][0]['in_result'])

    def test_long_lists_are_cut_with_totals(self):
        lines = [f'빠진 줄 {k}번' for k in range(60)]
        r = self.compare(self.hwpx(['없음']), self.pdf(*[lines[k:k + 20] for k in (0, 20, 40)]))
        self.assertEqual((len(r['missing']), r['missing_total']), (40, 60))

    def test_no_text_layer_is_not_a_pass(self):
        import pymupdf
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (20, 20), (220, 230, 240)).save(buf, 'PNG')

        def scan(doc):
            for page in doc:
                page.insert_image(pymupdf.Rect(0, 0, 500, 700), stream=buf.getvalue())
        done = tool('pdf_compare.py', self.hwpx(BODY), self.pdf([], extra=scan))
        self.assertEqual(done.returncode, 3)
        self.assertIn('글자층', json.loads(done.stdout)['error'])
        doc = pymupdf.open(self.pdf(BODY, []))
        doc[1].insert_image(pymupdf.Rect(0, 0, 500, 700), stream=buf.getvalue())
        mixed = self.dir / '섞임.pdf'
        doc.save(mixed)
        self.assertEqual(self.compare(self.hwpx(BODY), mixed)['pages_without_text'], [2])
        qa = json.loads(tool('qa_hwpx.py', self.hwpx(BODY), '--source-pdf', mixed).stdout)
        self.assertIn('source_no_text', [t['rule'] for t in qa['todo']])

    def test_qa_reports_missing_text_in_todo(self):
        pdf, out = self.pdf(BODY), self.hwpx(BODY[:3])
        report = json.loads(tool('qa_hwpx.py', out, '--source-pdf', pdf).stdout)
        self.assertTrue(report['ok'])                                      # 선택 점검은 ok 를 바꾸지 않는다
        (todo,) = [t for t in report['todo'] if t['source'] == 'source-pdf']
        self.assertEqual((todo['rule'], todo['address']), ('source_missing', '1쪽'))
        report = json.loads(tool('qa_hwpx.py', self.hwpx(BODY), '--source-pdf', pdf).stdout)
        self.assertEqual([t for t in report['todo'] if t['source'] == 'source-pdf'], [])

    @unittest.skipUnless(CAN_RENDER, 'requires Node.js and scripts/vendor')
    def test_page_count_and_page_by_page_after_render(self):
        out = self.hwpx([*BODY[:2], {'page_break': True}, *BODY[2:]], page_number=True)

        def qa(pdf, folder):
            report = json.loads(tool('qa_hwpx.py', out, '--source-pdf', pdf, '--render', self.dir / folder, '--no-png').stdout)
            entry = next(a for a in report['advisory'] if a['name'] == 'source-pdf')['report']
            return entry, [t['rule'] for t in report['todo'] if t['source'] == 'source-pdf']
        entry, todo = qa(self.pdf(BODY[:2], BODY[2:]), 'r1')
        self.assertEqual((entry['pages'], todo), ({'source': 2, 'result': 2}, []))
        self.assertEqual(entry['by_page'], {'status': 'compared', 'pages': []})
        entry, todo = qa(self.pdf(BODY[:3], BODY[3:]), 'r2')
        self.assertEqual((entry['by_page']['status'], todo), ('skipped', []))
        entry, todo = qa(self.pdf(BODY), 'r3')
        self.assertEqual((entry['pages'], entry['by_page']['status'], todo),
                         ({'source': 1, 'result': 2}, 'skipped', ['source_page_count']))


class Unchecked(Base):
    def test_without_pymupdf_it_is_not_a_pass(self):
        out = self.hwpx(BODY)
        pdf = self.dir / '원본.pdf'
        pdf.write_bytes(b'%PDF-1.4')
        blocked = ('import sys; sys.modules["pymupdf"] = None; sys.path.insert(0, sys.argv[1]); import pdf_compare; '
                   'sys.exit(pdf_compare.main(sys.argv[2:]))')
        done = subprocess.run([sys.executable, '-c', blocked, str(SCRIPTS), str(out), str(pdf)],
                              capture_output=True, encoding='utf-8', env=dict(os.environ, PYTHONUTF8='1'))
        self.assertEqual(done.returncode, 3)
        report = json.loads(done.stdout)
        self.assertIsNone(report['ok'])
        self.assertIn('PyMuPDF', report['error'])

    def test_qa_lists_an_unreadable_pdf_as_not_checked(self):
        pdf = self.dir / '원본.pdf'
        pdf.write_bytes(b'%PDF-1.4 broken')
        report = json.loads(tool('qa_hwpx.py', self.hwpx(BODY), '--source-pdf', pdf).stdout)
        self.assertIn(('source-pdf', 'tool_error'), [(t['source'], t['rule']) for t in report['todo']])


if __name__ == '__main__':
    unittest.main()
