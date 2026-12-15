"""drift_check: 양식을 채운 뒤 늘어난 줄·커지는 표 행·더 생길 쪽."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
LONG = ('지역 주민을 대상으로 하는 디지털 교육 프로그램에 참여하여 스마트폰 사진 정리와 온라인 민원 신청 방법을 '
        '배우고, 이를 바탕으로 우리 마을 어르신들께 배운 내용을 다시 알려 드리는 봉사 활동을 하고 싶어서 신청합니다.')


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=120,
                          env=dict(os.environ, PYTHONUTF8='1'))


class Drift(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        spec = self.dir / 'spec.json'
        spec.write_text(json.dumps({'blocks': ['신청서', {'table': {'rows': [
            ['성명', '○○'], ['주소', '○○'], ['사유', '○○']]}}, '본문 끝 문단']}, ensure_ascii=False),
            encoding='utf-8')
        self.form = self.dir / 'form.hwpx'
        r = run('make_hwpx_blocks.py', spec, self.form)
        self.assertEqual(r.returncode, 0, r.stderr)

    def fill(self, cells, src=None, rows=None):
        data, out = self.dir / 'map.json', self.dir / 'out.hwpx'
        if out.exists():
            out.unlink()
        mapping = {'cells': cells}
        if rows:
            mapping['rows'] = rows
        data.write_text(json.dumps(mapping, ensure_ascii=False), encoding='utf-8')
        r = run('fill_cells_hwpx.py', 'fill', src or self.form, out, data)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return out

    def drift(self, out, origin=None, *extra):
        r = run('drift_check.py', out, '--origin', origin or self.form, *extra)
        return r.returncode, json.loads(r.stdout)

    def test_short_value_does_not_grow(self):
        code, rep = self.drift(self.fill({'S0.T0.R0.C1': '홍길동'}))
        self.assertEqual((code, rep['grown'], rep['total_added_mm']), (0, [], 0.0))

    def test_long_value_grows_row(self):
        code, rep = self.drift(self.fill({'S0.T0.R2.C1': LONG}))
        self.assertEqual(code, 0)
        [g] = rep['grown']
        self.assertEqual((g['address'], g['kind'], g['row_grows'], g['measured']), ('S0.T0.R2.C1', 'cell', True, False))
        self.assertGreaterEqual(g['after'], 4)
        self.assertGreater(rep['total_added_mm'], 10)

    def test_mask_values_hides_text(self):
        _, rep = self.drift(self.fill({'S0.T0.R2.C1': LONG}), None, '--mask-values')
        self.assertTrue(rep['grown'][0]['text'].startswith('[가림 '))

    def with_cache(self, last_bottom):
        """원본 맨 바깥 문단마다 한글이 저장한 것 같은 줄 배치 캐시를 넣는다(마지막 문단 아래끝 = last_bottom)."""
        sys.path.insert(0, str(SCRIPTS))
        from fill_cells_hwpx import Q, parse, serialize
        cached = self.dir / 'cached.hwpx'
        with zipfile.ZipFile(self.form) as src, zipfile.ZipFile(cached, 'w') as dst:
            for info in src.infolist():
                data = src.read(info)
                if info.filename == 'Contents/section0.xml':
                    root, nsmap = parse(data)
                    ps = root.findall(Q('p'))
                    for i, p in enumerate(ps):
                        top = last_bottom - 1600 - (len(ps) - 1 - i) * 1600
                        arr = ET.SubElement(p, Q('linesegarray'))
                        ET.SubElement(arr, Q('lineseg'), {'textpos': '0', 'vertpos': str(top), 'vertsize': '1000',
                                                          'spacing': '600', 'horzsize': '42520'})
                    data = serialize(root, nsmap).encode('utf-8')
                dst.writestr(info, data)
        return cached

    def test_page_spill_when_last_page_is_nearly_full(self):
        cached = self.with_cache(last_bottom=70000)          # 본문 높이에 거의 닿은 원본
        code, rep = self.drift(self.fill({'S0.T0.R2.C1': LONG}, cached), cached)
        self.assertIsNotNone(rep['last_page_slack_mm'])
        self.assertTrue(rep['page_spill'])
        self.assertEqual(code, 1)

    def test_room_on_last_page_is_no_spill(self):
        cached = self.with_cache(last_bottom=20000)
        code, rep = self.drift(self.fill({'S0.T0.R2.C1': LONG}, cached), cached)
        self.assertGreater(rep['last_page_slack_mm'], 100)
        self.assertEqual((code, rep['page_spill']), (0, False))

    def test_growth_over_a_page_spills_without_cache(self):
        code, rep = self.drift(self.fill({'S0.T0.R2.C1': LONG * 14}))
        self.assertIsNone(rep['last_page_slack_mm'])
        self.assertEqual((code, rep['page_spill']), (1, True))

    def test_added_rows_count(self):
        out = self.fill({}, rows={'S0.T0': {'after': 2, 'values': [['비고', '추가']]}})
        _, rep = self.drift(out)
        self.assertEqual(rep['rows_added'][0]['rows'], 1)
        self.assertGreater(rep['rows_added'][0]['added_mm'], 0)

    def test_qa_origin_runs_drift(self):
        out = self.fill({'S0.T0.R2.C1': LONG})
        r = run('qa_hwpx.py', out, '--origin', self.form)
        names = [e['name'] for e in json.loads(r.stdout)['advisory']]
        self.assertIn('drift', names)


if __name__ == '__main__':
    unittest.main()
