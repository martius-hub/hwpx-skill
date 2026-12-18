"""make_hwpx_blocks: 구역(가로 용지·여백)·머리말·꼬리말·그림 블록, Markdown 그림 줄."""
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
MM = 283.465


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=120,
                          env=dict(os.environ, PYTHONUTF8='1'))


def png(path, w, h):
    """표준 라이브러리만으로 단색 PNG."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    raw = b''.join(b'\x00' + b'\x30\x60\x90' * w for _ in range(h))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


class BlocksLayout(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def build(self, spec, ok=True):
        src, out = self.dir / 'spec.json', self.dir / 'out.hwpx'
        if out.exists():
            out.unlink()
        src.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
        r = run('make_hwpx_blocks.py', src, out)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
            checked = run('check_hwpx.py', out)
            self.assertEqual(checked.returncode, 0, checked.stdout)
        return r, out

    def test_sections_landscape_and_header_footer(self):
        _, out = self.build({
            'header': '기관 · 문서', 'footer': {'text': '대외비', 'bold': True}, 'page_number': True,
            'blocks': ['세로 본문',
                       {'section': {'landscape': True, 'header': '붙임 1', 'margins_mm': {'left': 15, 'right': 15}}},
                       {'table': {'rows': [['가', '나']]}},
                       {'section': {'header': False, 'footer': False, 'page_number': False}},
                       '머리말 없는 쪽']})
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            secs = [z.read(f'Contents/section{i}.xml').decode() for i in range(3)]
            head = z.read('Contents/header.xml').decode()
            hpf = z.read('Contents/content.hpf').decode()
        self.assertNotIn('Contents/section3.xml', names)
        self.assertIn('secCnt="3"', head)
        for i in range(3):
            self.assertIn(f'href="Contents/section{i}.xml"', hpf)
            self.assertIn(f'idref="section{i}"', hpf)
        orient = [re.search(r'<hp:pagePr landscape="(\w+)"', x).group(1) for x in secs]
        self.assertEqual(orient, ['WIDELY', 'NARROWLY', 'WIDELY'])
        # 가로 구역의 표는 가로 본문 폭(297 - 15 - 15 mm)에 맞는다
        width = int(re.search(r'<hp:tbl[^>]*>.*?<hp:sz width="(\d+)"', secs[1], re.S).group(1))
        self.assertAlmostEqual(width / MM, 297 - 30, delta=1)
        self.assertIn('기관 · 문서', secs[0])
        self.assertIn('대외비', secs[0])
        self.assertIn('붙임 1', secs[1])
        self.assertNotIn('기관 · 문서', secs[1])          # 구역 머리말이 문서 머리말을 대신한다
        self.assertIn('대외비', secs[1])                  # 꼬리말은 문서 설정을 이어받는다
        # 끈 구역은 앞의 머리말·꼬리말·쪽 번호가 이어지지 않게 빈 것·자리 없음으로 덮는다
        self.assertRegex(secs[2], r'<hp:header [^>]*>.*?</hp:header>')
        self.assertNotIn('붙임 1', secs[2])
        self.assertNotIn('대외비', secs[2])
        self.assertIn('pageNum pos="NONE"', secs[2])
        # 쪽 번호가 아래 가운데면 꼬리말은 기본으로 왼쪽
        foot = re.search(r'<hp:footer .*?</hp:footer>', secs[0], re.S).group(0)
        pid = re.search(r'paraPrIDRef="(\d+)"', foot).group(1)
        self.assertRegex(head, rf'<hh:paraPr id="{pid}"[^>]*>(?:(?!</hh:paraPr>).)*horizontal="LEFT"')

    def test_header_off_in_first_section_adds_nothing(self):
        _, out = self.build({'blocks': ['본문']})
        with zipfile.ZipFile(out) as z:
            sec = z.read('Contents/section0.xml').decode()
        self.assertNotIn('<hp:header', sec)
        self.assertNotIn('pageNum', sec)

    def test_image_block(self):
        png(self.dir / 'logo.png', 200, 100)
        _, out = self.build({'blocks': [
            {'image': {'path': 'logo.png', 'width_mm': 40, 'alt': '기관 로고', 'caption': '그림 1. 로고'}},
            {'image': {'path': 'logo.png', 'width_mm': 999}}]})
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            sec = z.read('Contents/section0.xml').decode()
            hpf = z.read('Contents/content.hpf').decode()
            self.assertEqual(z.read('BinData/image1.png'), (self.dir / 'logo.png').read_bytes())
        self.assertIn('BinData/image2.png', names)
        self.assertIn('href="BinData/image1.png" media-type="image/png" isEmbeded="1"', hpf)
        sizes = [(int(w), int(h)) for w, h in re.findall(r'<hp:sz width="(\d+)" widthRelTo="ABSOLUTE" '
                                                          r'height="(\d+)"', sec)]
        self.assertAlmostEqual(sizes[0][0] / MM, 40, delta=0.1)
        self.assertAlmostEqual(sizes[0][1] / MM, 20, delta=0.1)       # 그림 비율(2:1) 유지
        self.assertAlmostEqual(sizes[1][0] / MM, 210 - 40, delta=0.5)  # 본문 폭으로 줄임
        self.assertAlmostEqual(sizes[1][0] / sizes[1][1], 2, delta=0.01)
        self.assertIn('treatAsChar="1"', sec)
        self.assertIn('<hp:shapeComment>기관 로고</hp:shapeComment>', sec)
        self.assertIn('그림 1. 로고', sec)
        qa = json.loads(run('qa_hwpx.py', out).stdout)
        self.assertTrue(qa['ok'], qa['errors'])

    def test_image_errors_are_clear(self):
        r, _ = self.build({'blocks': [{'image': {'path': 'missing.png'}}]}, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('그림 파일을 열 수 없습니다: missing.png', r.stderr)
        self.assertNotIn('Traceback', r.stderr)
        (self.dir / 'note.png').write_text('그림 아님', encoding='utf-8')
        r, _ = self.build({'blocks': [{'image': {'path': 'note.png'}}]}, ok=False)
        self.assertIn('그림 형식을 알 수 없습니다', r.stderr)
        r, _ = self.build({'blocks': [{'image': {'pth': 'a.png'}},
                                      {'section': {'landscap': True, 'header': {'txt': 'x'}}}]}, ok=False)
        self.assertEqual(r.returncode, 2)
        for expect in ('blocks[0].image: "path"', '"landscap" (혹시 "landscape"?)', 'blocks[1].section.header: 모르는 키 "txt"'):
            self.assertIn(expect, r.stderr)

    def test_markdown_image_line(self):
        png(self.dir / 'chart.png', 300, 150)
        md = self.dir / 'doc.md'
        md.write_text('# 보고\n\n![예산 추이 그래프](chart.png)\n\n![웹 그림](https://example.com/a.png)\n',
                      encoding='utf-8')
        spec = json.loads(run('make_hwpx_blocks.py', md, '--print-spec').stdout)
        self.assertIn({'image': {'path': 'chart.png', 'alt': '예산 추이 그래프'}}, spec['blocks'])
        self.assertFalse(any('example.com' in json.dumps(b) and 'image' in b
                             for b in spec['blocks'] if isinstance(b, dict)))
        out = self.dir / 'md.hwpx'
        cwd_elsewhere = subprocess.run([sys.executable, str(SCRIPTS / 'make_hwpx_blocks.py'), str(md), str(out)],
                                       capture_output=True, encoding='utf-8', cwd=str(SCRIPTS),
                                       env=dict(os.environ, PYTHONUTF8='1'))
        self.assertEqual(cwd_elsewhere.returncode, 0, cwd_elsewhere.stderr)   # 그림 경로는 원고 파일 기준
        with zipfile.ZipFile(out) as z:
            self.assertIn('BinData/image1.png', z.namelist())


if __name__ == '__main__':
    unittest.main()
