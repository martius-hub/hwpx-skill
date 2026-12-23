"""rhwp 0.9.3 사례: 누름틀 안내문이 제 글자 크기로 그려진다(0.9.2는 바탕 글자 크기로 그림)."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'node 없음')
class FieldGuideText(unittest.TestCase):
    def test_guide_text_keeps_its_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run(
                [NODE, str(ROOT / 'scripts/rhwp_render.mjs'),
                 str(ROOT / 'templates/standard-forms/gian.hwpx'), tmp],
                capture_output=True, encoding='utf-8', timeout=120)
            report = json.loads(run.stdout)
            svg = (Path(tmp) / 'page-001.svg').read_text(encoding='utf-8')
        version = json.loads((ROOT / 'scripts/vendor/rhwp/package.json').read_text(encoding='utf-8'))['version']
        self.assertEqual(report['rhwp_version'], version)
        sizes = {}
        for tag, char in re.findall(r'<text\b([^>]*)>([^<])</text>', svg):
            sizes.setdefault(char, []).append(float(re.search(r'font-size="([\d.]+)"', tag).group(1)))
        # '행정기관명'의 '행'은 제목 크기, '수신'의 '신'은 본문 크기
        self.assertGreater(max(sizes['행']), 1.5 * min(sizes['신']))


if __name__ == '__main__':
    unittest.main()
