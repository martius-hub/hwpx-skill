"""fill_cells_hwpx inspect: 표 안의 표가 어느 칸에 있는지 알려 주고, 바깥 칸을 채워도 안쪽 표는 그대로."""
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


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=120,
                          env=dict(os.environ, PYTHONUTF8='1'))


def nest(src, out):
    """make_hwpx_blocks 로 만든 표 두 개 가운데 둘째 표를 첫 표의 R1.C1 칸 안으로 옮긴다."""
    with zipfile.ZipFile(src) as z:
        infos = [(i, z.read(i.filename)) for i in z.infolist()]
    sec = dict((i.filename, d) for i, d in infos)['Contents/section0.xml'].decode('utf-8')
    outer, inner = re.findall(r'<hp:tbl .*?</hp:tbl>', sec, re.S)
    holder = re.search(r'<hp:p [^>]*><hp:run[^>]*>' + re.escape(inner) + r'<hp:t/></hp:run></hp:p>', sec).group(0)
    sec = sec.replace(holder, '')
    cell = re.findall(r'<hp:tc .*?</hp:tc>', outer, re.S)[3]
    t = re.search(r'<hp:t>[^<]*</hp:t>', cell).group(0)
    sec = sec.replace(cell, cell.replace(t, t + '</hp:run><hp:run charPrIDRef="0">'
                                          + inner.replace('treatAsChar="0"', 'treatAsChar="1"') + '<hp:t/>', 1))
    with zipfile.ZipFile(out, 'w') as z:
        for i, d in infos:
            if i.filename == 'Contents/section0.xml':
                d = sec.encode('utf-8')
            z.writestr(i, d, compress_type=zipfile.ZIP_STORED if i.filename == 'mimetype' else zipfile.ZIP_DEFLATED)


class NestedInspect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        spec = d / 'spec.json'
        spec.write_text(json.dumps({'blocks': [{'table': {'rows': [['구분', '내용'], ['세부', '○○']]}},
                                               {'table': {'rows': [['안1', '○○'], ['안2', '○○']]}}]},
                                   ensure_ascii=False), encoding='utf-8')
        flat = d / 'flat.hwpx'
        self.assertEqual(run('make_hwpx_blocks.py', spec, flat).returncode, 0)
        self.form = d / 'nested.hwpx'
        nest(flat, self.form)
        self.assertEqual(run('check_hwpx.py', self.form).returncode, 0)
        self.dir = d

    def test_inspect_names_parent_cell(self):
        lines = run('fill_cells_hwpx.py', 'inspect', self.form).stdout.splitlines()
        self.assertIn('S0.T0.R1.C1        [칸] ○○ [표 S0.T1]', lines)
        self.assertIn('S0.T1              (표: S0.T0.R1.C1 칸 안의 표)', lines)
        self.assertLess(lines.index('S0.T0.R1.C1        [칸] ○○ [표 S0.T1]'),
                        lines.index('S0.T1              (표: S0.T0.R1.C1 칸 안의 표)'))
        self.assertIn('S0.T1.R0.C1        [칸] ○○', lines)

    def test_fill_outer_and_inner_cells(self):
        m, out = self.dir / 'm.json', self.dir / 'out.hwpx'
        m.write_text(json.dumps({'cells': {'S0.T0.R1.C1': '바깥값', 'S0.T1.R0.C1': '안값'}}, ensure_ascii=False),
                     encoding='utf-8')
        r = run('fill_cells_hwpx.py', 'fill', self.form, out, m)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = run('fill_cells_hwpx.py', 'inspect', out).stdout.splitlines()
        self.assertIn('S0.T0.R1.C1        [칸] 바깥값 [표 S0.T1]', lines)
        self.assertIn('S0.T1.R0.C1        [칸] 안값', lines)
        self.assertIn('S0.T1.R1.C0        [칸] 안2', lines)
        self.assertEqual(run('check_hwpx.py', out, self.form).returncode, 0)


if __name__ == '__main__':
    unittest.main()
