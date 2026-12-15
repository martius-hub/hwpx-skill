# examples

스크립트에 넘기는 입력 예시. 파일마다 받는 스크립트가 다르니 아래 표에서 고른다. 모르는 값은 `○○`로 남아 있다. 복사해서 아는 값만 바꿔 쓴다.

## 서식 명세 → `make_hwpx_blocks.py`

`forms/` 안 15개. 유형별 설명과 작성 규칙은 [서식 문서](../references/forms.md).

```bash
cp examples/forms/quote.json 작업/견적서.json
python3 scripts/make_hwpx_blocks.py 작업/견적서.json 견적서.hwpx
```

| 파일 | 서식 |
|---|---|
| `minutes.json` | 회의록 |
| `resume.json` | 이력서·자기소개서 |
| `quote.json` | 견적서 |
| `invoice.json` | 청구서 |
| `employment-cert.json` | 재직증명서 |
| `career-cert.json` | 경력증명서 |
| `poomui.json` | 품의서 |
| `consent.json` | 개인정보 수집·이용 동의서 |
| `jichul.json` | 지출결의서 |
| `trip-request.json` | 출장 신청서 |
| `trip-report.json` | 출장 복명서 |
| `proxy.json` | 위임장 |
| `labor-contract.json` | 근로계약서 |
| `application.json` | 신청서(별표4 일반 서식) |
| `gajeong.json` | 가정통신문과 회신서 |

## 그 밖의 입력

| 파일 | 받는 스크립트 | 내용 |
|---|---|---|
| `forms/gian-fields.json` | `fill_fields_hwpx.py` | 일반기안문(`templates/standard-forms/gian.hwpx`) 누름틀 값 |
| `forms/gian-simple-fields.json` | `fill_fields_hwpx.py` | 간이기안문(`templates/standard-forms/gian-simple.hwpx`) 누름틀 값 |
| `forms/quote-check.json` | `budget_basis.py` | 견적서 품목의 단가×수량, 공급가액·부가세·총액 검산 예시 |
| `plan/plan.md`·`plan/sources.md` | `source_check.py` | 근거 번호(REF·D)를 단 계획서 원고와 근거 기록 |
| `school-worksheet.json` | `hwpx_diagrams.py` | 국어 활동지 |
| `school-formative.json` | `hwpx_diagrams.py` | 형성평가지 |

```bash
python3 scripts/fill_fields_hwpx.py fill templates/standard-forms/gian.hwpx 기안.hwpx examples/forms/gian-fields.json
python3 scripts/budget_basis.py examples/forms/quote-check.json
python3 scripts/source_check.py check examples/plan/plan.md examples/plan/sources.md
python3 scripts/hwpx_diagrams.py examples/school-worksheet.json      # 현재 폴더에 school-worksheet.hwpx
```

자세히: 누름틀은 [채우기 상세](../references/fill.md), 검산 입력 형식은 [양식 사전점검](../references/form-preflight.md), 활동지·형성평가지는 [수업 자료](../references/school-worksheets.md).
