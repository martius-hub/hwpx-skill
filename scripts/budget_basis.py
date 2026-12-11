"""예산 산출근거 검산: 단가 × 인원/수량 × 기간을 금액과 비교한다."""
import argparse
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
import json
from pathlib import Path
import re

WON = {'원': Decimal(1), '천원': Decimal(1000), '만원': Decimal(10000)}
NUMBER = re.compile(r'-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?\Z')


def number(raw):
    text = str(raw).strip()
    if len(text) > 30 or not NUMBER.fullmatch(text):
        raise ValueError(f'숫자를 읽을 수 없음: {text}')
    return Decimal(text.replace(',', ''))


def verify(row):
    if not isinstance(row, dict):
        raise ValueError('항목은 JSON 객체여야 합니다.')
    with localcontext() as ctx:
        ctx.prec = 128
        raw = number(row['unit_price']) * WON[row['unit_price_unit']]
        factors = row['factors']
        if not isinstance(factors, list) or not 1 <= len(factors) <= 3:
            raise ValueError('factors는 1~3개(예: 수량, 인원, 기간)를 지정합니다.')
        for factor in factors:
            value = number(factor)
            if value < 0:
                raise ValueError('수량·인원·기간에는 음수를 쓸 수 없습니다.')
            raw *= value
        expected = raw / WON[row['amount_unit']]
        if 'round_digits' in row:
            digits = row['round_digits']
            if type(digits) is not int or not 0 <= digits <= 4:
                raise ValueError('round_digits는 0~4 정수여야 합니다.')
            expected = expected.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
        actual = number(row['amount'])
        return {'expected': format(expected, 'f'), 'actual': format(actual, 'f'),
                'unit': row['amount_unit'], 'status': 'passed' if actual == expected else 'mismatch'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', type=Path, help='UTF-8 JSON 배열 (references/form-preflight.md 참조)')
    args = parser.parse_args()
    try:
        rows = json.loads(args.spec.read_text(encoding='utf-8-sig'), parse_float=str)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')
    if not isinstance(rows, list) or not rows:
        parser.error('예산 항목을 하나 이상 배열로 지정하세요.')
    results = []
    for line, row in enumerate(rows, 1):
        try:
            result = verify(row)
        except (ValueError, KeyError, TypeError, DecimalException) as exc:
            result = {'status': 'invalid', 'error': str(exc)}
        results.append({'item': line, **result})
    invalid = any(r['status'] == 'invalid' for r in results)
    ok = all(r['status'] == 'passed' for r in results)
    print(json.dumps({'ok': ok, 'rows': results}, ensure_ascii=False, indent=2))
    return 2 if invalid else (0 if ok else 1)


if __name__ == '__main__':
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    raise SystemExit(main())
