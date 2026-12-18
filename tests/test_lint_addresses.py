"""린트 지적의 블록 주소(.hwpx): 문단 S0.P3, 표 칸 S0.T1.R2.C1 (para_hwpx --list, fill_cells_hwpx inspect 와 같은 꼴)."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import doc_lines  # noqa: E402

SPEC = {'blocks': [
    '사업 계획',
    '회의는 2026.1.6 오후 3시에 열었다. 결국 핵심은 사람이 아니라 문화다.',
    {'table': {'header_row': True, 'rows': [['구분', '금액(원)'], ['인건비', '1,200'], ['운영비', '800'],
                                             ['합계', '2,100']]}},
    '산출근거: 10명 × 100,000원 = 1,500,000원',
    {'table': {'rows': [['일정', '2026.2.3 회의'], [{'text': '합친 칸 2026.3.4', 'colspan': 2}]]}},
]}


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=60)


class LintAddresses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        spec = cls.dir / 'spec.json'
        spec.write_text(json.dumps(SPEC, ensure_ascii=False), encoding='utf-8')
        cls.doc = cls.dir / '문서.hwpx'
        done = run('make_hwpx_blocks.py', spec, cls.doc)
        assert done.returncode == 0, done.stderr

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def findings(self, script, *args, key='findings'):
        done = run(script, *args)
        self.assertIn(done.returncode, (0, 1, 2), done.stderr)
        return json.loads(done.stdout)[key]

    def by_rule(self, findings, rule):
        return [(f['match' if 'match' in f else 'text'], f.get('address'), f.get('block'))
                for f in findings if f['rule'] == rule]

    def inspect_addresses(self):
        out = run('fill_cells_hwpx.py', 'inspect', self.doc).stdout
        return {line.split()[0]: line for line in out.splitlines() if line.startswith('S')}

    def test_lines_are_unchanged_and_addresses_match_inspect(self):
        text, addrs = doc_lines.hwpx_lines_with_addresses(self.doc)
        self.assertEqual(text, doc_lines.hwpx_lines(self.doc))
        self.assertEqual(len(text), len(addrs))
        known = self.inspect_addresses()
        paras = {a['address'] for a in addrs if a and 'address' in a}
        cells = {c for a in addrs if a and 'cells' in a for c in a['cells'] if c}
        self.assertEqual(paras, {'S0.P0', 'S0.P1', 'S0.P3'})
        self.assertTrue(paras | cells <= set(known), (paras | cells) - set(known))
        listed = {p['address'] for p in json.loads(run('para_hwpx.py', self.doc, '--list').stdout)}
        self.assertTrue(paras <= listed)
        md_lines, md_addrs = doc_lines.lines_with_addresses(SCRIPTS.parent / 'README.md')
        self.assertEqual(set(md_addrs), {None})

    def test_gonmun_paragraph_and_cell_addresses(self):
        findings = self.findings('gonmun_lint.py', '--hwpx', self.doc, '--json')
        self.assertEqual(self.by_rule(findings, 'DATE_NO_SPACE'),
                         [('2026.1.6', 'S0.P1', 'para'), ('2026.2.3', 'S0.T1.R0.C1', 'cell'),
                          ('2026.3.4', 'S0.T1.R1.C0', 'cell')])
        self.assertEqual(self.by_rule(findings, 'TIME_AMPM'), [('오후 3시', 'S0.P1', 'para')])
        doc_level = [f for f in findings if f['rule'] == 'DOC_SUMMARY_MISSING'][0]
        self.assertNotIn('address', doc_level)                     # 문서 정보 지적에는 주소가 없다
        text = run('gonmun_lint.py', '--hwpx', self.doc, '--format', 'text').stdout
        self.assertIn('— 날짜 온점 뒤에 한 칸씩 띄워야 함 → 예) 2025. 1. 6.  @S0.P1', text)

    def test_budget_cell_and_paragraph(self):
        findings = self.findings('budget_lint.py', self.doc, '--json')
        self.assertEqual(self.by_rule(findings, 'BUDGET_TOTAL_MISMATCH'), [('2,100', 'S0.T0.R3.C1', 'cell')])
        self.assertEqual(self.by_rule(findings, 'BUDGET_CALC_MISMATCH')[0][1:], ('S0.P3', 'para'))

    def test_munche_reads_hwpx_with_addresses(self):
        findings = self.findings('munche_lint.py', self.doc, '--json')
        self.assertEqual({(f['rule'], f.get('address')) for f in findings if f['rule'] == 'RHETORIC_CONTRAST'},
                         {('RHETORIC_CONTRAST', 'S0.P1')})
        human = run('munche_lint.py', self.doc).stdout
        self.assertIn('@S0.P1', human)

    def test_other_lints_keep_working_and_add_addresses(self):
        for script in ('slop_lint.py', 'logic_lint.py'):
            with self.subTest(script=script):
                for f in self.findings(script, self.doc, '--json'):
                    if 'address' in f:
                        self.assertRegex(f['address'], r'^S\d+\.(P\d+|T\d+\.R\d+(\.C\d+)?)$')
        md = self.dir / '원고.md'
        md.write_text('표와 같이 인건비는 1,300원이다.\n', encoding='utf-8')
        for f in self.findings('munche_lint.py', md, '--json'):
            self.assertNotIn('address', f)                          # .md 에는 주소가 없다

    def test_number_lint_review_gets_address(self):
        spec = self.dir / 'num.json'
        spec.write_text(json.dumps({'blocks': [
            '인건비는 1,300억원으로 늘었다.',
            {'table': {'rows': [['구분', '2026', '2027'], ['인건비(억원)', '1,200', '1,250'],
                                ['운영비(억원)', '800', '820'], ['합계(억원)', '2,000', '2,070']]}}]},
            ensure_ascii=False), encoding='utf-8')
        doc = self.dir / 'num.hwpx'
        self.assertEqual(run('make_hwpx_blocks.py', spec, doc).returncode, 0)
        review = self.findings('number_lint.py', doc, '--json', key='review')
        self.assertEqual([(r['match'], r.get('address')) for r in review], [('1,300억원', 'S0.P0')])

    def test_address_for_row_fallback(self):
        info = {'table': 'S0.T2', 'row': 1, 'cells': ['S0.T2.R1.C0', 'S0.T2.R1.C1'], 'texts': ['가 나', '가 다']}
        self.assertEqual(doc_lines.address_for(info, '가'), {'address': 'S0.T2.R1', 'block': 'row'})
        self.assertEqual(doc_lines.address_for(info, '나'), {'address': 'S0.T2.R1.C0', 'block': 'cell'})
        self.assertEqual(doc_lines.address_for(info, '가나|가다'), {'address': 'S0.T2.R1', 'block': 'row'})
        self.assertIsNone(doc_lines.address_for(None, 'x'))

    def test_fix_by_address_clears_the_finding(self):
        """지적 주소를 그대로 fill_cells_hwpx.py 에 넘겨 고치면 다시 검수할 때 그 지적이 없어진다."""
        findings = self.findings('gonmun_lint.py', '--hwpx', self.doc, '--json')
        fixes = {}
        for f in findings:
            if f['rule'] == 'DATE_NO_SPACE':
                current = self.inspect_addresses()[f['address']]
                text = re.sub(r'^\S+\s+(\[칸\]\s*)?', '', current)
                fixes[f['address']] = text.replace(f['match'], f['match'].replace('.', '. ').rstrip() + '.')
        self.assertEqual(len(fixes), 3)
        mapping = self.dir / 'fix.json'
        mapping.write_text(json.dumps({'cells': fixes, 'overwrite': list(fixes)}, ensure_ascii=False), encoding='utf-8')
        fixed = self.dir / '고침.hwpx'
        done = run('fill_cells_hwpx.py', 'fill', self.doc, fixed, mapping)
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        after = self.findings('gonmun_lint.py', '--hwpx', fixed, '--json')
        self.assertEqual(self.by_rule(after, 'DATE_NO_SPACE'), [])


if __name__ == '__main__':
    unittest.main()
