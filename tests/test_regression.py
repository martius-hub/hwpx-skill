import html
import importlib.util
import io
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from render_hwpx import render_document
from hwpx_common import blank_png, png_size


def run(script, *args):
    command = [shutil.which('node') if script.endswith('.mjs') else sys.executable,
               str(SCRIPTS / script), *map(str, args)]
    return subprocess.run(command, capture_output=True, encoding='utf-8', timeout=30)


class Regression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # resvg 경로가 푼 TTF 글꼴을 사용자 캐시가 아니라 테스트 임시 폴더에 둔다
        cls.font_cache = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.font_cache.cleanup)
        environ = patch.dict(os.environ, {'HWPX_FONT_CACHE': cls.font_cache.name})
        environ.start()
        cls.addClassCleanup(environ.stop)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_ok(self, *args):
        result = run(*args)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result.stdout

    def make_example(self):
        spec = self.dir / 'spec.json'
        spec.write_text(json.dumps({'blocks': ['검토용 본문', {'table': {'rows': [['이름', '빈칸']]}}]}),
                        encoding='utf-8')
        doc = self.dir / 'original.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        return doc

    def test_make_hwpx_missing_fields_become_placeholders(self):
        # formal에서 org·subject, report에서 title·paragraphs가 빠져도 KeyError 없이 ○○로 채운다
        for spec in ({'doc_type': 'formal', 'paragraphs': ['1. 본문']},
                     {'doc_type': 'formal', 'org': '', 'subject': '  '},
                     {'doc_type': 'report'}):
            doc = self.dir / 'missing.hwpx'
            path = self.dir / 'missing.json'
            path.write_text(json.dumps(dict(spec, output=str(doc)), ensure_ascii=False), encoding='utf-8')
            self.run_ok('make_hwpx.py', path)
            with zipfile.ZipFile(doc) as z:
                section = ''.join(ET.fromstring(z.read('Contents/section0.xml')).itertext())
            self.assertIn('○○', section)
            if spec['doc_type'] == 'formal':
                self.assertIn('제목: ○○', section)

    def test_cli_help(self):
        for script in sorted(SCRIPTS.glob('*.py')) + sorted(SCRIPTS.glob('*.mjs')):
            if script.suffix == '.py' and '__main__' not in script.read_text(encoding='utf-8'):
                continue
            if script.suffix == '.mjs' and not shutil.which('node'):
                continue
            with self.subTest(script=script.name):
                output = self.run_ok(script.name, '--help')
                self.assertTrue(re.search(r'usage|사용', output, flags=re.I), output)

    def test_make_verify_and_fill(self):
        doc = self.make_example()
        source = doc.read_bytes()
        self.assertIn('검토용 본문', self.run_ok('verify_hwpx.py', doc))
        listing = self.run_ok('fill_cells_hwpx.py', 'inspect', doc)
        address = re.search(r'^(\S+)\s+\[칸\] 빈칸$', listing, re.M).group(1)
        data = self.dir / 'map.json'
        data.write_text(json.dumps({'cells': {address: '홍길동'}}), encoding='utf-8')
        filled = self.dir / 'filled.hwpx'
        refused = run('fill_cells_hwpx.py', 'fill', doc, filled, data)    # 이미 글자가 있는 칸은 막는다
        self.assertEqual(refused.returncode, 2, refused.stdout)
        self.assertIn('overwrite', refused.stderr)
        self.assertFalse(filled.exists())
        data.write_text(json.dumps({'cells': {address: '홍길동'}, 'overwrite': [address]}), encoding='utf-8')
        self.run_ok('fill_cells_hwpx.py', 'fill', doc, filled, data)
        self.assertIn('홍길동', self.run_ok('verify_hwpx.py', filled))
        self.run_ok('check_hwpx.py', filled, doc)
        self.assertEqual(doc.read_bytes(), source)

    def test_blocks_section_run_matches_title(self):
        spec = self.dir / 'title.json'
        spec.write_text(json.dumps({'blocks': [
            {'text': '운영 계획', 'align': 'center', 'size': 16, 'bold': True, 'font': 1}, '본문']}),
            encoding='utf-8')
        doc = self.dir / 'title.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        with zipfile.ZipFile(doc) as z:
            xml = z.read('Contents/section0.xml').decode('utf-8')
        first = re.search(r'<hp:p [^>]*>(.*?)</hp:p>', xml, re.S).group(1)
        refs = re.findall(r'<hp:run charPrIDRef="(\d+)">', first)
        self.assertIn('<hp:secPr', first)
        self.assertEqual(len(set(refs)), 1, refs)
        self.assertNotEqual(refs[0], '0')

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_keeps_svg_when_chrome_times_out(self):
        doc = self.make_example()
        output = self.dir / 'render'
        actual_run = subprocess.run

        def run_or_timeout(command, **kwargs):
            if command[0] == 'test-chrome':
                raise subprocess.TimeoutExpired(command[0], 120)
            return actual_run(command, **kwargs)

        with patch('render_hwpx._resvg_pngs', side_effect=RuntimeError('resvg off')), \
                patch('render_hwpx._find_chrome', return_value='test-chrome'), \
                patch('render_hwpx.subprocess.run', side_effect=run_or_timeout):
            report = render_document(doc, output, expected_pages=1, engine='rhwp')
        self.assertEqual(report['status'], 'partial')
        self.assertFalse(report['ok'])
        self.assertEqual(report['image_error']['stage'], 'chrome')
        self.assertIn('resvg off', report['image_error']['resvg'])
        self.assertTrue(report['page_count_check']['ok'])
        self.assertTrue(report['page_review'])
        self.assertTrue(Path(report['page_svgs'][0]).is_file())
        self.assertEqual(json.loads((output / 'render.json').read_text(encoding='utf-8')), report)

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_no_png_skips_images_keeps_review(self):
        doc = self.make_example()
        output = self.dir / 'render'
        with patch('render_hwpx._find_chrome', side_effect=AssertionError('no PNG step expected')), \
                patch('render_hwpx._resvg_pngs', side_effect=AssertionError('no PNG step expected')):
            report = render_document(doc, output, expected_pages=1, engine='rhwp', grid=True, png=False)
        self.assertTrue(report['ok'])
        self.assertEqual(report['page_images'], [])
        self.assertEqual(report['page_images_status'], 'skipped (--no-png)')
        self.assertEqual(report['grid']['status'], 'not_run')
        self.assertTrue(report['page_review'])
        self.assertTrue(Path(report['page_svgs'][0]).is_file())
        self.assertFalse(list(output.glob('*.png')))
        self.assertTrue(report['page_count_check']['ok'])

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_keeps_pdf_sha_when_raster_fails(self):
        doc = self.make_example()
        output = self.dir / 'render'
        actual_run = subprocess.run

        def fake_chrome(command, **kwargs):
            if command[0] == 'test-chrome':
                (output / 'document.pdf').write_bytes(b'PDF test sentinel')
                return subprocess.CompletedProcess(command, 0)
            return actual_run(command, **kwargs)

        with patch('render_hwpx._resvg_pngs', side_effect=RuntimeError('resvg off')), \
                patch('render_hwpx._find_chrome', return_value='test-chrome'), \
                patch('render_hwpx.subprocess.run', side_effect=fake_chrome), \
                patch('render_hwpx._rasterize', side_effect=RuntimeError('raster failed')):
            report = render_document(doc, output, engine='rhwp')
        self.assertEqual(report['status'], 'partial')
        self.assertEqual(report['image_error']['stage'], 'rasterize')
        self.assertIn('pdf_sha256', report)
        self.assertEqual(json.loads((output / 'render.json').read_text(encoding='utf-8')), report)

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_falls_back_to_resvg_without_chrome(self):
        # Chromium이 없으면 쪽 SVG를 resvg로 바로 PNG로 바꾼다(번들 글꼴은 TTF로 풀어 쓴다)
        output = self.dir / 'render'
        source = SCRIPTS.parent / 'templates' / 'press-release.hwpx'
        with patch('render_hwpx._find_chrome', return_value=None):
            report = render_document(source, output, engine='rhwp')
        self.assertEqual(report['status'], 'passed', report.get('image_error'))
        self.assertEqual(report['image_engine'], 'resvg')
        self.assertEqual(report['image_fallback']['stage'], 'chrome')
        self.assertNotIn('warnings', report)
        self.assertEqual(len(report['page_images']), report['pages'])
        from PIL import Image
        with Image.open(report['page_images'][0]) as image:
            self.assertEqual(max(image.size), 1600)
            dark = sum(image.convert('L').histogram()[:128])
        self.assertGreater(dark, 2000)  # 글자가 그려졌다(글꼴을 못 찾으면 선과 상자만 남는다)
        self.assertEqual(len(list(Path(self.font_cache.name).glob('*.ttf'))), 4)

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_resvg_warns_when_fonts_cannot_unpack(self):
        output = self.dir / 'render'
        with patch.dict(os.environ, {'HWPX_FONT_CACHE': str(self.dir / 'fonts')}), \
                patch.dict(sys.modules, {'fontTools.ttLib': None}), \
                patch('render_hwpx._find_chrome', return_value=None):
            report = render_document(self.make_example(), output, engine='rhwp')
        self.assertEqual(report['status'], 'passed')
        self.assertIn('fonttools[woff]', report['warnings'][-1])

    def test_text_review(self):
        doc = self.make_example()
        lock, revised = self.dir / 'locked.txt', self.dir / 'after.txt'
        lock.write_text('검토용 본문\n빈칸\n', encoding='utf-8')
        self.run_ok('check_locked.py', doc, lock)
        revised.write_text('검토용 수정 본문\n본문 (김하늘, 2022)\n참고문헌\n김하늘(2024). 예시.\n', encoding='utf-8')
        self.assertEqual(run('check_locked.py', revised, lock).returncode, 1)
        self.assertIn('바뀐 문단', self.run_ok('difftext.py', doc, revised))
        self.assertIn('참고문헌에 없는 인용 1', self.run_ok('check_refs.py', revised))

    def test_label_preview_and_budget(self):
        doc = self.make_example()
        original = doc.read_bytes()
        requests = self.dir / 'labels.json'
        right = {'label': '이름', 'direction': 'right'}
        requests.write_text(json.dumps([right]), encoding='utf-8')
        preview = json.loads(self.run_ok('fill_cells_hwpx.py', 'preview', doc, requests))
        self.assertTrue(preview['dry_run'])
        self.assertEqual(preview['labels'][0]['candidates'][0]['current_text'], '빈칸')
        requests.write_text(json.dumps([right, right]), encoding='utf-8')
        preview = run('fill_cells_hwpx.py', 'preview', doc, requests)
        self.assertEqual(preview.returncode, 2)
        self.assertIn('duplicate_target', preview.stdout)
        spec = self.dir / 'duplicate.json'
        spec.write_text(json.dumps({'blocks': [{'table': {'rows': [['이름', '첫칸'], ['이름', '둘째칸']]}}]}))
        other = self.dir / 'duplicate.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, other)
        requests.write_text(json.dumps([right]), encoding='utf-8')
        preview = run('fill_cells_hwpx.py', 'preview', other, requests)
        self.assertEqual(preview.returncode, 2)
        label = json.loads(preview.stdout)['labels'][0]
        self.assertEqual((label['status'], len(label['candidates'])), ('ambiguous', 2))
        self.assertEqual(doc.read_bytes(), original)
        rows = [{'unit_price': '12,550', 'unit_price_unit': '원', 'factors': [3, 2],
                 'amount': 75, 'amount_unit': '천원', 'round_digits': 0}]
        budget = self.dir / 'budget.json'
        budget.write_text(json.dumps(rows), encoding='utf-8')
        self.run_ok('budget_basis.py', budget)
        rows[0].pop('round_digits')
        budget.write_text(json.dumps(rows), encoding='utf-8')
        self.assertEqual(run('budget_basis.py', budget).returncode, 1)

    def test_school_specs(self):
        examples = SCRIPTS.parent / 'examples'
        for name, expected in [('school-worksheet.json', '학습 목표'),
                               ('school-formative.json', '관찰한 사실')]:
            with self.subTest(name=name):
                spec = json.loads((examples / name).read_text(encoding='utf-8'))
                doc = self.dir / spec['output']
                spec['output'] = str(doc)
                tmp_spec = self.dir / name
                tmp_spec.write_text(json.dumps(spec), encoding='utf-8')
                result = json.loads(self.run_ok('hwpx_diagrams.py', tmp_spec))
                self.assertEqual(result['lint'], 'OK')
                self.run_ok('verify_hwpx.py', doc)
                from review_text import read_text
                self.assertIn(expected, read_text(doc))

    def test_typeset_uses_separate_new_output(self):
        doc = self.make_example()
        source = doc.read_bytes()
        output = self.dir / 'typeset.hwpx'
        self.assertNotEqual(run('typeset.py', doc, '-o', output).returncode, 0)
        self.assertFalse(output.exists())
        report = json.loads(self.run_ok('typeset.py', doc, '-o', output, '--new-document'))
        self.assertTrue(report['applied'])
        self.run_ok('verify_hwpx.py', output)
        self.run_ok('check_hwpx.py', output)
        self.assertEqual(doc.read_bytes(), source)
        result = output.read_bytes()
        self.assertNotEqual(run('typeset.py', doc, '-o', output, '--new-document').returncode, 0)
        self.assertNotEqual(run('typeset.py', doc, '-o', doc, '--new-document').returncode, 0)
        self.assertEqual(output.read_bytes(), result)
        self.assertEqual(doc.read_bytes(), source)

    def test_fill_and_like_never_overwrite_source(self):
        doc = self.make_example()
        source = doc.read_bytes()
        pairs = self.dir / 'pairs.json'
        pairs.write_text(json.dumps([['검토용 본문', '바뀐 본문']], ensure_ascii=False), encoding='utf-8')
        same = doc.parent / '.' / doc.name          # 같은 파일을 다른 표기로
        self.assertNotEqual(run('fill_hwpx.py', doc, pairs, same).returncode, 0)
        self.assertEqual(doc.read_bytes(), source)
        content = self.dir / 'content.txt'
        content.write_text('# 제목\n본문\n', encoding='utf-8')
        self.assertNotEqual(run('like_hwpx.py', doc, content, same).returncode, 0)
        self.assertEqual(doc.read_bytes(), source)
        self.run_ok('like_hwpx.py', doc, content, self.dir / 'like.hwpx')

    def test_map_preflight_accepts_fill_hwpx_pairs(self):
        doc = self.make_example()
        pairs = self.dir / 'pairs.json'
        pairs.write_text(json.dumps([['검토용 본문', 'x']], ensure_ascii=False), encoding='utf-8')
        self.run_ok('map_preflight.py', 'check', '--map', pairs, doc)
        fixed = self.dir / 'fixed.json'
        pairs.write_text(json.dumps([['검토용  본문', 'x']], ensure_ascii=False), encoding='utf-8')
        self.assertEqual(run('map_preflight.py', 'check', '--map', pairs, doc, '--fix', fixed).returncode, 2)
        self.assertEqual(json.loads(fixed.read_text(encoding='utf-8')), [['검토용 본문', 'x']])

    def test_gantt_category_rows(self):
        spec = self.dir / 'gantt.json'
        out = self.dir / 'gantt.hwpx'
        spec.write_text(json.dumps({'output': str(out), 'blocks': [
            {'type': 'gantt', 'months': ['3', '4'], 'rows': [['준비', '협의체 구성', ['3']]]}]},
            ensure_ascii=False), encoding='utf-8')
        result = run('hwpx_diagrams.py', spec)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('gantt', result.stderr)

    def test_fill_hwpx_gate(self):
        doc = self.make_example()
        source = doc.read_bytes()
        pairs = self.dir / 'pairs.json'
        out = self.dir / 'filled.hwpx'
        pairs.write_text(json.dumps([['없는 문구', 'x']], ensure_ascii=False), encoding='utf-8')
        self.assertEqual(run('fill_hwpx.py', doc, pairs, out).returncode, 2)
        self.assertFalse(out.exists())                       # 게이트에 걸리면 아무것도 쓰지 않는다
        pairs.write_text(json.dumps([['검토용 본문', '바뀐 본문']], ensure_ascii=False), encoding='utf-8')
        self.run_ok('fill_hwpx.py', doc, pairs, out)
        self.assertIn('바뀐 본문', self.run_ok('verify_hwpx.py', out))
        self.run_ok('check_hwpx.py', out, doc)
        self.assertEqual(doc.read_bytes(), source)

    def test_templates_and_generators(self):
        root = SCRIPTS.parent / 'templates'
        names = sorted(p.name for p in root.iterdir() if p.is_dir() and p.name != 'base')
        standalone = {'yoyak', 'geomto', 'standard-forms'}     # 서식만 있거나 조립용이 아닌 폴더
        for name in names:
            with self.subTest(template=name):
                out = self.dir / f'{name}.hwpx'
                if name in standalone:
                    refused = run('build_hwpx.py', '--template', name, '--output', out)
                    self.assertNotEqual(refused.returncode, 0, refused.stdout)
                    self.assertFalse(out.exists())
                    continue
                self.run_ok('build_hwpx.py', '--template', name, '--output', out)
                self.run_ok('verify_hwpx.py', out)
                checked = run('check_hwpx.py', out)
                slots = re.findall(r'\{\{[^{}]+\}\}', checked.stdout)
                self.assertTrue(slots, f'{name}: 자리 표시가 없습니다')
                self.assertEqual(checked.returncode, 1, checked.stdout)   # 채우다 만 문서는 실패
                self.assertIn('채우지 않은 템플릿 자리', checked.stdout)
                self.assertNotIn('YYYY년', checked.stdout)              # 날짜 자리도 공문 꼴
                dump = run('map_preflight.py', 'dump', out).stdout
                keys = sorted(set(re.findall(r'\{\{[^{}]+\}\}', dump)))
                pairs = self.dir / f'{name}-pairs.json'
                pairs.write_text(json.dumps([[k, '○○'] for k in keys], ensure_ascii=False), encoding='utf-8')
                filled = self.dir / f'{name}-filled.hwpx'
                self.run_ok('fill_hwpx.py', out, pairs, filled)
                self.assertIn('확인 통과', self.run_ok('check_hwpx.py', filled, out))
        press = root / 'press-release.hwpx'
        self.run_ok('verify_hwpx.py', press)
        checked = run('check_hwpx.py', press)                # 자리 표시 견본이라 채우기 전에는 실패
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertIn('{{제목: 핵심 메시지}}', checked.stdout)
        with zipfile.ZipFile(press) as z:                     # 실제 기사·기관 글과 그림 이름이 남지 않는다
            body = z.read('Contents/section0.xml').decode('utf-8') + z.read('Preview/PrvText.txt').decode('utf-8')
        for word in ('행정안전부', '행안부', '원스톱', '하남시', '원본 그림의 이름'):
            self.assertNotIn(word, body)
        alts = [html.unescape(x) for x in re.findall(r'<hp:shapeComment>([^<]*)</hp:shapeComment>', body)]
        self.assertEqual(alts, ['기관 로고', '정부 슬로건', '대한민국 정책브리핑(www.korea.kr) 바로가기',
                                '정부 슬로건', '공공누리 제1유형(출처표시) 표시'])
        self.assertNotIn('대체텍스트를 확인할', checked.stdout)
        for args in [('gonmun.py', '--sample', '--output'), ('yoyak.py', '--sample', '-o'),
                     ('geomto.py', '--sample', '-o')]:
            with self.subTest(generator=args[0]):
                out = self.dir / (args[0] + '.hwpx')
                self.run_ok(*args, out)
                self.run_ok('verify_hwpx.py', out)
                self.run_ok('check_hwpx.py', out)
        sheet = self.dir / 'sheet.json'
        sheet.write_text(json.dumps({'title': '단원', 'scenes': [{'title': f'장면{i}', 'summary': '요약'}
                                                                 for i in range(3)]},
                                    ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'sheet.hwpx'
        self.run_ok('build_problem_answer_sheet.py', '--input-json', sheet, '--output', out)
        self.run_ok('check_hwpx.py', out)

    def test_hwpx_check_runs_tools_in_process_like_cli(self):
        spec = self.dir / 'pii.json'
        spec.write_text(json.dumps({'blocks': ['주민번호 900101-1234567, 연락처 010-1234-5678',
                                               {'table': {'rows': [['구분', '인원'], ['가', '10'], ['계', '11']]}},
                                               '○○ 확인']}, ensure_ascii=False), encoding='utf-8')
        doc = self.dir / 'pii.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        report = self.run_ok('hwpx_check.py', doc, '--letter')
        tools = SCRIPTS / 'gosu' / 'tools'
        for name, script, extra in (('structure', 'lint_hwpx.py', []), ('numbers', 'check_numbers.py', []),
                                    ('privacy', 'check_privacy.py', []), ('official', 'check_official.py', ['--letter'])):
            alone = subprocess.run([sys.executable, str(tools / script), str(doc), *extra],
                                   capture_output=True, encoding='utf-8', timeout=60)
            # 같은 프로세스 안에서 실행해도 따로 실행했을 때와 출력이 같다
            self.assertIn(f'##### {name} ({script}) #####\n' + (alone.stdout + alone.stderr).strip() + '\n', report)
        self.assertIn('900101-1234567', report)
        self.assertIn('금액·붙임·끝', report)
        text = subprocess.run([sys.executable, str(tools / 'dumptext.py'), str(doc), '--pics'],
                              capture_output=True, encoding='utf-8', timeout=60).stdout
        self.assertIn('▦ 구분 | 인원', text)

    def test_qa_letter_review_runs_official_once(self):
        doc = self.make_example()
        report = json.loads(self.run_ok('qa_hwpx.py', doc, '--official', '--letter', '--review'))
        names = [e['name'] for e in report['advisory']]
        self.assertNotIn('official-letter', names)
        review = next(e for e in report['advisory'] if e['name'] == 'review')
        self.assertIn('금액·붙임·끝', review['output'])
        only = json.loads(self.run_ok('qa_hwpx.py', doc, '--official', '--letter'))
        self.assertIn('official-letter', [e['name'] for e in only['advisory']])

    def test_checkers_on_generated_document(self):
        doc = self.make_example()
        self.run_ok('validate.py', doc)
        final = self.dir / 'final.hwpx'
        self.run_ok('finalize_hwpx.py', doc, '-o', final, '--strip-linesegarray')
        self.run_ok('fix_namespaces.py', final)
        self.run_ok('verify_hwpx.py', final)
        self.run_ok('hwpx_check.py', doc)
        self.run_ok('gonmun_lint.py', '--hwpx', doc)
        draft = self.dir / 'draft.md'
        draft.write_text('# 제목\n\n- 행사를 진행한다.\n', encoding='utf-8')
        result = run('munche_lint.py', draft)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DA_ENDING', result.stdout)

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_blocks_long_table_splits_across_pages(self):
        rows = [['번호', '내용']] + [[str(i), f'세부 {i}'] for i in range(1, 96)]
        spec = self.dir / 'long.json'
        spec.write_text(json.dumps({'blocks': ['앞 문단', {'table': {
            'widths': [20, 80], 'header_row': True, 'rows': rows}}, '뒤 문단']}), encoding='utf-8')
        doc = self.dir / 'long.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        with zipfile.ZipFile(doc) as z:
            xml = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('treatAsChar="0"', xml)  # 글자처럼 취급 표는 쪽에서 나뉘지 않는다
        self.assertIn('repeatHeader="1"', xml)
        out = self.dir / 'svg'
        report = json.loads(self.run_ok('rhwp_render.mjs', doc, out))
        self.assertGreaterEqual(len(report['svgs']), 3)
        texts = [(out / name).read_text(encoding='utf-8') for name in report['svgs']]
        self.assertEqual(sum(t.count('>세<') for t in texts), 95)
        for name, text in zip(report['svgs'], texts):
            self.assertIn('>번<', text, name)  # 머리 행이 쪽마다 되풀이된다

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_vendored_rhwp_version_matches_package(self):
        # render_hwpx.py turns the 0.7.x table workaround on or off from package.json
        from render_hwpx import _vendored_rhwp_version
        doc = self.make_example()
        out = self.dir / 'svg'
        report = json.loads(self.run_ok('rhwp_render.mjs', doc, out))
        self.assertEqual(report['rhwp_version'], _vendored_rhwp_version())

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_rhwp_render_adds_bundled_fonts_to_stacks(self):
        # 바탕 계열 목록에는 RHWP Public Batang을 설치된 바탕 뒤에 넣는다
        source = SCRIPTS.parent / 'templates' / 'press-release.hwpx'
        out = self.dir / 'svg'
        report = json.loads(self.run_ok('rhwp_render.mjs', source, out))
        self.assertEqual(report['bundled_fonts'],
                         ['RHWP Public Batang', 'Pretendard', 'NanumMyeongjo', 'RHWP Old Hangul'])
        svg = (out / report['svgs'][0]).read_text(encoding='utf-8')
        stacks = set(re.findall(r'font-family="([^"]*)"', svg))
        serif = [s for s in stacks if s.endswith(',serif')]
        sans = [s for s in stacks if s.endswith(',sans-serif')]
        self.assertTrue(serif and sans)
        for stack in serif:
            self.assertIn('&apos;바탕&apos;,&apos;RHWP Public Batang&apos;', stack)
            self.assertNotIn('NanumMyeongjo', stack)   # 굵은 글자에만 (보도자료에는 굵은 바탕 글자가 없다)
        for stack in sans:
            # 고딕은 Pretendard, 그 글꼴에 없는 기호(∼ 등)는 이모지 글꼴보다 먼저 바탕 대체 글꼴
            self.assertIn('&apos;Pretendard&apos;', stack)
            self.assertIn('&apos;RHWP Public Batang&apos;,&apos;Segoe UI Emoji&apos;', stack)
        html = (out / 'pages.html').read_text(encoding='utf-8')
        for family, weight, file in (('RHWP Public Batang', 400, 'RHWPPublicBatang-Regular.woff2'),
                                     ('Pretendard', 400, 'Pretendard-Regular.woff2'),
                                     ('Pretendard', 700, 'Pretendard-Bold.woff2'),
                                     ('NanumMyeongjo', 700, 'NanumMyeongjo-Bold.woff2'),
                                     ('RHWP Old Hangul', 400, 'RHWPOldHangul-Regular.woff2')):
            face = re.escape(f"@font-face{{font-family:'{family}';font-weight:{weight};src:url(")
            self.assertRegex(html, face + r'"[^"]*' + re.escape(file) + '"')

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_rhwp_render_old_hangul_and_gungsuh_fonts(self):
        # 옛한글 자모 글자는 rhwp가 목록 맨 앞에 둔 RHWP Old Hangul로, 궁서는 바탕 대체 글꼴로 그린다
        md = self.dir / 'old.md'
        md.write_text('# 옛한글\n\n나랏 말ᄊᆞ미 ᄒᆞᆫ글\n', encoding='utf-8')
        base = self.dir / 'old.hwpx'
        self.run_ok('make_hwpx_blocks.py', md, base)
        out = self.dir / 'svg-old'
        report = json.loads(self.run_ok('rhwp_render.mjs', base, out))
        svg = (out / report['svgs'][0]).read_text(encoding='utf-8')
        old = [t for t in re.findall(r'<text\b[^>]*>[^<]*</text>', svg) if re.search('[\u1100-\u11ff]', t)]
        self.assertTrue(old)
        for tag in old:
            # 목록 맨 앞은 옛한글 글꼴, 바탕 대체 글꼴은 요청 글꼴(함초롬바탕) 다음의 바탕 이름 뒤
            self.assertIn('font-family="&apos;RHWP Old Hangul&apos;,&apos;함초롬바탕&apos;,', tag)
            self.assertIn('&apos;바탕&apos;,&apos;RHWP Public Batang&apos;', tag)
        gungsuh = self.dir / 'gungsuh.hwpx'
        self.run_ok('replace_font.py', base, gungsuh, '--map', '함초롬바탕=궁서', '--map', '함초롬돋움=궁서')
        out = self.dir / 'svg-gungsuh'
        report = json.loads(self.run_ok('rhwp_render.mjs', gungsuh, out))
        stacks = set(re.findall(r'font-family="([^"]*)"', (out / report['svgs'][0]).read_text(encoding='utf-8')))
        stacks = {s for s in stacks if s.startswith('&apos;궁서&apos;')}
        self.assertTrue(stacks)
        for stack in stacks:
            self.assertIn('&apos;바탕&apos;,&apos;RHWP Public Batang&apos;', stack)

    def test_rhwp_render_adds_serif_bold_substitute(self):
        # 굵은 바탕 계열 글자에만 나눔명조 Bold를 바탕 대체 글꼴 앞에 넣는다
        source = SCRIPTS.parent / 'assets' / 'problem-answer-reference.hwpx'
        out = self.dir / 'svg-bold'
        report = json.loads(self.run_ok('rhwp_render.mjs', source, out))
        tags = []
        for name in report['svgs']:
            tags += re.findall(r'<text\b[^>]*>', (out / name).read_text(encoding='utf-8'))
        serif = [t for t in tags if re.search(r'font-family="[^"]*,serif"', t)]
        bold = [t for t in serif if re.search(r'font-weight="(bold|[6-9]00)"', t)]
        self.assertTrue(bold)   # 이 문서의 바탕 계열 글자는 모두 굵다 (보통 굵기는 위 보도자료 테스트)
        for tag in bold:
            self.assertIn('&apos;바탕&apos;,&apos;NanumMyeongjo&apos;,&apos;RHWP Public Batang&apos;', tag)

    def test_vendored_notices_match_files(self):
        # 벤더링한 rhwp 버전·글꼴 파일이 THIRD_PARTY_NOTICES.md와 rhwp 글꼴 고지 목록에 맞는지
        notices = (SCRIPTS.parent / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
        vendor = SCRIPTS / 'vendor'
        version = json.loads((vendor / 'rhwp' / 'package.json').read_text(encoding='utf-8'))['version']
        self.assertIn(f'- Version: {version} (vendored from the official npm package `@rhwp/core@{version}`)',
                      notices)
        inventory = json.loads((vendor / 'rhwp' / 'notices' / 'assets' / 'fonts' / 'licenses'
                                / 'font-notices.json').read_text(encoding='utf-8'))
        expected = {f['file']: f['sha256'] for f in inventory['fonts']}
        fonts = sorted((vendor / 'fonts').glob('*.woff2'))
        self.assertTrue(fonts)
        for font in fonts:
            self.assertEqual(hashlib.sha256(font.read_bytes()).hexdigest(), expected.get(font.name), font.name)
            self.assertIn(f'scripts/vendor/fonts/{font.name}', notices)
            # 라이선스 파일 이름은 rhwp의 font-notices.json을 따른다(RHWP Old Hangul → SourceHanSerifK-OFL.txt)
            licenses = next(f['licenseFiles'] for f in inventory['fonts'] if f['file'] == font.name)
            for license_file in licenses:
                self.assertTrue((vendor / 'fonts' / license_file).is_file(), (font.name, license_file))

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_convert_hwp_with_rhwp(self):
        source = Path(__file__).with_name('fixtures') / 'labor_template.hwp'
        before = source.read_bytes()
        out = self.dir / 'labor.hwpx'
        self.run_ok('convert_hwp.py', source, '-o', out)
        self.assertIn('근로', self.run_ok('verify_hwpx.py', out))
        self.run_ok('check_hwpx.py', out)
        self.assertNotEqual(run('convert_hwp.py', source, '-o', source).returncode, 0)
        self.assertEqual(source.read_bytes(), before)

    def test_export_patch_keeps_whitespace_before_tables(self):
        # 표 바로 앞의 공백 글자(<hp:t>   </hp:t>)는 원본 문단의 일부다. 지우면 표가 밀려
        # 중첩 표가 있는 문서에서 쪽이 사라졌다(20쪽 → 18쪽).
        from hwpx_export_patch import normalize_exported_hwpx
        run_xml = (b'<hp:run charPrIDRef="0"><hp:t>   </hp:t><hp:tbl id="1" rowCnt="1" colCnt="1"/>'
                   b'</hp:run><hp:run charPrIDRef="0"><hp:t>\t</hp:t><hp:tbl id="2" rowCnt="1" colCnt="1"/></hp:run>')
        section = (b'<?xml version="1.0" encoding="UTF-8"?><hs:sec xmlns:hs="urn:s" xmlns:hp="urn:p">'
                   b'<hp:p>' + run_xml + b'</hp:p></hs:sec>')
        source = io.BytesIO()
        with zipfile.ZipFile(source, 'w') as z:
            z.writestr('Contents/section0.xml', section)
        out = self.dir / 'normalized.hwpx'
        normalize_exported_hwpx(source, out)
        with zipfile.ZipFile(out) as z:
            body = z.read('Contents/section0.xml')
        self.assertIn(b'<hp:t>   </hp:t><hp:tbl id="1"', body)
        self.assertIn(b'<hp:t>\t</hp:t><hp:tbl id="2"', body)

    def test_hwp2hwpx_with_python_hwpx(self):
        try:
            import hwpx  # noqa: F401  (python-hwpx)
        except ImportError:
            self.skipTest('python-hwpx not installed')
        source = Path(__file__).with_name('fixtures') / 'labor_template.hwp'
        before = source.read_bytes()
        out = self.dir / 'labor.hwpx'
        self.run_ok('hwp2hwpx.py', source, out)
        self.assertIn('근로', self.run_ok('verify_hwpx.py', out))
        self.run_ok('check_hwpx.py', out)
        self.assertNotEqual(run('hwp2hwpx.py', source, source).returncode, 0)
        self.assertEqual(source.read_bytes(), before)

    def test_convert_hwp_engine_choice(self):
        source = Path(__file__).with_name('fixtures') / 'labor_template.hwp'
        bad = run('convert_hwp.py', source, '-o', self.dir / 'x.hwpx', '--engine', 'nope')
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn('unknown engine', bad.stderr)
        import convert_hwp
        if convert_hwp._hancom_unavailable():
            # 직접 고른 엔진은 다른 엔진으로 넘어가지 않고 실패한다
            out = self.dir / 'hancom.hwpx'
            result = run('convert_hwp.py', source, '-o', out, '--engine', 'hancom')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('hancom 엔진을 쓸 수 없습니다', result.stderr)
            self.assertFalse(out.exists())
        if convert_hwp._python_hwpx_unavailable():
            self.skipTest('python-hwpx not installed')
        out = self.dir / 'ph.hwpx'
        report = json.loads(self.run_ok('convert_hwp.py', source, '-o', out, '--engine', 'python-hwpx', '--json'))
        self.assertEqual((report['engine'], report['skipped']), ('python-hwpx', []))
        self.assertIn('근로', self.run_ok('verify_hwpx.py', out))

    def test_convert_hwp_auto_falls_back_to_next_engine(self):
        import convert_hwp
        source = Path(__file__).with_name('fixtures') / 'labor_template.hwp'
        no_hancom = patch.dict(convert_hwp.UNAVAILABLE, {'hancom': lambda: 'test: no hancom'})
        no_vendor = patch.object(convert_hwp, 'RHWP_WASM', self.dir / 'missing.wasm')
        no_python_hwpx = patch.dict(convert_hwp.UNAVAILABLE, {'python-hwpx': lambda: 'test: no python-hwpx'})
        no_kordoc = patch.dict(convert_hwp.UNAVAILABLE, {'kordoc': lambda: 'test: no kordoc'})
        with no_hancom, no_vendor, no_python_hwpx, no_kordoc:      # 아무 엔진도 없으면 이유를 모두 알리고 아무것도 쓰지 않는다
            with self.assertRaises(convert_hwp.ConversionError) as caught:
                convert_hwp.convert_report(source, self.dir / 'none.hwpx')
        self.assertIn('git sparse-checkout add scripts/vendor', str(caught.exception))
        self.assertIn('test: no python-hwpx', str(caught.exception))
        self.assertFalse((self.dir / 'none.hwpx').exists())
        if convert_hwp._python_hwpx_unavailable():
            self.skipTest('python-hwpx not installed')

        def broken(source, staging):
            raise convert_hwp.ConversionError('test: python-hwpx broke')
        never = Mock(side_effect=AssertionError('rhwp must come after python-hwpx'))
        with no_hancom, patch.dict(convert_hwp.EXPORTERS, {'rhwp': never}), \
                patch.dict(convert_hwp.UNAVAILABLE, {'rhwp': lambda: None}):     # python-hwpx가 되면 rhwp는 부르지 않는다
            report = convert_hwp.convert_report(source, self.dir / 'first.hwpx')
        self.assertEqual((report['engine'], report['skipped']), ('python-hwpx', [['hancom', 'test: no hancom']]))
        never.assert_not_called()

        real_python_hwpx = convert_hwp.EXPORTERS['python-hwpx']
        with no_hancom, no_kordoc, patch.dict(convert_hwp.EXPORTERS, {'python-hwpx': broken, 'rhwp': real_python_hwpx}), \
                patch.dict(convert_hwp.UNAVAILABLE, {'rhwp': lambda: None}):     # 앞 엔진이 실패하면 다음 엔진으로 넘어간다
            report = convert_hwp.convert_report(source, self.dir / 'fb.hwpx')
        self.assertEqual(report['engine'], 'rhwp')
        self.assertEqual(report['skipped'], [['hancom', 'test: no hancom'], ['python-hwpx', '변환 실패: test: python-hwpx broke'],
                                             ['kordoc', 'test: no kordoc']])
        self.assertIn('근로', self.run_ok('verify_hwpx.py', self.dir / 'fb.hwpx'))

    def test_render_without_vendor_explains_sparse_checkout(self):
        import render_hwpx
        with patch.object(render_hwpx, 'RHWP_WASM', self.dir / 'missing.wasm'):
            report = render_hwpx._render_rhwp(SCRIPTS.parent / 'templates' / 'press-release.hwpx', self.dir / 'out')
        self.assertEqual(report['status'], 'not_run')
        self.assertIn('git sparse-checkout add scripts/vendor', report['message'])

    def test_hwp_converters_never_overwrite_existing_hwpx(self):
        fixture = Path(__file__).with_name('fixtures') / 'labor_template.hwp'
        source = self.dir / '양식.hwp'
        shutil.copyfile(fixture, source)
        default = self.dir / '양식.hwpx'
        explicit = self.dir / 'explicit.hwpx'
        user = b'USER FILE\n'
        cases = [('hwp2hwpx.py', (), ('--force',)), ('hwp2hwpx.py', (explicit,), (explicit, '--force'))]
        if shutil.which('node'):
            cases += [('convert_hwp.py', (), ('--force',)),
                      ('convert_hwp.py', ('-o', explicit), ('-o', explicit, '--force'))]
        try:
            import hwpx  # noqa: F401  (python-hwpx)
            have_hwpx = True
        except ImportError:
            have_hwpx = False
        for script, plain, forced in cases:
            target = explicit if explicit in plain else default
            with self.subTest(script=script, args=plain):
                target.write_bytes(user)
                result = run(script, source, *plain)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn('이미 있습니다', result.stderr)
                self.assertIn('--force', result.stderr)
                self.assertEqual(target.read_bytes(), user)
                if script == 'hwp2hwpx.py' and not have_hwpx:
                    continue
                self.run_ok(script, source, *forced)
                self.assertTrue(zipfile.is_zipfile(target))
                self.assertIn('근로', self.run_ok('verify_hwpx.py', target))
                target.unlink()

    def test_fill_hwpx_keeps_table_cells_apart(self):
        spec = self.dir / 'table.json'
        spec.write_text(json.dumps({'blocks': ['본문', {'table': {'rows': [['이름', '빈칸'], ['학년', '○학년']]}}]},
                                   ensure_ascii=False), encoding='utf-8')
        doc, out = self.dir / 'table.hwpx', self.dir / 'filled.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        pairs = self.dir / 'pairs.json'
        pairs.write_text(json.dumps([['○학년', '3학년']], ensure_ascii=False), encoding='utf-8')
        self.run_ok('fill_hwpx.py', doc, pairs, out)
        cells = dict(re.findall(r'^(S0\.T0\.R\d\.C\d)\s+\[칸\] (.*)$',
                                self.run_ok('fill_cells_hwpx.py', 'inspect', out), re.M))
        self.assertEqual(cells, {'S0.T0.R0.C0': '이름', 'S0.T0.R0.C1': '빈칸',
                                 'S0.T0.R1.C0': '학년', 'S0.T0.R1.C1': '3학년'})

    def test_fill_hwpx_inline_controls_and_preview(self):
        spec = self.dir / 'spec.json'
        spec.write_text(json.dumps({'blocks': ['검토용 본문 ○○']}, ensure_ascii=False), encoding='utf-8')
        made, doc = self.dir / 'made.hwpx', self.dir / 'controls.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, made)
        old_png = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x05\x00\x00\x00\x07'
                   b'\x08\x02\x00\x00\x00')                       # only the header is read
        with zipfile.ZipFile(made) as zin, zipfile.ZipFile(doc, 'w') as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == 'Contents/section0.xml':    # 한컴처럼 글 사이에 고정폭 빈칸
                    data = data.replace('<hp:t>검토용 본문 ○○</hp:t>'.encode(),
                                        '<hp:t>검토용<hp:fwSpace/>본문 ○○</hp:t>'.encode())
                zout.writestr(item, data)
            zout.writestr('Preview/PrvImage.png', old_png)
        pairs, out = self.dir / 'pairs.json', self.dir / 'filled.hwpx'
        pairs.write_text(json.dumps([['본문 ○○', '본문 홍길동']], ensure_ascii=False), encoding='utf-8')
        self.run_ok('fill_hwpx.py', doc, pairs, out)      # 빈칸 뒤 글도 찾는다
        with zipfile.ZipFile(out) as z:
            section = html.unescape(z.read('Contents/section0.xml').decode('utf-8'))
            preview = z.read('Preview/PrvText.txt').decode('utf-8')
            image = z.read('Preview/PrvImage.png')
        self.assertIn('<hp:t>검토용<hp:fwSpace/>본문 홍길동</hp:t>', section)   # 빈칸은 제자리
        self.assertIn('홍길동', preview)                  # 미리보기 글도 새 글
        self.assertNotIn('○○', preview)
        self.assertEqual(image, blank_png(*png_size(old_png)))   # 옛 그림 대신 같은 크기 흰 쪽
        self.run_ok('check_hwpx.py', out, doc)

    def make_cells_form(self):
        """표를 품은 문단에 자기 글자와 줄 배치 캐시, 원본 미리보기 그림이 있는 양식."""
        made, doc = self.make_example(), self.dir / 'form.hwpx'
        seg = '<hp:linesegarray><hp:lineseg textpos="0" vertpos="0" vertsize="1000" textheight="1000" ' \
              'baseline="850" spacing="600" horzpos="0" horzsize="42520" flags="393216"/></hp:linesegarray>'
        old_png = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x05\x00\x00\x00\x07'
                   b'\x08\x02\x00\x00\x00')
        with zipfile.ZipFile(made) as zin, zipfile.ZipFile(doc, 'w') as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == 'Contents/section0.xml':
                    xml = data.decode('utf-8')
                    xml = xml.replace('</hp:tbl><hp:t/></hp:run></hp:p>',
                                      f'</hp:tbl><hp:t>앵커 ○○</hp:t></hp:run>{seg}</hp:p>')
                    xml = xml.replace('<hp:t>빈칸</hp:t></hp:run></hp:p>',
                                      f'<hp:t>빈칸</hp:t></hp:run>{seg}</hp:p>')
                    data = xml.encode('utf-8')
                elif item.filename == 'Preview/PrvText.txt':
                    data = '비밀 원본 글'.encode()
                zout.writestr(item, data)
            zout.writestr('Preview/PrvImage.png', old_png)
        return doc, old_png

    def test_fill_cells_gate_writes_nothing_on_miss(self):
        doc, _ = self.make_cells_form()
        data, out = self.dir / 'map.json', self.dir / 'filled.hwpx'
        data.write_text(json.dumps({'cells': {'S0.T9.R0.C0': '없는 칸'}, 'replace': {'앵커 ○○': '앵커 홍길동'}},
                                   ensure_ascii=False), encoding='utf-8')
        result = run('fill_cells_hwpx.py', 'fill', doc, out, data)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('S0.T9.R0.C0', result.stderr)
        self.assertFalse(out.exists())                       # 부분 파일을 남기지 않는다
        result = run('fill_cells_hwpx.py', 'fill', doc, out, data, '--allow-unmatched')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('앵커 홍길동', self.run_ok('verify_hwpx.py', out))

    def test_fill_cells_preview_lineseg_and_newlines(self):
        doc, old_png = self.make_cells_form()
        listing = self.run_ok('fill_cells_hwpx.py', 'inspect', doc)
        address = re.search(r'^(\S+)\s+\[칸\] 빈칸$', listing, re.M).group(1)
        data, out = self.dir / 'map.json', self.dir / 'filled.hwpx'
        data.write_text(json.dumps({'cells': {address: '첫째 줄\n둘째 줄\n셋째 줄'}, 'overwrite': True,
                                    'replace': {'앵커 ○○': '앵커 홍길동'}}, ensure_ascii=False),
                        encoding='utf-8')
        self.run_ok('fill_cells_hwpx.py', 'fill', doc, out, data)
        listing = self.run_ok('fill_cells_hwpx.py', 'inspect', out)
        self.assertIn('[칸] 첫째 줄\n둘째 줄\n셋째 줄', listing)   # 줄 나눔으로, 공백으로 합치지 않음
        hp = '{http://www.hancom.co.kr/hwpml/2011/paragraph}'
        with zipfile.ZipFile(out) as z:
            root = ET.fromstring(z.read('Contents/section0.xml'))
            preview = z.read('Preview/PrvText.txt').decode('utf-8')
            image = z.read('Preview/PrvImage.png')
        anchor = next(p for p in root.iter(hp + 'p')
                      if p.find(f'.//{hp}tbl') is not None)
        self.assertIsNotNone(anchor.find(hp + 'linesegarray'))   # 표를 품은 문단은 캐시 유지
        cell_ps = [p for p in anchor.iter(hp + 'p') if p is not anchor]
        self.assertTrue(all(p.find(hp + 'linesegarray') is None for p in cell_ps))
        self.assertIn('홍길동', preview)
        self.assertNotIn('비밀 원본 글', preview)
        self.assertEqual(image, blank_png(*png_size(old_png)))   # 원본 썸네일 대신 흰 쪽
        self.assertIn('확인 통과', self.run_ok('check_hwpx.py', out, doc))

    def test_fill_cells_paragraph_newline_becomes_line_break(self):
        doc = self.make_example()
        data, out = self.dir / 'map.json', self.dir / 'filled.hwpx'
        data.write_text(json.dumps({'cells': {'S0.P0': '가\n나'}}, ensure_ascii=False), encoding='utf-8')
        self.run_ok('fill_cells_hwpx.py', 'fill', doc, out, data)
        with zipfile.ZipFile(out) as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('<hp:t>가<hp:lineBreak />나</hp:t>', section.replace('<hp:lineBreak/>', '<hp:lineBreak />'))
        self.run_ok('check_hwpx.py', out, doc)

    def test_make_hwpx_uses_bundled_skeleton_offline(self):
        import os
        home = self.dir / 'home'
        home.mkdir()
        spec, out = self.dir / 'make.json', self.dir / 'made.hwpx'
        spec.write_text(json.dumps({'output': str(out), 'title': '안내',
                                    'paragraphs': [{'text': '안내', 'style': 'title'}, '1. 목적']},
                                   ensure_ascii=False), encoding='utf-8')
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PATH='',
                   HTTPS_PROXY='http://127.0.0.1:9', HTTP_PROXY='http://127.0.0.1:9')
        result = subprocess.run([sys.executable, str(SCRIPTS / 'make_hwpx.py'), str(spec)],
                                capture_output=True, encoding='utf-8', timeout=60, env=env)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertFalse((home / '.cache').exists())      # 내려받지도 캐시하지도 않는다
        self.assertIn('확인 통과', self.run_ok('check_hwpx.py', out))

    def test_blocks_from_markdown(self):
        md = self.dir / '원고.md'
        md.write_text('# 겨울방학 **운영** 계획\n\n## 1. 목적\n\n1. 목적: 안전 확보\n  가. **안전교육** 강화\n'
                      '    1) 담임 지도\n- 글머리\n  - 하위\n\n'
                      '| 구분 | 비고 \\| 참고 |\n|:---:|---:|\n| **방학식** | 강당<br>2층 |\n| 개학식 |\n\n'
                      '<!-- pagebreak -->\n붙임 1. 일정표 1부.  끝.\n', encoding='utf-8')
        spec = json.loads(self.run_ok('make_hwpx_blocks.py', md, '--print-spec'))
        blocks = spec['blocks']
        self.assertEqual(spec['title'], '겨울방학 운영 계획')
        self.assertEqual(blocks[0]['align'], 'center')
        self.assertEqual(blocks[0]['text'][1], {'text': '운영', 'bold': True})
        levels = {b['text'] if isinstance(b['text'], str) else ''.join(r['text'] for r in b['text']): b['level']
                  for b in blocks if isinstance(b, dict) and 'level' in b}
        self.assertEqual(levels, {'1. 목적: 안전 확보': 0, '가. 안전교육 강화': 1, '1) 담임 지도': 2,
                                  '- 글머리': 0, '- 하위': 1})
        table = next(b['table'] for b in blocks if isinstance(b, dict) and 'table' in b)
        self.assertEqual(table['align'], ['center', 'right'])
        self.assertEqual(table['rows'], [['구분', '비고 | 참고'], [{'text': '방학식', 'bold': True}, '강당\n2층'],
                                         ['개학식', '']])
        self.assertIn({'page_break': True}, blocks)
        out = self.dir / 'md.hwpx'
        self.run_ok('make_hwpx_blocks.py', md, out)
        self.assertTrue(json.loads(self.run_ok('qa_hwpx.py', out))['ok'])
        listing = self.run_ok('fill_cells_hwpx.py', 'inspect', out)
        self.assertIn('[칸] 강당 / 2층', listing)

    def test_verify_rejects_compressed_mimetype(self):
        doc, bad = self.make_example(), self.dir / 'deflated.hwpx'
        with zipfile.ZipFile(doc) as zin, zipfile.ZipFile(bad, 'w') as zout:
            for item in zin.infolist():
                zout.writestr(item.filename, zin.read(item.filename), compress_type=zipfile.ZIP_DEFLATED)
        result = run('verify_hwpx.py', bad)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('ZIP_STORED', result.stdout)

    def test_qa_gate_reports_required_and_placeholders(self):
        spec = self.dir / 'qa_spec.json'
        spec.write_text(json.dumps({'blocks': ['담당: ○○○', {'table': {'rows': [['이름', '빈칸']]}}]},
                                   ensure_ascii=False), encoding='utf-8')
        doc, other = self.dir / 'doc.hwpx', self.dir / 'other.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        spec.write_text(json.dumps({'blocks': ['표 없는 문서']}, ensure_ascii=False), encoding='utf-8')
        self.run_ok('make_hwpx_blocks.py', spec, other)
        report = json.loads(self.run_ok('qa_hwpx.py', doc, '--official'))
        self.assertTrue(report['ok'])
        self.assertEqual([e['name'] for e in report['required']], ['verify', 'check'])
        self.assertEqual([e['name'] for e in report['advisory']], ['residue', 'official', 'budget'])
        self.assertEqual([h['text'] for h in report['holes']], ['담당: ○○○'])
        result = run('qa_hwpx.py', doc, '--origin', other)   # 표가 없는 문서와 비교하면 구조가 다르다
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report['ok'])
        self.assertTrue(any('구조' in e for e in report['errors']), report['errors'])

    def test_fill_hwpx_drops_lineseg_of_changed_paragraphs_only(self):
        from lxml import etree
        hp = '{http://www.hancom.co.kr/hwpml/2011/paragraph}'
        long_text, cell_text = '보도시점', '담당 부서'   # 캐시가 남아 있는 칸 문단 둘
        doc, out = self.dir / 'press.hwpx', self.dir / 'filled.hwpx'
        shutil.copy(SCRIPTS.parent / 'templates' / 'press-release.hwpx', doc)
        dump = self.run_ok('map_preflight.py', 'dump', doc)
        slots = sorted(set(re.findall(r'\{\{[^{}]+\}\}', dump)))
        self.assertGreater(len(slots), 20)                  # 실제 기사 글 대신 자리 표시만 있다
        pairs = self.dir / 'pairs.json'
        pairs.write_text(json.dumps([[long_text, '배포 시점'], [cell_text, '담당 부서·과']]
                                    + [[k, '○○'] for k in slots], ensure_ascii=False),
                         encoding='utf-8')
        report = json.loads(self.run_ok('fill_hwpx.py', doc, pairs, out))
        self.assertEqual(report['lineseg_removed'], 6)      # 두 칸 + 연락처 자리 넷(성명·전화 두 줄)

        def paragraphs(path):
            with zipfile.ZipFile(path) as z:
                root = etree.fromstring(z.read('Contents/section0.xml'))
            result = []
            for p in root.iter(hp + 'p'):
                text = ''.join((t.text or '') + ''.join(c.tail or '' for c in t)
                               for t in p.iter(hp + 't')
                               if next(t.iterancestors(hp + 'p'), None) is p)
                nested = next(p.iterdescendants(hp + 'p'), None) is not None
                result.append((text, nested, p.find(hp + 'linesegarray')))
            return result

        before, after = paragraphs(doc), paragraphs(out)
        self.assertEqual(len(before), len(after))
        changed = 0
        contacts = ('{{책임자 성명}}', '({{책임자 전화}})', '{{담당자 성명}}', '({{담당자 전화}})')
        for (old, _nested, old_ls), (new, _, new_ls) in zip(before, after):
            if old in (long_text, cell_text) + contacts:
                self.assertIsNotNone(old_ls)
                self.assertIsNone(new_ls, new)               # 바꾼 문단(본문·칸)은 캐시가 없다
                changed += 1
            elif old_ls is not None:                         # 바꾸지 않은 문단·표를 담은 문단은 그대로
                self.assertIsNotNone(new_ls, old)
                self.assertEqual(etree.tostring(old_ls), etree.tostring(new_ls))
        self.assertEqual(changed, 6)
        self.assertIn('VALID HWPX', self.run_ok('verify_hwpx.py', out))
        self.assertIn('확인 통과', self.run_ok('check_hwpx.py', out, doc))

    def test_render_warns_when_no_korean_font(self):
        import render_hwpx
        self.assertIsNone(render_hwpx._font_warning())  # 번들 글꼴이 있으면 경고하지 않는다
        with patch.object(render_hwpx, 'BUNDLED_FONTS', (self.dir / 'missing.woff2',)), \
                patch.object(render_hwpx.sys, 'platform', 'linux'), \
                patch.object(render_hwpx.shutil, 'which', return_value='/usr/bin/fc-list'), \
                patch.object(render_hwpx.subprocess, 'run') as fake:
            fake.return_value.stdout = 'DejaVu Sans\nLiberation Serif\n'
            self.assertIn('fonts-noto-cjk', render_hwpx._font_warning())
            fake.return_value.stdout = 'DejaVu Sans\nNoto Sans CJK KR\n'
            self.assertIsNone(render_hwpx._font_warning())

    def test_borderless_title_cell_beside_approval_box(self):
        out = self.dir / 'poomui.hwpx'
        self.run_ok('make_hwpx_blocks.py', SCRIPTS.parent / 'examples' / 'forms' / 'poomui.json', out)
        with zipfile.ZipFile(out) as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
            header = z.read('Contents/header.xml').decode('utf-8')
        first = section[section.index('<hp:tbl'):section.index('</hp:tbl>')]
        title = re.search(r'<hp:tc [^>]*borderFillIDRef="(\d+)"[^>]*>.*?</hp:tc>', first).group(0)
        self.assertIn('품 의 서', title)                     # 제목과 결재 상자가 한 표의 같은 줄
        self.assertIn('borderFillIDRef="1"', title[:200])   # 제목 칸은 테두리 없음
        self.assertIn('결', first)
        self.assertIn('height="2200"', header)              # 칸별 글자 크기(22pt)

    def test_form_examples_pass_qa(self):
        forms = SCRIPTS.parent / 'examples' / 'forms'
        names = sorted(p.stem for p in forms.glob('*.json')
                       if p.stem != 'quote-check' and not p.stem.endswith('-fields'))
        self.assertEqual(names, ['application', 'career-cert', 'compare', 'consent', 'employment-cert', 'gajeong',
                                 'invoice', 'jichul', 'labor-contract', 'minutes', 'poomui', 'press-agenda',
                                 'press-release', 'proxy', 'quote', 'resume', 'trip-report', 'trip-request'])
        for name in names:
            doc = self.dir / f'{name}.hwpx'
            self.run_ok('make_hwpx_blocks.py', forms / f'{name}.json', doc)
            report = json.loads(self.run_ok('qa_hwpx.py', doc))
            self.assertTrue(report['ok'], (name, report['errors']))
            self.assertTrue(report['holes_total'], name)       # 모르는 값은 ○○ 자리로 남는다
            lint = json.loads(self.run_ok('gonmun_lint.py', '--hwpx', doc, '--format', 'json'))
            doc_level = [f['rule'] for f in lint['findings'] if f.get('scope') == 'document']
            self.assertEqual(doc_level, [], name)               # 요지·키워드, 동의서 고지 4항목
        with zipfile.ZipFile(self.dir / 'quote.hwpx') as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('일금 ○○원정', section)
        self.run_ok('budget_basis.py', forms / 'quote-check.json')

    def test_blocks_table_width_position_heights(self):
        spec = self.dir / 'box.json'
        spec.write_text(json.dumps({'blocks': [
            {'table': {'width_mm': 78, 'position': 'right', 'widths': [8, 23, 23, 23],
                       'heights_mm': [None, 16],
                       'rows': [[{'text': '결\n재', 'rowspan': 2}, '담당', '검토', '승인'], ['', '', '']]}},
            {'table': {'rows': [['기본', '표']]}}]}, ensure_ascii=False), encoding='utf-8')
        doc = self.dir / 'box.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        with zipfile.ZipFile(doc) as z:
            root = ET.fromstring(z.read('Contents/section0.xml'))
        hp = '{http://www.hancom.co.kr/hwpml/2011/paragraph}'
        box, plain = root.iter(hp + 'tbl')
        self.assertEqual(box.find(hp + 'pos').get('horzAlign'), 'RIGHT')
        self.assertEqual(plain.find(hp + 'pos').get('horzAlign'), 'LEFT')
        mm = 7200 / 25.4
        self.assertAlmostEqual(int(box.find(hp + 'sz').get('width')) / mm, 78, delta=0.5)
        self.assertGreater(int(plain.find(hp + 'sz').get('width')), int(box.find(hp + 'sz').get('width')))
        heights = [int(tc.find(hp + 'cellSz').get('height')) for tc in box.iter(hp + 'tc')]
        self.assertAlmostEqual(heights[-1] / mm, 16, delta=0.5)   # 서명 행은 16mm
        self.assertGreater(heights[0], heights[-1])                # 두 행을 합친 '결재' 칸

    def test_budget_totals(self):
        rows = [{'item': 'A', 'unit_price': 120000, 'unit_price_unit': '원', 'factors': [3],
                 'amount': 360000, 'amount_unit': '원'},
                {'item': 'B', 'unit_price': 45501, 'unit_price_unit': '원', 'factors': [7],
                 'amount': 318507, 'amount_unit': '원'}]
        budget = self.dir / 'totals.json'
        def check(**totals):
            budget.write_text(json.dumps({'rows': rows, **totals}), encoding='utf-8')
            return run('budget_basis.py', budget)
        good = check(subtotal=678507, vat_rate=10, vat=67850, total=746357)   # 부가세 67,850.7 → 원 미만 버림
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        report = json.loads(good.stdout)
        self.assertTrue(report['ok'])
        self.assertEqual([(t['name'], t['status']) for t in report['totals']],
                         [('subtotal', 'passed'), ('vat', 'passed'), ('total', 'passed')])
        self.assertEqual(check(subtotal=678507, vat_rate=10, vat=67851, total=746358).returncode, 1)
        self.assertEqual(check(subtotal=678000, vat_rate=10, vat=67800, total=745800).returncode, 1)
        rows[1]['amount'], rows[1]['amount_unit'] = 318.507, '천원'
        self.assertEqual(check(subtotal=678507, vat_rate=10, vat=67850, total=746357).returncode, 2)

    # ---- kordoc(MIT)에서 옮긴 검수 규칙 ----
    def lint_json(self, script, path, code=0):
        result = run(script, path, '--json')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def rules(self, report):
        return {f['rule'] for f in report['findings']}

    def test_slop_and_logic_lints(self):
        draft = self.dir / 'ai.md'
        draft.write_text('# 개선 보고\n\n## 1. 추진배경\n- 급변하는 행정환경에 대응 필요\n\n'
                         '## 2. 현황 및 문제점\n- **문제점**\n  - 야간 단속 공백으로 상습 투기 반복\n\n'
                         '## 3. 개선방안\n- 결론적으로 주민 만족도 향상\n\n'
                         '## 4. 기대효과\n- 주민 체감도 높은 행정\n', encoding='utf-8')
        slop = self.lint_json('slop_lint.py', draft, 2)
        self.assertTrue({'SLOP_PIVOT', 'SLOP_ERA_CLICHE', 'SLOP_FEEL_GOOD'} <= self.rules(slop))
        logic = self.lint_json('logic_lint.py', draft)
        self.assertTrue({'LOGIC_BASIS_NO_FACT', 'LOGIC_PROBLEM_UNANSWERED', 'LOGIC_NO_HOW',
                         'LOGIC_EFFECT_VAGUE'} <= self.rules(logic), logic)
        doc = self.dir / 'ai.hwpx'
        self.run_ok('make_hwpx_blocks.py', draft, doc)
        self.assertEqual(self.rules(self.lint_json('logic_lint.py', doc)), self.rules(logic))  # 문단 단계도 되살린다
        draft.write_text('# 보고\n\n## 개선방안\n- 가\n\n## 세부 추진계획\n- 나\n\n## 추진일정\n- 2026. 3.\n',
                         encoding='utf-8')
        self.assertIn('LOGIC_NO_WHY', self.rules(self.lint_json('logic_lint.py', draft, 2)))
        draft.write_text('# 보고\n\n## 서론\n- 가\n', encoding='utf-8')
        self.assertIn('LOGIC_ESSAY_HEADING', self.rules(self.lint_json('logic_lint.py', draft, 2)))

    def test_budget_and_number_lints(self):
        draft = self.dir / 'budget.md'
        draft.write_text('- 강사비: 200,000원 × 2명 × 3회 = 1,300,000원\n'
                         '- 간식비: 5,000원 × 30명 = 150,000원\n'
                         '- 400,000원 × 2명 + 200,000원 × 3명 = 1,400,000원\n'
                         '- 장비 300달러\n\n'
                         '| 구분 | 금액 | 비율(%) |\n|---|---|---|\n| 합계 | 1,600 | 50 |\n'
                         '| 강사비 | 1,200 | 40 |\n| 간식비 | 300 | 10 |\n', encoding='utf-8')
        report = self.lint_json('budget_lint.py', draft, 1)
        calc = [f for f in report['findings'] if f['rule'] == 'BUDGET_CALC_MISMATCH']
        self.assertEqual(len(calc), 1)
        self.assertIn('= 1,200,000원', calc[0]['suggest'])
        total = [f for f in report['findings'] if f['rule'] == 'BUDGET_TOTAL_MISMATCH']
        self.assertEqual([f['suggest'] for f in total], ['1,600 → 1,500'])        # 비율 열은 더하지 않는다
        self.assertTrue({'BUDGET_WON_FIRST', 'BUDGET_RATE_MISSING'} <= self.rules(report))
        doc = self.dir / 'budget.hwpx'
        self.run_ok('make_hwpx_blocks.py', draft, doc)
        self.assertEqual(self.rules(self.lint_json('budget_lint.py', doc, 1)), self.rules(report))
        draft.write_text('예산은 총 218억원, 목표 300억원 이상. 인원 1,250명.\n\n| 구분 | 2025 | 2026 |\n'
                         '|---|---|---|\n| 예산 | 180억원 | 210억원 |\n| 인원 | 1,100명 | 1,250명 |\n'
                         '| 사업 | 12건 | 15건 |\n', encoding='utf-8')
        numbers = self.lint_json('number_lint.py', draft)
        self.assertEqual([r['match'] for r in numbers['review']], ['218억원'])

    def test_gonmun_lint_kordoc_rules(self):
        text = ('일시: 2026. 12. 10.(수) 14:00-16:00\n금13,500원(금일만삼천원), 금5,000원\n'
                '2026-07-18, 몇일, 금번, 컨텐츠, 학부형, 년도별 실적, 몇 년간, 2026년도\n'
                '<개정 2012.2.14> 연혁\n배포 ········ \'26. 10.\n붙임 계획서 1부.\n')
        source = self.dir / 'letter.txt'
        source.write_text(text, encoding='utf-8')
        result = run('gonmun_lint.py', '--file', source)
        self.assertEqual(result.returncode, 1, result.stderr)
        found = {(f['rule'], f['match']) for f in json.loads(result.stdout)['findings']}
        for expected in [('WEEKDAY_MISMATCH', '2026. 12. 10.(수)'), ('RANGE_DASH', '14:00-16:00'),
                         ('MONEY_HANGUL_MISMATCH', '금13,500원(금일만삼천원)'), ('MONEY_NO_HANGUL', '금5,000원'),
                         ('DATE_HYPHEN', '2026-07-18'), ('SPELLING_ERROR', '몇일'), ('PLAIN_LANGUAGE', '금번'),
                         ('LOANWORD_ERROR', '컨텐츠'), ('DISCRIMINATORY_TERM', '학부형'),
                         ('DUEUM_ERROR', '년도별'), ('BUNIM_SPACE', '붙임'), ('END_MARK_MISSING', '붙임')]:
            self.assertIn(expected, found)
        rules = {r for r, _ in found}
        self.assertNotIn('DATE_NO_SPACE', rules)      # 법령 연혁 표기
        self.assertNotIn('DATE_2DIGIT_YR', rules)     # 점선 뒤 일정 줄
        self.assertEqual([m for r, m in found if r == 'DUEUM_ERROR'], ['년도별'])
        spec = self.dir / 'letter.json'
        spec.write_text(json.dumps({'blocks': ['회의: ○○:○○', '붙임  계획서 1부.  끝.']}, ensure_ascii=False),
                        encoding='utf-8')
        doc = self.dir / 'letter.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        report = json.loads(self.run_ok('gonmun_lint.py', '--hwpx', doc))
        local = [f for f in report['findings'] if f.get('scope') != 'document']   # 문서 정보(요지·키워드) 지적 빼고
        self.assertEqual(local, [])      # .hwpx 도 2타 공백을 그대로 읽는다

    def test_generators_bind_date_spaces(self):
        spec = self.dir / 'date.json'
        spec.write_text(json.dumps({'blocks': ['회의 2026. 12. 10. 14:00 ~ 16:00 ○○실, 예산 3억 원']},
                                   ensure_ascii=False), encoding='utf-8')
        doc = self.dir / 'date.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        with zipfile.ZipFile(doc) as z:
            xml = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('2026.<hp:nbSpace/>12.<hp:nbSpace/>10.', xml)
        self.assertIn('14:00<hp:nbSpace/>~<hp:nbSpace/>16:00', xml)
        self.assertIn('3억<hp:nbSpace/>원', xml)
        checked = self.run_ok('check_hwpx.py', doc)
        self.assertIn('2026. 12. 10. 14:00 ~ 16:00 ○○실', checked)    # 묶음 빈칸 뒤 ○○ 도 찾는다
        self.assertIn('2026. 12. 10.', self.run_ok('verify_hwpx.py', doc))
        report = json.loads(self.run_ok('qa_hwpx.py', doc, '--review', '--writing'))
        self.assertEqual([e['name'] for e in report['advisory']], ['residue', 'review', 'budget', 'numbers', 'slop', 'logic'])

    def test_preview_normalized_labels(self):
        spec = self.dir / 'form.json'
        spec.write_text(json.dumps({'blocks': [{'table': {'rows': [['성   명 :', '        (인)'],
                                                                     ['금 액', '        원']]}}]},
                                   ensure_ascii=False), encoding='utf-8')
        doc = self.dir / 'form.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        requests = self.dir / 'labels.json'
        requests.write_text(json.dumps([{'label': '성명', 'direction': 'right'},
                                        {'label': '금액', 'direction': 'right'}], ensure_ascii=False),
                            encoding='utf-8')
        labels = json.loads(self.run_ok('fill_cells_hwpx.py', 'preview', doc, requests))['labels']
        self.assertEqual([e['status'] for e in labels], ['review', 'review'])
        self.assertEqual(labels[0]['label_match'], 'normalized')
        self.assertIn('(인)', labels[0]['candidates'][0]['notes'][0] + labels[0]['candidates'][0]['current_text'])
        self.assertTrue(any('단위' in n for n in labels[1]['candidates'][0]['notes']))

    def test_fill_fields_standard_forms(self):
        root = SCRIPTS.parent
        for name, form in (('gian', 'gian.hwpx'), ('gian-simple', 'gian-simple.hwpx')):
            with self.subTest(form=name):
                src = root / 'templates' / 'standard-forms' / form
                values = root / 'examples' / 'forms' / f'{name}-fields.json'
                fields = json.loads(self.run_ok('fill_fields_hwpx.py', 'inspect', src))['fields']
                self.assertEqual({f['name'] for f in fields},
                                 set(json.loads(values.read_text(encoding='utf-8'))))
                out = self.dir / f'{name}.hwpx'
                report = json.loads(self.run_ok('fill_fields_hwpx.py', 'fill', src, out, values))
                self.assertTrue(report['saved'], report)
                self.assertEqual(report['missed'], [])
                qa = json.loads(self.run_ok('qa_hwpx.py', out, '--origin', src))
                self.assertTrue(qa['ok'], qa['errors'])
        filled = {f['name']: f['value'] for f in
                  json.loads(self.run_ok('fill_fields_hwpx.py', 'inspect', self.dir / 'gian.hwpx'))['fields']}
        self.assertEqual(filled['제목'], '2026년 행정업무 자동화 시범사업 협조 요청')
        self.assertIn('\n', filled['본문'])                      # 줄바꿈은 lineBreak로 들어간다
        with zipfile.ZipFile(self.dir / 'gian.hwpx') as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
            preview = z.read('Preview/PrvText.txt').decode('utf-8', 'replace')
        self.assertIn('lineBreak', section)
        self.assertRegex(section, r'fieldBegin[^>]*name="제목"[^>]*dirty="1"|fieldBegin[^>]*dirty="1"[^>]*name="제목"')
        self.assertIn('시범사업', preview)
        self.assertEqual(filled['붙임'], '시범사업 계획서 1부.  끝.')
        texts = ''.join(re.findall(r'<hp:t>([^<]*)</hp:t>', section))
        self.assertEqual(texts.count('1부.  끝.'), 1)            # 고정 꼬리 없이 값에만 있다
        self.assertNotIn('<hp:t>  1부.  끝.</hp:t>', section)
        values = self.dir / 'bad.json'
        values.write_text(json.dumps({'없는이름': 'x'}, ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'bad.hwpx'
        result = run('fill_fields_hwpx.py', 'fill', root / 'templates' / 'standard-forms' / 'gian.hwpx', out, values)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse(out.exists())


    def test_privacy_number_patterns(self):
        text = self.dir / 'pii.txt'
        text.write_text('\n'.join([
            '주민번호 900101-1234567, 외국인 900101-5234567, 날짜 아님 991399-1234567',
            '카드 4111-1111-1111-1111 검증 틀림 4111-1111-1111-1112',
            '연락처 +82 10-1234-5678',
            '계좌: 신한은행 110-123-456789',
            '여권번호 M123A4567, 면허 11-12-123456-01',
            '사업자 220-81-62517, 검증 틀림 123-45-67890']), encoding='utf-8')
        result = run('gosu/tools/check_privacy.py', text)
        self.assertEqual(result.returncode, 1, result.stderr)    # 주민번호·카드번호는 반드시 지움
        out = result.stdout
        for found in ('900101-5234567', '4111-1111-1111-1111', '+82 10-1234-5678', '110-123-456789',
                      'M123A4567', '11-12-123456-01', '220-81-62517'):
            self.assertIn(found, out)
        for absent in ('991399-1234567', '4111-1111-1111-1112', '123-45-67890'):
            self.assertNotIn(absent + ' |', out)

    def make_spec_doc(self, blocks, name='doc.hwpx'):
        spec = self.dir / (name + '.json')
        spec.write_text(json.dumps({'blocks': blocks}, ensure_ascii=False), encoding='utf-8')
        doc = self.dir / name
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        return doc

    def test_redact_masks_numbers_and_rechecks(self):
        doc = self.make_spec_doc([
            '담당 홍길동(010-1234-5678, gildong@school.kr)', '주민등록번호 900101-1234567',
            {'table': {'rows': [['계좌', '신한은행 110-123-456789'], ['전화', '02-123-4567']]}},
            '문서번호 2026-12-1234567, 날짜 2026. 12. 11.'])
        dry = json.loads(self.run_ok('redact_hwpx.py', doc, '--dry-run'))
        self.assertEqual(dry['masked'], 5)
        out = self.dir / 'masked.hwpx'
        report = json.loads(self.run_ok('redact_hwpx.py', doc, out))
        self.assertTrue(report['saved'])
        self.assertEqual(report['remaining'], [])
        from doc_lines import lines
        text = '\n'.join(lines(str(out)))
        for gone in ('1234-5678', 'ildong@', '1234567,', '110-123-', '02-123-'):
            self.assertNotIn(gone, text.replace('2026-12-1234567,', ''))
        for kept in ('010-●●●●-5678', '900101-●●●●●●●', '2026-12-1234567', '456789'):
            self.assertIn(kept, text)
        with zipfile.ZipFile(out) as z:
            self.assertNotIn('1234-5678', z.read('Preview/PrvText.txt').decode('utf-8'))
        qa = json.loads(self.run_ok('qa_hwpx.py', out, '--origin', doc))
        self.assertTrue(qa['ok'], qa['errors'])
        only = json.loads(self.run_ok('redact_hwpx.py', doc, '--dry-run', '--rules', 'email'))
        self.assertEqual([f['rule'] for f in only['found']], ['email'])

    def test_redact_names_and_addresses(self):
        doc = self.make_spec_doc([
            '신청인 김민수는 서울특별시 강남구 테헤란로 123, 4층에 산다.',
            '이수아는 거래처 대표에게 연락했다. 교장 공모제 안내',
            {'table': {'rows': [['성명', '학년'], ['박서준', '3'], ['주무관', '최지우']]}}])
        plain = json.loads(self.run_ok('redact_hwpx.py', doc, '--dry-run'))
        self.assertEqual(plain['masked'], 0)          # 이름·주소는 켤 때만
        out = self.dir / 'named.hwpx'
        report = json.loads(self.run_ok('redact_hwpx.py', doc, out, '--names'))
        self.assertTrue(report['saved'], report)
        from doc_lines import lines
        text = '\n'.join(lines(str(out)))
        for kept in ('신청인 김●●는', '서울특별시 강남구 ●●●● ●●●, ●●에', '박●●', '최●●', '이수아는', '교장 공모제'):
            self.assertIn(kept, text)
        self.assertNotIn('민수', text)
        rules = {f['rule'] for f in report['found']}
        self.assertEqual(rules, {'name', 'address'})

    def test_integrity_catches_untouched_and_tag_changes(self):
        import integrity
        doc = self.make_spec_doc(['첫 문단', '둘째 문단'])
        with zipfile.ZipFile(doc) as z:
            items = [(n, z.read(n)) for n in z.namelist()]

        def rewrite(name, fn):
            out = self.dir / name
            with zipfile.ZipFile(out, 'w') as z:
                for n, d in items:
                    z.writestr(n, fn(n, d))
            return out

        same = rewrite('same.hwpx', lambda n, d: d)
        self.assertEqual(integrity.compare(doc, same, changed=set()), [])
        touched = rewrite('touched.hwpx', lambda n, d: d.replace(b'<', b' <', 1) if n == 'Contents/header.xml' else d)
        self.assertTrue(any('header.xml' in i for i in
                            integrity.compare(doc, touched, changed={'Contents/section0.xml'})))
        tagged = rewrite('tagged.hwpx', lambda n, d: d.replace(b'</hp:run>', b'</hp:run><hp:run/>', 1)
                         if n == 'Contents/section0.xml' else d)
        sec = {'Contents/section0.xml'}
        self.assertTrue(integrity.compare(doc, tagged, changed=sec, text_only=sec))
        self.assertEqual(integrity.compare(doc, tagged, changed=sec), [])
        broken = rewrite('broken.hwpx', lambda n, d: d[:-20] if n == 'Contents/section0.xml' else d)
        self.assertTrue(any('올바르지' in i for i in integrity.compare(doc, broken, changed=sec)))

    def test_para_insert_clones_same_marker_and_deletes(self):
        doc = self.make_spec_doc(['□ 추진 배경', '○ 학생 참여 확대 필요', '- 작년 참여율 40%', '□ 추진 일정',
                                  '○ 1차: 3월', {'table': {'rows': [['구분', '내용'], ['1차', '3월']]}}])
        listing = json.loads(self.run_ok('para_hwpx.py', doc, '--list'))
        by_text = {x['text']: x for x in listing}
        self.assertEqual(by_text['○ 1차: 3월']['marker'], '○')
        ops = self.dir / 'ops.json'
        ops.write_text(json.dumps([
            {'after': {'find': '1차: 3월'}, 'text': ['○ 2차: 5월', '- 결과 보고: 6월']},
            {'delete': {'find': '작년 참여율'}}], ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'para.hwpx'
        report = json.loads(self.run_ok('para_hwpx.py', doc, out, ops))
        self.assertEqual([x['text'] for x in report['inserted']], ['○ 2차: 5월', '- 결과 보고: 6월'])
        with zipfile.ZipFile(doc) as z:
            src = z.read('Contents/section0.xml').decode('utf-8')
        with zipfile.ZipFile(out) as z:
            sec = z.read('Contents/section0.xml').decode('utf-8')

        def para_pr(xml, text):
            return re.search(r'<hp:p [^>]*paraPrIDRef="(\d+)"(?:(?!</hp:p>).)*?<hp:t>' + re.escape(text), xml,
                             re.S).group(1)
        self.assertEqual(para_pr(sec, '○ 2차: 5월'), para_pr(src, '○ 1차: 3월'))
        self.assertEqual(para_pr(sec, '- 결과 보고: 6월'), para_pr(src, '- 작년 참여율 40%'))
        self.assertNotIn('작년 참여율', sec)
        from doc_lines import lines
        text = lines(str(out))
        self.assertLess(text.index('○ 1차: 3월'), text.index('○ 2차: 5월'))
        qa = json.loads(self.run_ok('qa_hwpx.py', out))
        self.assertTrue(qa['ok'], qa['errors'])
        bad = self.dir / 'bad-ops.json'
        bad.write_text(json.dumps([{'after': {'find': '추진'}, 'text': '○ x'}], ensure_ascii=False), encoding='utf-8')
        r = subprocess.run([sys.executable, str(SCRIPTS / 'para_hwpx.py'), str(doc), str(self.dir / 'no.hwpx'),
                            str(bad)], capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(r.returncode, 2)
        self.assertFalse((self.dir / 'no.hwpx').exists())

    def test_memo_manual_and_lint(self):
        doc = self.make_spec_doc(['2026-12-11 회의를 개최함', '금 13,500원 지급'])
        memos = self.dir / 'memos.json'
        memos.write_text(json.dumps([{'anchor': '회의를 개최함', 'text': '첫 줄\n둘째 줄'}], ensure_ascii=False),
                         encoding='utf-8')
        out = self.dir / 'memo.hwpx'
        report = json.loads(self.run_ok('memo_hwpx.py', doc, out, memos))
        self.assertEqual(report['placed'][0]['number'], 1)
        with zipfile.ZipFile(out) as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
            header = z.read('Contents/header.xml').decode('utf-8')
        self.assertIn('type="MEMO"', section)
        self.assertIn('<hp:t>둘째 줄</hp:t>', section)
        self.assertIn('fieldEnd', section)
        self.assertIn('memoPr', header)
        self.assertNotIn('memoShapeIDRef="0"', section)
        from doc_lines import lines
        self.assertEqual(lines(str(out))[:2], ['2026-12-11 회의를 개최함', '금 13,500원 지급'])   # 본문 글은 그대로
        lint = json.loads(self.run_ok('gonmun_lint.py', '--hwpx', out, '--format', 'json'))
        self.assertEqual(len([f for f in lint['findings'] if f.get('scope') != 'document']), 2)  # 메모 글은 검수 대상이 아니다
        out2 = self.dir / 'lint-memo.hwpx'
        report = json.loads(self.run_ok('memo_hwpx.py', doc, out2, '--lint'))
        self.assertEqual([p['anchor'] for p in report['placed']], ['2026-12-11', '금 1'])
        self.assertTrue(json.loads(self.run_ok('qa_hwpx.py', out2))['ok'])
        memos.write_text(json.dumps([{'anchor': '없는 문구', 'text': 'x'}], ensure_ascii=False), encoding='utf-8')
        out3 = self.dir / 'none.hwpx'
        self.assertEqual(run('memo_hwpx.py', doc, out3, memos).returncode, 2)
        self.assertFalse(out3.exists())

    def test_fill_cells_adds_rows(self):
        doc = self.make_spec_doc([{'table': {'header_row': True, 'rows': [['번호', '이름'], ['1', '']]}}])
        data, out = self.dir / 'rows.json', self.dir / 'rows.hwpx'
        data.write_text(json.dumps({'cells': {'S0.T0.R1.C1': '홍길동'},
                                    'rows': {'S0.T0': {'after': 1, 'values': [['2', '김철수'], ['3']]}}},
                                   ensure_ascii=False), encoding='utf-8')
        self.run_ok('fill_cells_hwpx.py', 'fill', doc, out, data)
        listing = self.run_ok('fill_cells_hwpx.py', 'inspect', out)
        self.assertRegex(listing, r'S0\.T0\.R2\.C1\s+\[칸\] 김철수')
        self.assertRegex(listing, r'S0\.T0\.R3\.C0\s+\[칸\] 3')
        with zipfile.ZipFile(out) as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('rowCnt="4"', section)
        self.assertTrue(json.loads(self.run_ok('qa_hwpx.py', out))['ok'])
        merged = self.make_spec_doc([{'table': {'rows': [[{'text': '합침', 'rowspan': 2}, 'a'], ['b']]}}], 'm.hwpx')
        data.write_text(json.dumps({'rows': {'S0.T0': {'after': 0, 'values': [['x', 'y']]}}}), encoding='utf-8')
        result = run('fill_cells_hwpx.py', 'fill', merged, self.dir / 'm2.hwpx', data)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('세로로 합친', result.stderr)

    def test_seal_places_floating_picture(self):
        doc = self.make_spec_doc([{'text': '○○초등학교장 (인)', 'align': 'center'}])
        seal = self.dir / 'seal.png'
        seal.write_bytes(blank_png(40, 40))
        out = self.dir / 'sealed.hwpx'
        report = json.loads(self.run_ok('seal_hwpx.py', doc, out, seal, '--size-mm', '12'))
        self.assertEqual(report['mode'], 'right')
        self.assertEqual(report['width_mm'], 12)
        with zipfile.ZipFile(out) as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
            hpf = z.read('Contents/content.hpf').decode('utf-8')
            self.assertEqual(z.read(report['entry']), seal.read_bytes())
        self.assertIn('textWrap="IN_FRONT_OF_TEXT"', section)
        self.assertIn('treatAsChar="0" affectLSpacing="0" flowWithText="0" allowOverlap="1"', section)
        self.assertIn(f'href="{report["entry"]}"', hpf)
        self.assertTrue(json.loads(self.run_ok('qa_hwpx.py', out))['ok'])
        missing = run('seal_hwpx.py', doc, self.dir / 'no.hwpx', seal, '--anchor', '서명')
        self.assertEqual(missing.returncode, 2)
        self.assertFalse((self.dir / 'no.hwpx').exists())
        text = self.dir / 'not-image.png'
        text.write_text('<html>', encoding='utf-8')
        self.assertNotEqual(run('seal_hwpx.py', doc, self.dir / 'no.hwpx', text).returncode, 0)

    def test_image_replace_keeps_frame(self):
        src = SCRIPTS.parent / 'templates' / 'press-release.hwpx'
        images = json.loads(self.run_ok('image_hwpx.py', 'list', src))['images']
        self.assertEqual(images[1]['id'], 'image2')
        logo = self.dir / 'logo.jpg'
        shutil.copy(src, self.dir / 'src.hwpx')
        with zipfile.ZipFile(src) as z:
            logo.write_bytes(z.read('BinData/image1.JPG'))
        mapping = self.dir / 'map.json'
        mapping.write_text(json.dumps({'image2': 'logo.jpg'}), encoding='utf-8')
        out = self.dir / 'swapped.hwpx'
        report = json.loads(self.run_ok('image_hwpx.py', 'replace', src, out, mapping))
        self.assertEqual(report['replaced'][0]['file'], 'BinData/image2.jpg')
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            hpf = z.read('Contents/content.hpf').decode('utf-8')
            section = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('BinData/image2.jpg', names)
        self.assertNotIn('BinData/image2.PNG', names)
        self.assertIn('href="BinData/image2.jpg" media-type="image/jpeg"', hpf)
        self.assertIn('dimwidth="90000" dimheight="18000"', section)
        qa = json.loads(run('qa_hwpx.py', out, '--origin', src).stdout)
        # 견본의 {{…}} 자리만 남고(채우기 전이라) 그림 교체로 생긴 서식·구조 오류는 없다
        self.assertTrue(qa['errors'])
        self.assertTrue(all(e.startswith('채우지 않은 템플릿 자리') for e in qa['errors']), qa['errors'])
        mapping.write_text(json.dumps({'image99': 'logo.jpg'}), encoding='utf-8')
        self.assertEqual(run('image_hwpx.py', 'replace', src, self.dir / 'x.hwpx', mapping).returncode, 2)
        self.assertFalse((self.dir / 'x.hwpx').exists())

    def test_pua_and_pasted_markdown(self):
        from pua import map_pua
        self.assertEqual(map_pua(' 제목 \U000F012B \U000F0289\U000F0298 '), '■ 제목 (인) ⑯ ❶')
        md = self.dir / 'draft.md'
        md.write_text('# 제목​\n\n본문입니다【4:0†source】 \\*\\*강조\\*\\* 【붙임】 [1]\n', encoding='utf-8')
        spec = json.loads(self.run_ok('make_hwpx_blocks.py', md, '--print-spec'))
        flat = json.dumps(spec, ensure_ascii=False)
        self.assertNotIn('​', flat)
        self.assertNotIn('source', flat)
        self.assertIn('【붙임】 [1]', flat)
        self.assertNotIn('\\\\*', flat)
        doc = self.make_spec_doc(['결재 \U000F012B'])
        from doc_lines import lines
        self.assertIn('결재 (인)', lines(str(doc)))
        sealed = self.dir / 'pua-seal.hwpx'
        seal = self.dir / 's.png'
        seal.write_bytes(blank_png(10, 10))
        self.run_ok('seal_hwpx.py', doc, sealed, seal)              # PUA "(인)"도 찾는다

    def test_doc_info_summary_keywords(self):
        from hwpx_common import read_doc_info, set_doc_info
        hpf = b'<opf:metadata><opf:title>t</opf:title><opf:meta name="keyword" content="text"/></opf:metadata>'
        out = set_doc_info(hpf, summary='요지 & 설명', keywords=['가', ' 나 ', ''])
        self.assertIn('<opf:meta name="description" content="text">요지 &amp; 설명</opf:meta>', out.decode())
        self.assertIn('<opf:meta name="keyword" content="text">가, 나</opf:meta>', out.decode())
        self.assertEqual(set_doc_info(out), out)                       # None 은 건드리지 않는다
        doc = self.dir / 'info.hwpx'
        self.run_ok('make_hwpx_blocks.py', SCRIPTS.parent / 'examples' / 'forms' / 'poomui.json', doc,
                    '--summary', '○○ 구입 품의', '--keywords', '품의,구입')
        info = read_doc_info(doc)
        self.assertEqual((info['summary'], info['keywords']), ('○○ 구입 품의', '품의, 구입'))
        lint = json.loads(self.run_ok('gonmun_lint.py', '--hwpx', doc, '--format', 'json'))
        self.assertFalse({'DOC_SUMMARY_MISSING', 'DOC_KEYWORD_MISSING'} & {f['rule'] for f in lint['findings']})
        built = self.dir / 'report.hwpx'
        self.run_ok('build_hwpx.py', '-t', 'report', '-o', built, '--summary', '보고 요지', '--keywords', '보고,현황')
        self.assertEqual(read_doc_info(built)['keywords'], '보고, 현황')
        bare = self.dir / 'bare.hwpx'
        self.run_ok('build_hwpx.py', '-t', 'minutes', '-o', bare)
        lint = json.loads(self.run_ok('gonmun_lint.py', '--hwpx', bare, '--format', 'json'))
        rules = {f['rule'] for f in lint['findings']}
        self.assertTrue({'DOC_SUMMARY_MISSING', 'DOC_KEYWORD_MISSING'} <= rules, rules)
        spec = self.dir / 'mk.json'
        spec.write_text(json.dumps({'title': '제목', 'summary': '요지', 'keywords': ['가', '나'],
                                    'blocks': [{'type': 'paragraph', 'text': '본문'}]}, ensure_ascii=False),
                        encoding='utf-8')
        made = self.dir / 'mk.hwpx'
        if run('make_hwpx.py', spec, made).returncode == 0:      # lxml 이 있을 때만
            self.assertEqual(read_doc_info(made), {'title': '제목', 'summary': '요지', 'keywords': '가, 나'})
            with zipfile.ZipFile(made) as z:
                self.assertNotIn('synthetic', z.read('Contents/content.hpf').decode('utf-8'))

    def test_doc_links_resolve(self):
        # 문서 안 상대 링크는 있는 파일을, #앵커는 그 문서의 제목(GitHub 슬러그)을 가리켜야 한다
        import unicodedata
        root = SCRIPTS.parent

        def strip_code(text):
            text = re.sub(r'(?ms)^(```|~~~).*?^\1[^\n]*$', '', text)     # 코드 블록
            return re.sub(r'`[^`\n]*`', '', text)                         # 인라인 코드

        def slug(heading):
            heading = re.sub(r'`([^`]*)`', r'\1', heading).strip().lower()
            kept = ''.join(c for c in heading if c in ' -_' or unicodedata.category(c)[0] in 'LN')
            return kept.replace(' ', '-')

        def anchors(path):
            found, seen = set(), {}
            for m in re.finditer(r'(?m)^#{1,6} +(.+?) *#*$', strip_code(path.read_text(encoding='utf-8'))):
                s = slug(m.group(1))
                n = seen.get(s, 0)
                seen[s] = n + 1
                found.add(s if n == 0 else f'{s}-{n}')
            return found

        docs = [root / 'README.md', root / 'SKILL.md', root / 'THIRD_PARTY_NOTICES.md',
                *sorted(root.glob('references/*.md')), *sorted(root.glob('examples/*.md'))]
        broken = []
        for doc in docs:
            for m in re.finditer(r'\]\(([^)\s]+)\)', strip_code(doc.read_text(encoding='utf-8'))):
                target = m.group(1)
                if re.match(r'[a-z]+:', target):                         # http(s)·mailto 는 보지 않는다
                    continue
                path, _, frag = target.partition('#')
                dest = (doc.parent / path).resolve() if path else doc
                if not dest.exists():
                    broken.append(f'{doc.relative_to(root)}: {target} (파일 없음)')
                elif frag and dest.suffix == '.md' and frag not in anchors(dest):
                    broken.append(f'{doc.relative_to(root)}: {target} (제목 없음)')
        self.assertEqual(broken, [])

    def test_old_law_name_rule(self):
        from gonmun_lint import lint_text
        found = lint_text('「행정 효율과 협업 촉진에 관한 규정 시행규칙」 제2조\n사무관리규정에 따라\n')['findings']
        self.assertEqual([f['rule'] for f in found], ['OLD_LAW_NAME', 'OLD_LAW_NAME'])
        self.assertIn('행정업무의 운영 및 혁신에 관한 규정 시행규칙', found[0]['suggest'])
        self.assertFalse(lint_text('「행정업무의 운영 및 혁신에 관한 규정」에 따라\n')['findings'])
        root = SCRIPTS.parent
        for doc in [root / 'SKILL.md', root / 'README.md', *root.glob('references/*.md')]:
            text = doc.read_text(encoding='utf-8')
            for m in re.finditer(r'「행정 효율과 협업 촉진에 관한 규정[^」]*」', text):
                self.assertIn('옛', text[max(0, m.start() - 4):m.start()], doc)   # 옛 이름은 '(옛 …)' 으로만

    def test_consent_notice_items(self):
        from gonmun_lint import lint_text
        partial = '개인정보 수집·이용 동의서\n1. 수집 목적: 행사 안내\n2. 수집 항목: 성명\n동의함 [ ]\n'
        missing = [f['match'] for f in lint_text(partial)['findings'] if f['rule'] == 'CONSENT_NOTICE_MISSING']
        self.assertEqual(missing, ['보유 및 이용 기간', '동의를 거부할 권리', '동의 거부 시 불이익'])
        self.assertFalse([f for f in lint_text('회의 목적: 예산 검토\n')['findings']
                          if f['rule'] == 'CONSENT_NOTICE_MISSING'])
        doc = self.dir / 'consent.hwpx'
        self.run_ok('make_hwpx_blocks.py', SCRIPTS.parent / 'examples' / 'forms' / 'consent.json', doc)
        report = json.loads(self.run_ok('qa_hwpx.py', doc, '--official'))
        self.assertTrue(report['ok'], report['errors'])
        lint = next(a for a in report['advisory'] if a['name'] == 'official')
        self.assertEqual(lint['report']['findings'], [])              # 4항목·요지·키워드 모두 있음

    def test_alt_text_check(self):
        from hwpx_common import alt_text_issues
        hp = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'
        root = ET.fromstring(
            f'<hp:sec {hp}><hp:p><hp:run>'
            '<hp:pic><hp:shapeComment>그림입니다.\n원본 그림의 이름: a.png</hp:shapeComment></hp:pic>'
            '<hp:pic/>'
            '<hp:pic><hp:shapeComment>학교 전경 사진</hp:shapeComment></hp:pic>'
            '<hp:rect><hp:shapeComment>사각형입니다.</hp:shapeComment></hp:rect>'
            '<hp:rect><hp:drawText><hp:subList><hp:p><hp:run><hp:t>글상자</hp:t></hp:run></hp:p>'
            '</hp:subList></hp:drawText></hp:rect>'
            '</hp:run></hp:p></hp:sec>')
        self.assertEqual([(k, why) for k, _, why in alt_text_issues(root)],
                         [('그림', '한글 기본 설명뿐'), ('그림', '대체텍스트 없음'), ('사각형', '한글 기본 설명뿐')])
        src = self.dir / 'p.hwpx'
        shutil.copy(SCRIPTS.parent / 'templates' / 'press-release.hwpx', src)
        with zipfile.ZipFile(src) as z:
            sec = z.read('Contents/section0.xml').decode('utf-8')
        sec = re.sub(r'<hp:shapeComment>[^<]*</hp:shapeComment>', '<hp:shapeComment>그림입니다.</hp:shapeComment>',
                     sec, count=1)
        bad = self.dir / 'bad.hwpx'
        with zipfile.ZipFile(src) as zi, zipfile.ZipFile(bad, 'w') as zo:
            for info in zi.infolist():
                data = sec.encode('utf-8') if info.filename == 'Contents/section0.xml' else zi.read(info)
                zo.writestr(info, data, compress_type=info.compress_type)
        report = json.loads(run('qa_hwpx.py', bad).stdout)
        self.assertEqual(report['alt_text'], ["그림: 한글 기본 설명뿐 ('그림입니다.')"])

    def test_export_markdown(self):
        md = self.dir / 'src.md'
        md.write_text('# 제목입니다\n\n1. 목적\n  가. 세부 **강조** 끝\n    1) 더 세부\n2. 둘\n\n'
                      '| 구분 | 내용 |\n|---|---|\n| 일시 | 2026. 12. 9. |\n\n붙임  계획서 1부.  끝.\n',
                      encoding='utf-8')
        doc = self.dir / 'src.hwpx'
        self.run_ok('make_hwpx_blocks.py', md, doc)
        out = self.run_ok('export_md.py', doc)
        self.assertIn('# 제목입니다', out)
        self.assertIn('1\\. 목적', out)
        self.assertIn('- 가\\. 세부 **강조** 끝\n  - 1\\) 더 세부', out)
        self.assertIn('| 일시 | 2026. 12. 9. |', out)
        self.assertIn('붙임 계획서 1부. 끝.', out)
        again = self.dir / 'again.md'
        again.write_text(out, encoding='utf-8')
        doc2 = self.dir / 'again.hwpx'
        self.run_ok('make_hwpx_blocks.py', again, doc2)
        self.assertEqual(self.run_ok('export_md.py', doc2), out)     # 내보낸 Markdown 으로 다시 만들어도 같다
        poomui = self.dir / 'poomui.hwpx'
        self.run_ok('make_hwpx_blocks.py', SCRIPTS.parent / 'examples' / 'forms' / 'poomui.json', poomui)
        out = self.run_ok('export_md.py', poomui)
        self.assertIn('<td rowspan="2">품 의 서</td>', out)            # 합친 칸은 HTML 표로
        self.assertIn('<td colspan="3">○○ 구입 품의</td>', out)
        press = SCRIPTS.parent / 'templates' / 'press-release.hwpx'
        target = self.dir / 'out' / 'press.md'
        target.parent.mkdir()
        self.run_ok('export_md.py', press, '-o', target, '--assets', self.dir / 'out' / 'img', '--meta')
        text = target.read_text(encoding='utf-8')
        self.assertIn('![기관 로고](img/image1.JPG)', text)
        self.assertTrue((self.dir / 'out' / 'img' / 'image1.JPG').exists())
        self.assertFalse(re.search(r'(?:\A|\n\n) +- ', text))       # 목록은 들여 쓰지 않고 시작한다(코드 블록 방지)

    def test_blocks_table_colors_valign_and_form_lines(self):
        spec = self.dir / 'styled.json'
        spec.write_text(json.dumps({'blocks': [
            {'text': [{'text': '신청인 '}, {'text': '(서명 또는 인)', 'color': '#808080'}]},
            {'table': {'lines': 'form', 'rows': [
                ['성명', {'text': '위', 'valign': 'top', 'color': '#c00000'}],
                [{'text': '바탕', 'fill': '#DDEBF7'}, {'text': '서명', 'border': 'bottom'}],
                ['가', '나']]}},
            {'table': {'rows': [[{'text': '머리', 'fill': True}, '보통']]}}]}, ensure_ascii=False),
            encoding='utf-8')
        doc = self.dir / 'styled.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        self.run_ok('check_hwpx.py', doc)
        with zipfile.ZipFile(doc) as z:
            header = z.read('Contents/header.xml').decode('utf-8')
            section = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('textColor="#808080"', header)
        self.assertIn('textColor="#C00000"', header)          # 소문자도 받아 대문자로 적는다
        fills = re.findall(r'<hh:borderFill id="(\d+)"', header)
        self.assertEqual(fills, [str(i) for i in range(1, len(fills) + 1)])
        self.assertIn(f'<hh:borderFills itemCnt="{len(fills)}">', header)
        self.assertIn('faceColor="#DDEBF7"', header)
        self.assertIn('faceColor="#E5E5E5"', header)
        self.assertIn('color="#A6A6A6"', header)               # 서식 표 안쪽 회색 선
        self.assertIn('width="0.4 mm"', header)                # 위아래 굵은 선
        self.assertIn('vertAlign="TOP"', section)
        self.assertEqual(re.findall(r'<hp:tbl [^>]*borderFillIDRef="(\d+)"', section), ['1', '3'])
        for bad, word in (({'text': 'x', 'color': 'red'}, '#RRGGBB'), ({'text': 'x', 'valign': 'middle'}, 'valign'),
                          ({'text': 'x', 'border': 'top'}, 'border')):
            spec.write_text(json.dumps({'blocks': [{'table': {'rows': [[bad]]}}]}), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPTS / 'make_hwpx_blocks.py'), str(spec), str(doc)],
                                    capture_output=True, text=True, encoding='utf-8')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(word, result.stderr)

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_form_examples_page_count_baseline(self):
        # 서식 예시가 몇 쪽으로 그려지는지 고정한다. 채움률은 보지 않고 쪽 수만 본다.
        expected = {name: 1 for name in (
            'application', 'career-cert', 'compare', 'consent', 'employment-cert', 'gajeong', 'invoice', 'jichul',
            'labor-contract', 'minutes', 'poomui', 'proxy', 'quote', 'trip-report', 'trip-request')}
        expected['resume'] = 2                                  # 쪽 나누기 뒤 자기소개서
        expected['press-release'] = 3                           # 본문 2쪽 + 붙임
        expected['press-agenda'] = 4                            # 표지·목차 + 본문 2쪽
        forms = SCRIPTS.parent / 'examples' / 'forms'
        actual = {p.stem for p in forms.glob('*.json')
                  if p.stem != 'quote-check' and not p.stem.endswith('-fields')}
        self.assertEqual(actual, set(expected), '새 서식 예시는 여기에 쪽 수를 적는다')
        for name, pages in sorted(expected.items()):
            with self.subTest(form=name):
                doc = self.dir / f'{name}.hwpx'
                self.run_ok('make_hwpx_blocks.py', forms / f'{name}.json', doc)
                with patch('render_hwpx._find_chrome', return_value=None):
                    report = render_document(doc, self.dir / f'render-{name}', expected_pages=pages, engine='rhwp')
                self.assertEqual(report.get('pages'), pages, report.get('page_count_check'))

    def test_style_lists_in_id_order(self):
        """한컴독스는 charPr·paraPr를 번호가 아니라 목록의 차례로 찾는다."""
        root = Path(__file__).resolve().parents[1]

        def orders(xml):
            for item in ('charPr', 'paraPr', 'borderFill', 'style'):
                ids = [int(i) for i in re.findall(rf'<hh:{item} id="(\d+)"', xml)]
                yield item, ids
        headers = {p: p.read_text(encoding='utf-8') for p in (root / 'templates').rglob('header.xml')}
        for p in [*(root / 'templates').rglob('*.hwpx'), root / 'assets/Skeleton.hwpx']:
            with zipfile.ZipFile(p) as z:
                headers[p] = z.read('Contents/header.xml').decode('utf-8')
        self.assertGreater(len(headers), 5)
        for path, xml in headers.items():
            for item, ids in orders(xml):
                self.assertEqual(ids, list(range(ids[0], ids[0] + len(ids))) if ids else [], (path, item))
        source = root / 'templates/standard-forms/gian.hwpx'
        self.assertNotIn('차례가 id', self.run_ok('check_hwpx.py', source))
        swapped = self.dir / 'swapped.hwpx'
        with zipfile.ZipFile(source) as z, zipfile.ZipFile(swapped, 'w') as out:
            for info in z.infolist():
                data = z.read(info)
                if info.filename == 'Contents/header.xml':
                    text = data.decode('utf-8')
                    one, two = (re.search(rf'<hh:paraPr id="{i}".*?</hh:paraPr>', text, re.S).group(0) for i in (1, 2))
                    data = text.replace(one, '@').replace(two, one).replace('@', two).encode('utf-8')
                out.writestr(info, data, compress_type=info.compress_type)
        self.assertIn('paraPr 차례가 id', self.run_ok('check_hwpx.py', swapped))

    def test_table_intro_stays_with_table(self):
        from make_hwpx_blocks import keep_table_intro
        table = {'table': {'rows': [['구분', '내용']]}}
        for text in ('아래 표는 주요 항목임', '추진 일정은 다음과 같음', '(단위: 천원)', '<표 1> 현황', '소요 예산:'):
            self.assertTrue(keep_table_intro([text, table])[0]['keep_with_next'], text)
        blocks = ['다음 달에 표를 만든다', table, '아래 표와 같음', '본문', table, {'text': '(단위: 원)', 'keep_with_next': False}, table]
        self.assertEqual(keep_table_intro(blocks), blocks)
        both = keep_table_intro(['내역은 아래와 같음', [{'text': 'x'}], '내역은 아래와 같음', {'text': [{'text': '(단위: '}, {'text': '원)'}]}, table])
        self.assertEqual([isinstance(b, dict) and b.get('keep_with_next', False) for b in both], [False, False, True, True, False])

    def test_blocks_page_number_and_keep_with_next(self):
        spec = self.dir / 'pn.json'
        spec.write_text(json.dumps({'page_number': True, 'blocks': [
            {'text': '큰 제목', 'size': 18, 'bold': True}, {'text': '2. 소제목', 'bold': True},
            '본문 문단입니다.', {'text': '묶지 않는 굵은 줄', 'bold': True, 'keep_with_next': False}]},
            ensure_ascii=False), encoding='utf-8')
        doc = self.dir / 'pn.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        with zipfile.ZipFile(doc) as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
            header = z.read('Contents/header.xml').decode('utf-8')
        self.assertIn('<hp:pageNum pos="BOTTOM_CENTER" formatType="DIGIT" sideChar=""/>', section)
        keep = {m.group(1): m.group(2) for m in re.finditer(
            r'<hh:paraPr id="(\d+)".*?keepWithNext="(\d)"', header, re.S)}
        para = {t: keep[pid] for pid, t in re.findall(
            r'<hp:p id="0" paraPrIDRef="(\d+)"[^>]*>(?:<hp:run[^>]*>(?:<hp:secPr.*?</hp:run>)?)?'
            r'.*?<hp:t>([^<]*)</hp:t>', section, re.S)}
        self.assertEqual((para['큰 제목'], para['2. 소제목'], para['본문 문단입니다.'], para['묶지 않는 굵은 줄']),
                         ('1', '1', '0', '0'))
        spec.write_text(json.dumps({'page_number': 'top_right', 'page_number_style': 'dash', 'blocks': ['a']}),
                        encoding='utf-8')
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        with zipfile.ZipFile(doc) as z:
            self.assertIn('pos="TOP_RIGHT" formatType="DIGIT" sideChar="-"', z.read('Contents/section0.xml').decode())
        spec.write_text(json.dumps({'page_number': 'middle', 'blocks': ['a']}), encoding='utf-8')
        self.assertNotEqual(run('make_hwpx_blocks.py', spec, doc).returncode, 0)

    def test_sample_books_fill_in_two_steps(self):
        root = SCRIPTS.parent / 'templates'
        for name in ('plan-book', 'brief-table'):
            with self.subTest(template=name):
                doc = root / f'{name}.hwpx'
                with zipfile.ZipFile(doc) as z:               # 원본 그림 이름·기관 글꼴이 남지 않는다
                    text = ''.join(z.read(n).decode('utf-8') for n in z.namelist() if n.endswith('.xml'))
                self.assertNotIn('원본 그림의 이름', text)
                self.assertNotIn('농협', text)
                pairs = self.dir / 'org.json'
                pairs.write_text(json.dumps([{'find': '○○ 기관명', 'replace': '한빛기관', 'expect': 1}],
                                            ensure_ascii=False), encoding='utf-8')
                first, edit, out = (self.dir / f'{name}{end}' for end in ('-1.hwpx', '.md', '-2.hwpx'))
                self.run_ok('fill_hwpx.py', doc, pairs, first)
                self.run_ok('patch_hwpx.py', 'export', first, edit)
                body = edit.read_text(encoding='utf-8')
                self.assertEqual(body.count('○○ 문서 제목'), 1)
                edit.write_text(body.replace('○○ 문서 제목', '업무 계획'), encoding='utf-8')
                self.run_ok('patch_hwpx.py', 'apply', first, edit, out)
                self.run_ok('check_hwpx.py', out, doc)         # 글자만 바뀌고 구조는 그대로
                dump = self.run_ok('map_preflight.py', 'dump', out)
                self.assertIn('한빛기관', dump)
                self.assertIn('업무 계획', dump)

    def test_template_page_numbers_and_press_contact_keys(self):
        root = SCRIPTS.parent / 'templates'
        for name in ('proposal', 'report'):
            section = (root / name / 'section0.xml').read_text(encoding='utf-8')
            self.assertIn('<hp:pageNum pos="BOTTOM_CENTER" formatType="DIGIT" sideChar="-"/>', section, name)
            self.assertNotIn('>- 1 -<', section, name)              # 본문에 박은 쪽 번호 글자가 없다
        dump = self.run_ok('map_preflight.py', 'dump', root / 'press-release.hwpx')
        for key in ('{{책임자 성명}}', '({{책임자 전화}})', '{{담당자 성명}}', '({{담당자 전화}})'):
            self.assertEqual(dump.count(key), 1, key)                # 연락처 두 줄을 따로 채울 수 있다
        self.assertNotIn('○○○-○○○', dump)

    def test_generators_write_doc_info(self):
        from hwpx_common import read_doc_info
        for args in [('gonmun.py', '--sample', '--output'), ('yoyak.py', '--sample', '-o'),
                     ('geomto.py', '--sample', '-o')]:
            with self.subTest(generator=args[0]):
                out = self.dir / (args[0] + '.hwpx')
                self.run_ok(*args, out)
                info = read_doc_info(out)
                self.assertTrue(info['summary'] and info['keywords'], info)
                lint = json.loads(self.run_ok('gonmun_lint.py', '--hwpx', out, '--format', 'json'))
                self.assertFalse([f for f in lint['findings'] if f.get('scope') == 'document'])
        out = self.dir / 'override.hwpx'
        self.run_ok('geomto.py', '--sample', '-o', out, '--summary', '바꾼 요지', '--keywords', '가,나')
        self.assertEqual(read_doc_info(out)['summary'], '바꾼 요지')
        self.assertEqual(read_doc_info(out)['keywords'], '가, 나')
        md = self.dir / 'y.md'
        md.write_text('---\n요지: 머리글 요지\n키워드: 하나, 둘\n---\n# 제목\n\n□ 소제목\n', encoding='utf-8')
        out = self.dir / 'y.hwpx'
        self.run_ok('yoyak.py', md, '-o', out)
        self.assertEqual((read_doc_info(out)['summary'], read_doc_info(out)['keywords']), ('머리글 요지', '하나, 둘'))
        meta = self.dir / 'g.json'
        meta.write_text(json.dumps({'제목': '안내', '기관명': '○○', '수신': '○○', 'body': ['1. 본문'],
                                    '발신명의': '○○', 'summary': '영문 키 요지', 'keywords': ['A', 'B']},
                                   ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'g.hwpx'
        self.run_ok('gonmun.py', '--input', meta, '--output', out)
        self.assertEqual(read_doc_info(out)['keywords'], 'A, B')

    # ---- 코드 점검(para 삭제·렌더 폴백·검사기 크래시·인자 검사 등) 회귀 시험 ----

    def test_para_clear_keeps_table_cell_text(self):
        import para_hwpx
        from hwpx_edit import Q
        hp = 'http://www.hancom.co.kr/hwpml/2011/paragraph'
        p = ET.fromstring(
            f'<hp:p xmlns:hp="{hp}"><hp:run><hp:t>바깥 글</hp:t><hp:tbl><hp:tr><hp:tc><hp:subList>'
            '<hp:p><hp:run><hp:t>KEEP THIS CELL</hp:t></hp:run></hp:p></hp:subList></hp:tc></hp:tr></hp:tbl>'
            '</hp:run><hp:linesegarray><hp:lineseg/></hp:linesegarray></hp:p>')
        para_hwpx.clear(p)
        self.assertEqual([t.text for t in p.iter(Q('t'))], ['', 'KEEP THIS CELL'])
        self.assertIsNotNone(p.find(Q('linesegarray')))       # 표를 품은 문단의 줄 배치 캐시는 둔다

    def test_render_auto_falls_back_when_hancom_missing(self):
        doc = self.make_example()
        output = self.dir / 'render'
        missing = {'ok': False, 'status': 'not_run', 'unavailable': True, 'message': 'no Hancom'}

        def fake_rhwp(source, out, highlights=None, png=True):
            out.mkdir(parents=True, exist_ok=True)
            self.assertFalse((out / 'document.pdf').exists())
            return {'ok': True, 'status': 'ok', 'engine': 'rhwp', 'pages': 1}
        with patch('render_hwpx._hancom_available', return_value=True), \
                patch('render_hwpx.run_hancom', return_value=missing), \
                patch('render_hwpx._render_rhwp', side_effect=fake_rhwp):
            report = render_document(doc, output, expected_pages=1, engine='auto')
            self.assertTrue(report['ok'], report)
            self.assertEqual(report['engine'], 'rhwp')
            self.assertEqual(report['hancom_unavailable'], 'no Hancom')
            explicit = render_document(doc, self.dir / 'render2', engine='hancom')
        self.assertFalse(explicit['ok'])                        # 한컴을 직접 고르면 넘어가지 않는다

    def test_check_hwpx_reports_broken_packages(self):
        empty = self.dir / 'empty.hwpx'
        with zipfile.ZipFile(empty, 'w'):
            pass
        r = run('check_hwpx.py', empty)
        self.assertEqual(r.returncode, 1)
        self.assertIn('zip 안에 파일이 없습니다', r.stdout)
        self.assertNotIn('Traceback', r.stderr)
        doc = self.make_example()
        broken = self.dir / 'broken.hwpx'
        with zipfile.ZipFile(doc) as zin, zipfile.ZipFile(broken, 'w') as zout:
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename == 'mimetype':
                    data = b'\xff\xfe'
                elif info.filename == 'Contents/section0.xml':
                    data = re.sub(rb'<hp:cellAddr [^>]*/>', b'', data, count=1)
                zout.writestr(info, data)
        r = run('check_hwpx.py', broken)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn('Traceback', r.stderr)
        self.assertIn('mimetype 내용이 다릅니다', r.stdout)
        self.assertIn('cellAddr', r.stdout)

    def test_cli_rejects_missing_values_and_empty_anchor(self):
        doc = self.make_example()
        out = self.dir / 'o.hwpx'
        png = self.dir / 's.png'
        png.write_bytes(blank_png(10, 10))
        for args in (('seal_hwpx.py', doc, out, png, '--anchor', '', '--occurrence', '1'),
                     ('seal_hwpx.py', doc, out, png, '--size-mm'),
                     ('redact_hwpx.py', doc, '--dry-run', '--rules'),
                     ('redact_hwpx.py', doc, '--dry-run', '--mask'),
                     ('memo_hwpx.py', doc, out, '--author')):
            with self.subTest(args=args[0] + ' ' + ' '.join(map(str, args[4:]))):
                r = run(*args)                                  # 시간 제한(30초) 안에 끝나야 한다
                self.assertNotEqual(r.returncode, 0)
                self.assertNotIn('Traceback', r.stderr)
                self.assertFalse(out.exists())

    def test_fill_cells_reads_text_after_inline_controls(self):
        doc = self.make_spec_doc(['회의 2026. 12. 10. 14:00 ~ 16:00 ○○실',
                                  {'table': {'rows': [['일시', '2026. 12. 11. 10:00 ~ 12:00']]}}])
        with zipfile.ZipFile(doc) as z:
            self.assertIn('2026.<hp:nbSpace/>12.<hp:nbSpace/>11.', z.read('Contents/section0.xml').decode('utf-8'))
        listing = self.run_ok('fill_cells_hwpx.py', 'inspect', doc)
        self.assertIn('2026. 12. 10. 14:00 ~ 16:00 ○○실', listing)            # 본문 문단
        self.assertRegex(listing, r'(?m)\[칸\] 2026\. 12\. 11\. 10:00 ~ 12:00$')   # 표 칸
        import fill_cells_hwpx
        with zipfile.ZipFile(doc) as z:
            root, _ns = fill_cells_hwpx.parse(z.read('Contents/section0.xml'))
        index = [(f'S0.P{i}', p) for i, p in enumerate(root.findall(fill_cells_hwpx.Q('p')))]
        hit = fill_cells_hwpx.suggest('14:00 ～ 16:00 ○○실', index)    # 물결이 전각이고 묶음 빈칸 뒤 글
        self.assertIsNotNone(hit)
        self.assertIn('16:00 ○○실', hit[1])

    def test_formal_doc_always_ends_with_end_mark(self):
        import make_hwpx
        base = {'org': '○○학교', 'subject': '안내', 'paragraphs': ['1. 안내합니다.']}
        items = make_hwpx.assemble_formal(base)
        self.assertIn('1. 안내합니다.  끝.', items)
        self.assertNotIn('끝.', items)                                 # 따로 떨어진 '끝.' 문단 없이
        items = make_hwpx.assemble_formal(dict(base, attachments=['시간표 1부.']))
        self.assertIn('1. 안내합니다.', items)
        self.assertIn('붙임  시간표 1부.  끝.', items)                  # 편람: 쌍점 없이 2타
        items = make_hwpx.assemble_formal(dict(base, attachments=['시간표 1부.', '명단 1부.']))
        self.assertIn('붙임  1. 시간표 1부.', items)
        self.assertIn('      2. 명단 1부.  끝.', items)                  # 둘째 줄은 '붙임' 자리만큼 들임
        items = make_hwpx.assemble_formal(dict(base, paragraphs=['1. 안내합니다.  끝.']))
        self.assertEqual(sum('끝.' in str(i) for i in items), 1)       # 이미 있으면 두 번 넣지 않는다
        items = make_hwpx.assemble_formal(dict(base, paragraphs=[{'text': '본문.', 'style': 'bold'}]))
        self.assertIn({'text': '본문.  끝.', 'style': 'bold'}, items)

    def test_jpeg_size_skips_fill_bytes(self):
        from hwpx_edit import _jpeg_size
        jpeg = (b'\xff\xd8' + b'\xff\xe0\x00\x04ab' + b'\xff\xff\xc0\x00\x11\x08\x00\x20\x00\x40'
                + b'\x00' * 20)
        self.assertEqual(_jpeg_size(jpeg), (64, 32))
        self.assertIsNone(_jpeg_size(b'\xff\xd8\xff\xda\x00\x02' + b'\x00' * 20))

    def test_blocks_empty_table_and_tilde_fence(self):
        import make_hwpx_blocks
        spec = make_hwpx_blocks.markdown_to_spec('# 제목\n~~~\n# 코드 안\n```\n~~~\n본문\n')
        self.assertEqual(spec['blocks'][1:], ['# 코드 안', '```', '본문'])
        bad = self.dir / 'empty-table.json'
        bad.write_text(json.dumps({'blocks': [{'table': {'rows': []}}]}), encoding='utf-8')
        r = run('make_hwpx_blocks.py', bad, self.dir / 'e.hwpx')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('표 rows 가 비었습니다', r.stderr)
        self.assertNotIn('Traceback', r.stderr)

    def test_pii_number_patterns_from_kordoc_4_25_87(self):
        import pii_rules
        rules = set(pii_rules.NUMBER_IDS)
        masked = {
            '전화 010-34567891': '전화 010-●●●●7891',              # 구분자가 하나뿐인 휴대전화
            '전화 02-4501299': '전화 02-●●●1299',                  # 지역번호는 이름표가 있을 때만
            'TEL02-450-1234': 'TEL02-●●●-1234',                    # 영문 이름표에 붙은 번호
            '전화 (+82) 10-2345-6789': '전화 (+82) 10-●●●●-6789',
            '전화 010 - 2345 - 6789': '전화 010 - ●●●● - 6789',    # 하이픈 앞뒤 빈칸
            '계좌 110 - 123 - 456789': '계좌 ●●● - ●●● - 456789',
            '카드 5312 - 9275 - 9487 - 3511': '카드 5312 - ●●●● - ●●●● - 3511',
            '사업자 220 - 81 - 62517': '사업자 220 - 81 - ●●●●●',
            '연락처 1023456789': '연락처 10●●●●6789',              # 엑셀에서 앞 0 이 빠진 번호
            '주민등록번호 | 101013234567': '주민등록번호 | 10101●●●●●●●',
            '연락처010-1234-5678': '연락처010-●●●●-5678',          # 한글에 붙은 번호
            '동의서_홍길동_010-1234-5678.pdf': '동의서_홍길동_010-●●●●-5678.pdf',
            '여권번호 E12345678': '여권번호 E●●●●●●●●',            # 외국 여권
            '여권번호: 123456789': '여권번호: 1●●●●●●●●',
            '주민번호 900101 1234568': '주민번호 900101 ●●●●●●●',
        }
        for text, want in masked.items():
            with self.subTest(text=text):
                self.assertEqual(pii_rules.mask_text(text, rules)[0], want)
        for text in ('02-4501299', '024501234', '콜센터 예산 1120000000', '관리번호 2019-141-0002',
                     '민원여권과 관리번호 AB1234567', '국민은행 2023 - 2024 - 2025', '기간 2026-01-15 - 2026-01-20',
                     '예산 064-1100-1131-301-210', '900101 1234568', '1592-1598'):
            with self.subTest(text=text):
                self.assertEqual(pii_rules.mask_text(text, rules)[1], [])
        # 열 머리가 계좌면 붙여 쓴 번호를 주민번호가 아니라 계좌로 본다
        self.assertEqual(pii_rules.mask_text('1101234567890', rules, header='계좌번호')[0], '●●●●●●●●●7890')
        long_text = 'a' * 40000          # 전자우편 규칙이 글자 수의 제곱으로 느려지지 않는다
        import time
        t0 = time.perf_counter()
        pii_rules.find(long_text)
        self.assertLess(time.perf_counter() - t0, 2)

    def test_pii_signature_names_and_address_column(self):
        import pii_rules
        rules = set(pii_rules.NUMBER_IDS) | {'name', 'address'}
        for text, want in (('홍길동 (인)', '홍●● (인)'), ('위임인 최지우 (서명 또는 인)', '위임인 최●● (서명 또는 인)'),
                           ('홍 길 동 ㊞', '홍 ● ● ㊞'), ('성명: 홍 길 동', '성명: 홍 ● ●'), ('서명: 김민수', '서명: 김●●'),
                           ('동의자 박서준은 동의함', '동의자 박●●은 동의함')):
            with self.subTest(text=text):
                self.assertEqual(pii_rules.mask_text(text, rules)[0], want)
        for text in ('법 정 대 리 인 (인)', '확인함 (인)', '서명 이후 김민수'):
            with self.subTest(text=text):
                self.assertEqual(pii_rules.mask_text(text, rules)[1], [])
        self.assertEqual(pii_rules.mask_text('아차산로 400, 101동 202호', rules, header='주소')[0],
                         '●●●● ●●●, ●●●● ●●●●')
        self.assertEqual(pii_rules.mask_text('아차산로 400', rules, header='비고')[1], [])

    def test_redact_tables_line_breaks_and_split_cells(self):
        doc = self.make_spec_doc([
            '담당 연락처 010-2345-§6789',                                           # 강제 줄 나눔
            {'table': {'rows': [[{'text': '직원 명단', 'colspan': 4}], ['부서', '성명', '주민등록번호', '계좌번호'],   # 제목 행 + 세로 병합
                                [{'text': '총무과', 'rowspan': 2}, '박서준', '9001011234568', '1101234567890'],
                                ['김민수', '8505051234567', '110-123-456789']]}},
            {'table': {'rows': [['연락처', '010-2345-\n6789'], ['주민등록번호', '900101-\n1234568'],
                                ['전자우편', 'gildong@\nexample.kr']]}},              # 좁은 칸에서 문단이 바뀐 번호
            {'table': {'rows': [['주민등록번호(앞)', '주민등록번호(뒤)'], ['900101', '1234568']]}},
            {'table': {'rows': [['주민등록번호'] + list('900101-1234568')]}},           # 한 칸에 한 글자씩
            {'table': {'rows': [['은행', '1월', '2월', '3월'], ['농협은행', '1523', '-', '2045']]}}])  # 통계표는 그대로
        lb = self.dir / 'lb.hwpx'
        with zipfile.ZipFile(doc) as zin, zipfile.ZipFile(lb, 'w', zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename.startswith('Contents/section'):
                    data = data.replace('§'.encode(), b'<hp:lineBreak/>')
                zout.writestr(info, data)
        out = self.dir / 'masked.hwpx'
        report = json.loads(self.run_ok('redact_hwpx.py', lb, out, '--names'))
        self.assertTrue(report['saved'], report)
        from doc_lines import lines
        text = '\n'.join(lines(str(out)))
        for gone in ('2345', '1234568', '1234567', '1101234567', '110-123', 'ildong', '서준', '민수'):
            self.assertNotIn(gone, text)
        self.assertIn('농협은행', text)
        for kept in ('1523', '2045'):
            self.assertIn(kept, text)
        with zipfile.ZipFile(out) as z:
            sections = ''.join(z.read(n).decode('utf-8') for n in z.namelist() if n.startswith('Contents/section'))
        self.assertIn('<hp:lineBreak', sections)                      # 서식은 그대로
        qa = json.loads(self.run_ok('qa_hwpx.py', out, '--origin', lb))
        self.assertTrue(qa['ok'], qa['errors'])

    def test_redact_blanks_jpeg_preview_image(self):
        import struct
        doc = self.make_spec_doc(['담당 010-1234-5678'])
        jpeg = (b'\xff\xd8\xff\xe0' + struct.pack('>H', 16) + b'JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00'
                + b'\xff\xc0' + struct.pack('>HBHHB', 11, 8, 1024, 724, 1) + b'\x01\x11\x00' + b'\xff\xd9')
        with_prv = self.dir / 'prv.hwpx'
        with zipfile.ZipFile(doc) as zin, zipfile.ZipFile(with_prv, 'w', zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                zout.writestr(info, zin.read(info.filename))
            zout.writestr('Preview/PrvImage.jpg', jpeg)
        out = self.dir / 'masked.hwpx'
        report = json.loads(self.run_ok('redact_hwpx.py', with_prv, out))
        self.assertTrue(report['saved'], report)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(png_size(z.read('Preview/PrvImage.jpg')), (724, 1024))   # 같은 크기의 흰 그림
        unknown = self.dir / 'unknown.hwpx'
        with zipfile.ZipFile(doc) as zin, zipfile.ZipFile(unknown, 'w', zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                zout.writestr(info, zin.read(info.filename))
            zout.writestr('Preview/PrvImage.tif', b'II*\x00not an image we know')
        out2 = self.dir / 'masked2.hwpx'
        result = run('redact_hwpx.py', unknown, out2)
        self.assertEqual(result.returncode, 2, result.stdout)             # 모르는 형식은 미검사
        self.assertFalse(out2.exists())
        self.assertIn('Preview/PrvImage.tif', json.loads(result.stdout)['unchecked'])

    def test_redact_masks_stale_preview_text(self):
        doc = self.make_spec_doc(['개인정보 없는 본문'])
        stale = self.dir / 'stale.hwpx'
        with zipfile.ZipFile(doc) as zin, zipfile.ZipFile(stale, 'w') as zout:
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename == 'Preview/PrvText.txt':
                    data = '예전 담당 010-1234-5678\r\n'.encode()
                zout.writestr(info, data)
        out = self.dir / 'masked.hwpx'
        report = json.loads(self.run_ok('redact_hwpx.py', stale, out))
        self.assertTrue(report['saved'], report)
        self.assertEqual([f['entry'] for f in report['found']], ['Preview/PrvText.txt'])
        with zipfile.ZipFile(out) as z:
            self.assertIn('010-●●●●-5678', z.read('Preview/PrvText.txt').decode('utf-8'))

    def test_generators_accept_korean_doc_info_keys(self):
        from hwpx_common import read_doc_info
        spec = self.dir / 'ko.json'
        spec.write_text(json.dumps({'요지': '한글 키 요지', '키워드': ['가', '나'], 'blocks': ['본문']},
                                   ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'ko.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, out)
        info = read_doc_info(out)
        self.assertEqual((info['summary'], info['keywords']), ('한글 키 요지', '가, 나'))

    def make_superscript_form(self):
        """{글} 을 위첨자 run 으로 바꾼 토지출입증 꼴 양식 (kordoc 4.25.82·main 2026-12-15 사례)."""
        doc = self.make_spec_doc([{'table': {'rows': [
            [{'text': '증 제      호', 'colspan': 2}, ''], ['성명', '', ''],
            [{'text': '유효기간', 'rowspan': 2}, '년 월 일부터', {'text': '( )일간', 'rowspan': 2}], ['년 월 일까지'],
            ['구분', '□{주}신규 □변경', ''], ['신청인{1)}:', '', ''], ['비고', '{1)}', '']]}}], 'form.hwpx')
        out = self.dir / 'form-sup.hwpx'
        with zipfile.ZipFile(doc) as z:
            items = [(i, z.read(i.filename)) for i in z.infolist()]
        header = next(d for i, d in items if i.filename == 'Contents/header.xml').decode('utf-8')
        ids = [int(x) for x in re.findall(r'<hh:charPr id="(\d+)"', header)]
        sup = max(ids) + 1
        base = re.search(r'<hh:charPr id="0".*?</hh:charPr>', header, re.S).group(0)
        header = header.replace(base, base + base.replace('id="0"', f'id="{sup}"', 1)
                                .replace('</hh:charPr>', '<hh:supscript/></hh:charPr>'), 1)
        header = re.sub(r'(<hh:charProperties itemCnt=")\d+', lambda m: m.group(1) + str(len(ids) + 1), header)

        def split(m):
            parts = re.split(r'\{([^}]*)\}', m.group(2))
            return ''.join(f'<hp:run charPrIDRef="{sup if k % 2 else m.group(1)}"><hp:t>{part}</hp:t></hp:run>'
                           for k, part in enumerate(parts) if part or k % 2)
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            for info, data in items:
                if info.filename == 'Contents/header.xml':
                    data = header.encode('utf-8')
                elif info.filename.startswith('Contents/section'):
                    data = re.sub(r'<hp:run charPrIDRef="(\d+)"><hp:t>([^<]*\{[^<]*)</hp:t></hp:run>', split,
                                  data.decode('utf-8')).encode('utf-8')
                z.writestr(info, data)
        return out

    def test_fill_cells_rowspan_label_number_slot_and_superscripts(self):
        form = self.make_superscript_form()
        labels = self.dir / 'labels.json'
        labels.write_text(json.dumps([{'label': '유효기간', 'direction': 'right'},
                                      {'label': '증 제 호', 'direction': 'right'},
                                      {'label': '신청인', 'direction': 'right'}], ensure_ascii=False), encoding='utf-8')
        preview = json.loads(self.run_ok('fill_cells_hwpx.py', 'preview', form, labels))
        got = {e['label']: e for e in preview['labels']}
        self.assertTrue(preview['ok'], preview)
        # 두 행에 걸친 이름표: 칸이 행마다 하나씩 (모호함이 아니다)
        self.assertEqual([c['address'] for c in got['유효기간']['candidates']], ['S0.T0.R2.C1', 'S0.T0.R3.C1'])
        self.assertEqual(got['유효기간']['slots'], 'rows')
        # 「증 제   호」의 번호 자리는 옆 칸이 아니라 이름표 칸 자신
        self.assertEqual([c['address'] for c in got['증 제 호']['candidates']], ['S0.T0.R0.C0'])
        # 이름표 뒤 위첨자 주석("신청인<sup>1)</sup>:")은 이름표 밖이다
        self.assertEqual([c['address'] for c in got['신청인']['candidates']], ['S0.T0.R5.C1'])
        fill = self.dir / 'map.json'
        fill.write_text(json.dumps({
            'cells': {'S0.T0.R2.C1': '2026년 12월 16일부터', 'S0.T0.R3.C1': '2026년 12월 31일까지',  # 날짜 자리표시
                      'S0.T0.R2.C2': '(16)일간', 'S0.T0.R0.C0': '증 제 2026-01 호', 'S0.T0.R5.C1': '김하늘',
                      'S0.T0.R6.C1': '해당 없음'},
            'overwrite': ['S0.T0.R6.C1'],
            'checkboxes': {'S0.T0.R4.C1': '신규'}}, ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'filled.hwpx'
        log = self.run_ok('fill_cells_hwpx.py', 'fill', form, out, fill)
        self.assertIn('첨자 자리에 쓴 값을 보통 글자로 바꾼 곳: S0.T0.R6.C1', log)
        shown = self.run_ok('fill_cells_hwpx.py', 'inspect', out)
        for want in ('증 제 2026-01 호', '2026년 12월 16일부터', '2026년 12월 31일까지', '(16)일간', '☑주신규 □변경', '김하늘'):
            self.assertIn(want, shown)
        with zipfile.ZipFile(out) as z:
            section = z.read('Contents/section0.xml').decode('utf-8')
            header = z.read('Contents/header.xml').decode('utf-8')
        ref = re.search(r'<hp:run charPrIDRef="(\d+)"><hp:t>해당 없음', section).group(1)
        prop = re.search(rf'<hh:charPr id="{ref}".*?</hh:charPr>', header, re.S).group(0)
        self.assertNotIn('supscript', prop)                     # 첨자 자리에 쓴 값은 보통 글자
        # 이름표 글자를 바꾸는 값은 여전히 막는다
        guard = self.dir / 'guard.json'
        guard.write_text(json.dumps({'cells': {'S0.T0.R0.C0': '2026-01'}}), encoding='utf-8')
        result = run('fill_cells_hwpx.py', 'fill', form, self.dir / 'g.hwpx', guard)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('이미 글자가 있음', result.stderr)

    def test_form_review_required_and_signature_cells(self):
        """이음오피스 0.14.2 양식 점검: * 범례가 있을 때만 *칸이 필수, 서명·날인 칸은 직접 기입, 채운 뒤 서명란 보호."""
        rows = [['*성명', ''], ['연락처', ''], ['부서명', ''], ['신청인', '(서명 또는 인)'], ['확인자 서명', '']]
        form = self.make_spec_doc(['* 표시는 필수 입력 항목입니다.', {'table': {'rows': rows}}], 'review.hwpx')
        result = run('form_review.py', form)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report['star_legend'])
        self.assertEqual([i['address'] for i in report['required']], ['S0.T0.R0.C1'])
        self.assertEqual([i['address'] for i in report['personal']], ['S0.T0.R3.C1', 'S0.T0.R4.C1'])
        # 부서명의 "서명"은 서명이 아니다
        self.assertEqual([i['label'] for i in report['blank']], ['연락처', '부서명'])
        # 범례가 없으면 *는 필수 표시가 아니다
        plain = json.loads(self.run_ok('form_review.py', self.make_spec_doc([{'table': {'rows': rows}}], 'plain.hwpx')))
        self.assertEqual(plain['required'], [])
        self.assertIn('*성명', [i['label'] for i in plain['blank']])

        cells = {'S0.T0.R0.C1': '홍길동', 'S0.T0.R3.C1': '홍길동 (서명 또는 인)', 'S0.T0.R4.C1': '김철수'}
        fill_map = self.dir / 'review-map.json'
        fill_map.write_text(json.dumps({'cells': cells, 'overwrite': ['S0.T0.R3.C1']}, ensure_ascii=False),
                            encoding='utf-8')
        filled = self.dir / 'review-filled.hwpx'
        self.run_ok('fill_cells_hwpx.py', 'fill', form, filled, fill_map)
        result = run('form_review.py', filled, '--origin', form)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['required'], [])
        # "(서명 또는 인)" 앞에 이름을 쓴 것은 괜찮고, 서명 칸을 채운 것만 알린다
        self.assertEqual([i['address'] for i in report['personal_filled']], ['S0.T0.R4.C1'])
        qa = json.loads(run('qa_hwpx.py', filled, '--origin', form).stdout)
        self.assertTrue(qa['ok'], qa)
        self.assertEqual([a['ok'] for a in qa['advisory'] if a['name'] == 'form'], [False])

    def test_fill_hwpx_occurrence_expect_and_mask(self):
        doc = self.make_spec_doc(['신청인 성명: ○○○', '대리인 성명: ○○○', {'table': {'rows': [['성명', '○○○']]}}])
        data = self.dir / 'r.json'
        out = self.dir / 'out.hwpx'
        data.write_text(json.dumps([{'find': '○○○', 'replace': '홍길동', 'occurrence': 1}], ensure_ascii=False),
                        encoding='utf-8')
        report = json.loads(self.run_ok('fill_hwpx.py', doc, data, out))
        self.assertEqual(report['replaced'], {'○○○': 1})
        from doc_lines import lines
        self.assertEqual(lines(str(out))[:2], ['신청인 성명: ○○○', '대리인 성명: 홍길동'])
        # 사람 이름을 키로 쓰는 일은 흔하다: 값·키 대신 글자 수만 보인다
        data.write_text(json.dumps([['신청인 성명: ○○○', '신청인 성명: 김영희'],
                                    {'find': '○○○', 'replace': '이철수', 'expect': 2}], ensure_ascii=False),
                        encoding='utf-8')
        out2 = self.dir / 'out2.hwpx'
        result = run('fill_hwpx.py', doc, data, out2, '--mask-values')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('김영희', result.stdout + result.stderr)
        self.assertNotIn('○○○', result.stdout)
        self.assertEqual(json.loads(result.stdout)['replaced'], {'#0 [가림 11자]': 1, '#1 [가림 3자]': 2})
        self.assertEqual(lines(str(out2))[:2], ['신청인 성명: 김영희', '대리인 성명: 이철수'])
        for entry, why in (({'find': '○○○', 'replace': 'x', 'expect': 1}, 'expect'),
                           ({'find': '○○○', 'replace': 'x', 'occurrence': 3}, 'occurrence')):
            with self.subTest(gate=why):
                data.write_text(json.dumps([entry], ensure_ascii=False), encoding='utf-8')
                bad = self.dir / f'bad-{why}.hwpx'
                result = run('fill_hwpx.py', doc, data, bad)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertFalse(bad.exists())
                self.assertEqual(json.loads(result.stdout)['count_mismatch']['○○○']['found'], 3)
        preflight = run('map_preflight.py', 'check', doc, '--map', data)
        self.assertEqual(preflight.returncode, 0, preflight.stderr)

    def test_fill_mask_values_hides_personal_values(self):
        src = SCRIPTS.parent / 'templates' / 'standard-forms' / 'gian.hwpx'
        values = self.dir / 'v.json'
        values.write_text(json.dumps({'제목': '홍길동 개인 요청'}, ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'f.hwpx'
        report = self.run_ok('fill_fields_hwpx.py', 'fill', src, out, values, '--mask-values')
        self.assertNotIn('홍길동', report)
        self.assertEqual(json.loads(report)['filled'][0]['value'], '[가림 9자]')
        fields = json.loads(self.run_ok('fill_fields_hwpx.py', 'inspect', out, '--mask-values'))['fields']
        self.assertNotIn('홍길동', json.dumps(fields, ensure_ascii=False))
        doc = self.make_example()
        data = self.dir / 'map.json'
        data.write_text(json.dumps({'replace': {'김민수 010-1234-5678': 'x'}}, ensure_ascii=False), encoding='utf-8')
        result = run('fill_cells_hwpx.py', 'fill', doc, self.dir / 'c.hwpx', data, '--mask-values')
        self.assertEqual(result.returncode, 2)
        self.assertNotIn('김민수', result.stderr + result.stdout)
        self.assertIn('[가림 17자]', result.stderr)

    def test_pii_crn_is_opt_in(self):
        import pii_rules
        text = '법인등록번호: 110111-0006240, 법인번호 1101111234560'
        self.assertEqual(pii_rules.find(text), [])                       # 기본 규칙에는 없다
        self.assertNotIn('crn', pii_rules.NUMBER_IDS)
        masked, found = pii_rules.mask_text(text, {'crn'})
        self.assertEqual([h[2] for h in found], ['crn'])                 # 검증 숫자가 틀린 둘째 번호는 그대로
        self.assertEqual(masked, '법인등록번호: 110111-●●●●●●●, 법인번호 1101111234560')
        doc = self.make_spec_doc(['법인등록번호 110111-0006240'])
        report = json.loads(self.run_ok('redact_hwpx.py', doc, '--dry-run', '--rules', 'crn,rrn'))
        self.assertEqual([f['rule'] for f in report['found']], ['crn'])

    def test_pasted_tool_residue(self):
        from make_hwpx_blocks import clean_pasted
        cases = {
            '「개인정보 보호법」(282791)에 따라': '「개인정보 보호법」에 따라',
            '개인정보 보호법 시행령(282791) 제3조': '개인정보 보호법 시행령 제3조',
            '인구(통계청 KOSIS, DT_1B04005N) 현황': '인구(통계청 KOSIS) 현황',
            '인구(DT_1B04005N, 통계청)': '인구(통계청)',
            '통계표 ID: DT_1B04005N 기준': '기준',
            '강남구 역삼동(법정동코드 1168010100) 일대': '강남구 역삼동 일대',
            '법제처 MCP 조회 결과, 개정되었다': '법제처 조회 결과, 개정되었다',
            '(국가법령정보 MCP로 검색)': '(국가법령정보로 검색)',
            '(법령ID: 011357) 참조': '참조',
        }
        for before, after in cases.items():
            with self.subTest(text=before):
                self.assertEqual(clean_pasted(before)[0], after)
        for keep in ('보고서(202412) 기준', '우편번호(04524) 참고', 'MCP 서버 구축 사업', '빈 괄호 () 유지',
                     '「민법」(011357) 및 ()'.replace('(011357) ', '')):
            with self.subTest(keep=keep):
                self.assertEqual(clean_pasted(keep), (keep, 0))
        self.assertEqual(clean_pasted('「민법」(011357) 및 ()')[0], '「민법」 및 ()')   # 지운 자리만 정리한다
        self.assertEqual(clean_pasted('```\n(DT_1B04005N)\n```')[1], 0)          # 코드 펜스 안은 그대로
        md = self.dir / 'a.md'
        md.write_text('# 제목\n\n「민법」(011357) 기준\n', encoding='utf-8')
        result = run('make_hwpx_blocks.py', md, self.dir / 'a.hwpx')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('1곳', result.stderr)

    def test_export_markdown_memos(self):
        doc = self.make_spec_doc(['신청인 성명: ○○○', {'table': {'rows': [['성명', '○○○']]}}])
        memos = self.dir / 'm.json'
        memos.write_text(json.dumps([{'anchor': '신청인 성명', 'text': '확인 필요\n서명 받기'},
                                     {'anchor': '○○○', 'text': '칸 채울 것', 'occurrence': 1}],
                                    ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'memo.hwpx'
        self.run_ok('memo_hwpx.py', doc, out, memos, '--author', '김검토')
        md = self.run_ok('export_md.py', out, '--memos')
        self.assertTrue(md.startswith("<!-- 메모 2개: 맨 끝 '메모' 절 -->"), md)
        self.assertIn('## 메모 (2)', md)
        self.assertIn('1. **김검토** 「신청인 성명」: 확인 필요 / 서명 받기', md)
        self.assertIn('2. **김검토** 「○○○」: 칸 채울 것', md)
        self.assertEqual(md.count('확인 필요'), 1)                     # 메모 글은 본문에 섞이지 않는다
        self.assertNotIn('메모', self.run_ok('export_md.py', out))     # --memos 없이는 싣지 않는다
        self.assertIn('메모 없음', self.run_ok('export_md.py', doc, '--memos'))

    def make_agency_doc(self, name, title_size):
        spec = self.dir / f'{name}.json'
        spec.write_text(json.dumps({'page_number': True, 'blocks': [
            {'text': f'2026년 사업 {name} 결과 보고', 'align': 'center', 'size': title_size, 'bold': True, 'font': 1},
            {'text': '2026. 12. 4.(금) 평생학습과', 'align': 'right', 'size': 11},
            {'blank': 1},
            {'text': [{'text': '□ '}, {'text': '(목적) ', 'bold': True}, {'text': f'시민 독서 습관 {name}'}]},
            {'text': 'ㅇ 참여 시민 380명', 'level': 1},
            {'text': '※ 세부 내용은 붙임 참고', 'size': 10},
            {'table': {'header_row': True, 'rows': [['구분', '신청', '참여'], ['1주차', '380', '341'], ['계', '380', '341']]}},
            '붙임 1. 완주자 현황 1부.  끝.']}, ensure_ascii=False), encoding='utf-8')
        doc = self.dir / f'{name}.hwpx'
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        # 개인정보가 든 머리말을 넣는다
        header = ('<hp:ctrl><hp:header id="1" applyPageType="BOTH"><hp:subList id="" textDirection="HORIZONTAL" '
                  'lineWrap="BREAK" vertAlign="TOP" linkListIDRef="0" linkListNextIDRef="0" textWidth="42520" '
                  'textHeight="4252" hasTextRef="0" hasNumRef="0"><hp:p id="0" paraPrIDRef="0" styleIDRef="0" '
                  'pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="0"><hp:t>담당 연락처 010-1234-5678 '
                  'reader@example.go.kr</hp:t></hp:run></hp:p></hp:subList></hp:header></hp:ctrl>')
        with zipfile.ZipFile(doc) as z:
            items = [(i, z.read(i.filename)) for i in z.infolist()]
        with zipfile.ZipFile(doc, 'w') as z:
            for info, raw in items:
                if info.filename == 'Contents/section0.xml':
                    raw = raw.replace(b'</hp:secPr>', b'</hp:secPr>' + header.encode(), 1)
                z.writestr(info, raw, zipfile.ZIP_STORED if info.filename == 'mimetype' else zipfile.ZIP_DEFLATED)
        return doc

    def test_pack_hwpx_majority_style(self):
        odd = self.make_agency_doc('odd', 16)          # 제목만 작은 문서를 맨 앞에
        docs = [odd, self.make_agency_doc('a', 18), self.make_agency_doc('b', 18)]
        pack = self.dir / '평생학습과.kpack'
        self.assertNotEqual(run('pack_hwpx.py', 'build', pack, docs[0]).returncode, 0)    # 한 편은 안 된다
        out = json.loads(self.run_ok('pack_hwpx.py', 'build', pack, *docs, '--name', '평생학습과'))
        self.assertEqual(out['documents']['문서1'], 'odd.hwpx')
        self.assertNotEqual(out['base'], '문서1')
        self.assertEqual(out['roles']['title'], '2/3')
        self.assertEqual(out['lost_in_sample'], [])
        self.assertEqual(out['masked_in_header_footer'], 2)
        info = json.loads(self.run_ok('pack_hwpx.py', 'info', pack))
        self.assertEqual(info['roles']['title']['style']['size'], 18)
        self.assertEqual([(d['document'], d['role']) for d in info['deviations']], [('문서1', 'title')])
        self.assertEqual(info['dates'], {'YYYY. M. D.(요일)': 3})
        self.assertEqual(info['ends_with_kkeut'], 3)
        with zipfile.ZipFile(pack) as z:
            meta = z.read('pack.json').decode('utf-8') + z.read('guide.md').decode('utf-8')
            with z.open('sample.hwpx') as f:
                sample = zipfile.ZipFile(io.BytesIO(f.read()))
        # 글자로 보이는 곳만 본다(문단·표 id 는 무작위 숫자라 '341' 같은 값이 우연히 들어갈 수 있다)
        texts = []
        for n in sample.namelist():
            if re.fullmatch(r'Contents/section\d+\.xml', n):
                texts += [t.text or '' for t in ET.fromstring(sample.read(n)).iter('{http://www.hancom.co.kr/hwpml/2011/paragraph}t')]
                texts += [t.tail or '' for t in ET.fromstring(sample.read(n)).iter() if t.tail]
            elif n == 'Contents/content.hpf':
                texts += [m.text or '' for m in ET.fromstring(sample.read(n)).iter()]
            elif n == 'Preview/PrvText.txt':
                raw = sample.read(n)
                texts.append(raw.decode('utf-16-le' if raw[1:2] == b'\x00' else 'utf-8', 'replace'))
        text = '\n'.join(texts)
        for secret in ('odd.hwpx', '1234-5678', 'reader@', '시민 독서 습관', '완주자', '380'):
            self.assertNotIn(secret, meta)
        for secret in ('1234-5678', 'reader@', '시민 독서', '완주자', '341', '380'):
            self.assertNotIn(secret, text)
        self.assertIn('○○○○', text)      # 머리말은 남고 값만 가려졌다
        guide = self.run_ok('pack_hwpx.py', 'info', pack, '--guide')
        self.assertIn('평생학습과 작성 요령', guide)
        self.assertIn('문서1 제목: 크기 16pt(다수 18pt)', guide)
        content = self.dir / 'content.txt'
        content.write_text('# 2027년 독서 마라톤 계획\n> 2027. 1. 5.(화) 평생학습과\n\n□ (목적) 새 계획\nㅇ 대상 500명\n'
                           '| 구분 | 신청 | 참여 |\n| 1주차 | 10 | 9 |\n붙임 1. 세부 계획 1부.  끝.\n', encoding='utf-8')
        result = self.dir / 'result.hwpx'
        self.run_ok('pack_hwpx.py', 'write', pack, content, result)
        self.run_ok('verify_hwpx.py', result)
        text = self.run_ok('export_md.py', result)
        self.assertIn('2027년 독서 마라톤 계획', text)
        self.assertIn('새 계획', text)
        shown = self.run_ok('like_hwpx.py', result, '--show')
        self.assertRegex(shown, r'제목\s+1개\s+\S+ 18pt center')
        self.assertNotEqual(run('pack_hwpx.py', 'write', pack, content, pack).returncode, 0)
        self.assertNotEqual(run('pack_hwpx.py', 'info', content).returncode, 0)

    def test_patch_hwpx_edit_insert_delete(self):
        src = self.dir / 'doc.md'
        src.write_text('# 운영 계획\n\n1. 목적: **학생 안전** 강화를 위한 점검\n\n- 1차 점검: 3월\n\n- 지울 문단\n\n'
                       '| 구분 | 담당 |\n|---|---|\n| 총괄 | ○○○ |\n\n끝.\n', encoding='utf-8')
        doc = self.dir / 'd.hwpx'
        self.run_ok('make_hwpx_blocks.py', src, doc)
        edit = self.dir / 'e.md'
        export = json.loads(self.run_ok('patch_hwpx.py', 'export', doc, edit))
        self.assertEqual(export['fixed'], ['S0.P4'])                      # 표를 품은 문단
        same = self.dir / 'same.hwpx'
        report = json.loads(self.run_ok('patch_hwpx.py', 'apply', doc, edit, same))
        self.assertEqual((report['edited'], report['ops']), ([], []))     # 손대지 않으면 바뀌는 것이 없다
        text = edit.read_text(encoding='utf-8')
        text = text.replace('목적: 학생 안전 강화', '목적: 학생·교직원 안전 강화')
        text = text.replace('- 1차 점검: 3월\n', '- 1차 점검: 3월 4일\n\n- 2차 점검: 5월\n- 3차 점검: 9월\n')
        text = text.replace('<!-- @S0.P3 -->\n- 지울 문단\n\n', '')
        text = text.replace('<!-- @S0.P4 고정 -->\n', '<!-- @S0.P4 고정 -->\n\n※ 담당자는 변경될 수 있음\n')
        text = text.replace('<!-- @S0.T0.R1.C1 칸 -->\n○○○', '<!-- @S0.T0.R1.C1 칸 -->\n홍길동')
        edit.write_text(text, encoding='utf-8')
        out = self.dir / 'out.hwpx'
        report = json.loads(self.run_ok('patch_hwpx.py', 'apply', doc, edit, out))
        self.assertTrue(report['saved'], report)
        self.assertEqual(report['edited'], ['S0.P1', 'S0.P2', 'S0.T0.R1.C1'])
        self.assertEqual(report['whole_text'], [])
        self.assertEqual(report['ops'][-1], {'delete': 'S0.P3'})
        md = self.run_ok('export_md.py', out)
        self.assertIn('**학생·교직원 안전**', md)                         # 굵은 run 안에 넣은 글은 굵게 남는다
        self.assertEqual([x for x in md.split('\n') if x.strip()][2:], [
            '\\- 1차 점검: 3월 4일', '\\- 2차 점검: 5월', '\\- 3차 점검: 9월',
            '| 구분 | 담당 |', '|---|---|', '| 총괄 | 홍길동 |', '※ 담당자는 변경될 수 있음', '끝.'])
        self.assertTrue(json.loads(self.run_ok('qa_hwpx.py', out))['ok'])
        # 고칠 수 없는 것은 아무것도 저장하지 않는다
        base = edit.read_text(encoding='utf-8')
        for name, bad in (('cell', base.replace('<!-- @S0.T0.R0.C0 칸 -->\n구분\n', '')),
                          ('unknown', base.replace('<!-- @S0.P5 -->', '<!-- @S0.P9 -->')),
                          ('order', base.replace('<!-- @S0.P0 -->\n운영 계획\n', '').replace(
                              '<!-- @S0.P5 -->', '<!-- @S0.P0 -->\n운영 계획\n\n<!-- @S0.P5 -->')),
                          ('stale', base.replace(base.split('\n', 1)[0], '<!-- patch_hwpx sha256=' + '0' * 64))):
            with self.subTest(bad=name):
                bad_md = self.dir / f'{name}.md'
                bad_md.write_text(bad, encoding='utf-8')
                bad_out = self.dir / f'{name}.hwpx'
                result = run('patch_hwpx.py', 'apply', doc, bad_md, bad_out)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertFalse(bad_out.exists())

    def test_highlight_matches_glyphs_across_lines(self):
        import highlight
        def glyph(c, x, y, extra=''):
            return f'<text x="{x}" y="{y}" font-size="16"{extra}>{c}</text>'
        body = ''.join(glyph(c, 100 + 16 * i, 200) for i, c in enumerate('성명홍길'))
        body += glyph('동', 100, 230) + glyph('·', 116, 230, ' fill-opacity="0"') + glyph('끝', 124, 230)
        body += '<text x="1" y="1" font-size="16" transform="rotate(90)">홍</text>'
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="1000"><rect/>{body}</svg>'
        gs = highlight.glyphs(svg)
        hits = highlight.find(gs, '홍 길동')                      # 빈칸은 무시하고 줄을 넘어 찾는다
        self.assertEqual(len(hits), 1)
        boxes = highlight.rects(gs, hits[0])
        self.assertEqual([(round(x), round(y)) for x, y, _w, _h in boxes], [(132, 186), (100, 216)])
        self.assertEqual(len(highlight.find(gs, '동끝')), 1)        # 안 보이는 가운뎃점은 건너뛴다
        self.assertEqual(highlight.find(gs, '없는글'), [])
        layers, items = highlight.page_overlays([svg, svg], ['홍길동', '없음'])
        self.assertEqual(items[0], {'index': 0, 'chars': 3, 'found': 2, 'pages': [1, 2]})
        self.assertEqual(items[1]['found'], 0)
        self.assertIn('id="hwpx-highlights"', layers[0])
        self.assertTrue(highlight._inject(svg, layers[0]).endswith(layers[0] + '</svg>'))   # 쪽의 맨 위에 그린다

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_highlights_rhwp_pages(self):
        doc = self.make_spec_doc(['신청인 성명: 홍길동', {'table': {'rows': [['날짜', '2026. 12. 10.']]}}])
        output = self.dir / 'render'
        with patch('render_hwpx._find_chrome', return_value=None):
            report = render_document(doc, output, engine='rhwp', highlights=['홍길동', '2026. 12. 10.', '없는 글'])
        marks = report['highlights']
        self.assertEqual([i['found'] for i in marks['items']], [1, 1, 0])
        self.assertEqual(marks['missing'], [2])
        self.assertNotIn('홍길동', json.dumps(marks, ensure_ascii=False))   # 값은 결과에 남기지 않는다
        svg = (output / 'page-001.svg').read_text(encoding='utf-8')
        page_html = (output / 'pages.html').read_text(encoding='utf-8')
        self.assertEqual(svg.count('hwpx-highlights'), 1)
        self.assertEqual(page_html.count('hwpx-highlights'), 1)
        self.assertLess(svg.index('hwpx-highlights'), svg.rindex('</svg>'))
        self.assertEqual(report['page_review']['pages'][0]['page'], 1)      # 쪽 점검은 칠하기 전 그림으로 했다
        qa = json.loads(self.run_ok('qa_hwpx.py', doc, '--render', self.dir / 'qa', '--highlight', '홍길동'))
        render = next(a for a in qa['advisory'] if a['name'] == 'render')
        self.assertEqual(render['report']['highlights']['items'][0]['found'], 1)
        self.assertNotEqual(run('qa_hwpx.py', doc, '--highlight', '홍길동').returncode, 0)  # --render 없이는 멈춘다

    @unittest.skipUnless(importlib.util.find_spec('pymupdf') or importlib.util.find_spec('fitz'), 'requires PyMuPDF')
    def test_highlight_pdf_with_pymupdf(self):
        import highlight
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        pdf = self.dir / 'a.pdf'
        doc = fitz.open()
        doc.new_page().insert_text((72, 100), 'name: Hong Gildong')
        doc.save(str(pdf))
        doc.close()
        marked = self.dir / 'b.pdf'
        result = highlight.highlight_pdf(pdf, marked, ['Gildong', 'absent'])
        self.assertEqual(result['items'][0]['pages'], [1])
        self.assertEqual(result['missing'], [1])
        self.assertTrue(marked.is_file())
