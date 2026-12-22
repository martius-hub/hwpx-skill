"""page_review 쪽 맞춤 권고: 쪽 끝 제목, 통째로 넘어간 표, 쪽 번호 없음 (rhwp 렌더)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
LONG = '가람시는 시민 누구나 디지털 기기를 편하게 쓸 수 있도록 도서관 디지털 교실을 두 배로 늘리고 저녁반을 새로 연다고 밝혔다.'


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                          encoding='utf-8', timeout=180, env=dict(os.environ, PYTHONUTF8='1'))


@unittest.skipUnless(shutil.which('node'), 'requires Node and vendored WASM')
class PageFit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def codes(self, spec, name):
        path = self.dir / (name + '.json')
        path.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
        doc = self.dir / (name + '.hwpx')
        self.assertEqual(run('make_hwpx_blocks.py', path, doc).returncode, 0)
        r = run('render_hwpx.py', doc, '--output-dir', self.dir / ('r-' + name), '--no-png', '--engine', 'rhwp')
        review = json.loads(r.stdout)['page_review']
        return [f['code'] for f in review['findings']]

    def test_table_pushed_whole_and_page_number(self):
        blocks = [LONG] * 12 + [{'table': {'rows': [['항목', '내용']], 'heights_mm': [120]}}, '끝']
        codes = self.codes({'blocks': blocks}, 'pushed')
        self.assertIn('table_pushed_whole', codes)
        self.assertIn('page_number_missing', codes)
        self.assertNotIn('page_number_missing', self.codes({'blocks': blocks, 'page_number': True}, 'numbered'))

    def test_heading_at_page_bottom_but_not_list(self):
        lines = [f'한 줄 문단 {i}.' for i in range(35)]
        heading = self.codes({'blocks': lines + ['1. 추진 계획', '본문 첫 문단입니다.', '본문 둘째 문단입니다.']}, 'h')
        self.assertIn('heading_at_page_bottom', heading)
        listed = self.codes({'blocks': lines + ['1. 첫 항목입니다.', '2. 둘째 항목입니다.', '3. 셋째 항목입니다.']}, 'l')
        self.assertNotIn('heading_at_page_bottom', listed)

    def diagram_findings(self, blocks, name):
        doc = self.dir / (name + '.hwpx')
        path = self.dir / (name + '.json')
        path.write_text(json.dumps({'output': str(doc), 'blocks': blocks}, ensure_ascii=False), encoding='utf-8')
        r = run('hwpx_diagrams.py', path)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run('render_hwpx.py', doc, '--output-dir', self.dir / ('r-' + name), '--no-png', '--engine', 'rhwp')
        review = json.loads(r.stdout)['page_review']
        self.assertGreaterEqual(len(review['pages']), 2)
        return [f['message'] for f in review['findings'] if f['code'] == 'heading_at_page_bottom']

    def test_text_in_shapes_is_not_a_heading_at_page_bottom(self):
        venn = {'type': 'venn', 'items': [['자율성', '설명'], ['유능감', '설명'], ['관계성', '설명']], 'center': '글자 수정', 'caption': '[그림 1] 겹치는 일'}
        after = [{'type': 'para', 'text': LONG, 'page_break': True}, {'type': 'para', 'text': LONG}]
        body = [{'type': 'para', 'text': LONG}] * 3
        self.assertEqual(self.diagram_findings(body + [venn] + after, 'venn'), [])
        self.assertEqual(self.diagram_findings(body + [{**venn, 'caption': None}] + after, 'bare'), [])
        # 도형이 있는 쪽이라도 제목만 홀로 남으면 알린다
        lone = self.diagram_findings(body + [venn, {'type': 'para', 'text': '2. 추진 계획'}] + after, 'lone')
        self.assertEqual(len(lone), 1)
        self.assertIn("'2.추진계획'", lone[0])

    def test_one_page_has_no_fit_findings(self):
        self.assertEqual(self.codes({'blocks': ['짧은 문서.']}, 'one'), [])


if __name__ == '__main__':
    unittest.main()
