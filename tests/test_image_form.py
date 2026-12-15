"""image_form: 그림 양식의 선·격자를 mm 로 재고, 렌더와 겹쳐 어긋남을 잰다."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import image_form  # noqa: E402

PX = 300 / 25.4          # 300dpi
COLS = [20, 45, 105, 190]
ROWS = [40, 52, 64, 94]


def page(path, shift_mm=0.0, words=True):
    """A4 세로 300dpi: 3열×3행 표(바깥 0.5mm, 안 0.15mm)와 글자 획 같은 짧은 선."""
    img = Image.new('L', (int(210 * PX), int(297 * PX)), 255)
    d = ImageDraw.Draw(img)
    p = lambda mm: int(round(mm * PX))
    for i, y in enumerate(ROWS):
        w = 6 if i in (0, len(ROWS) - 1) else 2
        d.rectangle([p(COLS[0]), p(y + shift_mm) - w // 2, p(COLS[-1]), p(y + shift_mm) + w // 2], fill=0)
    for i, x in enumerate(COLS):
        w = 6 if i in (0, len(COLS) - 1) else 2
        d.rectangle([p(x) - w // 2, p(ROWS[0] + shift_mm), p(x) + w // 2, p(ROWS[-1] + shift_mm)], fill=0)
    if words:   # 이름표 칸 안의 글자 획(10mm 가로 획), 표 위 제목
        d.rectangle([p(25), p(45 + shift_mm), p(35), p(45.3 + shift_mm)], fill=0)
        d.rectangle([p(80), p(20), p(130), p(26)], fill=0)
    img.save(path)


class ImageForm(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_measure_grid_in_mm(self):
        page(self.dir / 't.png')
        r = image_form.measure(str(self.dir / 't.png'))
        self.assertEqual(len(r['grid_x']), 4)
        self.assertEqual(len(r['grid_y']), 4)            # 글자 획(10mm)은 선이 아니다
        for got, want in zip(r['cols_mm'], [25, 60, 85]):
            self.assertAlmostEqual(got, want, delta=0.3)
        for got, want in zip(r['rows_mm'], [12, 12, 30]):
            self.assertAlmostEqual(got, want, delta=0.3)
        self.assertAlmostEqual(r['table_width_mm'], 170, delta=0.3)
        self.assertAlmostEqual(r['margin_mm']['left'], 20, delta=0.5)
        self.assertAlmostEqual(r['margin_mm']['top'], 20, delta=0.5)
        thick = sorted(l['thick'] for l in r['lines_h'])
        self.assertLess(thick[0], 0.3)
        self.assertGreater(thick[-1], 0.4)
        self.assertEqual(r['spec_hint']['table']['heights_mm'], r['rows_mm'])

    def test_overlay_same_page_is_ok(self):
        page(self.dir / 't.png')
        page(self.dir / 'r.png')
        rep = image_form.overlay(str(self.dir / 't.png'), str(self.dir / 'r.png'), str(self.dir / 'o.png'),
                                 str(self.dir / 's.png'))
        self.assertTrue(rep['ok'])
        self.assertLessEqual(rep['max_offset_mm'], 0.2)
        with Image.open(self.dir / 'o.png') as o:
            self.assertEqual(o.mode, 'RGB')

    def test_overlay_reports_shift(self):
        page(self.dir / 't.png')
        page(self.dir / 'r.png', shift_mm=2.0)
        r = subprocess.run([sys.executable, str(SCRIPTS / 'image_form.py'), 'overlay', self.dir / 't.png',
                            self.dir / 'r.png', self.dir / 'o.png', '--json'], capture_output=True, encoding='utf-8')
        self.assertEqual(r.returncode, 1, r.stderr)
        rep = json.loads(r.stdout)
        self.assertAlmostEqual(rep['max_offset_mm'], 2.0, delta=0.3)
        self.assertTrue(all(abs(d) < 0.3 for d in rep['offsets']['x']))
        with Image.open(self.dir / 'o.png') as o:      # 원본에만 있는 선은 빨강
            px = o.getpixel((int(100 * PX), int(ROWS[1] * PX)))
            self.assertEqual(px, (255, 0, 0))


if __name__ == '__main__':
    unittest.main()
