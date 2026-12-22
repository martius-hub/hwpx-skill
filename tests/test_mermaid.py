"""Mermaid 흐름도 → 한글 도형(hwpx_diagrams.py 의 mermaid 블록, mermaid_layout.mjs, mermaid_hwpx.py)."""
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
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import mermaid_hwpx  # noqa: E402


def node_major():
    exe = shutil.which('node')
    if not exe:
        return 0
    try:
        return int(subprocess.run([exe, '--version'], capture_output=True, text=True).stdout.strip().lstrip('v').split('.')[0])
    except (OSError, ValueError):
        return 0


HAS_NODE = node_major() >= 20

# mermaid_layout.mjs 가 낸 배치(Mermaid 13.0.0)를 줄인 것: Node 없이 그리기만 시험한다.
LAYOUT = {
    'ok': True, 'direction': 'TB', 'width': 368, 'height': 400, 'warnings': [],
    'groups': [{'id': 'S1', 'title': '1차 검토', 'x': 184, 'y': 60, 'w': 300, 'h': 110, 'title_at': [184, 15]}],
    'nodes': [
        {'id': 'A', 'shape': 'square', 'label': '신청서 접수', 'x': 183.5, 'y': 52, 'w': 152, 'h': 40.1},
        {'id': 'B', 'shape': 'diamond', 'label': '요건 검토', 'x': 183.5, 'y': 181.15, 'w': 166.1, 'h': 166.1},
        {'id': 'C', 'shape': 'round', 'label': '담당자<br>결재', 'x': 83, 'y': 330, 'w': 150, 'h': 46.1},
        {'id': 'D', 'shape': 'circle', 'label': '끝', 'x': 284, 'y': 330, 'w': 44, 'h': 44},
    ],
    'edges': [
        {'id': 'L_A_B_0', 'from': 'A', 'to': 'B', 'label': None, 'points': [[183.5, 72.05], [183.5, 98.1]],
         'label_at': None, 'start': None, 'end': 'arrow', 'pattern': 'solid', 'thick': False},
        {'id': 'L_B_C_0', 'from': 'B', 'to': 'C', 'label': '적합', 'label_at': [83, 290],
         'points': [[173.67, 264.2], [173.67, 282.2], [83, 282.2], [83, 307]],
         'start': None, 'end': 'arrow', 'pattern': 'dotted', 'thick': False},
        {'id': 'L_B_D_0', 'from': 'B', 'to': 'D', 'label': None, 'label_at': None,
         'points': [[193.33, 264.2], [193.33, 282.2], [284, 282.2], [284, 308]],
         'start': 'arrow', 'end': 'arrow', 'pattern': 'solid', 'thick': True},
    ],
}


def run(*args, stdin=None):
    return subprocess.run([sys.executable, str(SCRIPTS / 'hwpx_diagrams.py'), *map(str, args)], input=stdin,
                          capture_output=True, encoding='utf-8', timeout=300, env=dict(os.environ, PYTHONUTF8='1'))


class Draw(unittest.TestCase):
    """배치 JSON → 한글 도형(Node 없이)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def build(self, block):
        out = self.dir / 'flow.hwpx'
        spec = {'output': str(out), 'blocks': [{'type': 'para', 'text': '절차'}, block]}
        r = run('-', stdin=json.dumps(spec, ensure_ascii=False))
        return r, out

    def test_shapes_lines_and_alt_text(self):
        r, out = self.build({'type': 'mermaid', 'layout': LAYOUT, 'caption': '[그림 1] 절차'})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rep = json.loads(r.stdout)
        self.assertEqual(rep['lint'], 'OK', rep['lint_output'])
        info = rep['mermaid'][0]
        self.assertEqual((info['nodes'], info['edges']), (4, 3))
        self.assertGreaterEqual(info['font_pt'], mermaid_hwpx.MIN_PT)
        with zipfile.ZipFile(out) as z:
            sec = z.read('Contents/section0.xml').decode('utf-8')
        self.assertEqual(sec.count('<hp:container '), 1)
        self.assertEqual(sec.count('<hp:polygon '), 1)                   # 마름모
        self.assertEqual(sec.count('<hp:ellipse '), 1)                   # 원
        self.assertRegex(sec, r'<hp:rect [^>]*>.*?ratio="20"')            # 둥근 사각형
        self.assertIn('style="DOT"', sec)                                 # 점선 연결선
        self.assertIn('style="DASH"', sec)                                # 묶음(subgraph) 테
        self.assertIn('tailStyle="ARROW"', sec)
        self.assertIn('headStyle="ARROW"', sec)                           # 양쪽 화살표
        for word in ('신청서 접수', '요건 검토', '담당자', '결재', '적합', '1차 검토'):
            self.assertIn(word, sec)
        self.assertIn('<hp:shapeComment>흐름도: 신청서 접수 → 요건 검토 → 담당자 결재 → 끝</hp:shapeComment>', sec)
        self.assertEqual(subprocess.run([sys.executable, str(SCRIPTS / 'check_hwpx.py'), out],
                                        capture_output=True).returncode, 0)

    def test_lines_reach_diamond_sides(self):
        by_id = {n['id']: n for n in LAYOUT['nodes']}
        pts = mermaid_hwpx._touch(LAYOUT['edges'][1]['points'], by_id, 'B', 'C')
        b = by_id['B']
        dy = b['h'] / 2 * (1 - abs(173.67 - b['x']) / (b['w'] / 2))
        self.assertAlmostEqual(pts[0][1], b['y'] + dy, places=2)        # 꼭짓점 옆에서 나가는 선을 변까지 늘인다
        self.assertEqual(pts[-1], [83, 307])                              # 사각형 끝은 그대로

    def test_wide_chart_warns_and_alt_override(self):
        wide = json.loads(json.dumps(LAYOUT))
        wide['width'] = 3000
        r, out = self.build({'type': 'mermaid', 'layout': wide, 'alt': '민원 처리 절차도'})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        info = json.loads(r.stdout)['mermaid'][0]
        self.assertIn('TD', info['warning'])
        self.assertEqual(info['font_pt'], mermaid_hwpx.MIN_PT)
        with zipfile.ZipFile(out) as z:
            self.assertIn('<hp:shapeComment>민원 처리 절차도</hp:shapeComment>', z.read('Contents/section0.xml').decode())

    def test_missing_node_is_explained(self):
        with mock.patch('shutil.which', return_value=None):
            with self.assertRaises(mermaid_hwpx.MermaidError) as cm:
                mermaid_hwpx.layout('flowchart TD\n A --> B')
        self.assertIn('Node.js 20', str(cm.exception))
        self.assertIn('flow', str(cm.exception))


# Mermaid 13.0.0 의 ishikawa 파서가 낸 나무(postParse 의 cause:i.j 번호)를 옮겨 적은 것.
ISHIKAWA_CASES = [
    ('ishikawa 민원 지연\n  사람\n    교육\n  방법',
     '민원 지연', [('사람', [('교육', [])]), ('방법', [])]),
    ('ishikawa-beta\n%% 주석\n결과\n    사람\n  방법\n      깊은\n        더깊은\n   중간\n      옆',
     '결과', [('사람', []), ('방법', [('깊은', [('더깊은', [])])]), ('중간', [('옆', [])])]),
    ('ishikawa\n  결과\n  가\n      나\n    다\n  라',
     '결과', [('가', [('나', []), ('다', [])]), ('라', [])]),
    ('---\ntitle: 제목\n---\nishikawa\n  결과 &amp; 영향\n  사람<br>요인',
     '결과 &amp; 영향', [('사람<br>요인', [])]),
]


def tree(causes):
    return [(c['text'], tree(c['causes'])) for c in causes]


class Ishikawa(unittest.TestCase):
    def test_parse_matches_mermaid(self):
        for src, effect, causes in ISHIKAWA_CASES:
            t = mermaid_hwpx.parse_ishikawa(src)
            self.assertEqual((t['effect'], tree(t['causes'])), (effect, causes), src)

    def test_parse_errors(self):
        for src, word in (('ishikawa\n', '결과'), ('ishikawa\n  결과만', '원인'), ('mindmap\n  a', 'ishikawa')):
            with self.assertRaises(mermaid_hwpx.MermaidError) as cm:
                mermaid_hwpx.parse_ishikawa(src)
            self.assertIn(word, str(cm.exception))

    def test_kind_of(self):
        self.assertEqual(mermaid_hwpx.kind_of('%% 메모\nflowchart LR\n A-->B'), 'flowchart')
        self.assertEqual(mermaid_hwpx.kind_of(['---', 'title: x', '---', 'ishikawa-beta', ' 결과']), 'ishikawa')
        with self.assertRaises(mermaid_hwpx.MermaidError) as cm:
            mermaid_hwpx.kind_of('pie title 예산')
        self.assertIn('어골도', str(cm.exception))

    def test_fishbone_document_without_node(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch('shutil.which', return_value=None):
            out = Path(tmp) / 'f.hwpx'
            spec = {'output': str(out), 'blocks': [{'type': 'mermaid', 'caption': '[그림 1] 원인', 'source': [
                'ishikawa 민원 처리 지연', '  사람', '    담당자 부족', '    교육 미흡', '      신규 직원',
                '  방법', '    절차 복잡', '  설비', '    시스템 노후', '  환경']}]}
            r = run('-', stdin=json.dumps(spec, ensure_ascii=False))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            rep = json.loads(r.stdout)
            self.assertEqual(rep['lint'], 'OK', rep['lint_output'])
            self.assertEqual((rep['mermaid'][0]['kind'], rep['mermaid'][0]['causes']), ('ishikawa', 4))
            with zipfile.ZipFile(out) as z:
                sec = z.read('Contents/section0.xml').decode('utf-8')
        for word in ('민원 처리 지연', '사람', '담당자 부족', '신규', '환경', '원인</hp:t>'):
            self.assertIn(word, sec)
        self.assertIn('<hp:shapeComment>어골도: 결과 민원 처리 지연, 원인 사람(담당자 부족, 교육 미흡), 방법(절차 복잡), '
                      '설비(시스템 노후), 환경</hp:shapeComment>', sec)
        self.assertGreaterEqual(sec.count('tailStyle="ARROW"'), 1 + 4 + 4)    # 등뼈·큰 뼈·잔뼈


# 담당 띠(스윔레인)를 시험할 배치: 크기·묶음 소속만 쓰고 자리는 swimlanes() 가 새로 정한다.
LANES = {
    'ok': True, 'direction': 'LR', 'width': 0, 'height': 0, 'warnings': [],
    'groups': [{'id': 'S1', 'title': '민원인', 'parent': None}, {'id': 'S2', 'title': '담당 부서', 'parent': None},
               {'id': 'S3', 'title': '내부', 'parent': 'S2'}],
    'nodes': [{'id': 'A', 'shape': 'stadium', 'label': '신청', 'group': 'S1', 'w': 90, 'h': 40},
              {'id': 'B', 'shape': 'square', 'label': '검토', 'group': 'S2', 'w': 90, 'h': 40},
              {'id': 'C', 'shape': 'diamond', 'label': '적합?', 'group': 'S2', 'w': 100, 'h': 100},
              {'id': 'D', 'shape': 'square', 'label': '결재', 'group': 'S3', 'w': 90, 'h': 40},
              {'id': 'E', 'shape': 'square', 'label': '보완', 'group': 'S1', 'w': 90, 'h': 40}],
    'edges': [{'id': 'e1', 'from': 'A', 'to': 'B', 'label': None},
              {'id': 'e2', 'from': 'B', 'to': 'C', 'label': None},
              {'id': 'e3', 'from': 'C', 'to': 'D', 'label': '예'},
              {'id': 'e4', 'from': 'C', 'to': 'E', 'label': '아니오'},
              {'id': 'e5', 'from': 'E', 'to': 'B', 'label': None, 'pattern': 'dotted'}],
}


class Swimlanes(unittest.TestCase):
    def lay(self, direction='LR'):
        return mermaid_hwpx.swimlanes({**LANES, 'direction': direction})

    def test_lanes_follow_top_level_subgraphs(self):
        d = self.lay()
        self.assertEqual([ln['title'] for ln in d['lanes']], ['민원인', '담당 부서'])   # 안쪽 묶음(내부)은 바깥 띠로
        nodes = {n['id']: n for n in d['nodes']}
        for nid, k in (('A', 0), ('E', 0), ('B', 1), ('C', 1), ('D', 1)):
            x0, y0, w, h = d['lanes'][k]['box']
            self.assertTrue(y0 <= nodes[nid]['y'] - nodes[nid]['h'] / 2 and nodes[nid]['y'] + nodes[nid]['h'] / 2 <= y0 + h, nid)
        xs = [nodes[k]['x'] for k in 'ABCD']
        self.assertEqual(xs, sorted(xs))                                     # 연결 순서대로 왼쪽에서 오른쪽
        self.assertEqual(d['groups'], [])
        self.assertEqual(d['width'], d['lanes'][0]['box'][2])

    def test_back_edge_stays_in_source_lane(self):
        d = self.lay()
        back = next(e for e in d['edges'] if e['id'] == 'e5')
        y0, h = d['lanes'][0]['box'][1], d['lanes'][0]['box'][3]
        turn = back['points'][1:-1]
        self.assertTrue(all(y0 <= y <= y0 + h for _, y in turn), back['points'])
        self.assertTrue(all(abs(a[0] - b[0]) < 0.01 or abs(a[1] - b[1]) < 0.01
                            for a, b in zip(back['points'], back['points'][1:])))   # 가로·세로 도막만

    def test_label_gap_and_vertical_lanes(self):
        d = self.lay()
        e3 = next(e for e in d['edges'] if e['id'] == 'e3')
        nodes = {n['id']: n for n in d['nodes']}
        self.assertIsNotNone(e3['label_at'])
        self.assertGreater(nodes['D']['x'] - nodes['D']['w'] / 2 - (nodes['C']['x'] + nodes['C']['w'] / 2),
                           mermaid_hwpx.LANE_GAP)                           # 글이 앉을 틈을 넓힌다
        td = self.lay('TD')
        ys = [n['y'] for n in sorted(td['nodes'], key=lambda n: 'ABCD'.find(n['id'])) if n['id'] in 'ABCD']
        self.assertEqual(ys, sorted(ys))
        self.assertEqual(td['lanes'][0]['head'][1], 0)                       # 세로 띠는 머리 칸이 위

    def assert_labels_clear(self, d, avail=None):
        s, _, pt = mermaid_hwpx._fit(d, avail)
        seen = 0
        for e in d['edges']:
            if not e.get('label'):
                continue
            seen += 1
            _, tw, th = mermaid_hwpx._label_box(mermaid_hwpx._lines(e['label']), pt)      # draw() 가 그리는 글 상자(mm)
            x, y, w, h = *e['label_at'], tw / s, th / s
            for n in d['nodes']:
                gap = max(abs(n['x'] - x) - (n['w'] + w) / 2, abs(n['y'] - y) - (n['h'] + h) / 2)
                self.assertGreater(gap, 3, (d['direction'], e['label'], n['label']))
            self.assertTrue(w / 2 <= x <= d['width'] - w / 2 and h / 2 <= y <= d['height'] - h / 2, e)
            self.assertTrue(any(min(a[0], b[0]) - .1 <= x <= max(a[0], b[0]) + .1 and min(a[1], b[1]) - .1 <= y <= max(a[1], b[1]) + .1
                                for a, b in zip(e['points'], e['points'][1:])), '글은 제 선 위에 앉는다')
        self.assertTrue(seen)

    def test_return_line_label_clears_every_node(self):
        def node(i, label, group, w, h=40.1, shape='square'):
            return {'id': i, 'label': label, 'group': group, 'w': w, 'h': h, 'shape': shape}
        # flowchart TD / AI: C, G / 저장소 도구: D, E / C-->D-->E, E-->|예| G, E-.->|아니오| C 를 Mermaid 가 잰 크기
        data = {**LANES, 'groups': [{'id': 'S2', 'title': 'AI', 'parent': None}, {'id': 'S3', 'title': '저장소 도구', 'parent': None}],
                'nodes': [node('C', '명세 작성', 'S2', 152), node('G', '파일 전달', 'S2', 152), node('D', '문서 생성', 'S3', 152),
                          node('E', '검증 통과?', 'S3', 166.1, 166.1, 'diamond')]}
        for back in ('아니오', '고쳐서 다시 만들기', '고쳐서<br>다시 만들기'):
            data['edges'] = [{'id': 'a', 'from': 'C', 'to': 'D'}, {'id': 'b', 'from': 'D', 'to': 'E'},
                             {'id': 'c', 'from': 'E', 'to': 'G', 'label': '예'},
                             {'id': 'd', 'from': 'E', 'to': 'C', 'label': back, 'pattern': 'dotted'}]
            for direction in ('TB', 'LR', 'BT', 'RL'):
                for avail in (170, 60):                                          # 60: 글자가 최소 크기로 남아 상자가 커진다
                    with self.subTest(back=back, direction=direction, avail=avail):
                        self.assert_labels_clear(mermaid_hwpx.swimlanes({**data, 'direction': direction}, avail), avail)

    def test_same_step_and_skipping_labels_clear_every_node(self):
        nodes = [{'id': k, 'label': k, 'shape': 'square', 'group': g, 'w': 120, 'h': 40}
                 for k, g in (('A', 'S1'), ('B', 'S1'), ('C', 'S1'), ('D', 'S2'))]
        edges = [{'id': '1', 'from': 'A', 'to': 'B'}, {'id': '2', 'from': 'B', 'to': 'C'},
                 {'id': '3', 'from': 'A', 'to': 'C', 'label': '바로 결재'}, {'id': '4', 'from': 'A', 'to': 'D'},
                 {'id': '5', 'from': 'C', 'to': 'A', 'label': '반려'}, {'id': '6', 'from': 'D', 'to': 'B', 'label': '의견 회신'}]
        for direction in ('TB', 'LR'):
            with self.subTest(direction=direction):
                self.assert_labels_clear(mermaid_hwpx.swimlanes({**LANES, 'direction': direction, 'nodes': nodes, 'edges': edges}, 170), 170)

    def test_layout_without_label_trouble_is_unchanged(self):
        data = {**LANES, 'direction': 'LR'}
        self.assertEqual(mermaid_hwpx.swimlanes(data, 170), mermaid_hwpx._swimlanes(data))

    def test_needs_subgraph(self):
        with self.assertRaises(mermaid_hwpx.MermaidError):
            mermaid_hwpx.swimlanes({**LANES, 'groups': []})

    def test_swimlane_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 's.hwpx'
            spec = {'output': str(out), 'blocks': [{'type': 'mermaid', 'lanes': True, 'layout': LANES}]}
            r = run('-', stdin=json.dumps(spec, ensure_ascii=False))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            rep = json.loads(r.stdout)
            self.assertEqual(rep['lint'], 'OK', rep['lint_output'])
            self.assertEqual(rep['mermaid'][0]['kind'], 'swimlane')
            with zipfile.ZipFile(out) as z:
                sec = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('민원인', sec)
        self.assertIn('style="DOT"', sec)


def make_blocks(*args, stdin=None):
    return subprocess.run([sys.executable, str(SCRIPTS / 'make_hwpx_blocks.py'), *map(str, args)], input=stdin,
                          capture_output=True, encoding='utf-8', timeout=300, env=dict(os.environ, PYTHONUTF8='1'))


class Markdown(unittest.TestCase):
    """make_hwpx_blocks.py 의 ```mermaid 펜스와 {"mermaid": …} 블록."""

    def test_fence_becomes_block_with_caption(self):
        import make_hwpx_blocks as mk
        md = ('# 제목\n\n```mermaid lanes\nflowchart LR\n  A --> B\n```\n\n[그림 1] 절차\n\n'
              '~~~mermaid\nishikawa 지연\n  사람\n~~~\n본문\n\n```text\n그대로\n```\n')
        blocks = mk.markdown_to_spec(md)['blocks']
        ms = [b['mermaid'] for b in blocks if isinstance(b, dict) and 'mermaid' in b]
        self.assertEqual(ms, [{'source': ['flowchart LR', '  A --> B'], 'lanes': True, 'caption': '[그림 1] 절차'},
                              {'source': ['ishikawa 지연', '  사람']}])
        self.assertIn('본문', blocks)
        self.assertIn('그대로', blocks)                                       # 다른 펜스는 그대로 본문
        self.assertNotIn('[그림 1] 절차', blocks)

    def test_validate(self):
        import make_hwpx_blocks as mk
        self.assertTrue(any('source' in p for p in mk.validate_spec({'blocks': [{'mermaid': {}}]})))
        self.assertTrue(any('lane' in p for p in mk.validate_spec({'blocks': [{'mermaid': {'source': 'x', 'lane': 1}}]})))
        self.assertEqual(mk.validate_spec({'blocks': [{'mermaid': {'source': 'x', 'caption': 'c', 'lanes': True}}]}), [])

    def test_markdown_document_without_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            md, out = Path(tmp) / 'a.md', Path(tmp) / 'a.hwpx'
            md.write_text('# 원인 분석\n\n```mermaid\nishikawa 처리 지연\n  사람\n    인력 부족\n  방법\n```\n'
                          '그림 1. 지연 원인\n\n1. 대책은 다음과 같다.\n', encoding='utf-8')
            r = make_blocks(md, out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn('mermaid 1번째(ishikawa)', r.stderr)
            self.assertEqual(subprocess.run([sys.executable, str(SCRIPTS / 'check_hwpx.py'), out],
                                            capture_output=True).returncode, 0)
            with zipfile.ZipFile(out) as z:
                sec = z.read('Contents/section0.xml').decode('utf-8')
                head = z.read('Contents/header.xml').decode('utf-8')
        self.assertEqual(sec.count('<hp:container '), 1)
        self.assertIn('인력 부족', sec)
        self.assertIn('그림 1. 지연 원인', sec)
        for ref in set(re.findall(r'charPrIDRef="(\d+)"', sec)):              # 도형 글의 글자 모양도 머리에 있다
            self.assertIn(f'<hh:charPr id="{ref}"', head)
        for ref in set(re.findall(r'paraPrIDRef="(\d+)"', sec)):
            self.assertIn(f'<hh:paraPr id="{ref}"', head)

    def test_error_names_block(self):
        spec = {'blocks': [{'mermaid': {'source': 'pie title 예산'}}]}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 's.json'
            p.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
            r = make_blocks(p, Path(tmp) / 'o.hwpx')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('mermaid 1번째', r.stderr)


@unittest.skipUnless(HAS_NODE, 'Node.js 20+ 가 없어 Mermaid 배치는 건너뜀')
class Layout(unittest.TestCase):
    def test_layout_reads_shapes_labels_and_link_styles(self):
        d = mermaid_hwpx.layout(['flowchart TD', '  A[신청서 접수] --> B{요건 검토}',
                                 '  B -->|적합| C(담당자 결재)', '  B -. 부적합 .-> D[[반려 통보]]',
                                 '  C ==> E((끝))', '  D <--> E', '  E --o F', '  F --- G'])
        nodes = {n['id']: n for n in d['nodes']}
        self.assertEqual({k: nodes[k]['shape'] for k in 'ABCDE'},
                         {'A': 'square', 'B': 'diamond', 'C': 'round', 'D': 'subroutine', 'E': 'circle'})
        self.assertEqual(nodes['A']['label'], '신청서 접수')
        self.assertEqual(nodes['F']['label'], 'F')
        edges = {(e['from'], e['to']): e for e in d['edges']}
        self.assertEqual(edges[('B', 'C')]['label'], '적합')
        self.assertIsNotNone(edges[('B', 'C')]['label_at'])
        self.assertEqual(edges[('B', 'D')]['pattern'], 'dotted')
        self.assertEqual(edges[('B', 'D')]['label'], '부적합')
        self.assertTrue(edges[('C', 'E')]['thick'])
        self.assertEqual((edges[('D', 'E')]['start'], edges[('D', 'E')]['end']), ('arrow', 'arrow'))
        self.assertEqual(edges[('E', 'F')]['end'], 'circle')
        self.assertEqual((edges[('F', 'G')]['start'], edges[('F', 'G')]['end']), (None, None))
        self.assertGreater(nodes['C']['y'], nodes['A']['y'])            # TD: 아래로

    def test_block_keeps_double_brackets_and_subgraph(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'm.hwpx'
            spec = {'output': str(out), 'blocks': [{'type': 'mermaid', 'source': [
                'flowchart LR', '  subgraph S1[1차 검토]', '    A[접수] --> B[[서류 확인]]', '  end', '  B --> C{심의}']}]}
            r = run('-', stdin=json.dumps(spec, ensure_ascii=False))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with zipfile.ZipFile(out) as z:
                sec = z.read('Contents/section0.xml').decode('utf-8')
        self.assertIn('서류 확인', sec)                                  # [[ ]] 가 확인 표시로 바뀌지 않는다
        self.assertNotIn('C00000', sec)
        self.assertIn('1차 검토', sec)
        self.assertIn('style="DASH"', sec)

    def test_errors_stop_with_block_number(self):
        for source, word in (('pie title 예산\n "가" : 1', '흐름도'), ('flowchart TD\n A -->', '문법 오류')):
            spec = {'output': '/nonexistent/x.hwpx', 'blocks': [{'type': 'para', 'text': 'a'},
                                                               {'type': 'mermaid', 'source': source}]}
            r = run('-', stdin=json.dumps(spec, ensure_ascii=False))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('block 1 "mermaid"', r.stderr)
            self.assertIn(word, r.stderr)

    def test_layout_script_is_deterministic(self):
        src = 'flowchart TD\n A[가] --> B{나}\n B --> C[다]\n B --> D[라]\n'
        outs = [subprocess.run(['node', str(SCRIPTS / 'mermaid_layout.mjs'), '-'], input=src, capture_output=True,
                               encoding='utf-8', timeout=120).stdout for _ in range(2)]
        self.assertEqual(outs[0], outs[1])
        self.assertTrue(re.search(r'"ok":true', outs[0]))

    def test_layout_reports_subgraph_membership(self):
        d = mermaid_hwpx.layout('flowchart LR\n  A[접수] --> B\n  subgraph S1[민원인]\n    A\n  end\n'
                                '  subgraph S2[부서]\n    B[검토]\n    subgraph S3[내부]\n      C[결재]\n    end\n  end\n  B --> C\n')
        self.assertEqual({n['id']: n['group'] for n in d['nodes']}, {'A': 'S1', 'B': 'S2', 'C': 'S3'})
        self.assertEqual({g['id']: g['parent'] for g in d['groups']}, {'S1': None, 'S2': None, 'S3': 'S2'})

    def test_markdown_flowchart_and_lanes(self):
        with tempfile.TemporaryDirectory() as tmp:
            md, out = Path(tmp) / 'a.md', Path(tmp) / 'a.hwpx'
            md.write_text('# 절차\n\n```mermaid\nflowchart TD\n  A[접수] --> B{검토}\n  B -->|적합| C[[결재]]\n```\n\n'
                          '```mermaid lanes\nflowchart LR\n  subgraph 민원인\n    a([신청])\n  end\n'
                          '  subgraph 부서\n    b[검토]\n  end\n  a --> b\n```\n', encoding='utf-8')
            r = make_blocks(md, out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn('(flowchart)', r.stderr)
            self.assertIn('(swimlane)', r.stderr)
            with zipfile.ZipFile(out) as z:
                sec = z.read('Contents/section0.xml').decode('utf-8')
        self.assertEqual(sec.count('<hp:container '), 2)
        self.assertIn('결재', sec)


if __name__ == '__main__':
    unittest.main()
