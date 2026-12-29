# 도구 상세: 점검·검수

[도구 상세 목차](tools.md) · 가져온 코드의 출처는 `THIRD_PARTY_NOTICES.md`.

## 문서 점검: scripts/hwpx_check.py

만들거나 채운 문서, 또는 받은 문서를 점검한다. 결과는 '다시 볼 곳' 목록이며 최종 판단은 사람이 한다.

```bash
python3 scripts/hwpx_check.py FILE.hwpx [--letter] [--only structure,layout,numbers,privacy,official]
```

- `structure`: 표 안의 표, 좁은 칸, 칸보다 넓은 그림, 도형 밖으로 넘치는 글, 겹친 도형(.hwpx만)
- `layout`(`layout_lint.py`, 표준 라이브러리만): 세로로 3행 이상 합쳤거나 합친 칸이 1/3을 넘는 표, 빈 문단 5개 이상 연속, 한컴 한글에만 딸린 글꼴(한양·휴먼·신명·HCI·`#`·`-`로 시작하는 글꼴 등, 다른 프로그램에서 다른 글꼴로 바뀜), 본문 높이를 넘는데 제목 줄 반복이 꺼진 표, 본문 높이를 넘는 글자처럼 취급 표(`inline_table_too_tall`: 쪽에서 나뉘지 않아 아래 행이 잘린다. 결과의 `fix`가 `table_flow_hwpx.py --tables 주소`). 병합 점유율은 `sum(행폭×열폭−1)/(행×열)`. 모두 힌트이며 구조 점검 통과·실패에 영향이 없다. 결과의 `address`는 `fill_cells_hwpx.py inspect`와 같은 주소(`S0.T2`, `S0.P12`). 따로 돌릴 때 `python3 scripts/layout_lint.py FILE.hwpx [--json]`
- `numbers`: 인원·비율 짝 대조, 표 합계 대조, 채우지 않은 자리(○○, [확인])
- `privacy`: 주민·외국인등록번호 꼴(생년월일 검증), 전화번호(+82 포함), 전자우편, 카드번호(Luhn), 계좌번호(계좌·은행 이름표 옆), 여권·운전면허·사업자등록번호, 학년·반과 함께 적힌 이름, 생년월일, 주소, 사진의 GPS 정보. 주민번호·카드번호는 반드시 지움(exit 1), 나머지는 살펴봄
- `official`: 항목 기호 차례, 날짜·시간 표기. `--letter`를 붙이면 공문 꼴 문서의 금액 한글 병기·붙임·끝. 표시도 본다

사용자가 넣으라고 준 문장이나 양식 원래의 표기에서 나온 것은 고치지 않고 목록으로만 알린다.

## 검증 도구를 따로 돌릴 때

`qa_hwpx.py`가 아래 둘을 한 번에 돌린다. 따로 돌릴 때:

1. `python3 scripts/verify_hwpx.py FILE.hwpx`(표준 라이브러리만): `VALID HWPX`가 나와야 한다. zip 구조, mimetype(맨 앞·무압축), 필수 파트, XML 파싱, 본문 텍스트를 확인한다. 도식 문서는 `hwpx_diagrams.py`의 lint 결과도 함께 본다.
2. `python3 scripts/check_hwpx.py FILE.hwpx [원본.hwpx]`: `확인 통과`가 나와야 한다.
   - 서식 번호(charPr·paraPr·borderFill·style) 참조가 header.xml에 모두 있는지, 표 칸 수가 맞는지 본다(verify·validate로는 잡히지 않는 서식 번호 오류).
   - 남은 `○○` 자리(날짜·요일·기간·시각·단위 자리의 한 글자 `○` 포함)도 목록으로 나온다. 양식을 채웠으면 원본을 함께 주어 서식·표 구조가 바뀌지 않았는지 비교한다.
   - 빈 ZIP, UTF-8이 아닌 mimetype, 칸 주소(`cellAddr`)가 없는 표 칸도 멈추지 않고 `오류:`로 보고한다.
   - `… 차례가 id 번호와 다릅니다`(참고): 글자·문단 모양 목록의 차례가 번호와 어긋난 파일이다. 한컴독스는 차례로 모양을 찾으므로 정렬·글꼴이 다르게 보일 수 있다. 한글에서 열어 다시 저장하면 없어진다.
   - `check_hwpx.py FILE.hwpx --json`은 같은 결과를 JSON 하나(`ok`, `errors`, `placeholders`, `alt_text`, `notes`)로 낸다. `qa_hwpx.py`는 이 JSON을 읽어 `errors`·`holes`·`alt_text`로 올리고, 점검 보고서 안에는 되풀이하지 않는다.

설명(대체텍스트, 한글의 개체 설명문)이 없거나 한글 기본값("그림입니다.", "사각형입니다.", "원본 그림의 이름: …")뿐인 그림·도형도 `대체텍스트를 확인할 그림·도형` 아래 `  * ` 줄로 알린다(`qa_hwpx.py`의 `alt_text`). 오류는 아니다. 화면낭독기가 읽으므로 무엇을 보여 주는지 짧게 적는다(예: "학교 전경 사진", "2026년 예산 추이 그래프"). 글이 든 글상자와 선은 보지 않는다.

## 통합 검증: scripts/qa_hwpx.py

```bash
python3 scripts/qa_hwpx.py 결과.hwpx [--origin 원본.hwpx] [--official [--letter]] [--review] [--writing] [--render out/ [--highlight 글 ...] [--no-png]] [--forbid 글 ...] [--ai-friendly] [--source-pdf 원본.pdf]
```

필수 검증(`verify_hwpx`·`check_hwpx`, `--forbid`를 주면 `residue_check`)이 실패하면 `ok`가 false다. 아래 선택 점검은 `advisory`에 담기고 `ok`를 바꾸지 않는다(중요한 것은 `todo`로 올라온다).

- `--origin`: 서식·표 구조가 원본과 같은지(필수), 남은 필수 칸·서명·날인 칸(`form`, `form_review.py`), 길어진 글로 늘어난 줄·쪽(`drift`, `drift_check.py`)
- `--source-pdf 원본.pdf`: PDF에서 옮긴 문서의 글자를 원본과 대조([PDF 원본 대조](#pdf-원본-대조-scriptspdf_comparepy)). 서식을 견주는 `--origin`(.hwpx 원본)과 다른 옵션이다
- `--official`: 공문 표기·요일·금액 한글 병기·맞춤법(`gonmun_lint.py`). `--letter`는 시행문 전용 규칙까지
- `--official`·`--review`·`--writing` 공통: 예산 식·표 합계(`budget`, `budget_lint.py`). 하나라도 주면 한 번 돈다
- `--review`: 구조·수치·개인정보, 표 병합 과다·빈 줄 연속·한컴 전용 글꼴·제목 줄 반복 누락·본문보다 높은 글자처럼 취급 표(`inline_table_too_tall`, `layout_lint.py`)
- `--ai-friendly`: 행정안전부 「인공지능(AI) 친화적 문서 작성」 원칙으로 본 보고서·계획서([AI 친화 보고서](#ai-친화-보고서-행정안전부-2026-8))
- `--writing`: 보고서·계획서의 AI 문체 상투어와 왜→무엇→어떻게 구성([보고서 검수](#보고서-검수-윤문구성예산수치)). 새로 쓴 보고서·계획서는 이 error를 고쳐서 전달한다
- `--render D`: 쪽별 그림과 모든 쪽을 한 장에 모은 `D/pages-grid.png`(먼저 이 한 장으로 훑는다). `page_review.findings`의 `table_overflow`(표가 본문 아래로 넘쳐 행이 잘림)·`table_pushed_whole`은 `table_flow_hwpx.py`로 고친다. `--highlight 홍길동`은 넣은 값을 형광펜으로 칠한다(`highlights.missing`이 비어야 한다). `--no-png`는 빠른 중간 확인
- `--forbid 2025년`: 작년 문서를 복제했을 때 남으면 안 되는 글. 어디든 남으면 `ok`가 false([잔존 예시·금지어](#잔존-예시금지어-scriptsresidue_checkpy))

## qa_hwpx.py 결과의 todo·holes

`qa_hwpx.py`의 선택 점검(advisory)은 `ok`를 바꾸지 않아, 중요한 지적이 깊은 곳에 묻히기 쉽다. 그래서 결과 맨 위에 두 목록을 더 낸다.

- `todo`: 전달 전에 고치거나 사용자에게 꼭 알릴 것만 모은다. 항목은 `{"source": 점검 이름, "rule", "message", "suggest"?, "address"?, "match"?}`.
  - severity가 `error`인 지적: 공문 표기(`official`), 예산 식·표 합계(`budget`, 예: `BUDGET_TOTAL_MISMATCH` + `"suggest": "900,000 → 800,000"`), 윤문·구성(`slop`·`logic`), AI 친화(`ai-friendly`)
  - 렌더 `page_review`의 `table_overflow`(표 아래 행이 잘림). 주소는 `2쪽`처럼 쪽
  - 양식(`--origin`): 남은 필수 칸 `form_required`, 본인이 직접 쓸 칸에 글이 들어간 `personal_filled`, 쪽이 늘어날 수 있는 `page_spill`
  - 패키지가 없거나 실행에 실패한 점검 `tool_error`(돌리지 못한 점검을 통과로 오해하지 않게). 도구가 도중에 멈춘 경우, 렌더 실패, 쪽 그림(PNG)을 못 만든 경우도 들어간다
  - `--render` 폴더는 새 폴더나 빈 폴더여야 한다. 비어 있지 않으면 있던 파일을 건드리지 않고 `tool_error`로 알린다. 그때 폴더에 있는 쪽 그림은 이번 결과가 아니므로 보지 말고, 다른 폴더를 주어 다시 돌린다
  - 렌더는 됐지만 `--expected-pages`와 쪽 수가 다름 `page_count`
  - `--source-pdf`: 원본에서 빠진 글자 `source_missing`, 원본과 다른 쪽 수 `source_page_count`(`--render`도 줄 때), 글자층이 없어 견주지 못한 쪽 `source_no_text`
  - 변경 추적 기록이 남음 `track_changes`: 화면에 안 보이는 지운 글도 파일 안에 있어 받는 사람이 볼 수 있다. 한글에서 변경 내용을 모두 적용해 저장한 파일을 보낸다
- `holes`: 채울 빈자리를 블록 주소와 함께 앞에서 40개까지 낸다. 전체 수는 `holes_total`, 모두 보려면 `--all-holes`. 머리말·꼬리말·각주의 빈자리는 주소 없이 `"block": "other"`. `○○`는 어디에 있든, 한 글자 `○`는 날짜·요일·기간·시각·단위 자리(`2027. ○. ○.`, `(○)`, `○박 ○일`, `○시`, `○명`)일 때만 빈자리로 본다. 줄 첫머리 글머리표(`○ 추진 배경`)와 표 칸의 `○` 표시는 뺀다. `{"address": "S0.P3", "block": "para", "text": …}`, 표 칸이면 칸마다 `{"address": "S0.T1.R2.C1", "block": "cell", …}`. 채울 곳 목록을 사용자에게 알리거나 `fill_cells_hwpx.py fill`의 `"cells"`에 그대로 넣는다.

## PDF 원본 대조: scripts/pdf_compare.py

PDF를 보고 옮긴 `.hwpx`에서 빠지거나 더해진 글자를 찾는다. `qa_hwpx.py --source-pdf`가 advisory `source-pdf` 항목으로 부른다. PyMuPDF(선택 의존성)가 필요하고, 없으면 `todo`에 `tool_error`가 나온다(통과가 아니다).

```bash
python3 scripts/qa_hwpx.py 결과.hwpx --source-pdf 원본.pdf [--render out/]
python3 scripts/pdf_compare.py 결과.hwpx 원본.pdf [--rendered 렌더폴더]
```

- `missing`은 원본에 있고 결과에 없는 글자(`page`·`chars`·`text`), `extra`는 결과에만 있는 글자(`address`·`chars`·`text`). 앞의 40곳만 싣고 전체는 `missing_total`·`extra_total`(곳), `missing_chars`·`extra_chars`(글자 수). `missing`만 `todo`로 올라온다. `extra`는 일부러 더한 글일 수 있으니 목록을 보고 판단한다.
- 공백을 빼고 문서 전체의 글자 수를 센다. 줄바꿈·쪽 나눔·칸 차례가 달라도 되지만, **글자 차례만 바뀐 것(`12` → `21`)은 잡지 못한다.** 숫자가 중요한 표는 눈으로도 대조한다. 물결(`~`·`∼`)과 가운뎃점(`·`·`ㆍ`)은 같은 글자로 본다.
- 누락으로 세지 않고 `excluded`에 따로 적는 것: 쪽 번호(`page_numbers`), 목차 점선(`leaders`), 되풀이되는 머리글·바닥글·표 머리 행의 둘째부터(`repeated`, 글은 `repeated_text`), 그림에 가려진 글(`covered`, `in_result`가 true면 결과에 들어가 있다).
- `--render`도 주면 `pages`에 원본과 렌더의 쪽 수를 적고, 쪽 나눔이 같을 때만 `by_page`로 쪽마다 견준다. 다르면 `"skipped"`와 이유가 나온다. 렌더 쪽 수는 근사치다.
- 읽지 못한 글자 수는 `unreadable`(원본 글꼴에 글자 정보가 없음), 글자층이 없는 쪽은 `pages_without_text`. 모든 쪽에 글자층이 없는 스캔 PDF는 견주지 못한다.
- 한글이 저절로 매기는 문단 번호·글머리표는 파일에 글자로 없어 `missing`에 나올 수 있다.
- 글자만 본다. 색·글꼴·위치는 쪽 그림으로 대조한다.

## AI 친화 보고서 (행정안전부, 2026. 8.)

행정안전부는 2026. 8. 24. 보도자료(혁신행정담당관, 「복잡한 표·그림 대신 고품질 텍스트로 행안부, 인공지능(AI) 친화적 보고서 전면 도입」)로 실·국장 보고서까지 AI 친화적 작성을 넓혔다. 핵심 원칙은 둘이다.

1. 표·그림 데이터의 구조 명확화: 표·그림은 상단에 제목을 표기하고 번호 등으로 순서 표시, 셀은 단순하게 병합
2. 보고서 맥락의 명확화: 문장은 서술식으로 작성, 항목 표시 표준화(Ⅰ., 1., 가., 1), 가)), 불필요한 시각적 꾸미기 지양

```bash
python3 scripts/layout_lint.py 보고서.hwpx --ai-friendly [--strict] [--json]   # qa_hwpx.py --ai-friendly 와 같다
```

| 규칙 | 켜짐 | 원문 근거 |
|---|---|---|
| `nested_table` 표 안의 표 | `--ai-friendly` | 원칙 1, 예시 "표 안의 표 등 복잡한 구조" |
| `table_caption` 3행 이상 표 위에 `< ○○ >`·`[표 1]`·`표 1.` 꼴 제목이 없음. `보도시점`·`배포`·`엠바고` 칸이 있거나 `담당 부서`와 `책임자`·`담당자` 칸이 함께 있는 머리말·담당 표는 뺀다 | `--ai-friendly` | 원칙 1, 예시 "표 제목 부재" |
| `heading_table` 번호 칸 + 짧은 제목 칸뿐인 1행 표, `서면보고 \| 날짜 \| 부서` 머리정보 표 | `--ai-friendly` | 원칙 2, 예시 "디자인 표를 활용한 제목·목차 꾸미기" |
| `period_abbrev` `'25하)`·`'26상)` | `--ai-friendly` | 예시 적용 후 "'25년 하반기" |
| `title_box` 글이 든 1칸 표 | `--strict` | 예시의 제목 상자. 법정 간이기안문·보도자료 제목 상자도 이 꼴이라 기본은 끔 |
| `letter_spacing` `내  용`처럼 낱자 사이 띄움 | `--strict` | 예시 "적용 전" 표 머리. 서식 라벨(`성   명`)도 걸림 |
| `noun_ending` ○·- 항목이 명사로 끝남(`… 개선 요구 지속`) | `--strict` | 원칙 2 "서술식" |

- 원문의 "서술식"은 `~합니다`가 아니다. 예시의 적용 후 문장은 `… 제기되고 있음`, `… 응답함`, `… 마련할 예정임`처럼 주어와 서술어를 갖춘 문장이다. 그래서 어미(서술식·개조식) 혼용은 보지 않고, 명사로 끝나 서술어가 빠진 항목만 본다.
- 셀 병합은 예시의 적용 후 표에도 본문 행 세로 병합 2칸이 있다. 병합 과다는 기본 규칙의 `deep_merge`(세로 3행 이상 또는 점유율 1/3 이상)로만 본다.
- `double_mark`(기본 규칙)는 문단 모양이 번호·글머리표를 붙이는데 글도 `□`·`1.`·`가.`로 시작하는 문단을 한 건으로 묶어 알린다(`count`·`addresses`). 한글에서 `5. □ 추진 배경`처럼 겹쳐 보이지만 글만 뽑으면 드러나지 않는다. 문단 번호를 끄거나 친 기호를 지운다.
- 한컴 전용 글꼴·빈 줄 연속은 원칙에 없는 일반 호환성 힌트다(기본 규칙). 원문 보도자료도 휴먼명조를 쓴다.
- HY 글꼴(HY견명조·HY헤드라인M 등)은 MS Office 한국어판에도 함께 설치되므로 한컴 전용으로 보지 않는다. 이음오피스(pblsketch/ieumoffice)의 행정문서 점검은 HY 글꼴도 한글 전용으로 본다. 둘 다 공식 목록은 아니다.
- 기준값은 이음오피스가 행안부 보도자료 40개·보고서 18개로 잰 결과(`docs/plans/ai-friendly-docs.md` 8.1·8.2절)와 맞춰 보았다. 빈 줄 기준 5(3이면 40/40 문서에서 걸림), 표 제목 규칙에서 머리말 표 제외(보도자료 "표 제목 없음" 131곳 중 119곳이 머리말 표)가 그 결과다.
- 보도자료·기안문·서식 문서에는 쓰지 않는다(표 제목이 없는 머리 표가 정상이다).
- 원칙과 예시는 행정안전부 보도자료(2026. 8. 24.)에서 옮겼다. "가이드라인 2.0"이라는 이름이나 금지 글꼴 목록은 보도자료에 없다.

## 잔존 예시·금지어: scripts/residue_check.py

작년 문서를 복제해 올해 문서를 만들 때 남은 문구를 문서 전체(본문·표 칸·머리말·꼬리말·각주·글상자·누름틀 글·문서 정보·미리보기 글)에서 찾는다. 표준 라이브러리만 쓴다.

```bash
python3 scripts/residue_check.py 결과.hwpx --forbid 2025년 --forbid 김전임 [--forbid-file 목록.json] [--mask-values]
```

- `--forbid`로 준 글이 하나라도 남으면 exit 1(`qa_hwpx.py --forbid`면 `ok`가 false). 공백과 눈에 안 띄는 문자 차이는 무시하고 견준다.
- 기본 잔존 예시 패턴 `□□`·`OOO`·`(예시)`·`YYYY`는 참고로만 알린다(`--no-defaults`로 끔). `○○`는 `check_hwpx.py`가 따로 알린다. `홍길동` 같은 예시 이름은 실제 이름일 수 있어 기본 목록에 없으니 필요하면 `--forbid`로 준다.

## 채운 양식의 남은 빈칸: scripts/form_review.py

양식을 채운 뒤 아직 비어 있는 칸을 이름표(왼쪽 칸, 또는 머리 행)로 나눠 알린다. `qa_hwpx.py --origin`이 advisory `form` 항목으로 부른다. 표준 라이브러리만 쓴다.

```bash
python3 scripts/form_review.py 채운양식.hwpx [--origin 원본양식.hwpx] [--mask-values]
```

- `required`: 이름표에 "필수"가 있거나, 문서에 "* 표시는 필수"·"*는 반드시 기입" 같은 범례가 있고 이름표에 `*`가 붙은 빈칸. 범례가 없는 문서의 `*`(각주 표시 등)는 필수로 보지 않는다. 남아 있으면 exit 1.
- `personal`: 서명·날인·결재·자필·"직접 기입"·(인) 칸. 본인이 직접 쓰거나 도장을 찍을 자리라 채우지 않는다. 부서명·문서명·도서명의 "서명"은 서명이 아니다.
- `blank`: 그 밖에 성명·연락처·주소·일자 같은 이름표 옆 빈칸(참고).
- `--origin`: 원본에서 비어 있던 직접 기입 칸에 글이 들어가면 `personal_filled`로 알리고 exit 1. "(서명 또는 인)"만 든 성명 칸에 그 표시를 남긴 채 이름을 앞에 쓴 것은 알리지 않는다.
- 머리 칸·보호 칸, 체크 상자(□)가 든 칸, 표·그림이 든 칸, 통계표처럼 이름표가 없는 칸은 보지 않는다.
- 착상은 이음오피스(pblsketch/ieumoffice) v0.14.2 「양식 점검」(`apps/hwp/studio-plugin/form-review.mjs`)에서 얻었다. 코드는 새로 썼다.

## 채운 뒤 쪽 밀림: scripts/drift_check.py

양식을 채운 뒤 글이 길어져 늘어난 줄, 커지는 표 행, 더 생길 쪽을 미리 알린다. 구조는 그대로라 `check_hwpx.py 결과.hwpx 원본.hwpx`(원본 비교)는 통과해도 줄이 늘면 뒤 내용이 다음 쪽으로 밀린다. `qa_hwpx.py --origin`이 advisory `drift` 항목으로 부른다. 표준 라이브러리만 쓴다.

```bash
python3 scripts/drift_check.py 채운양식.hwpx --origin 원본양식.hwpx [--mask-values]
```

- 글이 바뀐 문단마다 채우기 전 줄 수(원본의 줄 배치 캐시 `hp:linesegarray`, 없으면 어림)와 채운 뒤 어림 줄 수(`glyph_width.py`의 글자 폭 표, 글자 크기·장평·자간, 글자/어절 줄 나눔, 줄 폭)를 견준다. 어림은 일부러 넓게 잡으므로 원본 줄 수와 원본 어림 둘 다보다 클 때만 `grown`에 넣는다.
- 표 칸은 칸 안 글 높이가 원본 칸 높이를 넘을 때만 `row_grows: true`. `fill_cells_hwpx.py`의 `rows`로 더한 행은 `rows_added`.
- `page_spill`: 원본 마지막 쪽에 남은 빈 높이(그 쪽 문단 모두에 캐시가 있을 때 `last_page_slack_mm`)보다 늘어난 높이 합(`total_added_mm`)이 크거나, 늘어난 높이가 본문 한 쪽 이상이면 true, exit 1.
- 늘어난 칸은 글을 줄이거나(사용자에게 물어서) `render_hwpx.py`로 그려 실제 쪽 수를 확인한다. 어림이라 몇 mm는 다를 수 있다.
- 착상은 BlackBuddle/hwpx-docs 의 `hd guard` BUDGET 점검에서 얻었다. 코드는 새로 썼다(그 저장소는 AGPL-3.0).

## 입력 zip 안전 검사: scripts/zip_gate.py

받은 `.hwpx`를 여는 도구(검증·채우기·편집·내보내기·렌더)는 먼저 `zip_gate`로 거른다. zip 헤더의 크기를 믿지 않고 실제로 풀면서 바이트를 세다가 파트 수(4096개)·파트 크기(256 MiB)·전체 크기(1024 MiB)·비정상 압축률을 넘으면 멈춘다. `../`·절대 경로·역슬래시 이름, 같은 이름 파트 두 개, CRC 오류도 막는다. 상한은 `HWPX_ZIP_MAX_ENTRIES`·`HWPX_ZIP_MAX_ENTRY_MB`·`HWPX_ZIP_MAX_TOTAL_MB` 환경 변수로 바꾼다. 따로 확인할 때 `python3 scripts/zip_gate.py FILE.hwpx`.

## 최종화·네임스페이스·구조 검사

```bash
python3 scripts/fix_namespaces.py 결과.hwpx                          # ns0 프리픽스 → hh/hp 표준 프리픽스
python3 scripts/finalize_hwpx.py 결과.hwpx --strip-linesegarray --layout  # 줄배치 캐시 제거 + 레이아웃 위험 점검
python3 scripts/validate.py 결과.hwpx                                # 구조 검사(verify_hwpx보다 상세)
python3 scripts/finalize_hwpx.py 받은.hwpx --repair-package -o 보정.hwpx [--title 제목] [--summary 요지] [--keywords 가,나]
```

**패키지 구성 파일 보정(`--repair-package`)**

- kordoc 같은 다른 도구가 만든 `.hwpx`에는 `version.xml`·`settings.xml`·`META-INF/manifest.xml`이 없거나, `content.hpf`에 settings 항목과 문서 정보(제목·설명·키워드)가 없기도 하다. `check_hwpx.py`(`qa_hwpx.py`)는 `version.xml`이 없으면 `필수 파일 없음: version.xml`로 실패한다.
- `--repair-package`는 `version.xml`·`settings.xml`·`META-INF/container.xml`·`META-INF/manifest.xml` 가운데 없는 것을 `make_hwpx_blocks.py`와 같은 값(`hwpx_common.PACKAGE_STUBS`, `appVersion="12, 0, 0, 0"`)으로 채운다. `content.hpf`에는 빠진 settings 항목과 제목·설명·키워드 자리를 더하고, `--title`·`--summary`·`--keywords`를 준 것만 그 값으로 쓴다.
- 이미 있는 파일은 바이트 그대로 둔다(있던 `version.xml`의 다른 `appVersion`도). 원본은 덮어쓰지 않으므로 `-o`가 꼭 필요하다. `--strip-linesegarray`와 함께 주면 보정본에서 캐시를 지운다.
- 결과의 `actions[].repair_package`에 더한 파일(`added`)·`content.hpf` 변경(`content_hpf`)·`app_version`이 나온다. 문서요지·키워드가 아직 비었으면 `notes`에 안내가 붙는다(`qa_hwpx.py --official`의 `DOC_SUMMARY_MISSING`·`DOC_KEYWORD_MISSING`).
- **쪽 수가 바뀔 수 있다.** rhwp는 `version.xml`의 `appVersion`으로 조판 프로필을 고른다. 같은 문서가 `version.xml` 없음·appVersion 10에서 97쪽, 12·13에서 108쪽으로 나온 일이 있다. 보정본으로 다시 렌더해 쪽 수를 확인한다([rhwp 호환성](rhwp-compatibility.md#versionxml의-appversion과-쪽-수)).

python-hwpx로 만든 파일은 한글 뷰어에서 빈 페이지로 보일 수 있으니 fix_namespaces.py를 거친다. XML을 직접 고친 뒤에는 finalize_hwpx.py로 줄 배치 캐시(hp:linesegarray)를 지워 한컴 손상 경고를 피한다. `fill_hwpx.py`·`fill_cells_hwpx.py`는 바꾼 문단의 캐시를 스스로 지우므로 그 결과에는 따로 할 필요가 없다.

## 공문서 표기·문체 검수: scripts/gonmun_lint.py, scripts/munche_lint.py

```bash
python3 scripts/gonmun_lint.py --hwpx 문서.hwpx     # 날짜·시간·금액·붙임 표기 (2025 행정업무운영 편람)
                                                    # + 요일 대조, 금액 한글 병기 대조, 기간 대시·물결표 띄움, 두음법칙,
                                                    #   외래어·맞춤법·차별 표현·공공언어, '끝.'·붙임 2타 (kordoc 이식)
                                                    # + 옛 규정 이름(OLD_LAW_NAME), 개인정보 동의서 고지 4항목
                                                    #   (CONSENT_NOTICE_MISSING), 문서 정보의 문서요지·키워드
                                                    #   (DOC_SUMMARY_MISSING·DOC_KEYWORD_MISSING, --hwpx 일 때만)
python3 scripts/gonmun_lint.py --hwpx 문서.hwpx --fix 결과.hwpx   # 날짜 표기만 고친 사본 + drift_check 결과
python3 scripts/munche_lint.py 본문.txt              # 문체(종결·사역·피동 등) 검문 (.hwpx 도 받는다)
```

**금액 '금' 규칙(`MONEY_GEUM_SP`·`MONEY_NO_HANGUL`)**: '금' 바로 앞이 한글이면 계정·낱말 이름(정기적금·외상매출금·미수금·예수금·선급금)이라 금액 표기로 보지 않는다. 단독 `금 13,500원`과 `일금 5,000원`만 잡는다.

**날짜 표기 자동 수정(`--fix 결과.hwpx`, `--hwpx`와 함께)**: 아래 넷만 `hp:t` 글자 안에서 바꾼 사본을 쓴다. 다른 지적은 고치지 않으니 결과를 다시 검수한다.

| 원문 | 고친 꼴 | 규칙 |
|---|---|---|
| `'25.12.31.` | `2025. 12. 31.` | `DATE_2DIGIT_YR`(탭·점선 뒤 일정 줄은 그대로). 2자리 연도는 올해+10년까지 20xx, 넘으면 19xx |
| `'23.7월` | `2023년 7월` | 2자리 연도 + 월 |
| `2014.07.10.` | `2014. 7. 10.` | `DATE_NO_SPACE`·`DATE_ZERO_PAD`(법령 연혁 `<개정 2014.07.10.>`은 그대로). 끝 마침표가 없으면 붙인다(뒤가 차·회·번·호·기면 빼고) |
| 날짜·시각 사이 `~`·`～` | `∼`(앞뒤 띄움 없이) | `TILDE_SPACE`. `1~2명` 같은 수 범위·빈 날짜 칸 `( 년 월 일 ~ 년 월 일)`은 그대로 |

- 결과 JSON: `fixes`(`address`·`before`·`after`, 주소는 `fill_cells_hwpx.py inspect`와 같은 꼴), `drift`(`drift_check.py` 결과의 `ok`·`grown`·`total_added_mm`·`page_spill`). 날짜가 길어져 좁은 열에서 두 줄로 꺾이면 `drift.grown`에 그 칸이 나오고 `drift_hint`가 붙는다. `qa_hwpx.py 결과.hwpx --render out/`으로 보고 열 너비를 넓힌다.
- 바꾼 문단의 줄 배치 캐시를 지우고 미리보기를 새로 만든다. 저장 뒤 무결성 검사(글만 바뀌었는지)를 한다. 한 날짜가 여러 run(글자 모양 조각)에 나뉘어 있으면 고치지 못하고 검수에 그대로 남는다.

`munche_lint.py`는 마크다운 목록(`-` 들여쓰기)과 개조식 부호를 둘 다 줄 종류로 읽는다: `□` 소제목(종결·길이 규칙 밖), `○ ❍ ◦ ㅇ` 항목, `⇒ => ➡ →` 결론, `※` 참고, `>` 리드문. 따옴표·괄호 안은 원문 인용으로 보고 종결·대조·물음표 판정에서 빼고, 코드 펜스 안은 검사하지 않는다. 줄마다 부호로 시작하는 `>` 묶음은 성과 요약 상자로 보고 리드문 규칙을 걸지 않으며, 리드문 종결은 `~하고자 함.` 외에 결과·착수 보고의 `~보고드림`·`~보고함`도 받는다.

공문서를 만들거나 채운 뒤 돌려서 표기법 오류를 잡는다. 문서 전체에 대한 지적(문서 정보·동의서 고지)은 `"scope": "document"`가 붙고, `memo_hwpx.py --lint`는 이것을 메모로 달지 않는다.

**문서요지·키워드**

- 근거: 「행정업무의 운영 및 혁신에 관한 규정」 제5조제2항제1호(2026. 5. 19. 개정, 2026. 10. 2. 시행)는 전자문서를 "개방형 문서 형식으로 문서요지와 키워드를 포함하여" 작성하라고 한다.
- 자리: 한글의 파일 > 문서 정보 > 설명·키워드 칸이 `Contents/content.hpf`의 `description`·`keyword`다.
- 넣는 방법: `make_hwpx_blocks.py`·`make_hwpx.py` 명세의 `"summary"`, `"keywords"`(목록 또는 쉼표 글, 한글 키 `"요지"`·`"키워드"`도 받는다), `make_hwpx_blocks.py --summary … --keywords 가,나`, `build_hwpx.py --summary … --keywords …`.
- 채우기 도구는 원본의 문서 정보를 그대로 둔다.

## 보고서 검수 (윤문·구성·예산·수치)

[kordoc](https://github.com/chrisryugj/kordoc)(MIT)의 검수 규칙을 Python으로 옮겼다. 네 도구 모두 표준 라이브러리만 쓰고, `.md`/`.txt` 원고와 `.hwpx`를 받는다(.hwpx 는 문단 단계를 들여쓰기로, 표를 `| 칸 |` 줄로 읽는다). `--json` 으로 기계용 출력. 한 번에 돌리려면 `qa_hwpx.py 문서.hwpx --review --writing`.

| 도구 | 보는 것 | 종료 코드 |
|---|---|---|
| `slop_lint.py` | 결론적으로·요컨대(error), 시사하는 바가·게임체인저(error), 획기적·극대화, 급변하는·중요성이 날로, 만족도 향상·체감도 높은, 번역투 반복, "A, B, 그리고 C", 줄 첫머리 이는·이를 통해 반복, 도모하고자·혁신적인·중요한 역할(한 번이라도), 다양한·효과적으로·체계적인·적극적으로·한층·더불어·나아가·줄 첫머리 이에·~를 통해(문서 안 합계 3회 이상), 이모지, 숫자 없이 강화·제고로 끝나는 줄이 15% 이상 | error 있으면 2 |
| `logic_lint.py` | 장 이름에 역할(배경·현황·문제·방안·실행·효과)을 매겨 왜 → 무엇을 → 어떻게 흐름을 본다. 서론·본론·결론 장 이름(error), 방안만 있고 배경·근거가 없음(error), 일정·예산 장 없음, 배경에 수치·법령·날짜·○○ 없음, 짝 없는 문제점, 기대효과에 목표치 없음 | error 있으면 2 |
| `budget_lint.py` | `단가 × 수량 × 기간 = 금액` 식 검산, 표 합계 행 = 항목(또는 소계) 합(비율·단가 열 제외), $·USD 표기, 원화 없는 달러, 환율 기준 누락, 증감 기준(본예산·추경) 누락 | error 있으면 1 |
| `number_lint.py` | 표 앞뒤 본문의 수치("218억원", "1,250명")가 근처 표에 있는지. 기준·목표값("이상", "목표")은 뺀다. 오류가 아니라 확인 목록. `.hwpx`면 `대전(19)` 같은 '이름(개수)' 칸을 옆 칸 개수의 합·이름 수와 맞추고, 묶음 합계가 본문의 `○○개 기관`과 조금 다르면 중복 집계인지 묻는다(`groups`) | 늘 0 |

- 구성 검수는 장이 셋 이상인 보고서·계획서만 판정한다. 기안문·통지문은 거의 걸리지 않는다.
- 문제점과 방안의 짝은 낱말 대조라 같은 뜻 다른 낱말은 놓친다. 방안 첫머리에 `(○○ 공백 해소)`처럼 어느 문제에 답하는지 적으면 검수기와 결재권자 모두에게 짝이 보인다.
- 사용자가 준 문장에서 나온 지적은 고치지 말고 알리기만 한다(SKILL.md 검증 절).
- 수치·이름·일자는 지어내지 않는다. 배경·기대효과에 사실이 없다는 지적은 `○○` 자리표시로 두고 채울 곳으로 안내해도 통과한다.

**지적의 블록 주소 (.hwpx)**

`gonmun_lint.py --hwpx`, `munche_lint.py`, `slop_lint.py`, `logic_lint.py`, `number_lint.py`, `budget_lint.py`에 `.hwpx`를 주면 지적마다 `"address"`와 `"block"`이 붙는다(`--json`, `gonmun_lint.py`는 기본 JSON 또는 `--json`). 사람용 출력은 줄 끝에 `@S0.P3`을 덧붙이기만 하고 앞부분은 그대로다.

| block | address | 고치는 도구 |
|---|---|---|
| `para` | `S0.P3`(구역 0의 4번째 본문 문단) | `fill_cells_hwpx.py fill`의 `"cells": {"S0.P3": "고친 문단"}`, `para_hwpx.py`의 `after`·`before`·`delete` |
| `cell` | `S0.T1.R2.C1`(구역 0의 2번째 표, 3행 2열 칸) | `fill_cells_hwpx.py fill`의 `"cells"`(글이 있는 칸이라 `"overwrite": ["S0.T1.R2.C1"]`도 준다) |
| `row` | `S0.T1.R2`(지적 글이 여러 칸에 걸쳐 칸을 하나로 못 정함) | `fill_cells_hwpx.py inspect`로 그 행의 칸을 보고 고른다 |

- 주소 꼴과 번호 매김(표 안의 표 포함)은 `para_hwpx.py --list`, `fill_cells_hwpx.py inspect`와 같다. 글상자 안 글은 그 글상자를 품은 본문 문단 주소를 받는다. 표 안의 표에 든 글은 바깥 칸 주소를 받는다.
- 문서 전체 지적(`"scope": "document"`, 문서 정보·동의서 고지)과 `.md`/`.txt` 원고에는 주소가 없다.
- kordoc `lint-blocks`(블록 id로 지적 자리를 돌려줌)의 착상을 따랐고, 주소는 이 저장소 편집 도구의 주소를 쓴다.

## 계획서 근거 번호: scripts/source_check.py

받은 자료와 정할 것이 많은 계획서·보고서는 쓰기 전에 **근거 기록**(`근거기록.md`)을 만든다. 받은 자료마다 `REF-1`, 정할 것마다 `D-1` 번호를 붙여 표로 적고, 원고의 문장·항목 끝에 `(REF-1)`, `(D-2)`로 근거를 밝힌다. 그러면 결재권자가 "이 숫자 어디서 나왔어?"라고 물을 때 바로 답할 수 있고, 아직 정하지 않은 것을 정한 것처럼 쓰는 일을 막는다. 예시는 `examples/plan/sources.md`(기록)와 `examples/plan/plan.md`(원고).

```bash
python3 scripts/source_check.py check 원고.md 근거기록.md [--json]     # 원고 대신 결과.hwpx 도 된다
python3 scripts/source_check.py strip 원고.md 보낼원고.md              # 근거 표시만 지운 사본
```

- 근거 기록의 표는 첫 칸이 번호인 행만 읽는다. 자료 표는 `| REF-1 | 자료 | 받은 날 | 쓴 내용 |`, 결정 표는 `| D-1 | 결정할 것 | 결과 | 근거(REF 번호) |`.
- 오류(exit 1): 기록에 없는 번호를 부름(`missing_ref`·`missing_decision`), 결과가 비었거나 "미정"인 결정을 부름(`undecided`), 결과는 있는데 근거 칸이 비었거나 없는 REF를 부름(`decision_basis`).
- 알림: 부르지 않은 자료(`unused_ref`), 남은 결정 거리(`open_decision`), 수치가 있는데 근거 번호가 없는 줄(`uncited_numbers`, 날짜·시각 제외, 표는 바로 아래 ※ 줄에 근거가 있으면 된다).
- 미정 결정을 원고에 쓰려면 사용자에게 먼저 물어 기록의 결과 칸을 채운다. 지어내지 않는다.
- 받는 사람에게 보낼 문서는 `strip`한 원고로 만든다(`make_hwpx_blocks.py 보낼원고.md 결과.hwpx`). 기관이 근거 표시를 남기라고 하면 그대로 둔다. 근거 기록은 사용자에게 함께 준다.
- 착상은 BlackBuddle/hwpx-docs(AGPL-3.0)의 `examples/plan-workflow`에서 얻었다. 코드와 예시 글은 새로 썼다.

## 필요할 때만 쓰는 도구

| 상황 | 명령 | 자세히 |
|---|---|---|
| 확정 문구가 빠지거나 바뀌지 않았는지 | `python3 scripts/check_locked.py 수정본.hwpx locked.txt` | [글 점검](text-review.md) |
| 고친 곳 전후 비교표 | `python3 scripts/difftext.py 원본.hwpx 수정본.hwpx -o 변경표.md` | [글 점검](text-review.md) |
| 본문 인용과 참고문헌 대조 | `python3 scripts/check_refs.py 수정본.hwpx` | [글 점검](text-review.md) |
| 같은 대상을 다른 표현·띄어쓰기로 섞어 썼는지 | `python3 scripts/check_terms.py 문서.hwpx [terms.json]` | [글 점검](text-review.md) |
| 예산 산출근거(단가 × 수량 × 기간) 검산 | `python3 scripts/budget_basis.py budget.json` | [양식 사전점검](form-preflight.md) |
| 완성 원고·문서 안의 산출근거 식·표 합계 재계산 | `python3 scripts/budget_lint.py 문서.hwpx` | 아래 [보고서 검수](#보고서-검수-윤문구성예산수치) |
| AI 문체 상투어(윤문)·보고서 구성 검수 | `python3 scripts/slop_lint.py 원고.md` / `python3 scripts/logic_lint.py 원고.md` | 아래 [보고서 검수](#보고서-검수-윤문구성예산수치) |
| 본문 수치가 표와 맞는지 | `python3 scripts/number_lint.py 문서.hwpx` | 아래 [보고서 검수](#보고서-검수-윤문구성예산수치) |
| 활동지·형성평가지 | `python3 scripts/hwpx_diagrams.py examples/school-worksheet.json` | [수업 자료](school-worksheets.md) |
| 새로 만든 문서 자동 조판 | `python3 scripts/typeset.py 새문서.hwpx -o 조판본.hwpx --new-document` | [자동 조판](typesetting.md) |

자동 조판은 새로 만든 문서에만 쓴다. 받은 양식이나 편집 제한이 있는 문서에 쓰면 서식·위치가 바뀌어 양식 보존 원칙(규칙 1)을 어긴다.
