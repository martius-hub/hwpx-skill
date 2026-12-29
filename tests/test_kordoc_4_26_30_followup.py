"""가리기 누락·오탐, qa 출력 크기, Markdown 기호, 변경 추적으로 지운 글. 잡아야 할 예와 잡으면 안 되는 예를 함께 둔다."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import pii_rules  # noqa: E402
from make_hwpx_blocks import markdown_to_spec  # noqa: E402

NUMBERS = set(pii_rules.NUMBER_IDS)
ALL = NUMBERS | {'name', 'address'}


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, encoding='utf-8', timeout=300, env=dict(os.environ, PYTHONUTF8='1'))


class Pii(unittest.TestCase):
    def check(self, cases, rules):
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(pii_rules.mask_text(text, rules)[0], want)

    def test_numbers(self):
        self.check({
            '☎2345-6789': '☎●●●●-6789',                                        # 지역번호 없는 전화
            '전화 345-6780 /전송 345-6781': '전화 ●●●-6780 /전송 ●●●-6781',
            '총무과장(2345-1450)': '총무과장(●●●●-1450)',
            '02-2345-7521-3': '02-●●●●-7521-3',                                # 끝 번호 범위
            '82-2-3456-1060': '82-2-●●●●-1060',
            'O2-6345-3473': 'O2-●●●●-3473',                                    # 0 을 O 로 씀
            '4111111111111111': '4111●●●●●●●●1111',
            'hong@가온시.kr로 보냄': 'h●●●@가온시.kr로 보냄',
            'hong@korea.kr입니다.pdf': 'h●●●@korea.kr입니다.pdf',
        }, NUMBERS)

    def test_not_numbers(self):
        for text in ('예산 064-1100-1131-301-210', '제82-2-949-2318', '품번 O2-7863-1310', '송장번호 4111111111111111',
                     'https://a.kr/p/4111111111111111', '2020-2024', '담당(2024-2026)', '1200-1500', '문서번호 234-5678',
                     '사업비 2345-6789', '4111111111111112'):
            with self.subTest(text=text):
                self.assertEqual(pii_rules.mask_text(text, NUMBERS)[1], [])
        self.assertEqual(pii_rules.mask_text('2345-6789', NUMBERS, header='전화번호')[0], '●●●●-6789')

    def test_addresses(self):
        self.check({
            '서울특별시 광진구 자양로 117, 101-1004': '서울특별시 광진구 ●●● ●●●, ●●●-●●●●',
            '서울 광진구 자양로 117 (자양동, 광진아파트) 101동 1004호': '서울 광진구 ●●● ●●● (●●●, ●●●●●) ●●●● ●●●●●',
            '주소: 동성로2가 12-3': '주소: ●●●●● ●●-●',
            '연락처 서울 광진구 자양로 117, 302-1502': '연락처 서울 광진구 ●●● ●●●, ●●●-●●●●',   # 동-호를 전화로 읽지 않는다
            '서울 광진구 자양로 117 (자양동) 2호 서식': '서울 광진구 ●●● ●●● (●●●) 2호 서식',
        }, ALL)
        for text in ('광진구 새로 3 개 사업을 추진', '광진구 능동로 4 곳 정비'):
            with self.subTest(text=text):
                self.assertEqual(pii_rules.mask_text(text, ALL)[1], [])

    def test_long_text_is_fast(self):
        t0 = time.perf_counter()
        for text in ('1' * 40000, '가로 1 ' * 8000, '2345-6789 ' * 5000, 'hong@' + '가' * 20000):
            pii_rules.find(text, ALL)
        self.assertLess(time.perf_counter() - t0, 8)


class Markdown(unittest.TestCase):
    def blocks(self, md):
        return markdown_to_spec(md)['blocks']

    def test_syntax_does_not_print(self):
        for md, want in {
            '가 [글](https://a.kr/x_(1)) 나': '가 글 나',
            '가 [글](https://a.kr "제목") 나': '가 글 나',
            '가 [글][r]\n\n[r]: https://a.kr': '가 글',
            '<a@b.kr>, <https://z.kr>': 'a@b.kr, https://z.kr',
            '가 <!-- 메모 --> 나': '가  나',
            '> 인용': '인용',
        }.items():
            with self.subTest(md=md):
                self.assertEqual(self.blocks(md), [want])
        self.assertEqual(self.blocks('가\n<!-- 여러\n줄 -->\n나'), ['가', '나'])
        self.assertEqual([b['text'] for b in self.blocks('- [ ] 할 일\n- [x] 한 일')], ['□ 할 일', '■ 한 일'])
        self.assertEqual(self.blocks('**[글](https://a.kr)**')[0]['text'], [{'text': '글', 'bold': True}])

    def test_plain_text_is_kept(self):
        for text in ('[추진계획](안)', '[오늘의 주요 일정](25일·화)', '[출처]: https://a.kr', '>> 소제목',
                     '홍** 님과 김** 님', '010-****-1234'):
            with self.subTest(text=text):
                self.assertEqual(self.blocks(text), [text])
        self.assertEqual(self.blocks('\\[글\\](https://a.kr) \\<!-- 가 --\\>'), ['[글](https://a.kr) <!-- 가 -->'])
        self.assertEqual(self.blocks('```\n<!-- 가 --> [나](https://a.kr)\n```'), ['<!-- 가 --> [나](https://a.kr)'])
        self.assertEqual(self.blocks('가\n<!-- pagebreak -->\n나')[1], {'page_break': True})

    def test_bold_over_lines(self):
        got = self.blocks('앞 **두 줄에\n걸친 굵게** 뒤')
        self.assertEqual(got[0]['text'], [{'text': '앞 '}, {'text': '두 줄에', 'bold': True}])
        self.assertEqual(got[1]['text'], [{'text': '걸친 굵게', 'bold': True}, {'text': ' 뒤'}])
        self.assertEqual(self.blocks('**짝 없음\n다음 **굵게** 줄')[0], '**짝 없음')

    def test_table_without_outer_pipes(self):
        rows = self.blocks('가 | 나\n---|---\n1 | 2\n3 | 4\n\n끝 문단')[0]['table']['rows']
        self.assertEqual(rows, [['가', '나'], ['1', '2'], ['3', '4']])


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def make(self, text, marks=()):
        """원고로 문서를 만들고 본문 XML 에서 (옛, 새)를 바꾼다."""
        md, made, out = self.dir / 'a.md', self.dir / 'made.hwpx', self.dir / 'doc.hwpx'
        md.write_text(text, encoding='utf-8')
        r = run('make_hwpx_blocks.py', md, made)
        self.assertEqual(r.returncode, 0, r.stderr)
        with zipfile.ZipFile(made) as src, zipfile.ZipFile(out, 'w') as dst:
            for info in src.infolist():
                data = src.read(info)
                if info.filename == 'Contents/section0.xml':
                    for old, new in marks:
                        self.assertIn(old.encode(), data)
                        data = data.replace(old.encode(), new.encode())
                dst.writestr(info, data)
        return out

    @staticmethod
    def deleted(text, i=1):
        return f'<hp:deleteBegin Id="{i}" TcId="{i}"/>{text}<hp:deleteEnd Id="{i}" TcId="{i}" paraend="0"/>'

    def test_deleted_text_is_not_exported(self):
        split = self.deleted('지운글').replace('지운글', '지운</hp:t></hp:run><hp:run charPrIDRef="0"><hp:t>글')
        doc = self.make('기한은 자리갑까지\n\n둘째 자리을 줄\n\n셋째 자리병 줄\n',
                        [('자리갑', self.deleted('3월') + '4월'), ('자리을', split), ('자리병', '<hp:deleteBegin Id="9" TcId="9"/>짝없음')])
        md = run('export_md.py', doc).stdout
        self.assertIn('기한은 4월까지', md)
        self.assertNotIn('3월', md)
        self.assertNotIn('지운', md)
        self.assertIn('짝없음 줄', md)                       # 짝 없는 표시는 무시한다
        todo = json.loads(run('qa_hwpx.py', doc).stdout)['todo']
        self.assertEqual([t['rule'] for t in todo], ['track_changes'])
        self.assertEqual(json.loads(run('qa_hwpx.py', self.make('가\n')).stdout)['todo'], [])

    def test_redact_sees_deleted_text(self):
        doc = self.make('가 자리갑 나\n\n다 자리을 라\n', [('자리갑', self.deleted('010-1111-2222')),
                                              ('자리을', '010-23' + self.deleted('99') + '45-6789')])
        out = self.dir / 'red.hwpx'
        r = run('redact_hwpx.py', doc, out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with zipfile.ZipFile(out) as z:
            xml = z.read('Contents/section0.xml').decode()
        self.assertIn('010-●●●●-2222', xml)
        self.assertIn('010-●●<', xml)
        self.assertIn('>●●-6789', xml)

    def test_qa_output_is_short(self):
        doc = self.make('\n\n'.join(f'담당 {i} ○○' for i in range(100)) + '\n')
        out = run('qa_hwpx.py', doc).stdout
        rep = json.loads(out)
        self.assertEqual((rep['holes_total'], len(rep['holes'])), (100, 40))
        self.assertNotIn('placeholders', out)
        self.assertLess(len(out), 6000)
        self.assertEqual(len(json.loads(run('qa_hwpx.py', doc, '--all-holes').stdout)['holes']), 100)


if __name__ == '__main__':
    unittest.main()
