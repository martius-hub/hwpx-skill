"""typeset 끝 줄 자간(RD14)과 make_hwpx_blocks 표 뒤 간격(RD13)."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
LINE = '가람시는 시민 누구나 디지털 기기를 편하게 쓸 수 있도록 도서관 디지털 교실을 두 배'


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                          encoding='utf-8', timeout=120, env=dict(os.environ, PYTHONUTF8='1'))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def build(self, blocks, name='a.hwpx'):
        spec = self.dir / (name + '.json')
        spec.write_text(json.dumps({'blocks': blocks}, ensure_ascii=False), encoding='utf-8')
        out = self.dir / name
        r = run('make_hwpx_blocks.py', spec, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def part(self, doc, name):
        with zipfile.ZipFile(doc) as z:
            return z.read(name).decode('utf-8')


class TailSpacing(Base):
    def typeset(self, doc, *extra):
        out = self.dir / ('t-' + doc.name)
        r = run('typeset.py', doc, '-o', out, '--new-document', *extra)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return out, json.loads(r.stdout)

    def spacing_of_paragraphs(self, doc):
        header, section = self.part(doc, 'Contents/header.xml'), self.part(doc, 'Contents/section0.xml')
        spacing = {cid: int(v) for cid, v in re.findall(
            r'<hh:charPr id="(\d+)".*?<hh:spacing hangul="(-?\d+)"', header, re.S)}
        runs = re.findall(r'<hp:run charPrIDRef="(\d+)"><hp:t>([^<]+)</hp:t>', section)
        return [(text, spacing[cid]) for cid, text in runs]

    def test_short_tail_is_tightened_away(self):
        doc = self.build([LINE + '로 함.', LINE + '로 늘리고 저녁반을 새로 연다고 밝혔다. 이번 확대는 수강생 만족도 조사 '
                                        '결과를 반영한 것으로 저녁반은 화요일 운영함.'])
        out, report = self.typeset(doc)
        self.assertEqual(report['tail_spacing'], 1)
        found = dict(self.spacing_of_paragraphs(out))
        self.assertTrue(-8 <= found[LINE + '로 함.'] < 0)
        self.assertEqual([v for t, v in found.items() if t.startswith(LINE + '로 늘리고')], [0])   # 끝 줄이 길다

    def test_switch_off_keeps_character_shapes(self):
        doc = self.build([LINE + '로 함.'])
        out, report = self.typeset(doc, '--no-tail-spacing')
        self.assertEqual(report['tail_spacing'], 0)
        self.assertEqual(set(v for _, v in self.spacing_of_paragraphs(out)), {0})

    def test_one_line_paragraph_untouched(self):
        doc = self.build(['짧은 문단.'])
        _, report = self.typeset(doc)
        self.assertEqual((report['tail_spacing'], report['tail_advice']), (0, 0))


class SpaceAfterTable(Base):
    def margins(self, doc):
        return [(int(t), int(b)) for t, b in re.findall(r'<hp:outMargin [^>]*top="(\d+)" bottom="(\d+)"',
                                                        self.part(doc, 'Contents/section0.xml'))]

    def test_space_before_after_table_moves_to_table_margin(self):
        doc = self.build(['앞', {'table': {'rows': [['가', '나']]}}, {'text': '뒤', 'space_before': 10}])
        self.assertEqual(self.margins(doc), [(283, 1283)])
        section = self.part(doc, 'Contents/section0.xml')
        header = self.part(doc, 'Contents/header.xml')
        pid = re.search(r'<hp:p [^>]*paraPrIDRef="(\d+)"[^>]*><hp:run charPrIDRef="\d+"><hp:t>뒤<', section).group(1)
        para = re.search(r'<hh:paraPr id="%s".*?</hh:paraPr>' % pid, header, re.S).group(0)
        self.assertTrue(all(v == '0' for v in re.findall(r'<hc:prev value="(\d+)"', para)))

    def test_table_space_keys(self):
        doc = self.build([{'table': {'rows': [['가']], 'space_before': 5, 'space_after': 2}}, '끝'])
        self.assertEqual(self.margins(doc), [(783, 483)])

    def test_space_before_elsewhere_is_kept(self):
        doc = self.build(['앞', {'text': '뒤', 'space_before': 10}])
        self.assertEqual(self.margins(doc), [])
        self.assertIn('<hc:prev value="1000"', self.part(doc, 'Contents/header.xml'))


if __name__ == '__main__':
    unittest.main()
