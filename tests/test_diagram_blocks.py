"""hwpx_diagrams.py 도식 블록: 키 검사, 엔진 인자 전달, 자료 줄, 대체텍스트."""
import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import hwpx_diagrams  # noqa: E402

CYCLE = {'type': 'cycle', 'steps': [['가', 'a'], ['나', 'b'], ['다', 'c']]}


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                          encoding='utf-8', timeout=180, env=dict(os.environ, PYTHONUTF8='1'))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def make(self, blocks, name='doc', **top):
        out = self.dir / (name + '.hwpx')
        spec = self.dir / (name + '.json')
        spec.write_text(json.dumps({'output': str(out), 'blocks': blocks, **top}, ensure_ascii=False), encoding='utf-8')
        return run('hwpx_diagrams.py', spec), out

    def xml(self, blocks, name='doc', **top):
        result, out = self.make(blocks, name, **top)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['lint'], 'OK', result.stdout)
        with zipfile.ZipFile(out) as z:
            return z.read('Contents/section0.xml').decode('utf-8')


class BlockKeysTest(Base):
    def test_unknown_key_stops_without_a_file(self):
        result, out = self.make([{'type': 'para', 'text': '본문'}, {**CYCLE, '오타키': 1, 'sise': 40}])
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        for want in ('block 1 "cycle"', '"오타키"', '"sise" (혹시 "size"?)'):
            self.assertIn(want, result.stderr)
        self.assertEqual([p.name for p in self.dir.iterdir()], ['doc.json'])

    def test_unknown_key_in_other_block_forms(self):
        for block in ({'type': 'radial', 'center': '가', 'items': [['나', '다']] * 3, '오타키': 1},
                      ['cycle', CYCLE['steps'], {'오타키': 1}],
                      {'type': 'mermaid', 'source': 'flowchart TD', '오타키': 1}):
            with self.subTest(block=block):
                result, out = self.make([block])
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('오타키', result.stderr)
                self.assertFalse(out.exists())

    def test_renamed_and_note_keys_pass(self):
        xml = self.xml([{'type': 'swot', 's': ['강점글'], 'W': ['약점글'], '_메모': 'x', 'caption': '[그림 1] 분석'},
                        {'type': 'radial', 'center': '가', 'items': [['나', '다']] * 3, '$note': 'x'},
                        {'type': 'para', 'text': '굵은 본문', 'bold': True}])
        for want in ('강점글', '약점글', '분석'):
            self.assertIn(want, xml)

    def test_size_and_source_reach_the_engine(self):
        blocks = [{**CYCLE, 'size': 40, 'source': '출처시험'},
                  {'type': 'colchart', 'labels': ['1', '2'], 'series': [[1, 2]], 'source': '출처시험2', 'note': '주석시험'}]
        xml = self.xml(blocks)
        for want in ('자료: 출처시험<', '자료: 출처시험2<', '주석시험'):
            self.assertIn(want, xml)
        width = lambda x: int(re.search(r'<hp:container .*?<hp:orgSz width="(\d+)"', x).group(1))
        self.assertAlmostEqual(width(xml) / 7200 * 25.4, 40, delta=0.1)
        self.assertGreater(width(self.xml([CYCLE], 'default')), width(xml))

    def test_every_engine_argument_is_a_key(self):
        from gosu import Book
        for name in hwpx_diagrams._EXPLICIT - {'mermaid'}:
            params = [p for p in inspect.signature(getattr(Book, name)).parameters.values()
                      if p.name != 'self' and p.kind is not inspect.Parameter.VAR_KEYWORD]
            block = {'type': name, **{p.name: 1 for p in params}}
            with self.subTest(name=name):
                self.assertEqual(hwpx_diagrams.spec_problems({'blocks': [block]}), [])
                self.assertEqual(set(hwpx_diagrams._kw(block)), {p.name for p in params} - {'caption'})

    def test_example_specs_have_no_unknown_keys(self):
        paths = [p for k in ('diagram-*.json', 'school-*.json') for p in (ROOT / 'examples').glob(k)]
        self.assertGreater(len(paths), 8)
        for path in paths:
            with self.subTest(path=path.name):
                self.assertEqual(hwpx_diagrams.spec_problems(json.loads(path.read_text(encoding='utf-8'))), [])


if __name__ == '__main__':
    unittest.main()
