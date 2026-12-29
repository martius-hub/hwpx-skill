"""PDF 양식 재현(pdf_layout_hwpx.py). 시험용 PDF 는 PyMuPDF 로 가상 내용을 그 자리에서 만든다."""
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / 'scripts'
HAS_PYMUPDF = bool(importlib.util.find_spec('pymupdf')) and bool(importlib.util.find_spec('PIL'))
CAN_RENDER = bool(shutil.which('node')) and (SCRIPTS / 'vendor' / 'rhwp').is_dir()
HP = '{http://www.hancom.co.kr/hwpml/2011/paragraph}'
HH = '{http://www.hancom.co.kr/hwpml/2011/head}'
GRAY, BLUE, RED = (.9, .9, .9), (.8, .88, 1), (.8, 0, 0)


def tool(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=180)


def put(page, x, y, text, size=11, **kw):
    page.insert_text((x, y), text, fontname='korea', fontsize=size, **kw)


def table(page, xs, ys, cells, size=10):
    """격자 표: 가로·세로 선을 모두 긋고 cells {(행, 열): 글} 을 쓴다."""
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y), width=.5)
    for x in xs:
        page.draw_line((x, ys[0]), (x, ys[-1]), width=.5)
    for (r, c), text in cells.items():
        put(page, xs[c] + 6, (ys[r] + ys[r + 1]) / 2 + size * .35, text, size)


def number(page, n):
    put(page, page.rect.width / 2 - 12, page.rect.height - 30, f'- {n} -', 10)


def pdf_text_table(pymupdf):
    """① 글과 단순 표, 세 쪽, 쪽 번호."""
    doc = pymupdf.open()
    for n in (1, 2, 3):
        page = doc.new_page()
        put(page, 230, 90, f'가상 운영 계획 {n}장', 18)
        put(page, 60, 130, '□ 추진 배경', 13)
        for k, line in enumerate(['  ❍ 주민이 책을 쉽게 빌릴 수 있도록 작은 도서관 세 곳을 새로 열고, 이용', '     시간을 저녁 아홉 시까지 늘린다.',
                                  '  ❍ 책은 한 번에 다섯 권까지 빌려준다.']):
            put(page, 60, 156 + 20 * k, line)
        table(page, [60, 200, 330, 535], [240, 264, 288, 312],
              {(0, 0): '구분', (0, 1): '기간', (0, 2): '내용', (1, 0): '준비', (1, 1): '3. 2.∼3. 6.', (1, 2): '자리 정하기',
               (2, 0): '운영', (2, 1): '3. 9.∼6. 5.', (2, 2): f'책 {n * 100}권 놓기'})
        put(page, 60, 350, '□ 기대 효과', 13)
        for k in range(18):
            put(page, 72, 380 + 20 * k, f'{k + 1}) 이용자 수를 {k * 37 + n}명 늘린다.')
        number(page, n)
    return doc


def pdf_merged(pymupdf):
    """② 병합 칸·중첩 표·색 칸·밑줄·굵게·취소선·형광펜·그림."""
    from PIL import Image
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect((60, 60, 535, 90), color=None, fill=BLUE)
    put(page, 230, 81, '가상 신청서', 16)
    # 바깥 표: 첫 열은 두 행을 합치고, 마지막 행은 모두 합친다
    page.draw_rect((60, 110, 140, 210), color=None, fill=GRAY)
    for a, b in (((60, 110), (535, 110)), ((140, 160), (535, 160)), ((60, 210), (535, 210)), ((60, 400), (535, 400)),
                 ((60, 110), (60, 400)), ((535, 110), (535, 400)), ((140, 110), (140, 210)), ((300, 110), (300, 160))):
        page.draw_line(a, b, width=.7)
    put(page, 80, 164, '신청인')
    put(page, 150, 139, '성명')
    put(page, 310, 139, '홍길동', color=RED)
    put(page, 150, 189, '연락처는 비워 둔다')
    put(page, 70, 230, '세부 내역')
    table(page, [80, 200, 320, 500], [250, 280, 310, 340], {(0, 0): '항목', (0, 1): '수량', (0, 2): '비고', (1, 0): '의자',
                                                          (1, 1): '12', (2, 0): '책상', (2, 1): '4', (2, 2): '접이식'})
    put(page, 70, 380, '위와 같이 신청합니다.')
    put(page, 60, 440, '밑줄 친 글', 11)
    page.draw_line((60, 442), (126, 442), width=.5)
    put(page, 160, 440, '굵은 글', 11, render_mode=2, border_width=.03)
    page.draw_rect((258, 429, 317, 443), color=None, fill=(1, 1, 0))
    put(page, 260, 440, '형광펜 글', 11)
    put(page, 360, 440, '지운 글', 11)
    page.draw_line((360, 436), (404, 436), width=.5)
    buf = io.BytesIO()
    Image.new('RGB', (40, 20), (40, 120, 90)).save(buf, 'PNG')
    page.insert_image(pymupdf.Rect(60, 480, 180, 540), stream=buf.getvalue())
    page.insert_image(pymupdf.Rect(400, 343, 440, 363), stream=buf.getvalue())      # 표 칸 안
    put(page, 60, 570, '그림 아래 글')
    put(page, 60, 620, '점선 표')
    for y in (640, 670):
        for k in range(100):
            page.draw_line((60 + 4 * k, y), (62 + 4 * k, y), width=.4)
    page.draw_line((60, 640), (60, 670), width=.4)
    page.draw_line((458, 640), (458, 670), width=.4)
    put(page, 70, 659, '점선 안의 글')
    return doc


def pdf_mixed(pymupdf):
    """③ 세로 1쪽, 가로 2쪽, 세로 1쪽."""
    doc = pymupdf.open()
    for n, (w, h) in enumerate(((595, 842), (842, 595), (842, 595), (595, 842)), 1):
        page = doc.new_page(width=w, height=h)
        put(page, 60, 80, f'{n}쪽 제목', 15)
        step = (w - 120) / 6
        table(page, [60 + step * k for k in range(7)], [100 + 26 * k for k in range(12)],
              {(r, c): f'{n}-{r}-{c}' for r in range(11) for c in range(6)})
        put(page, 60, 420, '표 아래 설명 글을 한 줄 적는다.')
        number(page, n)
    return doc


SAMPLES = {'글과 표': pdf_text_table, '병합과 중첩': pdf_merged, '세로와 가로': pdf_mixed}


@unittest.skipUnless(HAS_PYMUPDF, 'requires PyMuPDF and Pillow')
class PdfLayout(unittest.TestCase):
    def setUp(self):
        import pymupdf
        self.pymupdf = pymupdf
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def build(self, make, *args):
        pdf, out = self.dir / '원본.pdf', self.dir / '결과.hwpx'
        make(self.pymupdf).save(pdf)
        done = tool('pdf_layout_hwpx.py', pdf, '-o', out, '--force', '--json', *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return pdf, out, json.loads(done.stdout)

    def sections(self, out):
        with zipfile.ZipFile(out) as z:
            names = sorted(n for n in z.namelist() if re.match(r'Contents/section\d+\.xml', n))
            return [ET.fromstring(z.read(n)) for n in names], ET.fromstring(z.read('Contents/header.xml'))

    def style_of(self, out, text):
        """글 text 가 든 run 의 charPr 요소."""
        roots, header = self.sections(out)
        ref = next(r.get('charPrIDRef') for root in roots for r in root.iter(HP + 'run')
                   if text in ''.join(t.text or '' for t in r.findall(HP + 't')))
        return next(c for c in header.iter(HH + 'charPr') if c.get('id') == ref)

    def test_samples_keep_pages_and_characters(self):
        for name, make in SAMPLES.items():
            with self.subTest(name):
                pdf, out, report = self.build(make)
                args = ['--render', self.dir / f'r-{name}', '--no-png'] if CAN_RENDER else []
                qa = json.loads(tool('qa_hwpx.py', out, '--source-pdf', pdf, *args).stdout)
                self.assertTrue(qa['ok'], qa['errors'])
                self.assertEqual(qa['todo'], [])
                compared = next(a for a in qa['advisory'] if a['name'] == 'source-pdf')['report']
                self.assertEqual((compared['missing'], compared['extra']), ([], []))
                pages = len(self.pymupdf.open(pdf))
                self.assertEqual(report['pages'], pages)
                if CAN_RENDER:
                    self.assertEqual(compared['pages'], {'source': pages, 'result': pages})
                    self.assertEqual(compared['by_page'], {'status': 'compared', 'pages': []})

    def test_wrapped_lines_become_one_paragraph_and_tables_stay_tables(self):
        _pdf, out, report = self.build(pdf_text_table)
        (root,), _header = self.sections(out)
        paras = [''.join(t.text or '' for t in p.iter(HP + 't')) for p in root.iter(HP + 'p')]
        self.assertTrue(any('이용 시간을 저녁' in re.sub(' +', ' ', p) for p in paras), paras[:8])
        tables = list(root.iter(HP + 'tbl'))
        self.assertEqual([(t.get('rowCnt'), t.get('colCnt')) for t in tables], [('3', '3')] * 3)
        self.assertEqual(report['tables'], 3)
        self.assertEqual(report['pictures'], 0)
        self.assertEqual([n.get('numType') for n in root.iter(HP + 'autoNum')], ['PAGE'])
        self.assertFalse(any('- 1 -' in p for p in paras))

    def test_merged_cells_nested_table_and_character_styles(self):
        _pdf, out, report = self.build(pdf_merged)
        (root,), header = self.sections(out)
        cells = {''.join(t.text or '' for t in tc.iter(HP + 't')).strip(): tc for tc in root.iter(HP + 'tc')}
        span = cells['신청인'].find(HP + 'cellSpan')
        self.assertEqual((span.get('rowSpan'), span.get('colSpan')), ('2', '1'))
        self.assertEqual(cells['연락처는 비워 둔다'].find(HP + 'cellSpan').get('colSpan'), '2')
        nested = [t for tc in root.iter(HP + 'tc') for t in tc.iter(HP + 'tbl')]
        self.assertEqual([(t.get('rowCnt'), t.get('colCnt')) for t in nested], [('3', '3')])
        fills = {b.get('id'): [e.get('faceColor') for e in b.iter() if e.get('faceColor')] for b in header.iter(HH + 'borderFill')}
        self.assertEqual(fills[cells['신청인'].get('borderFillIDRef')], ['#E5E5E5'])
        self.assertEqual(self.style_of(out, '밑줄 친 글').find(HH + 'underline').get('type'), 'BOTTOM')
        self.assertIsNotNone(self.style_of(out, '굵은 글').find(HH + 'bold'))
        self.assertIsNone(self.style_of(out, '그림 아래 글').find(HH + 'bold'))
        self.assertEqual(self.style_of(out, '형광펜 글').get('shadeColor'), '#FFFF00')
        self.assertEqual(self.style_of(out, '지운 글').find(HH + 'strikeout').get('shape'), 'SOLID')
        self.assertEqual(self.style_of(out, '홍길동').get('textColor'), '#CC0000')
        self.assertEqual(report['pictures'], 1)                            # 같은 그림은 한 번만 담는다
        self.assertEqual(len(list(root.iter(HP + 'pic'))), 2)
        self.assertEqual({p.find(HP + 'pos').get('treatAsChar') for p in root.iter(HP + 'pic')}, {'1'})
        self.assertEqual(len([p for tc in root.iter(HP + 'tc') for p in tc.iter(HP + 'pic')]), 1)
        borders = {b.get('id'): b.find(HH + 'topBorder').get('type') for b in header.iter(HH + 'borderFill')}
        self.assertIn(borders[cells['점선 안의 글'].get('borderFillIDRef')], ('DOT', 'DASH'))

    def test_every_row_and_column_has_a_size(self):
        for make in SAMPLES.values():
            _pdf, out, report = self.build(make)
            self.assertNotIn('unresolved', report)
            for root in self.sections(out)[0]:
                for tbl in root.iter(HP + 'tbl'):
                    for axis, total in (('row', 'rowCnt'), ('col', 'colCnt')):
                        single = {tc.find(HP + 'cellAddr').get(axis + 'Addr') for tr in tbl.findall(HP + 'tr') for tc in tr
                                  if tc.find(HP + 'cellSpan').get(axis + 'Span') == '1'}
                        self.assertEqual(len(single), int(tbl.get(total)))

    def test_sections_follow_paper_direction(self):
        _pdf, out, report = self.build(pdf_mixed)
        roots, _header = self.sections(out)
        self.assertEqual([r.find('.//' + HP + 'pagePr').get('landscape') for r in roots], ['WIDELY', 'NARROWLY', 'WIDELY'])
        self.assertEqual([r.find('.//' + HP + 'startNum').get('page') for r in roots], ['1', '2', '4'])
        self.assertEqual(report['sections'], 3)

    def test_covered_text_is_left_out_and_listed(self):
        def make(pymupdf):
            doc = pymupdf.open()
            page = doc.new_page()
            put(page, 60, 100, '옛 초안 글')
            page.draw_rect((50, 80, 300, 110), color=None, fill=(1, 1, 1))
            put(page, 60, 100, '새로 쓴 글')
            return doc
        _pdf, out, report = self.build(make)
        text = ''.join(t.text or '' for t in self.sections(out)[0][0].iter(HP + 't'))
        self.assertIn('새로 쓴 글', text)
        self.assertNotIn('옛 초안', text)
        self.assertEqual(report['covered_text'], [{'page': 1, 'lines': ['옛 초안 글']}])

    def test_two_columns_do_not_mix(self):
        def make(pymupdf):
            page = (doc := pymupdf.open()).new_page()
            for k in range(5):
                put(page, 60, 100 + 16 * k, f'왼쪽 단의 {k}째 줄에 쓴 글')
                put(page, 320, 92 + 16 * k, f'오른쪽 단 {k}째 줄에 쓴 글')
            return doc
        _pdf, out, _report = self.build(make)
        (root,), _header = self.sections(out)
        cells = [''.join(t.text or '' for t in tc.iter(HP + 't')) for tc in root.iter(HP + 'tc')]
        self.assertEqual([('왼쪽' in c, '오른쪽' in c) for c in cells if c.strip()], [(True, False), (False, True)])

    def test_shadow_and_double_drawing_become_one_text(self):
        def make(pymupdf):
            page = (doc := pymupdf.open()).new_page()
            put(page, 101, 101, '그림자 글', 20, color=(.7, .7, .7))
            put(page, 100, 100, '그림자 글', 20)
            put(page, 100, 200, '두 번 쓴 글')
            put(page, 100.2, 200, '두 번 쓴 글')
            return doc
        _pdf, out, _report = self.build(make)
        text = ''.join(t.text or '' for t in self.sections(out)[0][0].iter(HP + 't'))
        self.assertEqual((text.count('그림자 글'), text.count('두 번 쓴 글')), (1, 1))
        self.assertEqual(self.style_of(out, '그림자 글').find(HH + 'shadow').get('type'), 'DROP')
        self.assertIsNotNone(self.style_of(out, '두 번 쓴 글').find(HH + 'bold'))

    def test_rotated_text_becomes_a_described_picture(self):
        def make(pymupdf):
            page = (doc := pymupdf.open()).new_page()
            put(page, 100, 100, '바로 쓴 글')
            put(page, 100, 300, '돌려 쓴 글', rotate=90)
            return doc
        _pdf, out, report = self.build(make)
        self.assertEqual(report['rotated_text'], [{'page': 1, 'text': '돌려 쓴 글'}])
        notes = [c.text for c in self.sections(out)[0][0].iter(HP + 'shapeComment')]
        self.assertEqual(notes, ['돌려 쓴 글: 돌려 쓴 글'])

    def test_document_info_from_options(self):
        _pdf, out, _report = self.build(pdf_merged, '--title', '가상 제목', '--summary', '가상 요지', '--keywords', '하나, 둘')
        sys.path.insert(0, str(SCRIPTS))
        from hwpx_common import read_doc_info
        self.assertEqual(read_doc_info(out), {'title': '가상 제목', 'summary': '가상 요지', 'keywords': '하나, 둘'})

    def test_scanned_pdf_and_existing_output_stop(self):
        doc = self.pymupdf.open()
        doc.new_page().draw_circle((200, 200), 50, fill=RED)
        pdf, out = self.dir / '스캔.pdf', self.dir / '있음.hwpx'
        doc.save(pdf)
        done = tool('pdf_layout_hwpx.py', pdf, '-o', out, '--json')
        self.assertEqual(done.returncode, 3)
        self.assertIn('글자층', json.loads(done.stdout)['error'])
        self.assertFalse(out.exists())
        out.write_bytes(b'keep')
        pdf_merged(self.pymupdf).save(pdf)
        self.assertEqual(tool('pdf_layout_hwpx.py', pdf, '-o', out).returncode, 2)
        self.assertEqual(out.read_bytes(), b'keep')


class WithoutPyMuPDF(unittest.TestCase):
    def test_reason_and_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / '원본.pdf'
            pdf.write_bytes(b'%PDF-1.4')
            code = ('import sys; sys.modules["pymupdf"] = None; sys.path.insert(0, sys.argv[1]); import pdf_layout_hwpx; '
                    'sys.exit(pdf_layout_hwpx.main(sys.argv[2:]))')
            done = subprocess.run([sys.executable, '-X', 'utf8', '-c', code, str(SCRIPTS), str(pdf), '--json'],
                                  capture_output=True, encoding='utf-8')
            self.assertEqual(done.returncode, 3, done.stderr)
            self.assertIn('PyMuPDF', json.loads(done.stdout)['error'])


if __name__ == '__main__':
    unittest.main()
