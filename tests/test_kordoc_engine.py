"""convert_hwp.py의 kordoc 선택 엔진(kordoc to-hwpx).

kordoc이 없어도 돌도록 가짜 CLI(fixtures/fake_kordoc.cjs)를 KORDOC_BIN으로 가리켜 시험한다.
진짜 kordoc이 깔려 있으면(KORDOC_BIN 또는 PATH·npx) 마지막 시험이 실제로 변환해 본다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / 'scripts'
FAKE = TESTS / 'fixtures' / 'fake_kordoc.cjs'
HWP = TESTS / 'fixtures' / 'labor_template.hwp'
sys.path.insert(0, str(SCRIPTS))


def run(script, *args, env=None):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=120, env=env)


@unittest.skipUnless(shutil.which('node'), 'requires Node.js for the fake kordoc CLI')
class KordocEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.log = self.dir / 'calls.jsonl'
        spec = self.dir / 'spec.json'
        spec.write_text(json.dumps({'blocks': ['근로계약서 변환 시험', {'table': {'rows': [['갑', '을']]}}]},
                                   ensure_ascii=False), encoding='utf-8')
        self.hwpx = self.dir / 'made.hwpx'
        done = run('make_hwpx_blocks.py', spec, self.hwpx)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.env = {k: v for k, v in os.environ.items() if k != 'KORDOC_OFFLINE'}
        self.env.update(KORDOC_BIN=str(FAKE), FAKE_KORDOC_HWPX=str(self.hwpx), FAKE_KORDOC_LOG=str(self.log))

    def calls(self):
        return [json.loads(line) for line in self.log.read_text(encoding='utf-8').splitlines()]

    def test_kordoc_engine_converts_and_runs_offline(self):
        out = self.dir / 'out.hwpx'
        done = run('convert_hwp.py', HWP, '-o', out, '--engine', 'kordoc', '--json', env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        report = json.loads(done.stdout)
        self.assertEqual((report['engine'], report['skipped']), ('kordoc', []))
        self.assertEqual(out.read_bytes(), self.hwpx.read_bytes())
        (call,) = self.calls()
        self.assertEqual(call['args'][0], 'to-hwpx')
        self.assertEqual(call['args'][-2:], ['--engine', 'kordoc'])   # 한컴은 hancom 엔진이 따로 맡는다
        self.assertEqual(call['offline'], '1')                         # 기본은 외부 통신 없이
        self.assertEqual(call['npm_offline'], 'true')                  # npx가 패키지를 내려받지 않게

    def test_user_kordoc_offline_value_is_kept(self):
        out = self.dir / 'out.hwpx'
        env = dict(self.env, KORDOC_OFFLINE='0')
        done = run('convert_hwp.py', HWP, '-o', out, '--engine', 'kordoc', env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.calls()[0]['offline'], '0')

    def test_existing_output_stops_before_kordoc(self):
        out = self.dir / 'out.hwpx'
        out.write_bytes(b'USER FILE')
        done = run('convert_hwp.py', HWP, '-o', out, '--engine', 'kordoc', env=self.env)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('--force', done.stderr)
        self.assertEqual(out.read_bytes(), b'USER FILE')
        self.assertFalse(self.log.exists())
        done = run('convert_hwp.py', HWP, '-o', out, '--engine', 'kordoc', '--force', env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(out.read_bytes(), self.hwpx.read_bytes())

    def test_kordoc_failure_is_reported_and_nothing_written(self):
        out = self.dir / 'out.hwpx'
        env = dict(self.env, FAKE_KORDOC_FAIL='HWP 3.x 암호 문서')
        done = run('convert_hwp.py', HWP, '-o', out, '--engine', 'kordoc', env=env)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('HWP 3.x 암호 문서', done.stderr)
        self.assertFalse(out.exists())

    def test_broken_kordoc_output_fails_structure_check(self):
        broken = self.dir / 'broken.hwpx'
        broken.write_bytes(b'not a zip')
        out = self.dir / 'out.hwpx'
        done = run('convert_hwp.py', HWP, '-o', out, '--engine', 'kordoc', env=dict(self.env, FAKE_KORDOC_HWPX=str(broken)))
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse(out.exists())

    def test_auto_tries_kordoc_after_python_hwpx_and_before_rhwp(self):
        import convert_hwp
        self.assertEqual(convert_hwp.ENGINES, ('hancom', 'python-hwpx', 'kordoc', 'rhwp'))
        others = {name: (lambda name=name: f'test: no {name}') for name in ('hancom', 'python-hwpx')}
        out = self.dir / 'auto.hwpx'
        with patch.dict(os.environ, self.env), patch.dict(convert_hwp.UNAVAILABLE, others):
            import kordoc_bridge
            kordoc_bridge.find_kordoc.cache_clear()
            self.addCleanup(kordoc_bridge.find_kordoc.cache_clear)
            report = convert_hwp.convert_report(HWP, out)
        self.assertEqual(report['engine'], 'kordoc')
        self.assertEqual([name for name, _ in report['skipped']], ['hancom', 'python-hwpx'])   # rhwp까지 가지 않는다

    def test_missing_kordoc_is_skipped_with_reason(self):
        import kordoc_bridge
        env = dict(self.env, KORDOC_BIN=str(self.dir / 'no-such-kordoc'), PATH=str(self.dir))
        with patch.dict(os.environ, env, clear=True):
            kordoc_bridge.find_kordoc.cache_clear()
            self.addCleanup(kordoc_bridge.find_kordoc.cache_clear)
            reason = kordoc_bridge.kordoc_unavailable()
        self.assertTrue(reason)
        done = run('convert_hwp.py', HWP, '-o', self.dir / 'x.hwpx', '--engine', 'kordoc', env=env)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('kordoc 엔진을 쓸 수 없습니다', done.stderr)


class RealKordoc(unittest.TestCase):
    """진짜 kordoc이 깔려 있을 때만: 변환 결과가 구조 검증과 qa_hwpx를 통과하는지."""

    def test_real_kordoc_to_hwpx(self):
        import kordoc_bridge
        kordoc_bridge.find_kordoc.cache_clear()
        if kordoc_bridge.kordoc_unavailable():
            self.skipTest('kordoc not installed')
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'labor.hwpx'
            done = run('convert_hwp.py', HWP, '-o', out, '--engine', 'kordoc', '--json')
            self.assertEqual(done.returncode, 0, done.stderr)
            qa = json.loads(run('qa_hwpx.py', out).stdout)
            self.assertTrue(qa['ok'], qa['errors'])
            self.assertIn('근로', run('verify_hwpx.py', out).stdout)


if __name__ == '__main__':
    unittest.main()
