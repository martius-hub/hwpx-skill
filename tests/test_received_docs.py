"""받은 문서(kordoc 출력 등) 보정: 패키지 구성 파일 보정, 긴 표를 흐름 표로, 잘리는 표 점검,
--origin 폴더 항목, 금액 '금' 오탐, 날짜 표기 자동 수정."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import page_review  # noqa: E402
from gonmun_lint import fix_dates, lint_text  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                          encoding='utf-8', timeout=300, env=dict(os.environ, PYTHONUTF8='1'))


def rewrite(src, dst, change=lambda name, data: data, drop=(), dirs=False):
    """src 를 다시 써서 dst 로. drop 이름은 빼고, change(name, bytes) 로 고치고, dirs 면 폴더 항목을 넣는다."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        seen = set()
        for info in zin.infolist():
            if info.filename in drop:
                continue
            folder = info.filename.rsplit('/', 1)[0] + '/' if '/' in info.filename else ''
            if dirs and folder and folder not in seen:
                seen.add(folder)
                zout.writestr(zipfile.ZipInfo(folder), b'')
            data = change(info.filename, zin.read(info.filename))
            kind = zipfile.ZIP_STORED if info.filename == 'mimetype' else zipfile.ZIP_DEFLATED
            zout.writestr(info.filename, data, compress_type=kind)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def make(self, spec, name):
        path = self.dir / f'{name}.json'
        path.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
        out = self.dir / f'{name}.hwpx'
        r = run('make_hwpx_blocks.py', path, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def qa(self, path, *extra):
        r = run('qa_hwpx.py', path, *extra)
        return json.loads(r.stdout)


def kordoc_like(src, dst):
    """kordoc 출력처럼: version.xml·settings.xml·manifest.xml 없음, content.hpf 에 문서 정보·settings 없음, 폴더 항목."""
    def change(name, data):
        if name == 'Contents/content.hpf':
            text = data.decode('utf-8')
            text = re.sub(r'<opf:title>.*?</opf:title>', '', text)
            text = re.sub(r'<opf:meta name="(?:creator|description|keyword)"[^>]*>.*?</opf:meta>', '', text)
            text = re.sub(r'<opf:item id="settings"[^>]*/>', '', text)
            return text.encode('utf-8')
        return data
    rewrite(src, dst, change, drop={'version.xml', 'settings.xml', 'META-INF/manifest.xml'}, dirs=True)


class RepairPackage(Base):
    def test_kordoc_output_becomes_valid_and_keeps_files(self):
        made = self.make({'title': '매뉴얼', 'blocks': ['업무 매뉴얼', '본문']}, 'made')
        got = self.dir / 'kordoc.hwpx'
        kordoc_like(made, got)
        before = self.qa(got)
        self.assertFalse(before['ok'])
        self.assertTrue(any('version.xml' in e for e in before['errors']))

        fixed = self.dir / 'fixed.hwpx'
        r = run('finalize_hwpx.py', got, '--repair-package', '-o', fixed, '--title', '업무 매뉴얼',
                '--summary', '업무 처리 절차', '--keywords', '매뉴얼,절차', '--json', self.dir / 'r.json')
        self.assertEqual(r.returncode, 0, r.stderr)
        action = json.loads((self.dir / 'r.json').read_text(encoding='utf-8'))['actions'][0]['repair_package']
        self.assertEqual(action['added'], ['version.xml', 'settings.xml', 'META-INF/manifest.xml'])
        self.assertIn('note', action)                       # rhwp 쪽 수 안내
        after = self.qa(fixed, '--official')
        self.assertTrue(after['ok'], after['errors'])
        official = next(a for a in after['advisory'] if a['name'] == 'official')['report']
        rules = {f['rule'] for f in official['findings']}
        self.assertFalse(rules & {'DOC_SUMMARY_MISSING', 'DOC_KEYWORD_MISSING'})

        with zipfile.ZipFile(made) as zm, zipfile.ZipFile(got) as zg, zipfile.ZipFile(fixed) as zf:
            names = zf.namelist()
            self.assertEqual(names[:2], ['mimetype', 'version.xml'])
            self.assertEqual(zf.infolist()[0].compress_type, zipfile.ZIP_STORED)
            for name in ('version.xml', 'settings.xml', 'META-INF/manifest.xml'):
                self.assertEqual(zf.read(name), zm.read(name))           # make_hwpx_blocks 와 같은 값
            for name in zg.namelist():                                   # 있던 파일은 그대로(문서 정보만 더함)
                if name != 'Contents/content.hpf':
                    self.assertEqual(zf.read(name), zg.read(name), name)
            hpf = zf.read('Contents/content.hpf').decode('utf-8')
        self.assertIn('<opf:title>업무 매뉴얼</opf:title>', hpf)
        self.assertIn('href="settings.xml"', hpf)
        self.assertIn('>매뉴얼, 절차</opf:meta>', hpf)
        self.assertTrue(self.qa(fixed, '--origin', got)['ok'])          # 폴더 항목이 빠져도 오류 아님

    def test_existing_parts_untouched_and_no_overwrite(self):
        made = self.make({'blocks': ['본문']}, 'whole')
        odd = self.dir / 'odd.hwpx'
        rewrite(made, odd, lambda n, d: d.replace(b'appVersion="12, 0, 0, 0"', b'appVersion="4.26.0"')
                if n == 'version.xml' else d)
        out = self.dir / 'out.hwpx'
        r = run('finalize_hwpx.py', odd, '--repair-package', '-o', out, '--json', self.dir / 'r.json')
        self.assertEqual(r.returncode, 0, r.stderr)
        action = json.loads((self.dir / 'r.json').read_text(encoding='utf-8'))['actions'][0]['repair_package']
        self.assertEqual((action['added'], action['content_hpf']), ([], []))
        self.assertEqual(action['app_version'], '4.26.0')
        with zipfile.ZipFile(odd) as a, zipfile.ZipFile(out) as b:
            self.assertEqual(a.read('version.xml'), b.read('version.xml'))
        self.assertEqual(run('finalize_hwpx.py', odd, '--repair-package').returncode, 2)
        self.assertEqual(run('finalize_hwpx.py', odd, '--repair-package', '-o', odd).returncode, 2)


LONG_ROWS = [['번호', '항목', '내용']] + [[str(i), f'항목 {i}', f'분개 내용 설명 {i}'] for i in range(1, 61)]
MID_ROWS = [['구분', '값']] + [[f'나{i}', str(i)] for i in range(1, 25)]
SHORT_ROWS = [['구분', '값']] + [[f'가{i}', str(i)] for i in range(1, 6)]
INLINE = (b'treatAsChar="0" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
          b'vertRelTo="PARA"')


def inline_tables(src, dst, lineseg=False):
    """make_hwpx_blocks 흐름 표를 받은 문서의 글자처럼 취급 표로 되돌린다."""
    def change(name, data):
        if name != 'Contents/section0.xml':
            return data
        data = data.replace(INLINE, INLINE.replace(b'treatAsChar="0"', b'treatAsChar="1"'))
        data = data.replace(b'repeatHeader="1"', b'repeatHeader="0"')
        data = data.replace(b'<hp:outMargin left="0" right="0" top="283" bottom="283"/>',
                            b'<hp:outMargin left="0" right="0" top="0" bottom="0"/>')
        if lineseg:   # 표를 품은 문단에 표 높이를 담은 줄 배치 캐시(한글 저장본처럼)
            data = data.replace(b'</hp:tbl><hp:t/></hp:run></hp:p>',
                                b'</hp:tbl><hp:t/></hp:run><hp:linesegarray><hp:lineseg textpos="0" vertpos="0" '
                                b'vertsize="99999" textheight="99999" baseline="85000" spacing="600" horzpos="0" '
                                b'horzsize="48188" flags="393216"/></hp:linesegarray></hp:p>')
        return data
    rewrite(src, dst, change)


class TableFlow(Base):
    def setUp(self):
        super().setUp()
        flow = self.make({'blocks': ['표 시험', {'table': {'rows': SHORT_ROWS, 'header_row': True}}, '가운데',
                                     {'table': {'rows': MID_ROWS, 'header_row': True}}, '다음',
                                     {'table': {'rows': LONG_ROWS, 'header_row': True}}, '끝.']}, 'flow')
        self.inline = self.dir / 'inline.hwpx'
        inline_tables(flow, self.inline, lineseg=True)

    def test_list_and_lint_find_tall_inline_table(self):
        tables = json.loads(run('table_flow_hwpx.py', self.inline, '--list').stdout)['tables']
        self.assertEqual([t['inline'] for t in tables], [True, True, True])
        self.assertGreater(tables[2]['ratio'], 1)
        lint = json.loads(run('layout_lint.py', self.inline, '--json').stdout)
        tall = [f for f in lint['findings'] if f['rule'] == 'inline_table_too_tall']
        self.assertEqual([f['address'] for f in tall], ['S0.T2'])
        self.assertIn('table_flow_hwpx.py', tall[0]['message'])

    def test_long_converts_only_tall_tables(self):
        out = self.dir / 'out.hwpx'
        r = run('table_flow_hwpx.py', self.inline, out, '--long')
        self.assertEqual(r.returncode, 0, r.stderr)
        report = json.loads(r.stdout)
        self.assertEqual([c['address'] for c in report['changed']], ['S0.T1', 'S0.T2'])
        self.assertTrue(all(c['header_rows'] == 1 for c in report['changed']))
        tables = {t['address']: t for t in json.loads(run('table_flow_hwpx.py', out, '--list').stdout)['tables']}
        self.assertTrue(tables['S0.T0']['inline'])                          # 짧은 표는 그대로
        self.assertFalse(tables['S0.T2']['inline'])
        self.assertTrue(tables['S0.T2']['repeat_header'])
        with zipfile.ZipFile(out) as z:
            sec = z.read('Contents/section0.xml').decode('utf-8')
        for tbl in re.findall(r'<hp:tbl [^>]*rowCnt="(?:25|61)".*?<hp:inMargin', sec, re.S):
            self.assertIn('textWrap="TOP_AND_BOTTOM"', tbl)
            self.assertIn('textFlow="BOTH_SIDES"', tbl)
            self.assertRegex(tbl, r'<hp:pos treatAsChar="0"[^>]*flowWithText="1"[^>]*horzRelTo="COLUMN"')
            self.assertIn('top="283" bottom="283"', tbl)
        self.assertEqual(sec.count('vertsize="99999"'), 1)                 # 바꾼 두 표의 캐시만 지움
        self.assertTrue(self.qa(out)['ok'])
        self.assertEqual(json.loads(run('layout_lint.py', out, '--json').stdout)['findings'], [])

    def test_tables_option_and_bad_addresses(self):
        out = self.dir / 'one.hwpx'
        r = run('table_flow_hwpx.py', self.inline, out, '--tables', 'S0.T0')
        self.assertEqual([c['address'] for c in json.loads(r.stdout)['changed']], ['S0.T0'])
        self.assertEqual(run('table_flow_hwpx.py', self.inline, self.dir / 'x.hwpx', '--tables', 'S0.T9').returncode, 2)
        self.assertFalse((self.dir / 'x.hwpx').exists())
        self.assertEqual(run('table_flow_hwpx.py', self.inline, self.inline, '--long').returncode, 1)
        by_option = self.dir / 'by-option.hwpx'
        r = run('table_flow_hwpx.py', self.inline, '--long', '-o', by_option)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)['saved'] and by_option.is_file())
        for bad in (['-o'], ['x.hwpx', '-o', 'y.hwpx'], ['-o', self.inline], ['-x', 'y.hwpx']):
            self.assertEqual(run('table_flow_hwpx.py', self.inline, '--long', *bad).returncode, 1, bad)
        dry = json.loads(run('table_flow_hwpx.py', self.inline, '--long', '--dry-run').stdout)
        self.assertFalse(dry['saved'])
        self.assertEqual(len(dry['changed']), 2)

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_overflow_found_then_gone(self):
        def review(doc, name):
            r = run('render_hwpx.py', doc, '--output-dir', self.dir / name, '--no-png', '--engine', 'rhwp')
            return json.loads(r.stdout)['page_review']['findings']
        before = [f for f in review(self.inline, 'r1') if f['code'] == 'table_overflow']
        self.assertEqual(len(before), 1)
        self.assertGreater(before[0]['overflow_mm'], 100)
        out = self.dir / 'out.hwpx'
        run('table_flow_hwpx.py', self.inline, out, '--long')
        codes = [f['code'] for f in review(out, 'r2')]
        self.assertNotIn('table_overflow', codes)
        self.assertNotIn('table_pushed_whole', codes)


class OverflowSvg(unittest.TestCase):
    def test_cell_clip_below_body(self):
        def svg(bottom):
            return ('<svg><defs><clipPath id="cell-clip-1"><rect x="10" y="100" width="50" height="20"/></clipPath>'
                    f'<clipPath id="cell-clip-2"><rect x="10" y="120" width="50" height="{bottom - 120}"/></clipPath>'
                    '</defs></svg>')
        body_bottom = 1000.0
        self.assertEqual(page_review.table_overflow_mm(svg(990), body_bottom), 0)
        self.assertAlmostEqual(page_review.table_overflow_mm(svg(1000 + 96 / 25.4 * 11), body_bottom), 11, 1)


class OriginFolders(Base):
    def test_folder_entries_are_not_files(self):
        made = self.make({'blocks': ['본문']}, 'plain')
        with_dirs = self.dir / 'dirs.hwpx'
        rewrite(made, with_dirs, dirs=True)
        report = self.qa(made, '--origin', with_dirs)
        self.assertTrue(report['ok'], report['errors'])


class MoneyGeum(unittest.TestCase):
    def rules(self, text):
        return [f['rule'] for f in lint_text(text)['findings'] if f['rule'].startswith('MONEY_GEUM')]

    def test_account_names_are_not_amounts(self):
        for text in ('정기적금 500,000,000', '외상매출금 1,000,000', '미수금 250,000,000', '| 예수금 | 1,000 |',
                     '선급금 3,000원'):
            self.assertEqual(self.rules(text), [], text)
        self.assertEqual(self.rules('금 13,500원'), ['MONEY_GEUM_SP'])
        self.assertEqual(self.rules('지급액: 일금 5,000원'), ['MONEY_GEUM_SP'])
        no_hangul = [f['rule'] for f in lint_text('미수금5,000원 정리')['findings']]
        self.assertNotIn('MONEY_NO_HANGUL', no_hangul)


class DateFix(Base):
    def test_rules(self):
        cases = {"'25.12.31.": '2025. 12. 31.', "'23.7월 시행": '2023년 7월 시행', '2014.07.10.': '2014. 7. 10.',
                 '2014.07.10 회의': '2014. 7. 10. 회의', '2014.7.10(목)': '2014. 7. 10.(목)',
                 "기간: '25.12.31.~'26.1.5.": '기간: 2025. 12. 31.∼2026. 1. 5.',
                 '2025. 3. 2.(월) ~ 3. 6.(금)': '2025. 3. 2.(월)∼3. 6.(금)', '09:00 ~ 18:00': '09:00∼18:00',
                 # 그대로 둘 것: 법령 연혁, 일정 줄, 수 범위, 빈 날짜 칸, 이미 맞는 날짜
                 '<개정 2014.07.10.>': None, "행사\t'25. 3. 1.": None, '1~2명': None,
                 '( 년 월 일 ~ 년 월 일)': None, '2025. 1. 6.': None}
        for src, want in cases.items():
            got, fixes = fix_dates(src)
            self.assertEqual(got, want or src, src)
            self.assertEqual(bool(fixes), want is not None, src)

    def test_fix_hwpx_reports_drift(self):
        doc = self.make({'blocks': ['날짜', "기간: '25.12.31.~'26.1.5.", "'23.7월부터", '회의 2014.07.10. 개최',
                                    {'table': {'header_row': True, 'widths': [11, 11, 78],
                                               'rows': [['일자', '구분', '내용'], ["'24.3.2.", '시작', '시작']]}}]},
                        'dates')
        out = self.dir / 'dates-fixed.hwpx'
        r = run('gonmun_lint.py', '--hwpx', doc, '--fix', out)
        self.assertEqual(r.returncode, 0, r.stderr)
        report = json.loads(r.stdout)
        self.assertTrue(report['saved'])
        self.assertIn({'address': 'S0.T0.R1.C0', 'before': "'24.3.2.", 'after': '2024. 3. 2.'}, report['fixes'])
        self.assertIn('grown', report['drift'])
        self.assertIn('S0.T0.R1.C0', [g['address'] for g in report['drift']['grown']])
        left = [f['rule'] for f in json.loads(run('gonmun_lint.py', '--hwpx', out).stdout)['findings']]
        self.assertFalse({'DATE_2DIGIT_YR', 'DATE_NO_SPACE', 'DATE_ZERO_PAD', 'TILDE_SPACE'} & set(left))
        self.assertTrue(self.qa(out, '--origin', doc)['ok'])
        self.assertNotEqual(run('gonmun_lint.py', '--hwpx', doc, '--fix', doc).returncode, 0)


if __name__ == '__main__':
    unittest.main()
