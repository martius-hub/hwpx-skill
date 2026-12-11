"""예산 산출근거·견적서 검산: 단가 × 인원/수량 × 기간을 금액과 비교한다.

입력이 배열이면 항목별 검산만 한다. 객체 {"rows": [...], "subtotal", "vat_rate", "vat", "total"}이면
항목 금액의 합(공급가액), 부가세(공급가액 × vat_rate%, 원 미만 버림), 총액(공급가액 + 부가세)도
표에 적힌 값과 비교한다. 합계 쪽 값은 모두 rows의 amount_unit과 같은 단위로 적는다."""
import argparse
from decimal import Decimal, DecimalException, ROUND_DOWN, ROUND_HALF_UP, localcontext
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


def verify_totals(spec, rows, results):
    """공급가액·부가세·총액 검산. 각 항목은 {'name', 'expected', 'actual', 'status'}."""
    units = {row.get('amount_unit') for row in rows if isinstance(row, dict)}
    if len(units) != 1:
        raise ValueError('합계를 검산하려면 모든 항목의 amount_unit이 같아야 합니다.')
    unit = units.pop()
    if any(r['status'] == 'invalid' for r in results):
        raise ValueError('항목 입력 오류가 있어 합계를 검산하지 않았습니다.')
    subtotal = sum((number(row['amount']) for row in rows), Decimal(0))
    checks, expected = [], {'subtotal': subtotal}
    if 'vat_rate' in spec:
        rate = number(spec['vat_rate'])
        if not 0 <= rate <= 100:
            raise ValueError('vat_rate는 0~100(%)입니다.')
        won = WON[unit]
        expected['vat'] = (subtotal * won * rate / 100).quantize(Decimal(1), rounding=ROUND_DOWN) / won
        expected['total'] = subtotal + expected['vat']
    else:
        expected['total'] = subtotal
    for name in ('subtotal', 'vat', 'total'):
        if name in spec and name in expected:
            actual = number(spec[name])
            checks.append({'name': name, 'expected': format(expected[name].normalize(), 'f'),
                           'actual': format(actual, 'f'), 'unit': unit,
                           'status': 'passed' if actual == expected[name] else 'mismatch'})
        elif name in spec:
            raise ValueError(f'{name}을 검산하려면 vat_rate가 필요합니다.')
    if not checks:
        raise ValueError('subtotal, vat, total 가운데 하나 이상을 적으세요.')
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', type=Path, help='UTF-8 JSON 배열 (references/form-preflight.md 참조)')
    args = parser.parse_args()
    try:
        rows = json.loads(args.spec.read_text(encoding='utf-8-sig'), parse_float=str)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')
    spec = rows if isinstance(rows, dict) else None
    if spec is not None:
        rows = spec.get('rows')
    if not isinstance(rows, list) or not rows:
        parser.error('예산 항목을 하나 이상 배열(또는 {"rows": [...]} 객체)로 지정하세요.')
    results = []
    for line, row in enumerate(rows, 1):
        try:
            result = verify(row)
        except (ValueError, KeyError, TypeError, DecimalException) as exc:
            result = {'status': 'invalid', 'error': str(exc)}
        results.append({'item': line, **result})
    report = {'rows': results}
    if spec is not None:
        try:
            report['totals'] = verify_totals(spec, rows, results)
        except (ValueError, KeyError, TypeError, DecimalException) as exc:
            report['totals'] = [{'status': 'invalid', 'error': str(exc)}]
    checked = results + report.get('totals', [])
    invalid = any(r['status'] == 'invalid' for r in checked)
    ok = all(r['status'] == 'passed' for r in checked)
    print(json.dumps({'ok': ok, **report}, ensure_ascii=False, indent=2))
    return 2 if invalid else (0 if ok else 1)


if __name__ == '__main__':
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    raise SystemExit(main())
