"""hangeul-gosu에서 옮겨 온 것: 아이콘 자료, 사진 정보 지우기, 용어 흔들림, 엔진 블록 전체 호출,
차례 쪽 번호, 칸 바탕 그림 비율·도형 안 글자 대비."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import photo_meta  # noqa: E402
import check_terms  # noqa: E402
import toc_pages  # noqa: E402
import typeset_checks  # noqa: E402

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


def run(script, *args):
    timeout = 600 if '--toc-pages' in args else 120
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=timeout,
                          env=dict(os.environ, PYTHONIOENCODING='utf-8'))


def has_node():
    return shutil.which('node') is not None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def diagrams(self, blocks, *flags, **spec):
        out = self.dir / 'out.hwpx'
        path = self.dir / 'spec.json'
        path.write_text(json.dumps(dict(output=str(out), blocks=blocks, **spec), ensure_ascii=False),
                        encoding='utf-8')
        result = run('hwpx_diagrams.py', path, *flags)
        return result, out


@unittest.skipIf(Image is None, 'Pillow 없음')
class PhotoMetaTest(unittest.TestCase):
    def photo(self, fmt):
        ex = Image.Exif()
        ex[0x0112] = 6
        ex[0x010F] = 'PhoneMaker'
        gps = ex.get_ifd(0x8825)
        gps[1] = 'N'
        buf = io.BytesIO()
        Image.new('RGB', (40, 20), 'red').save(buf, fmt, exif=ex.tobytes())
        return buf.getvalue()

    def test_jpeg_keeps_only_orientation(self):
        data = self.photo('JPEG')
        self.assertTrue(photo_meta.has_meta(data))
        self.assertTrue(typeset_checks.has_gps(data))
        clean = photo_meta.strip(data)
        self.assertFalse(photo_meta.has_meta(clean))
        self.assertFalse(typeset_checks.has_gps(clean))
        exif = dict(Image.open(io.BytesIO(clean)).getexif())
        self.assertEqual(exif, {0x0112: 6})
        self.assertIsNone(photo_meta.strip(clean))      # 두 번째는 뗄 것이 없다

    def test_png_and_unknown(self):
        clean = photo_meta.strip(self.photo('PNG'))
        Image.open(io.BytesIO(clean)).load()
        self.assertFalse(photo_meta.has_meta(clean))
        self.assertIsNone(photo_meta.strip(b'GIF89a....'))


class TermsTest(Base):
    TEXT = ('학급 문고를 운영한다.\n학급문고에 책을 둔다. 교실 문고 이용.\n'
            '독서 기록장과 독서 일지. 기록을 남긴다.\n')

    def test_groups_count_longest_match_once(self):
        terms = {'_설명': 'x', '독서 기록': ['독서 기록', '독서 일지', '기록']}
        used = dict(check_terms.check_groups(self.TEXT, terms))['독서 기록']
        self.assertEqual(used, [('독서 기록', 1), ('독서 일지', 1), ('기록', 1)])

    def test_spacing_with_particles(self):
        self.assertEqual(check_terms.check_spacing(self.TEXT), [('학급 문고', 1, '학급문고', 1)])

    def test_cli_exit_codes(self):
        doc = self.dir / 'a.txt'
        doc.write_text(self.TEXT, encoding='utf-8')
        terms = self.dir / 't.json'
        terms.write_text(json.dumps({'문고': ['학급 문고', '교실 문고']}, ensure_ascii=False), encoding='utf-8')
        result = run('check_terms.py', doc, terms, '--json')
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['terms'][0]['preferred'], '학급 문고')
        clean = self.dir / 'b.txt'
        clean.write_text('학급 문고를 운영한다.\n', encoding='utf-8')
        self.assertEqual(run('check_terms.py', clean).returncode, 0)


class DiagramsTest(Base):
    def test_icons_load(self):
        result, out = self.diagrams([{'type': 'org', 'top': ['위원회', '교장'],
                                      'children': [['실행', '할 일'], ['지원', '할 일']],
                                      'icons': ['users', 'book-open']}])
        self.assertEqual(result.returncode, 0, result.stderr)
        names = zipfile.ZipFile(out).namelist()
        self.assertTrue(any(n.startswith('BinData/') for n in names))

    def test_generic_blocks_and_check_marks(self):
        result, out = self.diagrams([
            {'type': 'rule_title', 'title': '결과 보고'},
            {'type': 'radial', 'center': '독서', 'items': [['가', '설명'], ['나', '설명'], ['다', '설명']]},
            ['keyline', '핵심 한 줄'],
            {'type': 'linechart', 'labels': ['3월', '6월'], 'series': [[40, 52]], 'caption': '[그림] 추이'},
            {'type': 'tiles', 'items': [['120', '권', '대출'], ['35', '회', '행사']], 'caption': '[그림] 숫자'},
            {'type': 'para', 'text': '참여율 [[확인: 12월 설문]], 인원 [[○○]]명'},
        ], fonts='basic', margins=[20, 20, 18, 18])
        self.assertEqual(result.returncode, 0, result.stderr)
        text = run(str(Path('gosu') / 'tools' / 'dumptext.py'), out).stdout.replace(' ', '')
        for want in ('결과보고', '핵심한줄', '[12월설문확인]', '[그림]숫자'):
            self.assertIn(want, text)
        self.assertNotIn('[[', text)

    def test_generic_errors_name_the_block(self):
        result, _ = self.diagrams([{'type': 'radial', 'nope': 1}])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('radial(center, items', result.stderr)
        result, _ = self.diagrams([{'type': 'no_such_block'}])
        self.assertIn('--parts', result.stderr)

    def test_parts_lists_engine_blocks(self):
        result = run('hwpx_diagrams.py', '--parts')
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ('radial(', 'likert(', 'answer_key(', 'slip('):
            self.assertIn(name, result.stdout)
        self.assertNotIn('\nsave(', result.stdout)


class TocPagesTest(Base):
    def test_walk_and_span(self):
        heads = [[1, 'Ⅰ', '추진 배경'], [2, '1', '필요성'], [1, 'Ⅱ', '추진 계획']]
        texts = ['표지', '차례Ⅰ.추진배경11.필요성1Ⅱ.추진계획2', 'Ⅰ추진배경1필요성', 'Ⅱ추진계획']
        self.assertEqual(toc_pages.toc_span(texts, heads), (1, 1))
        pages, miss = toc_pages.walk(texts, ['추진배경', '필요성', '추진계획'], 2)
        self.assertEqual((pages, miss), ([2, 2, 3], []))

    @unittest.skipUnless(has_node(), 'Node.js 없음(rhwp 렌더)')
    def test_fills_page_numbers(self):
        result, out = self.diagrams([
            {'type': 'cover', 'title': '계획', 'org': '기관', 'date': '2027. 2.'},
            {'type': 'toc'},
            {'type': 'chapter', 'num': 'Ⅰ', 'title': '추진 배경'},
            {'type': 'para', 'text': '본문.'},
            {'type': 'page_break'},
            {'type': 'chapter', 'num': 'Ⅱ', 'title': '추진 계획'},
        ], '--toc-pages')
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        if report['toc_pages'] == 'skipped':
            self.skipTest(report['toc_note'])
        state = json.loads(Path(str(out) + '.toc.json').read_text(encoding='utf-8'))
        self.assertEqual(state['pages'], {'0': 1, '1': 2})


HP = 'http://www.hancom.co.kr/hwpml/2011/paragraph'
HH = 'http://www.hancom.co.kr/hwpml/2011/head'
HC = 'http://www.hancom.co.kr/hwpml/2011/core'


@unittest.skipIf(Image is None, 'Pillow 없음')
class TypesetChecksTest(unittest.TestCase):
    def inspect(self, section_xml, image=None):
        header = ET.fromstring(
            f'<hh:head xmlns:hh="{HH}" xmlns:hc="{HC}"><hh:charProperties>'
            '<hh:charPr id="0" height="1000" textColor="#000000" shadeColor="none"/>'
            '<hh:charPr id="1" height="1000" textColor="#FFFFFF" shadeColor="none"/>'
            '</hh:charProperties><hh:borderFills>'
            '<hh:borderFill id="1"><hc:fillBrush><hc:imgBrush mode="TOTAL">'
            '<hc:img binaryItemIDRef="image1"/></hc:imgBrush></hc:fillBrush></hh:borderFill>'
            '</hh:borderFills></hh:head>')
        section = ET.fromstring(f'<hs:sec xmlns:hs="x" xmlns:hp="{HP}" xmlns:hc="{HC}">{section_xml}</hs:sec>')
        files = {'BinData/image1.png': image} if image else {}
        return typeset_checks.inspect_typesetting(header, [('section0.xml', section)],
                                                  {'image1': 'BinData/image1.png'}, files.get)

    def png(self, w, h):
        buf = io.BytesIO()
        Image.new('RGB', (w, h), 'white').save(buf, 'PNG')
        return buf.getvalue()

    def cell(self, w, h):
        return (f'<hp:p><hp:run><hp:tbl><hp:tr><hp:tc borderFillIDRef="1"><hp:subList/>'
                f'<hp:cellAddr colAddr="0" rowAddr="0"/><hp:cellSz width="{w}" height="{h}"/>'
                '</hp:tc></hp:tr></hp:tbl></hp:run></hp:p>')

    def test_cell_image_stretch(self):
        types = lambda r: [f['type'] for f in r['fix']]
        self.assertIn('cell_image_stretched', types(self.inspect(self.cell(20000, 10000), self.png(100, 100))))
        self.assertNotIn('cell_image_stretched', types(self.inspect(self.cell(20000, 10000), self.png(200, 100))))

    def test_text_on_shape_fill(self):
        shape = ('<hp:p><hp:run><hp:rect><hc:fillBrush><hc:winBrush faceColor="{fill}"/></hc:fillBrush>'
                 '<hp:drawText><hp:subList><hp:p><hp:run charPrIDRef="1"><hp:t>흰 글자</hp:t></hp:run></hp:p>'
                 '</hp:subList></hp:drawText></hp:rect></hp:run></hp:p>')
        low = [f for f in self.inspect(shape.format(fill='#F2F2F2'))['fix'] if f['type'] == 'low_contrast']
        self.assertEqual(len(low), 1)
        self.assertEqual(low[0].get('shape'), 1)
        self.assertFalse([f for f in self.inspect(shape.format(fill='#1F3864'))['fix'] if f['type'] == 'low_contrast'])


if __name__ == '__main__':
    unittest.main()
