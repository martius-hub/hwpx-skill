"""다른 형식 원본 → Markdown → HWPX (source_to_hwpx.py)와 make_hwpx_blocks.py 의 HTML 표(병합 칸).

kordoc 이 없어도 돌도록 가짜 CLI(fixtures/fake_kordoc.cjs)를 KORDOC_BIN 으로 가리킨다.
진짜 kordoc 이 깔려 있으면 RealKordoc 이 표준 라이브러리로 만든 XLSX 를 실제로 바꿔 본다.
"""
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

MERGED_HTML = """<table>
<tr><th rowspan="2">구분</th><th colspan="2">2027년</th></tr>
<tr><td>본예산</td><td>추경</td></tr>
<tr><td>인건비</td><td>1,200</td><td>1,300</td></tr>
</table>"""


def run(script, *args, env=None):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=180, env=env)


def spans(hwpx):
    with zipfile.ZipFile(hwpx) as z:
        xml = z.read('Contents/section0.xml').decode('utf-8')
    return sorted((int(c), int(r)) for c, r in re.findall(r'<hp:cellSpan colSpan="(\d+)" rowSpan="(\d+)"/>', xml)
                  if (c, r) != ('1', '1'))


class HtmlTables(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_merged_cells_become_spans(self):
        spec = mhb.markdown_to_spec('# 예산\n\n' + MERGED_HTML + '\n\n끝 문단')
        table = next(b['table'] for b in spec['blocks'] if isinstance(b, dict) and 'table' in b)
        self.assertTrue(table['header_row'])
        self.assertEqual(table['rows'][0], [{'text': '구분', 'rowspan': 2}, {'text': '2027년', 'colspan': 2}])
        self.assertEqual(table['rows'][1], ['본예산', '추경'])
        self.assertEqual(spec['blocks'][-1], '끝 문단')
        md = self.dir / '원고.md'
        md.write_text('# 예산\n\n' + MERGED_HTML + '\n', encoding='utf-8')
        out = self.dir / '결과.hwpx'
        done = run('make_hwpx_blocks.py', md, out)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(spans(out), [(1, 2), (2, 1)])
        self.assertEqual(run('check_hwpx.py', out).returncode, 0)

    def test_th_outside_header_row_nested_table_and_ragged_rows(self):
        html = ('<table><tr><td>가</td><td>나</td><td>다</td></tr>'
                '<tr><th>항목</th><td>값<br>둘째 줄</td></tr>'
                '<tr><td colspan="3"><table><tr><td>안1</td><td>안2</td></tr><tr><td>안3</td></tr></table></td></tr>'
                '</table>뒤 글')
        spec = mhb.markdown_to_spec(html)
        table = spec['blocks'][0]['table']
        self.assertNotIn('header_row', table)
        self.assertEqual(table['rows'][1], [{'text': '항목', 'bold': True, 'fill': True}, '값\n둘째 줄', ''])
        self.assertEqual(table['rows'][2], [{'text': '안1 안2\n안3', 'colspan': 3}])
        self.assertEqual(spec['blocks'][1], '뒤 글')
        self.assertEqual(mhb.validate_spec(spec), [])

    def test_export_md_round_trip_keeps_spans(self):
        spec = self.dir / 'spec.json'
        spec.write_text(json.dumps({'blocks': [{'table': {'header_row': True, 'rows': [
            [{'text': '구분', 'rowspan': 2}, {'text': '2027년', 'colspan': 2}], ['본예산', '추경'],
            ['인건비', '1,200', '1,300']]}}]}, ensure_ascii=False), encoding='utf-8')
        first, md, second = self.dir / 'a.hwpx', self.dir / 'a.md', self.dir / 'b.hwpx'
        self.assertEqual(run('make_hwpx_blocks.py', spec, first).returncode, 0)
        self.assertEqual(run('export_md.py', first, '-o', md).returncode, 0)
        self.assertIn('rowspan="2"', md.read_text(encoding='utf-8'))
        self.assertEqual(run('make_hwpx_blocks.py', md, second).returncode, 0)
        self.assertEqual(spans(first), spans(second))


@unittest.skipUnless(shutil.which('node'), 'requires Node.js for the fake kordoc CLI')
class SourceToHwpx(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.log = self.dir / 'calls.jsonl'
        self.source = self.dir / '원본.pdf'
        self.source.write_bytes(b'%PDF-1.4 fake')
        self.env = {k: v for k, v in os.environ.items() if k != 'KORDOC_OFFLINE'}
        self.env.update(KORDOC_BIN=str(FAKE), FAKE_KORDOC_LOG=str(self.log))

    def result(self, **extra):
        data = {'success': True, 'fileType': 'pdf', 'markdown': '# 예산 요약\n\n본문 문단\n\n' + MERGED_HTML}
        data.update(extra)
        path = self.dir / 'kordoc.json'
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return dict(self.env, FAKE_KORDOC_JSON=str(path))

    def call(self):
        return [json.loads(line) for line in self.log.read_text(encoding='utf-8').splitlines()][-1]

    def test_pdf_to_markdown_to_hwpx(self):
        out = self.dir / '결과.hwpx'
        done = run('source_to_hwpx.py', self.source, '-o', out, '--json', env=self.result())
        self.assertEqual(done.returncode, 0, done.stderr)
        report = json.loads(done.stdout)
        self.assertEqual((report['ok'], report['file_type'], report['ocr']), (True, 'pdf', {'used': False}))
        self.assertEqual((report['tables'], report['merged_cells']), (1, 2))
        md = self.dir / '결과.md'
        self.assertEqual(report['markdown'], str(md))
        self.assertIn('colspan="2"', md.read_text(encoding='utf-8'))
        self.assertEqual(spans(out), [(1, 2), (2, 1)])
        self.assertEqual(run('check_hwpx.py', out).returncode, 0)
        args = self.call()['args']
        self.assertEqual(args[1:3], ['--format', 'json'])
        self.assertNotIn('--ocr-mode', args)
        self.assertIsNone(self.call()['offline'])                     # 사용자 환경을 그대로

    def test_ocr_is_reported(self):
        warnings = [{'code': 'OCR_APPLIED', 'page': 1, 'message': 'OCR'},
                    {'code': 'OCR_APPLIED', 'page': 3, 'message': 'OCR'},
                    {'code': 'OCR_LOW_CONF', 'page': 3, 'message': '낮음'}]
        out = self.dir / '결과.hwpx'
        done = run('source_to_hwpx.py', self.source, '-o', out, '--json', '--ocr', 'on', '--offline',
                   env=self.result(warnings=warnings))
        self.assertEqual(done.returncode, 0, done.stderr)
        ocr = json.loads(done.stdout)['ocr']
        self.assertTrue(ocr['used'])
        self.assertEqual((ocr['pages'], ocr['low_confidence_pages']), ([1, 3], [3]))
        self.assertIn('원본과 대조', ocr['note'])
        call = self.call()
        self.assertEqual(call['args'][-2:], ['--ocr-mode', 'on'])
        self.assertEqual(call['offline'], '1')
        human = run('source_to_hwpx.py', self.source, '-o', out, '--force', env=self.result(warnings=warnings))
        self.assertIn('OCR 사용(쪽 1, 3)', human.stdout)

    def test_image_source_is_always_ocr_and_missing_text_layer_is_flagged(self):
        image = self.dir / '스캔.png'
        image.write_bytes(b'\x89PNG fake')
        done = run('source_to_hwpx.py', image, '--json', env=self.result(fileType='image', markdown='스캔 글'))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)['ocr']['pages'], [1])
        done = run('source_to_hwpx.py', self.source, '--json',
                   env=self.result(isImageBased=True, warnings=[{'code': 'NEEDS_OCR', 'page': 2, 'message': 'x'}]))
        ocr = json.loads(done.stdout)['ocr']
        self.assertFalse(ocr['used'])
        self.assertEqual(ocr['needs_ocr_pages'], [2])

    def test_md_only_and_unusable_image(self):
        env = self.result(markdown='본문\n\n![도표](images/원고/chart.emf)')
        md = self.dir / '원고.md'
        done = run('source_to_hwpx.py', self.source, '--md', md, '--md-only', env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(md.is_file())
        self.assertFalse(self.source.with_suffix('.hwpx').exists())
        out = self.dir / '그림.hwpx'
        done = run('source_to_hwpx.py', self.source, '-o', out, '--json', env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)['dropped_images'], ['images/원고/chart.emf'])
        self.assertIn('[그림: 도표]', run('verify_hwpx.py', out).stdout)

    def test_refusals(self):
        out = self.dir / '결과.hwpx'
        out.write_bytes(b'USER')
        done = run('source_to_hwpx.py', self.source, '-o', out, env=self.result())
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('--force', done.stderr)
        self.assertEqual(out.read_bytes(), b'USER')
        self.assertFalse(self.log.exists())
        hwp = self.dir / '양식.hwp'
        hwp.write_bytes(b'x')
        done = run('source_to_hwpx.py', hwp, env=self.result())
        self.assertEqual(done.returncode, 2)
        self.assertIn('convert_hwp.py', done.stderr)
        failed = dict(self.result(), FAKE_KORDOC_FAIL='깨진 PDF')
        done = run('source_to_hwpx.py', self.source, '-o', self.dir / 'x.hwpx', env=failed)
        self.assertEqual(done.returncode, 1)
        self.assertIn('깨진 PDF', done.stderr)
        self.assertFalse((self.dir / 'x.hwpx').exists())

    def test_without_kordoc(self):
        env = dict(self.env, KORDOC_BIN=str(self.dir / 'no-such-kordoc'), PATH=str(self.dir))
        done = run('source_to_hwpx.py', self.source, '-o', self.dir / 'x.hwpx', env=env)
        self.assertEqual(done.returncode, 3)
        self.assertIn('make_hwpx_blocks.py', done.stderr)


def minimal_xlsx(path):
    """표준 라이브러리로 병합 칸이 있는 XLSX 를 만든다(A1:A2, B1:C1 병합)."""
    def row(r, cells):
        return f'<row r="{r}">' + ''.join(
            f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>' for ref, text in cells) + '</row>'
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
             + row(1, [('A1', '구분'), ('B1', '2027년')]) + row(2, [('B2', '본예산'), ('C2', '추경')])
             + row(3, [('A3', '인건비'), ('B3', '1200'), ('C3', '1300')])
             + '</sheetData><mergeCells count="2"><mergeCell ref="A1:A2"/><mergeCell ref="B1:C1"/></mergeCells>'
             '</worksheet>')
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '</Types>')
        z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   f'xmlns:r="{rel}"><sheets><sheet name="예산" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml', sheet)


class RealKordoc(unittest.TestCase):
    def test_real_xlsx_keeps_merged_cells(self):
        import kordoc_bridge
        kordoc_bridge.find_kordoc.cache_clear()
        if kordoc_bridge.kordoc_unavailable():
            self.skipTest('kordoc not installed')
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / '예산.xlsx'
            minimal_xlsx(source)
            out = Path(tmp) / '예산.hwpx'
            done = run('source_to_hwpx.py', source, '-o', out, '--json', '--offline')
            self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
            report = json.loads(done.stdout)
            self.assertEqual((report['file_type'], report['merged_cells'], report['ocr']['used']), ('xlsx', 2, False))
            self.assertEqual(spans(out), [(1, 2), (2, 1)])
            self.assertTrue(json.loads(run('qa_hwpx.py', out).stdout)['ok'])


if __name__ == '__main__':
    unittest.main()
