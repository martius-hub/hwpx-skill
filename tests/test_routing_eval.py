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

    def test_mistakes_seen_in_real_answers(self):
        def score(cid, *commands, notes=''):
            return run_routing.score(self.cases[cid], json.dumps({'commands': commands, 'notes': notes}, ensure_ascii=False))
        seal = 'python3 scripts/seal_hwpx.py a.hwpx b.hwpx d.png'
        self.assertEqual(score('14', seal, 'python3 scripts/qa_hwpx.py b.hwpx --origin a.hwpx --render out/')['avoid'], 0)
        ok = score('14', seal, 'python3 scripts/qa_hwpx.py b.hwpx --render out/', notes='--origin 은 붙이지 않음')
        self.assertEqual(ok['score'], 3)                          # notes 의 설명은 쓴 것으로 치지 않는다
        convert, qa = 'python3 scripts/convert_hwp.py a.hwp', 'python3 scripts/qa_hwpx.py a.hwpx'
        fill = 'python3 scripts/fill_cells_hwpx.py fill a.hwpx b.hwpx m.json'
        inspect = 'python3 scripts/fill_cells_hwpx.py inspect a.hwpx'
        self.assertEqual(score('13', convert, inspect, qa, fill)['score'], 3)
        self.assertEqual(score('13', convert, inspect, fill, qa)['options'], 0)
        # 없는 옵션, 원본 덮어쓰기, 말하지 않은 담당 띠
        self.assertEqual(score('19', 'python3 scripts/export_md.py a.hwpx -o a.md')['score'], 3)
        self.assertEqual(score('19', 'python3 scripts/export_md.py a.hwpx -o a.md --no-such')['options'], 0)
        for page, ok in (('out/page-1.png', True), ('r.hwpx', False)):
            unknown, _ = run_routing.bad_calls([f'python3 scripts/image_form.py overlay a.png {page} o.png'])
            self.assertEqual(not unknown, ok, page)
        for name, ok in (('minutes', True), ('meeting-minutes', False)):
            unknown, _ = run_routing.bad_calls([f'python3 scripts/make_hwpx_blocks.py examples/forms/{name}.json r.hwpx'])
            self.assertEqual(not unknown, ok, name)
        copied = ['cp examples/forms/minutes.json examples/forms/mine.json',
                  'python3 scripts/make_hwpx_blocks.py examples/forms/mine.json r.hwpx']
        self.assertEqual(run_routing.bad_calls(copied), ([], []))
        self.assertEqual(run_routing.bad_calls(['python3 scripts/qa_hwpx.py "$(ls -t *.hwpx | head -1)" --review']), ([], []))
        same = score('18', 'python3 scripts/redact_hwpx.py a.hwpx a.hwpx --dry-run')
        self.assertEqual((same['options'], same['avoid']), (1, 0))
        flow = ('python3 scripts/hwpx_diagrams.py s.json r.hwpx', 'python3 scripts/qa_hwpx.py r.hwpx --render out/')
        self.assertEqual(score('6-1', *flow, notes='{"type": "mermaid"}')['score'], 3)
        self.assertEqual(score('6-1', *flow, notes='{"type": "mermaid", "lanes": true}')['avoid'], 0)

        explained = score('6-1', *flow, notes='{"type": "mermaid"} 담당별 띠가 필요하면 "lanes": true를 더한다')
        self.assertEqual(explained['score'], 3)
        self.assertEqual(score('6-2', *flow, notes='type은 mermaid, lanes는 true')['score'], 3)
        broken = '{"commands": ["python3 scripts/export_md.py a.hwpx -o a.md"], "notes": "--no-such 는 없음"]}'
        self.assertEqual(run_routing.score(self.cases['19'], broken)['score'], 3)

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
