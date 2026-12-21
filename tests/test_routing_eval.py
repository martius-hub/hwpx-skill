"""evals/run_routing.py: routing.md 읽기와 채점(모델 없이, 저장한 답으로)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'evals'))
import run_routing  # noqa: E402


class RoutingEval(unittest.TestCase):
    def setUp(self):
        self.cases = {c['id']: c for c in run_routing.load_cases(ROOT / 'evals' / 'routing.md')}

    def test_cases_parsed(self):
        self.assertIn('6-2', self.cases)
        self.assertNotIn('---', self.cases)                      # 표 구분 줄은 요청이 아니다
        for cid, c in self.cases.items():
            self.assertTrue(run_routing.expected(c)[0], f'{cid}: 기대 도구(xxx.py)가 없음')

    def test_optional_options_not_required(self):
        self.assertEqual(run_routing.expected(self.cases['18'])[1], ['--dry-run'])

    def test_score(self):
        c = self.cases['11']
        good = '{"commands": ["python3 scripts/batch_fill.py 양식.hwpx 명단.csv out --map t.json --merge 인쇄본.hwpx"]}'
        self.assertEqual(run_routing.score(c, good)['score'], 3)
        bad = '{"commands": ["python3 scripts/batch_fill.py 양식.hwpx 명단.csv out --map t.json", "python3 scripts/hwpx_merge.py a b"]}'
        r = run_routing.score(c, bad)
        self.assertEqual((r['tool'], r['options'], r['avoid']), (1, 0, 0))
        # 이름의 일부만 같은 스크립트는 맞은 것으로 치지 않는다
        self.assertEqual(run_routing.score(self.cases['12'], 'batch_fill_hwpx.py --origin qa_hwpx.py')['tool'], 0)

    def test_cli_with_saved_responses(self):
        with tempfile.TemporaryDirectory() as d:
            saved = Path(d) / 'a.json'
            saved.write_text(json.dumps({'16': 'python3 scripts/qa_hwpx.py 문서.hwpx --official --review'}),
                             encoding='utf-8')
            r = subprocess.run([sys.executable, str(ROOT / 'evals' / 'run_routing.py'), '--responses', str(saved),
                                '--only', '16,17', '--json'], capture_output=True, encoding='utf-8', timeout=60)
        rep = json.loads(r.stdout)
        self.assertEqual((rep['score'], rep['max']), (4, 6))     # 16 은 3점, 답 없는 17 은 피함 1점만


if __name__ == '__main__':
    unittest.main()
