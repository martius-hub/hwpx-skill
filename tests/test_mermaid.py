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


if __name__ == '__main__':
    unittest.main()
