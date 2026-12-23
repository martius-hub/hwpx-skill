"""이음오피스 0.14.4·kordoc 4.26 사례: 날짜 줄, 가린 별표, 굵은 글 섞인 문단, 번호 겹침, 은행 번호, 옛 꼴 누름틀."""
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import layout_lint  # noqa: E402
import make_hwpx_blocks  # noqa: E402
import pii_rules  # noqa: E402
from fill_fields_hwpx import placeholder  # noqa: E402
from make_hwpx_blocks import markdown_to_spec, md_cell, md_inline  # noqa: E402


def spec(md):
    return markdown_to_spec(md)['blocks']


class MarkdownText(unittest.TestCase):
    def test_paragraph_with_bold_run_passes_spec_check(self):
        blocks = spec('참석은 **필수**다.')
        self.assertEqual(blocks, [{'text': [{'text': '참석은 '}, {'text': '필수', 'bold': True}, {'text': '다.'}]}])
        self.assertEqual(make_hwpx_blocks.validate_spec({'blocks': blocks}), [])

    def test_end_mark_joins_paragraph_with_bold_run(self):
        blocks = spec('가. 참석은 **필수**\n\n끝.')
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]['text'][-1], {'text': '  끝.'})

    def test_date_is_not_an_item_number(self):
        self.assertEqual(spec('- 2026. 3. 6.(금) 회의')[0], {'text': '- 2026. 3. 6.(금) 회의', 'level': 0})
        self.assertEqual(spec('2026. 3. 2.(월) 개학'), ['2026. 3. 2.(월) 개학'])
        self.assertEqual(spec('3. 2.(월) 입학'), ['3. 2.(월) 입학'])
        self.assertEqual(spec('1. 3. 2.(월) 개학')[0]['level'], 0)       # 1번 항목

    def test_mask_stars_stay(self):
        for text in ('전화 010-****-1234', 'ab****@naver.com', '홍**, 김**, 박**', '900101-1******', '110-***-123456'):
            self.assertEqual(md_inline(text), text)
        self.assertEqual(md_inline('**문의: 010-****-1234**'), [{'text': '문의: 010-****-1234', 'bold': True}])

    def test_bold_still_works(self):
        self.assertEqual([r['text'] for r in md_inline('**가****나**')], ['가', '나'])
        self.assertEqual(md_inline('**"중요"**는')[0], {'text': '"중요"', 'bold': True})
        self.assertEqual(md_inline('**짝 없음'), '**짝 없음')
        self.assertEqual(md_cell('**가** 나 **다**'), '가 나 다')
        self.assertEqual(md_cell('**가**'), {'text': '가', 'bold': True})


class BankNumbers(unittest.TestCase):
    def found(self, text):
        return [h[2] for h in pii_rules.find(text)]

    def test_bank_names(self):
        for text in ('케이뱅크 100-123-456789', '신한 110-234-567890', '계좌번호: 국민은행 110-234-567890',
                     '계좌 관리번호 110-234-567890'):
            self.assertEqual(self.found(text), ['account'], text)

    def test_other_numbers_near_a_bank(self):
        for text in ('국민은행 접수번호 123-45-67890', '기업은행 문서번호: 2026-123-45678', '하나 2024-0012-0034',
                     '우리 123-45-67890', '우리 2026-12-23'):
            self.assertEqual(self.found(text), [], text)


class LegacyClickHere(unittest.TestCase):
    def guide(self, command):
        return placeholder('<hp:fieldBegin type="CLICK_HERE"><hp:parameters><hp:stringParam name="Command">'
                           f'{command}</hp:stringParam></hp:parameters></hp:fieldBegin>')

    def test_guide_from_command(self):
        self.assertEqual(self.guide('계급;발신명의자 계급;'), '계급')
        self.assertEqual(self.guide('가\\;나;메모;'), '가;나')
        self.assertEqual(self.guide('Clickhere:set:20:Direction:wstring:2:이름 HelpState:wstring:0:'), '이름')
        self.assertIsNone(self.guide('Clickhere:set:9:HelpState:wstring:0:'))


class DoubleMark(unittest.TestCase):
    """Skeleton 의 문단 모양 2번은 개요 1수준('^1.')이다."""

    def lint(self, text, header=lambda x: x):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'a.hwpx'
            with zipfile.ZipFile(ROOT / 'assets/Skeleton.hwpx') as src, zipfile.ZipFile(out, 'w') as dst:
                for info in src.infolist():
                    data = src.read(info)
                    if info.filename == 'Contents/section0.xml':
                        para = (f'<hp:p id="1" paraPrIDRef="2" styleIDRef="0"><hp:run charPrIDRef="0"><hp:t>{text}</hp:t>'
                                '</hp:run></hp:p></hs:sec>')
                        data = data.decode().replace('</hs:sec>', para).encode()
                    elif info.filename == 'Contents/header.xml':
                        data = header(data.decode()).encode()
                    dst.writestr(info, data)
            return [f for f in layout_lint.lint(str(out)) if f['rule'] == 'double_mark']

    def test_mark_typed_after_outline_number(self):
        for text in ('□ 추진 배경', 'ㅇ 추진 배경', '1. 추진 배경', '가. 추진 배경'):
            hits = self.lint(text)
            self.assertEqual([(h['address'], h['count']) for h in hits], [('S0.P1', 1)], json.dumps(hits))

    def test_no_mark_or_no_visible_number(self):
        self.assertEqual(self.lint('추진 배경'), [])
        self.assertEqual(self.lint('2026. 3. 2.(월) 개학'), [])
        empty = lambda x: re.sub(r'(<hh:paraHead\b[^>]*level="1"[^>]*>)[^<]*', r'\1', x)  # noqa: E731
        self.assertEqual(self.lint('□ 추진 배경', empty), [])


if __name__ == '__main__':
    unittest.main()
