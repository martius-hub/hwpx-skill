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


def run(script, *args, env=None):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=60,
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
        self.assertEqual([f['table'] for f in found if f['type'] == 'repeat_header'], [1])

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
