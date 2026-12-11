# 양식 채우기 미리보기와 예산 검산

## 라벨로 주소 찾기

1. `python3 scripts/fill_cells_hwpx.py inspect 양식.hwpx`로 문단과 칸을 확인한다.
2. `labels.json`에 `[ {"label": "이름", "direction": "right"} ]`를 적고 `python3 scripts/fill_cells_hwpx.py preview 양식.hwpx labels.json`을 실행한다. `right`는 오른쪽, `below`는 아래의 맞닿은 표 칸이다. 띄어쓰기를 정리한 **표 칸 전체**가 라벨과 일치해야 한다. 그대로 맞는 칸이 없으면 띄어 쓴 라벨(`성   명`), 쌍점(`주 소 :`), 괄호·가운뎃점, 끝의 `(인)`·`(남·여)`를 걷어 한 번 더 찾고 `"label_match": "normalized"`와 실제 칸 글자(`label_text`)를 함께 낸다.
3. 라벨마다 `status`가 나온다. `review`는 후보가 하나라 사람이 확인만 하면 되는 상태, `ambiguous`는 라벨이나 후보가 여럿, `duplicate_target`은 두 라벨이 같은 칸을 가리킴, `no_target`은 그 방향에 맞닿은 칸이 없음, `not_found`는 라벨이 없음이다. 모두 `review`일 때만 `"ok": true`.
4. `candidates`에는 `inspect`와 같은 주소 및 대상 칸의 기존 글자가 나온다. 대상 칸에 `(인)`·`(서명 또는 날인)`·단위(`원`, `명`, `㎡` 등)·`(남·여)`가 있으면 `notes`로 알린다. `fill`은 칸 글자를 통째로 바꾸므로 남길 글자는 값에 함께 적는다(예: `홍길동 (인)`, `1,000원`). `preview`는 읽기 전용이다. 동명 라벨, 합쳐진 칸 옆 복수 후보, 두 요청의 동일 목적지는 자동 선택하지 않는다. 사람이 후보를 보고 원할 때 `{"cells": {"S0.T0.R0.C1": "홍길동"}}`처럼 정확한 주소를 사용한다.
5. `python3 scripts/fill_cells_hwpx.py fill 양식.hwpx 결과.hwpx map.json`으로 다른 파일에 저장하고 `python3 scripts/check_hwpx.py 결과.hwpx 양식.hwpx`로 구조를 비교한다.

## 단가 × 수량 × 기간

`python3 scripts/budget_basis.py budget.json`에 다음처럼 넘긴다. (예: 25,000원 × 8명 × 2회 = 400천원.)

```json
[
  {"unit_price": "25,000", "unit_price_unit": "원", "factors": [8, 2],
   "amount": 400, "amount_unit": "천원"}
]
```

금액 단위는 `원`, `천원`, `만원`. 반올림이 필요한 경우에만 `round_digits: 0`처럼 표시 금액의 자릿수를 명시한다(절반은 0에서 멀어지는 방향). 항목별 일치 0, 불일치 1, 입력 오류 2. 비율·외화·증감은 이 검사 대상이 아니다.

## 공급가액·부가세·총액

배열 대신 객체 `{"rows": [...], "subtotal": ..., "vat_rate": 10, "vat": ..., "total": ...}`를 넘기면 항목 검산에 더해 합계도 본다. 공급가액은 항목 금액의 합, 부가세는 공급가액 × `vat_rate`%의 원 미만 버림, 총액은 공급가액 + 부가세다. 모든 항목의 `amount_unit`이 같아야 하고(다르면 입력 오류 2), 결과는 `totals`에 나온다. `vat_rate`·`vat`를 빼면 총액 = 공급가액으로 본다. 견적서 예시는 `examples/forms/quote-check.json`, 서식 쪽 규칙은 [서식 문서](forms.md).

## 참고

 HWPX 표를 추측해 읽는 대신 검토할 값만 명시해서 비교한다. 미리보기와 검산 사용 방식은 [kordoc 문서](https://github.com/chrisryugj/kordoc/blob/main/docs/usage.md) 참고, 구현·의존성은 별개다.
