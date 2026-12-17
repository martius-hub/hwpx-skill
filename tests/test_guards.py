"""zip_gate(압축 폭탄·경로 탈출), fill_cells_hwpx 의 체크박스·덮어쓰기 가드·안내문 서식 정규화."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import zip_gate  # noqa: E402

HP = '{http://www.hancom.co.kr/hwpml/2011/paragraph}'
HH = '{http://www.hancom.co.kr/hwpml/2011/head}'


# render_hwpx.py 는 Node(rhwp)와 Chromium 단계에 각각 120초를 준다. 첫 렌더는 Windows 러너에서 Chromium
# 냉시동·글꼴 풀기로 40초를 넘기므로, 렌더를 부르는 시험은 도구 자신의 한도보다 짧게 끊지 않는다.
def run(script, *args, env=None):
    timeout = 300 if script == 'render_hwpx.py' else 60
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=timeout,
                          env=dict(os.environ, **(env or {})))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_ok(self, *args, **kw):
        result = run(*args, **kw)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result.stdout

    def make(self, blocks, name='form.hwpx', **extra):
        spec = self.dir / (name + '.json')
        spec.write_text(json.dumps(dict(extra, blocks=blocks), ensure_ascii=False), encoding='utf-8')
        doc = self.dir / name
        self.run_ok('make_hwpx_blocks.py', spec, doc)
        return doc

    def cells(self, doc):
        listing = self.run_ok('fill_cells_hwpx.py', 'inspect', doc)
        return dict(re.findall(r'^(\S+)\s+\[칸\] (.*)$', listing, re.M))

    def fill(self, doc, mapping, ok=True):
        data, out = self.dir / 'map.json', self.dir / 'out.hwpx'
        if out.exists():
            out.unlink()
        data.write_text(json.dumps(mapping, ensure_ascii=False), encoding='utf-8')
        result = run('fill_cells_hwpx.py', 'fill', doc, out, data)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result, out


class ZipGate(Base):
    def repack(self, doc, extra):
        bad = self.dir / 'bad.hwpx'
        with zipfile.ZipFile(doc) as src, zipfile.ZipFile(bad, 'w') as dst:
            for info in src.infolist():
                dst.writestr(info, src.read(info))
            for name, data in extra:
                info = zipfile.ZipInfo('placeholder')
                info.filename = name        # Windows의 ZipInfo는 역슬래시를 /로 바꾸므로 이름을 나중에 넣는다
                info.compress_type = zipfile.ZIP_DEFLATED
                dst.writestr(info, data)
        return bad

    def test_normal_document_passes(self):
        doc = self.make(['본문'])
        self.assertEqual(zip_gate.inspect(doc), [])
        self.run_ok('zip_gate.py', doc)

    def test_bomb_is_stopped_while_decompressing(self):
        doc = self.make(['본문'])
        bad = self.repack(doc, [('BinData/zeros.bin', b'\0' * (3 * 1024 * 1024))])
        env = {'HWPX_ZIP_MAX_ENTRY_MB': '1'}
        result = run('verify_hwpx.py', bad, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('너무 큼', result.stderr + result.stdout)
        result = run('fill_cells_hwpx.py', 'inspect', bad, env=env)
        self.assertNotEqual(result.returncode, 0)
        # 압축률만으로도 잡는다(16 MiB 넘게 풀리는데 200배 넘게 줄어든 파트)
        bomb = self.repack(doc, [('BinData/zeros.bin', b'\0' * (20 * 1024 * 1024))])
        self.assertTrue(any('압축률' in p for p in zip_gate.inspect(bomb)))

    def test_total_size_and_entry_count(self):
        doc = self.make(['본문'])
        bad = self.repack(doc, [(f'BinData/b{i}.bin', os.urandom(400 * 1024)) for i in range(4)])
        lim = dict(zip_gate.limits(), max_total=1024 * 1024)
        self.assertTrue(any('모든 파트' in p for p in zip_gate.inspect(bad, lim)))
        lim = dict(zip_gate.limits(), max_entries=3)
        self.assertTrue(any('파트가 너무 많음' in p for p in zip_gate.inspect(bad, lim)))

    def test_bad_names(self):
        doc = self.make(['본문'])
        for name in ('../evil.xml', '/etc/x', 'C:/x', 'a\\b'):
            bad = self.repack(doc, [(name, b'x')])
            problems = zip_gate.inspect(bad)
            self.assertTrue(problems, name)
            result = run('check_hwpx.py', bad)
            self.assertNotEqual(result.returncode, 0, name)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            dup = self.repack(doc, [('Contents/section0.xml', b'<x/>')])
        self.assertTrue(any('두 번' in p for p in zip_gate.inspect(dup)))

    def test_unsafe_archive_is_bad_zip(self):
        self.assertTrue(issubclass(zip_gate.UnsafeArchive, zipfile.BadZipFile))


class FillGuards(Base):
    def test_checkbox_toggles_in_place(self):
        doc = self.make([{'table': {'rows': [
            ['동의 여부', '□ 동의함    □ 동의하지 않음'],
            ['수신 방법', '문자 □   우편 □'],
            ['확인', '□'],
        ]}}])
        cells = self.cells(doc)
        agree, recv, confirm = (a for a, t in cells.items() if a.endswith('.C1'))
        _, out = self.fill(doc, {'checkboxes': {agree: '동의함', recv: ['우편'], confirm: True}})
        after = self.cells(out)
        self.assertEqual(after[agree], '☑ 동의함    □ 동의하지 않음')
        self.assertEqual(after[recv], '문자 □   우편 ☑')
        self.assertEqual(after[confirm], '☑')
        self.run_ok('check_hwpx.py', out, doc)

    def test_checkbox_errors_save_nothing(self):
        doc = self.make([{'table': {'rows': [['동의', '□ 예 □ 아니요'], ['비고', '없음']]}}])
        cells = self.cells(doc)
        a = next(k for k, v in cells.items() if v.startswith('□'))
        b = next(k for k, v in cells.items() if v == '없음')
        for want in (True, '모름'):
            result, out = self.fill(doc, {'checkboxes': {a: want}}, ok=False)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertFalse(out.exists())
        result, _ = self.fill(doc, {'checkboxes': {b: True}}, ok=False)
        self.assertIn('상자(□) 글자가 없습니다', result.stderr)

    def test_bracket_checkbox_and_base_label_preview(self):
        doc = self.make([{'table': {'rows': [
            ['성명(법인명 또는 사업자명)', ''],
            ['주소(연락처):', ''],
            ['동의', '[ ] 예    [ ] 아니오'],
            ['성별', '[ ] 남 / [ ] 여'],
            ['신고 구분', '[ ] 변경 신고   [ ] 변경 허가'],
            ['확인', '예 [ ] / 아니오 [ ]'],
            ['단독', '[ ]'],
        ]}}])
        labels = self.dir / 'base-labels.json'
        labels.write_text(json.dumps([
            {'label': '성명', 'direction': 'right'},
            {'label': '주소', 'direction': 'right'},
        ], ensure_ascii=False), encoding='utf-8')
        preview = json.loads(self.run_ok('fill_cells_hwpx.py', 'preview', doc, labels))
        self.assertTrue(preview['ok'], preview)
        got = {e['label']: e for e in preview['labels']}
        self.assertEqual(got['성명']['candidates'][0]['address'], 'S0.T0.R0.C1')
        self.assertEqual(got['성명']['label_match'], 'normalized')
        self.assertEqual(got['주소']['candidates'][0]['address'], 'S0.T0.R1.C1')

        # 모호한 앞 낱말('변경')은 거부하고 저장하지 않는다
        res, bad_out = self.fill(doc, {'checkboxes': {'S0.T0.R4.C1': '변경'}}, ok=False)
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertFalse(bad_out.exists())

        _, out = self.fill(doc, {
            'cells': {'S0.T0.R0.C1': '홍길동', 'S0.T0.R1.C1': '서울시 중구'},
            'checkboxes': {
                'S0.T0.R2.C1': '예',
                'S0.T0.R3.C1': '여',
                'S0.T0.R4.C1': '변경 허가',
                'S0.T0.R5.C1': '예',
                'S0.T0.R6.C1': True,
            },
        })
        after = self.cells(out)
        self.assertEqual(after['S0.T0.R2.C1'], '[√] 예    [ ] 아니오')
        self.assertEqual(after['S0.T0.R3.C1'], '[ ] 남 / [√] 여')
        self.assertEqual(after['S0.T0.R4.C1'], '[ ] 변경 신고   [√] 변경 허가')
        self.assertEqual(after['S0.T0.R5.C1'], '예 [√] / 아니오 [ ]')
        self.assertEqual(after['S0.T0.R6.C1'], '[√]')
        self.run_ok('check_hwpx.py', out, doc)

        # 정확한 라벨('성명')이 있으면 괄호 설명 라벨('성명(법인명)')과 충돌하지 않는다
        doc2 = self.make([{'table': {'rows': [
            ['성명', ''],
            ['성명(법인명)', ''],
        ]}}])
        lbl2 = self.dir / 'exact-first.json'
        lbl2.write_text(json.dumps([{'label': '성명', 'direction': 'right'}], ensure_ascii=False), encoding='utf-8')
        prev2 = json.loads(self.run_ok('fill_cells_hwpx.py', 'preview', doc2, lbl2))
        self.assertTrue(prev2['ok'], prev2)
        self.assertEqual(prev2['labels'][0]['candidates'][0]['address'], 'S0.T0.R0.C1')

    def test_overwrite_guard(self):
        doc = self.make([{'table': {'rows': [
            ['성명', '김예시'],
            ['날짜', '      년    월    일'],
            ['금액', '            원'],
            ['서명', '(인)'],
            ['담당', '○○○'],
            ['비고', '예) 연락 가능한 시간'],
        ]}}])
        cells = {t: a for a, t in self.cells(doc).items() if a.endswith('.C1')}
        name = cells['김예시']
        blanks = {a: '값' for t, a in cells.items() if a != name}
        self.fill(doc, {'cells': blanks})                         # 빈칸과 다름없는 칸은 그대로 채운다
        result, out = self.fill(doc, {'cells': {name: '홍길동'}}, ok=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn(name, result.stderr)
        self.assertFalse(out.exists())
        for overwrite in (True, [name]):
            _, out = self.fill(doc, {'cells': {name: '홍길동'}, 'overwrite': overwrite})
            self.assertEqual(self.cells(out)[name], '홍길동')
        self.fill(doc, {'cells': {name: '김예시'}})                # 같은 값은 바꾸는 것이 아니다
        result, _ = self.fill(doc, {'cells': {name: 'x'}, 'overwrite': 'yes'}, ok=False)
        self.assertNotEqual(result.returncode, 0)

    def char_prs(self, doc):
        import xml.etree.ElementTree as ET
        with zipfile.ZipFile(doc) as z:
            header = ET.fromstring(z.read('Contents/header.xml'))
            section = ET.fromstring(z.read('Contents/section0.xml'))
        return {cp.get('id'): cp for cp in header.iter(HH + 'charPr')}, header, section

    def italicize(self, doc, color_id_text):
        """테스트용: 안내문 칸의 글자 모양에 기울임을 더한다."""
        import xml.etree.ElementTree as ET
        props, header, section = self.char_prs(doc)
        ref = next(r.get('charPrIDRef') for r in section.iter(HP + 'run')
                   if ''.join(t.text or '' for t in r.iter(HP + 't')) == color_id_text)
        out = self.dir / 'italic.hwpx'
        with zipfile.ZipFile(doc) as src, zipfile.ZipFile(out, 'w') as dst:
            for info in src.infolist():
                data = src.read(info)
                if info.filename == 'Contents/header.xml':
                    text = data.decode('utf-8')
                    text = re.sub(r'(<hh:charPr id="%s"[^>]*>)' % ref, r'\1<hh:italic/>', text)
                    data = text.encode('utf-8')
                dst.writestr(info, data)
        return out, ref

    def test_guide_text_becomes_black_upright(self):
        doc = self.make([{'table': {'rows': [
            ['성명', {'text': '이름을 적으세요', 'color': '#0000FF', 'bold': True}],
            ['비고', '보통 칸'],
        ]}}])
        doc, ref = self.italicize(doc, '이름을 적으세요')
        props, _, _ = self.char_prs(doc)
        self.assertIsNotNone(props[ref].find(HH + 'italic'))
        cells = {t: a for a, t in self.cells(doc).items()}
        target = cells['이름을 적으세요']
        result, out = self.fill(doc, {'cells': {target: '홍길동'}})   # 안내문이라 덮어쓰기 가드도 통과
        self.assertIn(target, result.stdout)
        props, header, section = self.char_prs(out)
        run_ref = next(r.get('charPrIDRef') for r in section.iter(HP + 'run')
                       if ''.join(t.text or '' for t in r.iter(HP + 't')) == '홍길동')
        self.assertNotEqual(run_ref, ref)
        new, old = props[run_ref], props[ref]
        self.assertEqual(new.get('textColor'), '#000000')
        self.assertIsNone(new.find(HH + 'italic'))
        self.assertEqual(new.get('height'), old.get('height'))
        self.assertEqual(new.find(HH + 'bold') is not None, old.find(HH + 'bold') is not None)
        self.assertEqual(new.find(HH + 'fontRef').attrib, old.find(HH + 'fontRef').attrib)
        holder = header.find(f'.//{HH}charProperties')
        self.assertEqual(int(holder.get('itemCnt')), len(holder.findall(HH + 'charPr')))
        self.run_ok('check_hwpx.py', out, doc)
        self.run_ok('verify_hwpx.py', out)
        # 그대로 두기
        _, out = self.fill(doc, {'cells': {target: '홍길동'}, 'keep_guide_style': True})
        props2, _, section = self.char_prs(out)
        run_ref = next(r.get('charPrIDRef') for r in section.iter(HP + 'run')
                       if ''.join(t.text or '' for t in r.iter(HP + 't')) == '홍길동')
        self.assertEqual(run_ref, ref)


class Residue(Base):
    def doc(self):
        return self.make(['2025학년도 운영 계획', '담당: OOO', {'table': {'rows': [
            ['기간', 'YYYY. MM. DD.'], ['담당자', '김 전임'], ['비고', '(예시) 적을 것'], ['선택', '□□ 확인']]}}],
            summary='2025학년도 사업 요지', keywords=['작년사업'])

    def test_residue_check_finds_everywhere(self):
        doc = self.doc()
        result = run('residue_check.py', doc, '--forbid', '김전임', '--forbid', '작년사업', '--forbid', '없는말')
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        hits = {(h['pattern'], h['where']) for h in report['forbidden']}
        self.assertIn(('김전임', '표'), hits)                       # 공백이 달라도 찾는다
        self.assertIn(('작년사업', '문서 정보(요약·키워드)'), hits)
        self.assertNotIn('없는말', {h['pattern'] for h in report['forbidden']})
        self.assertEqual({h['pattern'] for h in report['residue']}, {'OOO', 'YYYY', '(예시)', '□□'})
        clean = json.loads(self.run_ok('residue_check.py', doc, '--no-defaults'))
        self.assertEqual((clean['forbidden'], clean['residue']), ([], []))
        masked = run('residue_check.py', doc, '--forbid', '김전임', '--mask-values').stdout
        self.assertNotIn('김 전임', masked)
        self.assertIn('[가림', masked)

    def test_qa_forbid_makes_ok_false(self):
        doc = self.doc()
        report = json.loads(self.run_ok('qa_hwpx.py', doc))          # 기본 패턴은 참고용
        self.assertTrue(report['ok'])
        self.assertTrue(report['residue'])
        listfile = self.dir / 'forbid.json'
        listfile.write_text(json.dumps(['2025학년도']), encoding='utf-8')
        result = run('qa_hwpx.py', doc, '--forbid-file', listfile)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertFalse(report['ok'])
        self.assertIn('2025학년도', {h['pattern'] for h in report['forbidden']})
        self.assertIn('forbid', [e['name'] for e in report['required']])


class LayoutLint(Base):
    def rewrite(self, doc, part, change):
        out = self.dir / ('x-' + doc.name)
        with zipfile.ZipFile(doc) as src, zipfile.ZipFile(out, 'w') as dst:
            for info in src.infolist():
                data = src.read(info)
                if info.filename == part:
                    data = change(data.decode('utf-8')).encode('utf-8')
                dst.writestr(info, data)
        return out

    def findings(self, doc):
        return json.loads(self.run_ok('layout_lint.py', doc, '--json'))['findings']

    def test_clean_document(self):
        doc = self.make(['본문', {'blank': 2}, {'table': {'rows': [['a', 'b'], ['c', 'd']]}}])
        self.assertEqual(self.findings(doc), [])
        self.assertTrue(self.run_ok('layout_lint.py', doc).strip().endswith('OK'))

    def test_findings(self):
        long_rows = [['구분', '내용']] + [[str(i), '내용 ' * 3] for i in range(60)]
        doc = self.make(['제목', {'blank': 6}, '본문', {'table': {'rows': long_rows}},
                         {'table': {'rows': [[{'text': 'a', 'rowspan': 3}, 'b'], ['c'], ['d']]}}])
        types = [f['type'] for f in self.findings(doc)]
        self.assertEqual(sorted(types), ['blank_run', 'deep_merge'])    # 만든 표는 제목 줄 반복이 켜져 있다
        off = self.rewrite(doc, 'Contents/section0.xml', lambda x: x.replace('repeatHeader="1"', 'repeatHeader="0"'))
        found = self.findings(off)
        self.assertIn('repeat_header', [f['type'] for f in found])
        self.assertEqual([f['address'] for f in found if f['type'] == 'repeat_header'], ['S0.T0'])
        self.assertEqual([f['address'] for f in found if f['type'] == 'deep_merge'], ['S0.T1'])
        self.assertEqual([f['address'] for f in found if f['type'] == 'blank_run'], ['S0.P1'])

    def test_hangul_only_font(self):
        doc = self.make(['본문'])
        font = self.rewrite(doc, 'Contents/header.xml', lambda x: re.sub(r'face="[^"]+"', 'face="한양신명조"', x))
        found = [f for f in self.findings(font) if f['type'] == 'hangul_only_font']
        self.assertEqual([f['font'] for f in found], ['한양신명조'])
        self.assertIn('함초롬바탕', found[0]['message'])

    def test_hwpx_check_runs_layout(self):
        doc = self.make(['제목', {'blank': 6}, '끝'])
        out = self.run_ok('hwpx_check.py', doc, '--only', 'layout')
        self.assertIn('blank_run', out)
        self.assertIn('##### layout', out)


class AiFriendly(Base):
    """행정안전부 보도자료(2026. 8. 24.)의 <참고> 행정문서 작성 예시를 본떠 만든 적용 전·후 문서."""
    BEFORE = [
        {'table': {'rows': [['서면보고', '2026. 8. 24.(월)', '혁신행정담당관 ○○○']]}},
        {'table': {'rows': [['행정안전부 ○○사업 추진 계획']]}},
        {'table': {'rows': [['1', '추진 배경']]}},
        '○ □□관련 개선 요구 지속',
        "- '25하), '26상) 직원 설문조사시 00% 개선 필요 응답",
        {'table': {'rows': [['Ⅱ', '주요 내용']]}},
        '○ 추진절차',
        {'table': {'rows': [['구분', '내  용', '비고'], ['추진절차', '희망기관 접수 → 심사', ''],
                            ['세부일정', '9월 기관 접수', '']]}},
    ]
    AFTER = [
        '행정안전부 ○○사업 추진 계획',
        '서면보고 / 2026. 8. 24.(월) / 혁신행정담당관 ○○○',
        '1. 추진 배경',
        '○ 직원들의 □□에 대한 개선 요구가 지속적으로 제기되고 있음',
        "- △△부서에서 '25년 하반기, '26년 상반기 직원 대상 설문조사를 실시한 결과, 00%가 개선이 필요하다고 응답함",
        '2. 주요 내용',
        '○ (추진절차) ①희망기관 접수, ②심사, ③실시기관 확정의 3단계로 추진함',
        '< ○○사업 세부 추진일정 >',
        {'table': {'rows': [['기간', '내용', '일정'],
                            [{'text': '9월', 'rowspan': 2}, {'text': '사업 희망기관 접수', 'rowspan': 2}, '1주차'],
                            ['2주차'], ['10월', '사업 실시', '']]}},
        '3. 향후 계획',
        '○ 인구 유입 성과가 우수한 프로그램에 기금 활용이 확대될 수 있도록 기금 배분체계 개편안을 마련할 예정임',
    ]

    def lint(self, doc, *flags):
        report = json.loads(self.run_ok('layout_lint.py', doc, '--ai-friendly', *flags, '--json'))
        self.assertEqual(report['ruleset'], 'mois-ai-friendly-2026-08')
        return [(f['rule'], f['address']) for f in report['findings']]

    def test_before_is_flagged(self):
        doc = self.make(self.BEFORE, 'before.hwpx')
        found = self.lint(doc)
        self.assertIn(('heading_table', 'S0.T0'), found)          # 서면보고 | 날짜 | 부서
        self.assertIn(('heading_table', 'S0.T2'), found)          # 1 | 추진 배경
        self.assertIn(('heading_table', 'S0.T3'), found)          # Ⅱ | 주요 내용
        self.assertIn(('table_caption', 'S0.T4'), found)
        self.assertIn('period_abbrev', {r for r, _ in found})
        self.assertNotIn('title_box', {r for r, _ in found})      # 1칸 표·낱자 띄움·명사 끝맺음은 --strict
        strict = self.lint(doc, '--strict')
        self.assertIn(('title_box', 'S0.T1'), strict)
        self.assertIn(('letter_spacing', 'S0.T4.R0.C1'), strict)
        self.assertEqual(sorted(a for r, a in strict if r == 'noun_ending'), ['S0.P4', 'S0.P5'])      # S0.P0 은 구역 설정 문단

    def test_after_is_clean(self):
        doc = self.make(self.AFTER, 'after.hwpx')
        self.assertEqual(self.lint(doc, '--strict'), [])         # 본문 행 세로 병합 2칸은 '단순한 병합'

    def test_default_mode_and_templates(self):
        doc = self.make(self.BEFORE, 'before.hwpx')
        plain = json.loads(self.run_ok('layout_lint.py', doc, '--json'))
        self.assertNotIn('ruleset', plain)
        self.assertEqual([f for f in plain['findings'] if f['rule'] in ('heading_table', 'table_caption')], [])
        # 법정 간이기안문·보도자료 템플릿의 1칸 표·머리 표는 기본 보고서 규칙에서 꾸미기로 보지 않는다
        root = Path(__file__).resolve().parents[1] / 'templates'
        for name in ('standard-forms/gian-simple.hwpx', 'press-release.hwpx'):
            found = self.lint(root / name)
            self.assertFalse([f for f in found if f[0] in ('heading_table', 'title_box')], name)
        result = run('layout_lint.py', doc, '--strict')           # --strict 는 --ai-friendly 와 함께
        self.assertNotEqual(result.returncode, 0)

    def test_press_metadata_tables(self):
        doc = self.make([
            {'table': {'rows': [['보도시점', '(온라인) 8. 24.(월) 12:00'], ['', '(지  면) 8. 25.(화) 조간'],
                                ['배포', '8. 24.(월) 09:00']]}},
            {'table': {'rows': [['담당 부서', '혁신행정담당관', '책임자', '과장 ○○○'],
                                ['', '', '담당자', '주무관 ○○○'], ['', '', '', '']]}},
            {'table': {'rows': [['기관명', '담당자', '연락처'], ['가', '○○○', '1'], ['나', '○○○', '2']]}},
        ], 'press.hwpx')
        found = [a for r, a in self.lint(doc) if r == 'table_caption']
        self.assertEqual(found, ['S0.T2'])                        # 머리말·담당 표는 빼고 자료 표만

    def test_qa_option(self):
        doc = self.make(self.BEFORE, 'before.hwpx')
        report = json.loads(self.run_ok('qa_hwpx.py', doc, '--ai-friendly'))
        entry = next(e for e in report['advisory'] if e['name'] == 'ai-friendly')
        self.assertTrue(entry['report']['findings'])
        self.assertTrue(report['ok'])                             # 참고용이라 ok 에 영향 없음


class ReplaceFont(Base):
    PRESS = Path(__file__).resolve().parents[1] / 'templates' / 'press-release.hwpx'

    def faces(self, doc, lang='HANGUL'):
        with zipfile.ZipFile(doc) as z:
            from xml.etree import ElementTree as ET
            head = ET.fromstring(z.read('Contents/header.xml'))
        return [f.get('face') for ff in head.iter(HH + 'fontface') if ff.get('lang') == lang
                for f in ff.findall(HH + 'font')]

    def test_hangul_only_clears_layout_hint(self):
        before = json.loads(self.run_ok('layout_lint.py', self.PRESS, '--json'))
        self.assertTrue([f for f in before['findings'] if f['rule'] == 'hangul_only_font'])
        out = self.dir / 'out.hwpx'
        report = json.loads(self.run_ok('replace_font.py', self.PRESS, out, '--hangul-only'))
        self.assertTrue(report['saved'])
        self.assertIn({'from': '휴먼명조', 'to': '함초롬바탕'},
                      [{k: c[k] for k in ('from', 'to')} for c in report['changes']])
        after = json.loads(self.run_ok('layout_lint.py', out, '--json'))
        self.assertFalse([f for f in after['findings'] if f['rule'] == 'hangul_only_font'])
        self.run_ok('verify_hwpx.py', out)
        with zipfile.ZipFile(self.PRESS) as a, zipfile.ZipFile(out) as b:   # header.xml 만 바뀐다
            changed = [n for n in a.namelist() if a.read(n) != b.read(n)]
        self.assertEqual(changed, ['Contents/header.xml'])

    def test_map_rename_and_missing(self):
        out = self.dir / 'out.hwpx'
        self.run_ok('replace_font.py', self.PRESS, out, '--map', '휴먼명조=나눔명조')
        faces = self.faces(out)
        self.assertIn('나눔명조', faces)
        self.assertNotIn('휴먼명조', faces)
        missing = run('replace_font.py', self.PRESS, self.dir / 'no.hwpx', '--map', '없는글꼴=바탕')
        self.assertEqual(missing.returncode, 2)
        self.assertFalse((self.dir / 'no.hwpx').exists())
        listing = json.loads(self.run_ok('replace_font.py', self.PRESS, '--list'))
        self.assertIn('휴먼명조', [f['face'] for f in listing['fonts']])


class EditSafety(Base):
    def test_integrity_counts_objects(self):
        import integrity
        doc = self.make(['앞', {'table': {'rows': [['a', 'b']]}}, '뒤'])
        out = self.dir / 'lost.hwpx'
        with zipfile.ZipFile(doc) as z, zipfile.ZipFile(out, 'w') as w:
            for info in z.infolist():
                data = z.read(info)
                if info.filename == 'Contents/section0.xml':
                    data = re.sub(rb'<hp:tbl\b.*?</hp:tbl>', b'', data, flags=re.S)
                w.writestr(info, data)
        issues = integrity.compare(doc, out, changed={'Contents/section0.xml'})
        self.assertIn('표가 없어짐: 원본 1개 → 결과 0개', issues)
        self.assertEqual(integrity.compare(doc, out, changed={'Contents/section0.xml'}, may_drop=('tbl',)), [])

    def test_seal_refuses_ambiguous_anchor(self):
        from hwpx_common import blank_png
        doc = self.make(['신청인 홍길동 (인)', '보증인 김보증 (인)'])
        seal = self.dir / 'seal.png'
        seal.write_bytes(blank_png(40, 40))
        out = self.dir / 'sealed.hwpx'
        result = run('seal_hwpx.py', doc, out, seal)
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual([p['occurrence'] for p in report['places']], [0, 1])
        self.assertIn('김보증 [(인)]', report['places'][1]['context'])
        self.assertFalse(out.exists())
        self.assertEqual(json.loads(self.run_ok('seal_hwpx.py', doc, out, seal, '--occurrence', '1'))['occurrence'], 1)

    def test_memo_refuses_ambiguous_anchor(self):
        doc = self.make(['예산 검토', '예산 확정'])
        memos = self.dir / 'memos.json'
        memos.write_text(json.dumps([{'anchor': '예산', 'text': '확인'}], ensure_ascii=False), encoding='utf-8')
        out = self.dir / 'memo.hwpx'
        result = run('memo_hwpx.py', doc, out, memos)
        self.assertEqual(result.returncode, 2)
        self.assertIn('2번 있어', result.stdout)
        self.assertFalse(out.exists())
        memos.write_text(json.dumps([{'anchor': '예산', 'text': '확인', 'occurrence': 1}], ensure_ascii=False),
                         encoding='utf-8')
        self.run_ok('memo_hwpx.py', doc, out, memos)


class Grid(Base):
    @unittest.skipUnless(shutil.which('node'), 'Node.js 없음')
    def test_render_grid(self):
        from PIL import Image
        doc = self.make(['첫 쪽', {'page_break': True}, '둘째 쪽', {'page_break': True}, '셋째 쪽'])
        out = self.dir / 'render'
        report = json.loads(self.run_ok('render_hwpx.py', doc, '--output-dir', out, '--engine', 'rhwp', '--grid'))
        self.assertEqual(report['grid']['status'], 'ok')
        self.assertEqual(report['grid']['pages'], len(report['page_images']))
        with Image.open(out / 'pages-grid.png') as im:
            self.assertGreater(im.width, 400)
        saved = json.loads((out / 'render.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['grid']['status'], 'ok')

    def test_grid_without_images(self):
        import render_hwpx
        self.assertEqual(render_hwpx.make_grid([], self.dir / 'g.png')['status'], 'not_run')


if __name__ == '__main__':
    unittest.main()
