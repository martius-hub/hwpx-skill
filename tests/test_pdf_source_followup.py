"""PDF 원본을 옮길 때의 두 가지: <u> 밑줄(make_hwpx_blocks.py)과 그림에 가려진 글(pdf_covered.py, source_to_hwpx.py).

시험용 PDF 는 PyMuPDF 로 그 자리에서 만든다(가상 내용). PyMuPDF 가 없으면 그 테스트만 건너뛴다.
"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / 'scripts'
FAKE = TESTS / 'fixtures' / 'fake_kordoc.cjs'
sys.path.insert(0, str(SCRIPTS))

import make_hwpx_blocks as mhb  # noqa: E402

HAS_PYMUPDF = bool(importlib.util.find_spec('pymupdf'))


def u(text, **more):
    return {'text': text, 'underline': True, **more}


class Underline(unittest.TestCase):
    def test_underline_and_bold_combinations(self):
        for md, runs in (
                ('<u>글</u>', [u('글')]),
                ('앞 <u>글</u> 뒤', [{'text': '앞 '}, u('글'), {'text': ' 뒤'}]),
                ('**<u>글</u>**', [u('글', bold=True)]),
                ('<u>**글**</u>', [u('글', bold=True)]),
                ('<u>앞 **가운데** 뒤</u>', [u('앞 '), u('가운데', bold=True), u(' 뒤')]),
                ('**앞 <u>가운데</u> 뒤**', [{'text': '앞 ', 'bold': True}, u('가운데', bold=True),
                                          {'text': ' 뒤', 'bold': True}]),
                ('**가 <u>나** 다</u>', [{'text': '가 ', 'bold': True}, u('나', bold=True), u(' 다')]),
                ('**금액 1**<u>**2**</u>', [{'text': '금액 1', 'bold': True}, u('2', bold=True)]),
                ('<U>글</U>', [u('글')]),
        ):
            self.assertEqual(mhb.md_inline(md), runs, md)

    def test_unpaired_and_escaped_tags_stay(self):
        for md, text in (('<u>짝 없음', '<u>짝 없음'), ('짝 없음</u>', '짝 없음</u>'), ('</u>거꾸로<u>', '</u>거꾸로<u>'),
                         (r'\<u>글\</u>', '<u>글</u>'), ('<u></u>빈 밑줄', '빈 밑줄')):
            self.assertEqual(mhb.md_inline(md), text, md)
        self.assertEqual(mhb.md_inline('<u>가 <u>나</u>'), [{'text': '<u>가 '}, u('나')])
        # 가린 이름·번호의 별은 밑줄 안에서도 그대로
        self.assertEqual(mhb.md_inline('<u>홍**</u>, 김**'), [u('홍**'), {'text': ', 김**'}])
        self.assertEqual(mhb.md_inline('<u>010-****-1234</u>'), [u('010-****-1234')])

    def test_code_fence_heading_list_and_end_mark(self):
        spec = mhb.markdown_to_spec('# <u>제목</u>\n\n```\n<u>코드</u>\n```\n\n## <u>1. 배경</u>\n\n- 항목\n\n본문 <u>글</u>\n\n끝.')
        self.assertEqual(spec['title'], '제목')
        self.assertIn('<u>코드</u>', spec['blocks'])
        self.assertIn({'text': '- 항목', 'level': 1}, spec['blocks'])          # 번호 소제목 아래 한 단계
        self.assertEqual(spec['blocks'][-1]['text'], [{'text': '본문 '}, u('글'), {'text': '  끝.'}])
        self.assertEqual(mhb.validate_spec(spec), [])
        spec = mhb.markdown_to_spec('**굵게\n<u>밑줄</u> 이어서**')
        self.assertNotIn('**', json.dumps(spec, ensure_ascii=False))

    def test_cells(self):
        self.assertEqual(mhb.md_cell('<u>글</u>'), u('글'))
        self.assertEqual(mhb.md_cell('**<u>가</u>**<br><u>**나**</u>'), {'text': '가\n나', 'bold': True, 'underline': True})
        self.assertEqual(mhb.md_cell('앞 <u>글</u>'), '앞 글')
        self.assertEqual(mhb.md_cell('**가 <u>나</u>**'), {'text': '가 나', 'bold': True})
        self.assertEqual(mhb.md_cell(r'\<u>글\</u>'), '<u>글</u>')

    def test_html_table_matches_markdown_table(self):
        html = ('<table><tr><td colspan="2"><u>전체</u></td></tr><tr><td>앞 <u>일부</u></td><td>&lt;u&gt;글자&lt;/u&gt;</td></tr>'
                '<tr><td><u>닫지 않음</td><td>닫기만</u></td></tr></table>')
        rows = mhb.html_table_block(html)['table']['rows']
        self.assertEqual(rows, [[u('전체', colspan=2)], ['앞 일부', '<u>글자</u>'], [u('닫지 않음'), '닫기만']])

    def test_hwpx_has_underline_char_shape(self):
        md = ('본문 <u>밑줄글</u> 보통글\n\n| 가 | 나 |\n|---|---|\n| <u>칸밑줄</u> | 앞 <u>일부</u> |\n\n'
              '<table><tr><td colspan="2"><u>표밑줄</u></td></tr><tr><td>다</td><td>라</td></tr></table>\n')
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / '원고.md', Path(tmp) / '결과.hwpx'
            source.write_text(md, encoding='utf-8')
            done = subprocess.run([sys.executable, str(SCRIPTS / 'make_hwpx_blocks.py'), str(source), str(out)],
                                  capture_output=True, encoding='utf-8')
            self.assertEqual(done.returncode, 0, done.stderr)
            with zipfile.ZipFile(out) as z:
                body = z.read('Contents/section0.xml').decode('utf-8')
                head = z.read('Contents/header.xml').decode('utf-8')
        self.assertNotRegex(body, r'&lt;/?u&gt;')
        shapes = dict(re.findall(r'<hh:charPr id="(\d+)".*?<hh:underline type="(\w+)"', head, re.S))
        kind = {text: shapes[cid] for cid, text in re.findall(r'charPrIDRef="(\d+)"><hp:t>([^<]*)</hp:t>', body)}
        self.assertEqual([kind[t] for t in ('밑줄글', '칸밑줄', '표밑줄')], ['BOTTOM'] * 3)
        self.assertEqual([kind[t] for t in ('본문 ', ' 보통글', '앞 일부', '다')], ['NONE'] * 4)


@unittest.skipUnless(HAS_PYMUPDF, 'requires PyMuPDF')
class CoveredText(unittest.TestCase):
    """쪽 하나에 글과 그림·채움을 차례로 놓고 가려진 글만 나오는지 본다."""

    def setUp(self):
        import pymupdf
        from PIL import Image
        self.mu = pymupdf
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=600, height=800)

        def png(mode, color):
            buf = io.BytesIO()
            Image.new(mode, (40, 40), color).save(buf, 'PNG')
            return buf.getvalue()
        self.solid, self.sheer = png('RGB', (200, 220, 240)), png('RGBA', (200, 220, 240, 120))

    def text(self, x, y, s, size=12, page=None, **kw):
        (page or self.page).insert_text((x, y), s, fontname='korea', fontsize=size, **kw)

    def image(self, box, stream=None, page=None, clip=None):
        page = page or self.page
        before = set(page.get_contents())
        page.insert_image(self.mu.Rect(box), stream=stream or self.solid, keep_proportion=False)
        if clip:                               # PDF 좌표(아래가 0)로 쓴 잘라내기 경로 연산자
            (xref,) = set(page.get_contents()) - before
            self.doc.update_stream(xref, b'q ' + clip + b' W n ' + self.doc.xref_stream(xref) + b' Q')

    def fill(self, box, opacity=1.0):
        self.page.draw_rect(self.mu.Rect(box), color=None, fill=(1, 1, 1), fill_opacity=opacity)

    def save(self):
        path = self.dir / '원본.pdf'
        self.doc.save(path)
        return path

    def covered(self):
        import pdf_covered
        scan = pdf_covered.scan(self.save())
        self.assertNotIn('unchecked', scan)
        return [(p['page'], p['lines']) for p in scan['covered_text']]

    def test_opaque_image_and_fill_cover_text(self):
        self.text(50, 100, '옛 초안 첫 줄')
        self.text(50, 120, '옛 초안 둘째 줄')
        self.image((40, 80, 300, 130))
        self.text(50, 110, '그림 위 새 글')
        self.text(50, 200, '흰 칸 아래 글')
        self.fill((40, 185, 300, 205))
        self.text(50, 300, '보이는 글')
        self.assertEqual(self.covered(), [(1, ['옛 초안 첫 줄', '옛 초안 둘째 줄', '흰 칸 아래 글'])])

    def test_transparent_things_do_not_cover(self):
        self.text(50, 100, '반투명 그림 아래')
        self.image((40, 80, 300, 110), self.sheer)
        self.text(50, 200, '반투명 채움 아래')
        self.fill((40, 185, 300, 205), 0.5)
        self.text(50, 300, '취소선 글')
        self.page.draw_rect(self.mu.Rect(45, 295, 200, 296), color=None, fill=(0, 0, 0))
        self.assertEqual(self.covered(), [])

    def test_cropped_image_covers_only_what_shows(self):
        self.text(50, 100, '그림 뒤 글')
        self.text(50, 200, '그림 설명')
        self.image((40, 80, 300, 220), clip=b'40 720 260 -50 re')       # 위에서 80~130 만 보임
        self.assertEqual(self.covered(), [(1, ['그림 뒤 글'])])

    def test_round_clip_and_round_fill(self):
        self.text(45, 95, '구석')                                        # 원 밖, 네모 안
        self.text(140, 180, '가운데')
        k = 55.2
        circle = (
                  f'260 620 m 260 {620 + k} {160 + k} 720 160 720 c {160 - k} 720 60 {620 + k} 60 620 c '
                  f'60 {620 - k} {160 - k} 520 160 520 c {160 + k} 520 260 {620 - k} 260 620 c h').encode()
        self.image((40, 80, 280, 280), clip=circle)
        self.text(310, 95, '모서리')
        self.text(400, 180, '한복판')
        self.page.draw_circle((420, 180), 95, color=None, fill=(1, 1, 1))
        self.assertEqual(self.covered(), [(1, ['가운데', '한복판'])])

    def test_ocr_layer_is_not_covered_text(self):
        self.text(50, 100, '숨긴 글자층', render_mode=3)
        self.image((0, 0, 600, 800))
        self.assertEqual(self.covered(), [])

    def test_partly_covered_line_reports_only_the_hidden_part(self):
        self.text(50, 100, '보임 숨김')
        self.image((78, 80, 300, 110))
        self.assertEqual(self.covered(), [(1, ['숨김'])])

    def test_rotated_page(self):
        self.text(50, 100, '가린 글')
        self.image((40, 80, 300, 110))
        self.text(50, 300, '보이는 글')
        self.page.set_rotation(90)
        self.assertEqual(self.covered(), [(1, ['가린 글'])])

    def drop(self, md):
        import pdf_covered
        return pdf_covered.drop(md, pdf_covered.scan(self.save()))

    def test_drop_removes_only_certain_lines(self):
        self.text(50, 100, '옛 초안 첫 줄')
        self.text(50, 120, '이어지는 둘째 줄')
        self.text(50, 140, '행사 개요')
        self.image((40, 80, 300, 150))
        self.text(50, 300, '행사 개요')
        self.text(50, 320, '보이는 글')
        md, kept = self.drop('## 행사 개요\n\n- **옛 초안** 첫 줄 <u>이어지는</u> 둘째 줄\n\n행사 개요\n\n보이는 글\n')
        self.assertEqual(md, '## 행사 개요\n\n행사 개요\n\n보이는 글\n')
        self.assertEqual([(k['page'], k['text']) for k in kept], [(1, '행사 개요')])

    def test_drop_keeps_visible_twin_even_if_draft_has_one(self):
        self.text(50, 100, '행사 개요')
        self.image((40, 80, 300, 110))
        self.text(50, 100, '행사 개요')
        md, kept = self.drop('행사 개요\n')
        self.assertEqual((md, len(kept)), ('행사 개요\n', 1))

    def test_drop_keeps_merged_table_and_whole_page_text(self):
        self.text(50, 100, '옛 제목')
        self.image((40, 80, 300, 110))
        self.text(50, 300, '보이는 글')
        second = self.doc.new_page(width=600, height=800)
        self.text(50, 100, '스캔 글자층', page=second)
        self.image((0, 0, 600, 800), page=second)
        source = '옛 제목 보이는 글\n\n| 옛 제목 | 값 |\n|---|---|\n\n```\n옛 제목\n```\n\n스캔 글자층\n'
        md, kept = self.drop(source)
        self.assertEqual(md, source)
        self.assertEqual([k['text'] for k in kept], ['옛 제목', '스캔 글자층'])

    @unittest.skipUnless(shutil.which('node'), 'requires Node.js for the fake kordoc CLI')
    def test_source_to_hwpx_reports_and_drops(self):
        self.text(50, 100, '옛 초안 글')
        self.image((40, 80, 300, 110))
        self.text(50, 300, '보이는 글')
        source = self.save()
        answer = self.dir / 'kordoc.json'
        answer.write_text(json.dumps({'success': True, 'fileType': 'pdf', 'markdown': '옛 초안 글\n\n보이는 글'},
                                     ensure_ascii=False), encoding='utf-8')
        env = dict(os.environ, KORDOC_BIN=str(FAKE), FAKE_KORDOC_JSON=str(answer))

        def call(*args):
            return subprocess.run([sys.executable, str(SCRIPTS / 'source_to_hwpx.py'), str(source), *args],
                                  capture_output=True, encoding='utf-8', env=env)
        done = call('--json')
        report = json.loads(done.stdout)
        self.assertEqual(report['covered_text'], [{'page': 1, 'lines': ['옛 초안 글']}])
        self.assertNotIn('covered_text_kept', report)
        md = self.dir / '원본.md'
        self.assertEqual(md.read_text(encoding='utf-8'), '옛 초안 글\n\n보이는 글\n')
        self.assertIn('1쪽: 옛 초안 글', call('--force').stdout)
        report = json.loads(call('--force', '--json', '--drop-covered').stdout)
        self.assertEqual((report['covered_text'][0]['page'], report['covered_text_kept']), (1, []))
        self.assertEqual(md.read_text(encoding='utf-8'), '보이는 글\n')


class WithoutPyMuPDF(unittest.TestCase):
    def test_reports_not_checked(self):
        import pdf_covered
        saved = {k: sys.modules.get(k) for k in ('pymupdf', 'fitz')}
        sys.modules.update(pymupdf=None, fitz=None)
        try:
            scan = pdf_covered.scan(Path('없음.pdf'))
        finally:
            for k, v in saved.items():
                sys.modules.pop(k, None)
                if v is not None:
                    sys.modules[k] = v
        self.assertEqual(scan['covered_text'], [])
        self.assertIn('PyMuPDF', scan['unchecked'])
        self.assertEqual(pdf_covered.drop('글\n', scan), ('글\n', []))


if __name__ == '__main__':
    unittest.main()
