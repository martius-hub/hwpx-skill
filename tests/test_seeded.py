"""오류를 심어 둔 원고(hangeul-gosu seeded_*)에서 점검 도구가 심어 둔 오류를 모두 잡는지."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
SEEDED = ROOT / 'tests' / 'fixtures' / 'seeded'


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                          encoding='utf-8', timeout=60, env=dict(os.environ, PYTHONIOENCODING='utf-8'))


def rules(script, *args):
    result = run(script, *args)
    return {f['rule'] for f in json.loads(result.stdout)['findings']}


class Seeded(unittest.TestCase):
    def test_style_errors(self):
        doc = SEEDED / 'seeded_errors.txt'
        self.assertLessEqual({'SLOP_METAPHOR', 'SLOP_DOUBLE_PASSIVE'}, rules('slop_lint.py', doc, '--json'))
        self.assertIn('QUESTION_EXCLAIM', rules('munche_lint.py', doc, '--json'))
        gonmun = json.loads(run('gonmun_lint.py', '--file', doc, '--format', 'json').stdout)
        self.assertLessEqual({'AI_EM_DASH', 'COLON_SPACE', 'DATE_NO_SPACE'},
                             {f['rule'] for f in gonmun['findings']})
        terms = run('check_terms.py', doc, SEEDED / 'seeded_terms.json', '--json')
        self.assertEqual(terms.returncode, 1)
        self.assertEqual([g['group'] for g in json.loads(terms.stdout)['terms']], ['함께 읽는 시간'])

    def test_numbers(self):
        out = run('gosu/tools/check_numbers.py', SEEDED / 'seeded_numbers.txt').stdout
        self.assertEqual(out.count('같은 전체 인원에서 나오지 않음'), 2)
        self.assertIn('더한 값 105', out)
        self.assertIn('○○', out)

    def test_official(self):
        doc = SEEDED / 'seeded_official.txt'
        gonmun = json.loads(run('gonmun_lint.py', '--file', doc, '--format', 'json').stdout)
        self.assertLessEqual({'DATE_NO_SPACE', 'DATE_ZERO_PAD', 'DATE_NO_END_DOT', 'DATE_KOREAN', 'TIME_AMPM',
                              'MONEY_NO_HANGUL'}, {f['rule'] for f in gonmun['findings']})
        out = run('gosu/tools/check_official.py', doc, '--letter').stdout
        self.assertIn("'붙임'", out)
        self.assertIn("'끝.'", out)


if __name__ == '__main__':
    unittest.main()
