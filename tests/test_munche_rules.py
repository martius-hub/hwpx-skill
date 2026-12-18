"""munche_lint: 개조식 부호 줄 종류, 인용 빼기, 코드 펜스, 결론 부호, 성과 요약 상자."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import munche_lint  # noqa: E402


def rules(text):
    return [(f['line'], f['rule']) for f in munche_lint.lint(text)['findings']]


def names(text):
    return {r for _, r in rules(text)}


class MuncheLineKinds(unittest.TestCase):
    def test_symbol_items_get_item_rules(self):
        long = '❍ ' + '가' * 75
        for mark in ('❍', '○', '◦', 'ㅇ'):
            with self.subTest(mark=mark):
                self.assertIn('ITEM_LONG', names(long.replace('❍', mark, 1)))
                self.assertIn('DA_ENDING', names(f'{mark} 행사를 진행한다.'))
        self.assertEqual(munche_lint.classify('ㅇ 항목')[0], 'item')
        self.assertEqual(munche_lint.classify('ㅇㅇ구청 협조')[0], 'para')   # 띄어 쓰지 않은 ㅇ 은 부호가 아님

    def test_dae_heading_is_outside_ending_and_length_rules(self):
        self.assertEqual(munche_lint.classify('□ 추진 배경')[0], 'dae')
        self.assertEqual(names('□ 사업을 추진해야 한다'), set())
        self.assertIn('QUESTION_EXCLAIM', names('□ 왜 필요한가?'))

    def test_conclusion_markers(self):
        long = '가' * 65
        for mark in ('⇒', '=>', '➡', '→'):
            with self.subTest(mark=mark):
                self.assertEqual(munche_lint.classify(f'{mark} 예산 확보 필요')[0], 'concl')
                self.assertIn('CONCL_LONG', names(f'{mark} {long}'))


class MuncheQuotes(unittest.TestCase):
    def test_question_inside_quotes_or_parentheses_is_allowed(self):
        for line in ('❍ 주민 설문 "왜 늦어지나?" 의견 다수',
                     '❍ 주민 설문 “왜 늦어지나?” 의견 다수',
                     '❍ 구호 「함께 가요!」 사용',
                     '❍ 설문 문항(만족하십니까?) 수정'):
            with self.subTest(line=line):
                self.assertNotIn('QUESTION_EXCLAIM', names(line))
        self.assertIn('QUESTION_EXCLAIM', names('❍ 왜 늦어지나?'))

    def test_quoted_endings_and_contrast_are_not_judged(self):
        self.assertNotIn('DA_ENDING', names('- 위원 발언 "예산이 부족하다"'))
        self.assertNotIn('RHETORIC_CONTRAST', names('❍ 표어 "사람이 아니라 마음" 검토'))
        self.assertIn('RHETORIC_CONTRAST', names('❍ 사람이 아니라 마음 중심 행정'))


class MuncheBlocks(unittest.TestCase):
    def test_code_fence_is_skipped(self):
        text = '# 예시\n\n```\n- 행사를 진행한다.\n왜?\n```\n\n~~~md\n- 이것도 건너뛴다.\n~~~\n\n- 행사를 진행한다.\n'
        self.assertEqual(rules(text), [(12, 'DA_ENDING')])

    def test_bulleted_quote_block_is_summary_box_not_lead(self):
        box = '> ▪ 일자리 120개 창출, 목표 대비 105% 달성 실적\n> ▪ 민원 처리 기간 3일 단축, 만족도 92점 기록\n'
        self.assertFalse({'LEAD_ENDING', 'LEAD_LONG'} & names(box))
        lead = '> 주민 의견을 모으고 현장을 점검하여 생활 불편을 줄였습니다\n'
        self.assertIn('LEAD_ENDING', names(lead))

    def test_lead_accepts_report_endings_and_is_judged_as_one_block(self):
        self.assertFalse({'LEAD_ENDING', 'LEAD_LONG'} & names('> 2026년 상반기 주요 사업 추진 결과를 다음과 같이 보고드림.\n'))
        self.assertFalse({'LEAD_ENDING', 'LEAD_LONG'} & names('> 주민 의견을 모으고 현장을 점검하여\n> 생활 불편을 줄이고자 함.\n'))
        self.assertEqual([r for r in rules('> 주민 의견을 모으고 현장을 점검하여\n> 생활 불편을 줄였습니다\n\n- 끝') if r[1] == 'LEAD_ENDING'],
                         [(1, 'LEAD_ENDING')])

    def test_lead_lines_still_get_per_line_rules(self):
        self.assertIn('DATE_KOREAN', names('> 2026년 8월 행사 개최 결과를 다음과 같이 보고드림.\n'))


if __name__ == '__main__':
    unittest.main()
