"""예시마다 첫 쪽 미리보기 그림이 있고 examples/README.md 가 그것을 보여 주는지(렌더는 하지 않는다)."""
import importlib.util
from pathlib import Path
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('make_previews', ROOT / 'examples' / 'make_previews.py')
make_previews = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_previews)


class ExamplePreviews(unittest.TestCase):
    def test_every_example_has_preview_in_readme(self):
        readme = (ROOT / 'examples' / 'README.md').read_text(encoding='utf-8')
        names = [name for name, _ in make_previews.jobs()]
        self.assertGreaterEqual(len(names), 20)
        for name in names:
            with self.subTest(example=name):
                png = ROOT / 'examples' / 'previews' / f'{name}.png'
                self.assertTrue(png.is_file(), f'{png} 없음: python3 examples/make_previews.py {name}')
                with Image.open(png) as img:
                    self.assertEqual(img.width, make_previews.WIDTH)
                self.assertIn(f'previews/{name}.png', readme)

    def test_no_orphan_previews(self):
        names = {name for name, _ in make_previews.jobs()}
        orphans = {p.stem for p in (ROOT / 'examples' / 'previews').glob('*.png')} - names
        self.assertEqual(orphans, set())


if __name__ == '__main__':
    unittest.main()
