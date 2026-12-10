import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from render_hwpx import render_document


def run(script, *args):
    command = [shutil.which('node') if script.endswith('.mjs') else sys.executable,
               str(SCRIPTS / script), *map(str, args)]
    return subprocess.run(command, capture_output=True, encoding='utf-8', timeout=30)


class Regression(unittest.TestCase):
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
        self.run_ok('fill_cells_hwpx.py', 'fill', doc, filled, data)
        self.assertIn('홍길동', self.run_ok('verify_hwpx.py', filled))
        self.run_ok('check_hwpx.py', filled, doc)
        self.assertEqual(doc.read_bytes(), source)

    @unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
    def test_render_keeps_svg_when_chrome_times_out(self):
        doc = self.make_example()
        output = self.dir / 'render'
        actual_run = subprocess.run

        def run_or_timeout(command, **kwargs):
            if command[0] == 'test-chrome':
                raise subprocess.TimeoutExpired(command[0], 120)
            return actual_run(command, **kwargs)

        with patch('render_hwpx._find_chrome', return_value='test-chrome'), \
                patch('render_hwpx.subprocess.run', side_effect=run_or_timeout):
            report = render_document(doc, output, expected_pages=1, engine='rhwp')
        self.assertEqual(report['status'], 'partial')
        self.assertFalse(report['ok'])
        self.assertEqual(report['image_error']['stage'], 'chrome')
        self.assertTrue(report['page_count_check']['ok'])
        self.assertTrue(report['page_review'])
        self.assertTrue(Path(report['page_svgs'][0]).is_file())
        self.assertEqual(json.loads((output / 'render.json').read_text(encoding='utf-8')), report)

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

        with patch('render_hwpx._find_chrome', return_value='test-chrome'), \
                patch('render_hwpx.subprocess.run', side_effect=fake_chrome), \
                patch('render_hwpx._rasterize', side_effect=RuntimeError('raster failed')):
            report = render_document(doc, output, engine='rhwp')
        self.assertEqual(report['status'], 'partial')
        self.assertEqual(report['image_error']['stage'], 'rasterize')
        self.assertIn('pdf_sha256', report)
        self.assertEqual(json.loads((output / 'render.json').read_text(encoding='utf-8')), report)

    def test_text_review(self):
        doc = self.make_example()
        lock, revised = self.dir / 'locked.txt', self.dir / 'after.txt'
        lock.write_text('검토용 본문\n빈칸\n', encoding='utf-8')
        self.run_ok('check_locked.py', doc, lock)
        revised.write_text('검토용 수정 본문\n본문 (김하늘, 2022)\n참고문헌\n김하늘(2024). 예시.\n', encoding='utf-8')
        self.assertEqual(run('check_locked.py', revised, lock).returncode, 1)
        self.assertIn('바뀐 문단', self.run_ok('difftext.py', doc, revised))
        self.assertIn('참고문헌에 없는 인용 1', self.run_ok('check_refs.py', revised))
