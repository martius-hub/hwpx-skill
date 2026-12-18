"""batch_fill 의 엑셀 명단·--jobs·--merge 와 hwpx_merge(같은 양식 합본)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import batch_fill  # noqa: E402
import hwpx_merge  # noqa: E402

MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=300,
                          env=dict(os.environ, PYTHONUTF8='1'))


def make_xlsx(path, sheets, shared=(), styles=None):
    """sheets: [(이름, 시트 xml 의 <sheetData> 안쪽)]. 엑셀이 쓰는 모양을 손으로 만든다."""
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr('xl/workbook.xml', f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>' + ''.join(
            f'<sheet name="{n}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, (n, _) in enumerate(sheets))
            + '</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels',
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(
                       f'<Relationship Id="rId{i + 1}" Type="{REL}/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                       for i in range(len(sheets))) + '</Relationships>')
        for i, (_, data) in enumerate(sheets):
            z.writestr(f'xl/worksheets/sheet{i + 1}.xml', f'<worksheet xmlns="{MAIN}"><sheetData>{data}</sheetData></worksheet>')
        if shared:
            z.writestr('xl/sharedStrings.xml', f'<sst xmlns="{MAIN}">' + ''.join(shared) + '</sst>')
        if styles:
            z.writestr('xl/styles.xml', styles)


class XlsxRoster(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_shared_strings_dates_numbers_and_empty_rows(self):
        path = self.dir / 'list.xlsx'
        styles = (f'<styleSheet xmlns="{MAIN}"><numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy&quot;년&quot; m&quot;월&quot;"/>'
                  '</numFmts><cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/>'
                  '<xf numFmtId="2"/></cellXfs></styleSheet>')
        shared = ['<si><t>성명</t></si>', '<si><t>생일</t></si>', '<si><t>점수</t></si>', '<si><t>입학</t></si>',
                  '<si><r><t>홍</t></r><r><t>길동</t></r><rPh sb="0" eb="1"><t>ホン</t></rPh></si>', '<si><t>비고</t></si>']
        data = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c>'
                '<c r="D1" t="s"><v>3</v></c><c r="E1" t="s"><v>5</v></c></row>'
                '<row r="2"><c r="A2" t="s"><v>4</v></c><c r="B2" s="1"><v>46365</v></c><c r="C2" s="3"><v>95</v></c>'
                '<c r="D2" s="2"><v>46082</v></c><c r="E2" t="inlineStr"><is><t> 장학생 </t></is></c></row>'
                '<row r="3"/>'
                '<row r="4"><c r="A4" t="str"><f>"김"&amp;"철수"</f><v>김철수</v></c><c r="C4"><v>87.5</v></c>'
                '<c r="E4" t="b"><v>1</v></c></row>')
        make_xlsx(path, [('명단', data)], shared, styles)
        rows = batch_fill.load_rows(str(path))
        self.assertEqual(rows, [
            {'성명': '홍길동', '생일': '2026. 12. 9.', '점수': '95', '입학': '2026. 3. 1.', '비고': '장학생'},
            {'성명': '김철수', '생일': '', '점수': '87.5', '입학': '', '비고': 'TRUE'}])

    def test_sheet_option(self):
        path = self.dir / 'two.xlsx'
        make_xlsx(path, [('안내', '<row r="1"><c r="A1" t="inlineStr"><is><t>메모</t></is></c></row>'),
                         ('참가자', '<row r="1"><c r="A1" t="inlineStr"><is><t>성명</t></is></c></row>'
                                    '<row r="2"><c r="A2" t="inlineStr"><is><t>이영희</t></is></c></row>')])
        self.assertEqual(batch_fill.load_rows(str(path), '참가자'), [{'성명': '이영희'}])
        with self.assertRaises(SystemExit) as cm:
            batch_fill.load_rows(str(path), '없는시트')
        self.assertIn('있는 시트: 안내, 참가자', str(cm.exception))


class MergeBatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        spec = self.dir / 'form.json'
        spec.write_text(json.dumps({'page_number': 'bottom_center', 'blocks': ['참가 신청서', {'table': {'rows': [
            ['성명', '○○'], ['학교', '○○']]}}, '신청인 ○○○ (인)']}, ensure_ascii=False), encoding='utf-8')
        self.form = self.dir / 'form.hwpx'
        self.assertEqual(run('make_hwpx_blocks.py', spec, self.form).returncode, 0)
        self.map = self.dir / 'map.json'
        self.map.write_text(json.dumps({'cells': {'S0.T0.R0.C1': '${성명}', 'S0.T0.R1.C1': '${학교}'},
                                        'replace': {'○○○': '${성명}'}}, ensure_ascii=False), encoding='utf-8')

    def test_xlsx_jobs_and_merge(self):
        roster = self.dir / 'list.xlsx'
        names = ['홍길동', '김철수', '이영희', '박민수', '최지우']
        rows = ''.join(f'<row r="{i + 2}"><c r="A{i + 2}" t="inlineStr"><is><t>{n}</t></is></c>'
                       f'<c r="B{i + 2}" t="inlineStr"><is><t>{n[0]}초</t></is></c></row>' for i, n in enumerate(names))
        make_xlsx(roster, [('Sheet1', '<row r="1"><c r="A1" t="inlineStr"><is><t>성명</t></is></c>'
                                      '<c r="B1" t="inlineStr"><is><t>학교</t></is></c></row>' + rows)])
        merged = self.dir / '합본.hwpx'
        r = run('batch_fill.py', self.form, roster, self.dir / 'out', '--map', self.map, '--jobs', 3,
                '--merge', merged)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rep = json.loads(r.stdout)
        self.assertEqual([Path(x['output']).name for x in rep['items']], [f'{i:03d}.hwpx' for i in range(1, 6)])
        self.assertTrue(rep['merge']['ok'], rep['merge'])
        self.assertEqual((rep['merge']['documents'], rep['merge']['sections']), (5, 5))
        with zipfile.ZipFile(merged) as z:
            secs = [z.read(f'Contents/section{i}.xml').decode('utf-8') for i in range(5)]
            header = z.read('Contents/header.xml').decode('utf-8')
            hpf = z.read('Contents/content.hpf').decode('utf-8')
            self.assertEqual(z.infolist()[0].filename, 'mimetype')
        self.assertIn('secCnt="5"', header)
        self.assertEqual(len(re.findall(r'<opf:itemref idref="section\d"', hpf)), 5)
        for name, sec in zip(names, secs):                  # 명단 차례 그대로
            self.assertIn(name, sec)
        for sec in secs[1:]:                                # 부마다 쪽 번호 1부터
            self.assertRegex(sec, r'<hp:startNum\b[^>]*page="1"')
        ids = [re.search(r'<hp:tbl\b[^>]*\sid="(\d+)"', s).group(1) for s in secs]
        self.assertEqual(len(set(ids)), 5)                  # 표 id 가 겹치지 않는다
        self.assertEqual(run('check_hwpx.py', merged).returncode, 0)

    def test_failed_row_skips_merge(self):
        roster = self.dir / 'list.csv'
        roster.write_text('성명,학교\n홍길동,가나초\n', encoding='utf-8')
        bad = self.dir / 'bad.json'
        bad.write_text(json.dumps({'cells': {'S0.T9.R0.C0': '${성명}'}}, ensure_ascii=False), encoding='utf-8')
        merged = self.dir / 'm.hwpx'
        r = run('batch_fill.py', self.form, roster, self.dir / 'out', '--map', bad, '--merge', merged)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertFalse(json.loads(r.stdout)['merge']['ok'])
        self.assertFalse(merged.exists())

    def test_merge_name_must_be_new(self):
        roster = self.dir / 'list.csv'
        roster.write_text('성명,학교\n홍길동,가나초\n', encoding='utf-8')
        merged = self.dir / 'm.hwpx'
        merged.write_bytes(b'old')
        r = run('batch_fill.py', self.form, roster, self.dir / 'out', '--map', self.map, '--merge', merged)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(merged.read_bytes(), b'old')


def rewrite(src, dst, change):
    """src 를 복사하며 change(이름, 글) 로 XML 글을 바꾼다."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w') as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename.endswith(('.xml', '.hpf')):
                data = change(info.filename, data.decode('utf-8')).encode('utf-8')
            zout.writestr(info, data)


class MergeStyles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        spec = self.dir / 'a.json'
        spec.write_text(json.dumps({'blocks': ['첫째 문서', '둘째 문단']}, ensure_ascii=False), encoding='utf-8')
        self.a = self.dir / 'a.hwpx'
        self.assertEqual(run('make_hwpx_blocks.py', spec, self.a).returncode, 0)

    def char_ids(self, header):
        return re.findall(r'<hh:charPr id="(\d+)"', header)

    def test_changed_style_is_added_and_refs_remapped(self):
        with zipfile.ZipFile(self.a) as z:
            header = z.read('Contents/header.xml').decode('utf-8')
        ref = re.search(r'charPrIDRef="(\d+)"', zipfile.ZipFile(self.a).read('Contents/section0.xml').decode()).group(1)
        n = len(self.char_ids(header))
        b = self.dir / 'b.hwpx'

        def change(name, text):           # 같은 번호의 글자 모양 크기를 바꾼다(채우기 도구가 모양을 바꾼 경우)
            if name == 'Contents/header.xml':
                return re.sub(rf'(<hh:charPr id="{ref}"[^>]*?height=")\d+', r'\g<1>2345', text, count=1)
            return text.replace('첫째 문서', '둘째 문서')
        rewrite(self.a, b, change)
        out = self.dir / 'ab.hwpx'
        info = hwpx_merge.merge_same_form([str(self.a), str(b)], str(out))
        self.assertEqual(info['added_styles'], {'charPr': 1})
        with zipfile.ZipFile(out) as z:
            h = z.read('Contents/header.xml').decode('utf-8')
            s0 = z.read('Contents/section0.xml').decode('utf-8')
            s1 = z.read('Contents/section1.xml').decode('utf-8')
        self.assertEqual(len(self.char_ids(h)), n + 1)
        self.assertIn(f'<hh:charProperties itemCnt="{n + 1}"', h)
        self.assertRegex(h, rf'<hh:charPr id="{n}"[^>]*height="2345"')
        self.assertIn(f'charPrIDRef="{ref}"', s0)
        self.assertNotIn(f'charPrIDRef="{ref}"', s1)
        self.assertIn(f'charPrIDRef="{n}"', s1)
        self.assertEqual(run('check_hwpx.py', out).returncode, 0)

    def test_different_form_is_refused(self):
        b = self.dir / 'b.hwpx'
        rewrite(self.a, b, lambda name, text: re.sub(r'(<hh:font id="0" face=")[^"]*', r'\g<1>궁서', text, count=1)
                if name == 'Contents/header.xml' else text)
        r = run('hwpx_merge.py', self.dir / 'ab.hwpx', self.a, b)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn('양식이 다릅니다', json.loads(r.stdout)['error'])
        self.assertFalse((self.dir / 'ab.hwpx').exists())

    def test_images_deduplicated_or_renamed(self):
        import base64
        png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
        (self.dir / 'p.png').write_bytes(png)
        spec = self.dir / 'img.json'
        spec.write_text(json.dumps({'blocks': ['그림', {'image': {'path': 'p.png', 'alt': '점'}}]}, ensure_ascii=False),
                        encoding='utf-8')
        a = self.dir / 'ia.hwpx'
        self.assertEqual(run('make_hwpx_blocks.py', spec, a).returncode, 0)
        same, other = self.dir / 'ib.hwpx', self.dir / 'ic.hwpx'
        rewrite(a, same, lambda n, t: t)
        with zipfile.ZipFile(a) as zin, zipfile.ZipFile(other, 'w') as zout:
            for info in zin.infolist():
                data = zin.read(info.filename)
                zout.writestr(info, data + b'\0' if info.filename.startswith('BinData/') else data)
        out = self.dir / 'all.hwpx'
        r = run('hwpx_merge.py', out, a, same, other)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with zipfile.ZipFile(out) as z:
            bins = sorted(n for n in z.namelist() if n.startswith('BinData/'))
            refs = [re.findall(r'binaryItemIDRef="([^"]+)"', z.read(f'Contents/section{i}.xml').decode())
                    for i in range(3)]
            hpf = z.read('Contents/content.hpf').decode('utf-8')
        self.assertEqual(len(bins), 2)
        self.assertEqual(refs[0], refs[1])
        self.assertNotEqual(refs[0], refs[2])
        for ref in refs[2]:
            self.assertIn(f'id="{ref}"', hpf)
        self.assertEqual(run('check_hwpx.py', out).returncode, 0)


if __name__ == '__main__':
    unittest.main()
