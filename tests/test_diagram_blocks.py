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
from xml.etree import ElementTree
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import hwpx_diagrams  # noqa: E402
from hwpx_common import alt_text_issues  # noqa: E402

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

    def xml(self, blocks, name='doc', lint=True, **top):
        result, out = self.make(blocks, name, **top)
        self.assertEqual(result.returncode, 0, result.stderr)
        if lint:
            self.assertEqual(json.loads(result.stdout)['lint'], 'OK', result.stdout)
        with zipfile.ZipFile(out) as z:
            return z.read('Contents/section0.xml').decode('utf-8')


class OutputArgumentTest(Base):
    def test_output_on_command_line(self):
        spec = self.dir / 's.json'
        spec.write_text(json.dumps({'output': str(self.dir / 'spec.hwpx'), 'blocks': [{'type': 'para', 'text': '본문'}]},
                                   ensure_ascii=False), encoding='utf-8')
        for name, args in (('a.hwpx', []), ('b.hwpx', ['-o'])):
            r = run('hwpx_diagrams.py', spec, *args, self.dir / name)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)['output'], str(self.dir / name))
            self.assertTrue((self.dir / name).is_file())
        self.assertFalse((self.dir / 'spec.hwpx').exists())        # 명령에 적은 이름이 먼저다
        for bad in (['-o'], [self.dir / 'x.json'], ['--no-such'], ['a.hwpx', 'b.hwpx']):
            self.assertNotEqual(run('hwpx_diagrams.py', spec, *bad).returncode, 0, bad)
        spec.write_text(json.dumps({'blocks': []}), encoding='utf-8')
        r = run('hwpx_diagrams.py', spec)
        self.assertEqual(r.returncode, 1)
        self.assertIn('output', r.stderr)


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


P3 = [['가', '짧은 글'], ['나', '둘'], ['다', '셋']]
SWOT = {'s': ['강'], 'w': ['약'], 'o': ['기'], 't': ['위']}
# 도식·그래프 블록마다 하나씩(옆 설명·다른 꼴 포함)
DIAGRAMS = [
    {'type': 'cycle', 'steps': [['만들기', ''], ['점검', ''], ['보기', ''], ['고치기', '']]},
    {'type': 'pyramid', 'items': [['비전', '', '설명'], ['목표', '70%', '설명']]},
    {'type': 'venn', 'items': P3, 'center': '한가운데', 'overlaps': ['ㄱ', 'ㄴ', 'ㄷ']},
    {'type': 'venn', 'items': P3[:2], 'side': [['머리', '글'], ['머리', '글']]},
    {'type': 'colchart', 'labels': ['0.1.0', '0.2.0'], 'series': [[5, 9]], 'unit': '건'},
    {'type': 'colchart', 'labels': ['1월', '2월'], 'series': [[1, 2], [2, 3]], 'names': ['가반', '나반'], 'kind': 'line', 'suffix': '%'},
    {'type': 'bars', 'items': [['학생', [46, 63]]], 'unit': '%', 'series': ['3월', '12월']},
    {'type': 'roadmap', 'phases': [['1월', '준비', ['a'], '협의'], ['2월', '운영', ['b'], '공개']]},
    {'type': 'radial', 'center': '독서', 'items': P3},
    {'type': 'radial', 'center': '독서', 'items': [[*x, '설명'] for x in P3], 'side': True},
    {'type': 'ring', 'items': P3, 'center': '중심'},
    {'type': 'hexagons', 'items': P3, 'center': ['중', '심']},
    {'type': 'funnel', 'items': [['신청', 300, '공고'], ['선발', 120, '면담']], 'unit': '명'},
    {'type': 'funnel', 'items': [['신청', 300, '공고'], ['선발', 120, '면담']], 'unit': '명', 'kind': 'bars'},
    {'type': 'matrix', 'items': [['과제', 0.6, 0.8]], 'x_title': '비용', 'y_title': '효과'},
    {'type': 'combine', 'parts': P3, 'result': ['결과', '짧은']},
    {'type': 'swot', **SWOT}, {'type': 'swot', **SWOT, 'style': 'circle'}, {'type': 'swot', **SWOT, 'style': 'petal'},
    {'type': 'swot_circle', 'S_': ['강'], 'T_': ['위']}, {'type': 'swot_petal', 'S_': ['강'], 'T_': ['위']},
    {'type': 'linechart', 'labels': ['1월', '2월'], 'series': [[1, 2]], 'unit': '건'},
    {'type': 'likert', 'items': [['문항', [40, 30, 20, 5, 5]], ['문항2', [40, 30, 20, 5, 5]]]},
    {'type': 'prepost', 'items': [['문항', 40, 60]]},
    {'type': 'bar_table', 'header': ['학급', '권'], 'rows': [['1반', 30], ['2반', 20]], 'value_col': 1},
    {'type': 'pillars', 'items': [['과제', '담당', ['세부'], '지표']] * 2, 'top': '위', 'bottom': '아래'},
    {'type': 'org', 'top': ['위원회', '교장'], 'children': [['실행', '할 일'], ['지원', '할 일']], 'icons': ['users', 'book-open']},
    {'type': 'icon_cards', 'items': [['users', 'ㄱ', 'ㄴ'], ['users', 'ㄱ', 'ㄴ']]},
    {'type': 'compare', 'left': ['전', ['ㄱ']], 'right': ['후', ['ㄴ']]},
    {'type': 'venn_blank'}, {'type': 'idea_web', 'center': '중심'}, {'type': 'viewpoints', 'topic': '주제', 'who': ['ㄱ', 'ㄴ']},
    {'type': 'gantt', 'months': ['3', '4'], 'rows': [['준비', '협의체', ['3']]]},
    {'type': 'flow', 'steps': P3}, {'type': 'cards', 'items': P3}, {'type': 'chevrons', 'items': P3}, {'type': 'steps', 'items': P3},
    {'type': 'stack', 'items': [['ㄱ', 360], ['ㄴ', 40]], 'unit': '원'},
    {'type': 'system', 'rows': [['투입', ['ㄱ', 'ㄴ']], ['산출', ['ㄷ']]]},
    {'type': 'acronym', 'items': [['A', '낱말', '설명'], ['B', '낱말', '설명']]},
    {'type': 'donuts', 'items': [[40, 'ㄱ'], [50, 'ㄴ']]}, {'type': 'tiles', 'items': [['120', '권', '대출'], ['35', '회', '행사']]},
    {'type': 'timeline', 'items': [['1월', '가', '나'], ['2월', '다', '라']]},
]


class AltTextTest(Base):
    def issues(self, xml):
        return [t for _, t, _ in alt_text_issues(ElementTree.fromstring(xml.encode('utf-8')))]

    def comments(self, xml):
        return re.findall(r'<hp:shapeComment>(.*?)</hp:shapeComment>', xml)

    def test_no_default_alt_text_in_any_diagram(self):
        for preset in ('formal', 'casual', 'refined', 'report-box', 'school'):
            with self.subTest(preset=preset):
                self.assertEqual(self.issues(self.xml(DIAGRAMS, preset, lint=False, preset=preset)), [])

    def test_alt_text_is_built_from_the_spec(self):
        got = self.comments(self.xml(DIAGRAMS, lint=False))
        for want in ('순환 도식: 만들기 → 점검 → 보기 → 고치기', '피라미드(위에서 아래로): 비전, 목표(70%)',
                     '벤 다이어그램: 가운데 한가운데, 가(짧은 글), 나(둘), 다(셋), 겹친 곳 가·나 ㄱ, 가·다 ㄴ, 나·다 ㄷ',
                     '세로 막대 그래프: 0.1.0 5건, 0.2.0 9건', '꺾은선 그래프: 가반 - 1월 1%, 2월 2% / 나반 - 1월 2%, 2월 3%',
                     '막대: 학생 3월 46%', '막대: 학생 12월 63%', '단계 로드맵: 1월 준비(협의) → 2월 운영(공개)',
                     '방사형 도식: 가운데 독서, 가(짧은 글), 나(둘), 다(셋)', '깔때기 도식: 신청 300명(공고) → 선발 120명(면담)',
                     '2×2 매트릭스(가로 비용(낮음~높음), 세로 효과(낮음~높음)): 과제(가로 0.6, 세로 0.8)',
                     '결합 모형: 가(짧은 글) + 나(둘) + 다(셋) → 결과(짧은)', '꺾은선 그래프: 1월 1건, 2월 2건'):
            self.assertIn(want, got)

    def test_special_characters_and_inline_marks(self):
        xml = self.xml([{'type': 'cycle', 'steps': [['A&B', ''], ['<나>', ''], ['**다**', '']]},
                        {'type': 'bars', 'items': [['가 & <나>', 3]]}])
        self.assertIn('순환 도식: A&amp;B → &lt;나&gt; → 다', self.comments(xml))
        self.assertIn('막대: 가 &amp; &lt;나&gt; 3', self.comments(xml))

    def test_alt_key_replaces_the_description(self):
        from gosu import Book
        parts = {n for n in dir(Book) if not n.startswith('_') and callable(getattr(Book, n))
                 and 'alt' in inspect.signature(getattr(Book, n)).parameters} - {'mermaid'}
        self.assertLessEqual({b['type'] for b in DIAGRAMS}, parts)
        xml = self.xml([{**b, 'alt': f'설명{i:02d} A&B <다>'} for i, b in enumerate(DIAGRAMS)], lint=False)
        got = self.comments(xml)
        for i, b in enumerate(DIAGRAMS):
            with self.subTest(block=b['type'], i=i):
                self.assertEqual(got.count(f'설명{i:02d} A&amp;B &lt;다&gt;'), 1)
        self.assertFalse([c for c in got if c.startswith(('순환 도식', '피라미드', '벤 ', '세로 막대', '꺾은선', '단계 로드맵', '방사형'))])
        self.assertEqual(self.issues(xml), [])



class DetailTest(Base):
    def test_unknown_top_level_key_stops(self):
        result, out = self.make([CYCLE], presett='casual', _메모='x')
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn('명세 맨 위: 모르는 키 "presett" (혹시 "preset"?)', result.stderr)
        self.assertNotIn('_메모', result.stderr)
        self.assertFalse(out.exists())

    def test_swot_labels_in_every_style(self):
        for style in (None, 'circle', 'petal'):
            for labels in ({'S': '잘함', 'W': '아쉬움'}, {'S': ['잘함', 'Good'], 'W': ['아쉬움']}):
                with self.subTest(style=style, labels=labels):
                    xml = self.xml([{'type': 'swot', **SWOT, 'style': style, 'labels': labels}], 'swot')
                    for want in ('잘함', '아쉬움', '기회', '위협'):      # 빠진 칸은 기본 이름
                        self.assertIn(want, xml)
                    self.assertNotIn('강점', xml)

    def test_large_numbers_are_written_out(self):
        big = 1234567
        xml = self.xml([{'type': 'linechart', 'labels': ['가', '나'], 'series': [[big, 123456.7]]},
                        {'type': 'colchart', 'labels': ['가', '나'], 'series': [[big, 2]], 'unit': '원'},
                        {'type': 'colchart', 'labels': ['가', '나'], 'series': [[big, 1300000]], 'kind': 'line', 'ymin': 1000000},
                        {'type': 'bars', 'items': [['가', big], ['나', 46.0]], 'unit': '명'},
                        {'type': 'prepost', 'items': [['가', big, 2345678]], 'unit': '원'}])
        self.assertNotRegex(xml, r'\d+e\+\d+')
        for want in ('1234567', '123456.7', '1234567명', '46명', '1111111원'):
            self.assertIn(want, xml)

    def test_line_value_at_the_axis_top_stays_inside(self):
        for more in ({}, {'ymin': 100}, {'ymin': 100, 'unit': '건'}):
            with self.subTest(more=more):
                self.xml([{'type': 'colchart', 'labels': ['가', '나'], 'series': [[123, 130]], 'kind': 'line', **more}])

    def test_lint_uses_the_circle_not_its_corners(self):
        self.xml([{'type': 'ring', 'items': P3, 'center': '중심'}])      # lint OK 까지 본다

    def test_lint_still_finds_overlapping_circles(self):
        xml = self.xml([{'type': 'radial', 'center': '독서', 'items': P3}])
        box = [m for m in re.finditer(r'<hp:ellipse .*?</hp:ellipse>', xml, re.S) if '<hp:t>' in m.group()]
        at = [re.search(r'<hp:offset [^>]*>', m.group()).group() for m in box]
        moved = box[0].group().replace(at[0], at[1])
        out, src = self.dir / 'hit.hwpx', self.dir / 'doc.hwpx'
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(out, 'w') as b:
            for n in a.namelist():
                data = a.read(n)
                b.writestr(n, xml.replace(box[0].group(), moved).encode('utf-8') if n == 'Contents/section0.xml' else data)
        self.assertIn('서로 겹친 글 도형', run('gosu/tools/lint_hwpx.py', out).stdout)

    def test_preview_text_leaves_alt_text_out(self):
        _, out = self.make([{'type': 'bars', 'items': [['학생', 46]], 'unit': '%'}, {'type': 'para', 'text': '본문 글'}])
        with zipfile.ZipFile(out) as z:
            text = z.read('Preview/PrvText.txt').decode('utf-8')
        self.assertIn('본문 글', text)
        self.assertIn('46%', text)
        self.assertNotIn('막대:', text)


if __name__ == '__main__':
    unittest.main()
