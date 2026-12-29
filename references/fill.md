# 양식 채우기 상세: fill_hwpx.py, fill_cells_hwpx.py, fill_fields_hwpx.py, batch_fill.py, seal_hwpx.py, image_hwpx.py

SKILL.md의 요약을 넘는 동작·옵션을 정리한다.

## 양식 빈칸 채우기: scripts/fill_hwpx.py

`python3 scripts/fill_hwpx.py INPUT.hwpx replacements.json OUTPUT.hwpx [--allow-unmatched] [--mask-values]`

replacements.json: `[["○○기관", "oo초등학교"], ...]`

같은 글자가 여러 곳에 있으면(신청인·대리인 블록의 `성명: ○○○` 등) 쌍은 모두 바꾼다. 남의 칸을 덮어쓰지 않으려면 객체로 적는다.

```json
[{"find": "○○○", "replace": "홍길동", "occurrence": 0},
 {"find": "대리인 성명: ○○○", "replace": "대리인 성명: 김영희", "expect": 1}]
```

- `occurrence`: 그 차례(0부터)의 일치 하나만 바꾼다. 차례는 문서 차례(구역 → 문단, 표 칸은 글 속 자리)이고, 앞 항목이 바꾼 뒤의 글에서 센다.
- `expect`: 일치 수가 정확히 이만큼일 때만 바꾼다(앞 항목이 바꾼 뒤의 글에서 센다).
- 어느 쪽이든 맞지 않으면 아무것도 저장하지 않고 exit 2, 결과 JSON의 `count_mismatch`에 실제 수가 나온다. `occurrence` 항목은 다른 일치를 일부러 남기므로 잔재 검사에서 뺀다. 결과의 `replaced`는 항목마다 실제로 바꾼 일치 수다.
- `--mask-values`: 결과 JSON·오류 알림에 키·문서 글 대신 글자 수만 보인다(`"#0 [가림 3자]"`). 개인정보를 채울 때 AI 대화 기록에 값이 남지 않게 한다. `fill_cells_hwpx.py fill`, `fill_fields_hwpx.py inspect`·`fill`에도 같은 옵션이 있다.

- 원본은 절대 덮어쓰지 않는다(INPUT ≠ OUTPUT).
- 문단 전체 텍스트를 이어 붙여 치환하므로 한/글이 텍스트를 여러 run으로 쪼개 둔 경우에도 동작한다. `<hp:fwSpace/>`(고정폭 빈칸)·`<hp:tab/>`·`<hp:lineBreak/>` 같은 인라인 컨트롤 뒤의 글도 찾는다. 컨트롤은 글자 수 0으로 치므로 키는 `map_preflight.py dump`에 보이는 그대로 쓴다.
- 바뀐 부분만 고친다. 새 글은 일치가 시작된 run의 서식을 따르고, 다른 run의 글·서식과 일치 밖의 컨트롤은 그대로 남는다(일치 안에 낀 컨트롤은 바뀐 글과 함께 빠진다).
- 바꾼 문단의 줄 배치 캐시(`hp:linesegarray`)를 지운다. 바꾸지 않은 문단과 표를 담은 문단의 캐시는 그대로 두고, 칸 안 문단은 그 문단만 지운다. 지운 개수는 결과 JSON의 `lineseg_removed`로 알려 준다. 그래서 `fill_hwpx.py` 결과에는 `finalize_hwpx.py --strip-linesegarray`를 따로 돌릴 필요가 없다.
- 무언가 바뀌면 미리보기도 새로 만든다. `Preview/PrvText.txt`는 채운 본문으로(한컴과 같은 꼴, 앞 1024자), `Preview/PrvImage.*`(PNG·JPEG·GIF·BMP)는 같은 크기의 흰 쪽으로 바꿔 원래 글·그림이 남지 않게 한다. 실제 미리보기 그림은 한글에서 한 번 저장하면 다시 그려진다.
- **치환 게이트**: 키가 하나라도 문서에 없으면 아무것도 쓰지 않고 exit 2로 실패한다. `·/‧`, 따옴표, 물결, 대시, 전각 빈칸처럼 눈에 띄지 않는 문자 차이나 한컴 글머리 글리프(사설 영역 문자) 때문이면 실제 원문을 제안해 준다. 이 비교 규칙(혼동 문자 접기)은 `fill_cells_hwpx.py`·`map_preflight.py`와 같다(`hwpx_common.fold`). 무시하고 진행하려면 `--allow-unmatched`. 쓰기 뒤에는 출력에 원본 문구 잔재가 없는지도 검사한다(잔재가 있으면 exit 2).
- 키를 뽑을 때는 `python3 scripts/map_preflight.py dump 양식.hwpx`로 문단 텍스트를 그대로 본다. 키가 맞는지 미리 검증하려면 `map_preflight.py check 양식.hwpx --map map.json`.
- 양식의 표·서식·기호는 그대로 유지된다.

## 표 칸·문단을 주소로 채우기: scripts/fill_cells_hwpx.py

자리 표시 글자가 없는 빈 표 칸(예: "성명" 옆 빈칸)을 채울 때 쓴다.

```bash
python3 scripts/fill_cells_hwpx.py inspect 양식.hwpx                       # 문단 S0.P3, 표 칸 S0.T1.R2.C1 같은 주소와 글자(묶음 빈칸·탭 뒤 글까지)
python3 scripts/fill_cells_hwpx.py preview 양식.hwpx labels.json           # 라벨("성명" 등) 옆·아래 칸 주소 후보(읽기 전용)
python3 scripts/fill_cells_hwpx.py fill 양식.hwpx 양식_작성.hwpx map.json
```

표 안의 표(복합 양식)도 문서 차례대로 표 번호를 받는다. `inspect`가 `S0.T2              (표: S0.T1.R3.C1 칸 안의 표)`처럼 어느 칸 안에 있는지, 바깥 칸 줄 끝에 `[표 S0.T2]`를 붙여 알려 준다. 안쪽 칸은 `S0.T2.R0.C1`처럼 그 번호로 채운다. 바깥 칸을 채워도 안쪽 표는 그대로 남는다.

labels.json 형식과 후보를 자동으로 고르지 않는 경우는 [양식 사전점검](form-preflight.md)을 본다.

- `preview`는 이름표 뒤 위·아래첨자 주석(`신청인¹⁾:`, `면적(m²)`)과 끝 괄호 설명(`성명(법인명 또는 사업자명)` ← `성명`)을 빼고도 이름표를 찾는다.
- 이름표가 여러 행에 걸치면(`유효기간` 옆 `년 월 일부터`/`년 월 일까지`) 칸을 행 차례로 모두 후보로 내고 `"slots": "rows"`를 단다. 값이 하나면 첫 칸에, 시작일·종료일처럼 여럿이면 차례로 각 칸에 넣는다.
- 이름표 칸 안에 번호 자리가 있으면(`증 제      호`) 옆 칸(사진 자리 위 빈칸 등)이 아니라 그 칸 자신을 후보로 낸다. 값은 이름표 글자를 그대로 둔 채 자리만 채워 `"증 제 2026-01 호"`처럼 쓴다.

map.json: `{"cells": {"S0.T0.R1.C1": "3학년 2반", "S0.P5": "문단 전체를 이 글로"}, "replace": {"○○○": "홍길동"}}`. 라벨 칸이 아니라 그 옆 빈칸 주소에 넣는다. 자리 표시 글자 치환만 할 때는 위의 `fill_hwpx.py`(치환 게이트·잔재 검사)를 먼저 쓴다.

- 위·아래첨자 run(각주 표시 `1)` 자리 등)에 쓴 값은 첨자만 끈 글자 모양으로 바꾼다(글꼴·크기는 그대로, 알림에 주소가 나온다).
- 줄바꿈은 `\n`. 칸 문단에 한 줄씩 넣고, 문단보다 줄이 많으면 남는 줄은 마지막 문단 안에 줄 나눔(`hp:lineBreak`)으로 넣는다. 문단을 새로 만들지 않으므로 `check_hwpx.py 결과 원본` 구조 비교를 통과한다.
- **게이트**: 없는 주소나 찾지 못한 `replace` 키가 하나라도 있으면 아무것도 저장하지 않고 exit 2(혼동 문자 때문이면 실제 글자를 알려 준다. 날짜·시간의 묶음 빈칸(`<hp:nbSpace/>`)이나 탭 뒤 글까지 이어서 비교하고, 비교 규칙은 `fill_hwpx.py`와 같다). 그래도 저장하려면 `--allow-unmatched`. `--mask-values`면 알림에 키·문서 글 대신 글자 수만 보인다.
- **덮어쓰기 가드**: `cells`의 표 칸에 이미 글자가 있으면(라벨·예시 값·작년 값) 바꾸지 않고 게이트 실패로 알린다. 빈칸과 다름없는 칸(`○○`, 밑줄, `   년   월   일`, `년 월 일부터`·`( )일간`, 단위·`(인)`만 있는 칸)과 `예)`·`예시`로 시작하거나 색·기울임으로 쓴 안내문, 같은 값, 자리(두 칸 넘는 빈칸·밑줄·빈 괄호) 밖 글자를 차례대로 그대로 둔 값(`증 제      호` → `증 제 2026-01 호`, `성명: ____` → `성명: 홍길동`)은 채운다. 일부러 바꾸려면 `"overwrite": ["S0.T1.R2.C1"]`처럼 주소를 적거나 `"overwrite": true`. 문단 주소(`S0.P5`)는 통째로 바꾸는 것이 목적이라 막지 않는다.
- **안내문 서식 정규화**: 색 있는 글(검정이 아닌 글자색)·기울임으로 쓴 안내문 자리에 값을 쓰면 글꼴·크기·굵기는 그대로 두고 검정·바로 선 글자로 바꾼다. header.xml에 그 짝 글자 모양을 하나 더하고, `check_hwpx.py 결과 원본`(`qa_hwpx.py --origin`)은 이 짝만은 서식 변경으로 보지 않는다. 그대로 두려면 `"keep_guide_style": true`.
- **체크박스**: `"checkboxes": {"S0.T2.R1.C1": "동의함", "S0.T2.R2.C1": ["문자", "우편"], "S0.P9": true}`. 칸·문단 글 안의 `□`(`☐`) 하나를 제자리에서 `☑`로, 법령 서식의 `[ ]`는 `[√]`로 바꾼다(옆에 덧붙이지 않아 칸 너비·줄바꿈이 그대로다). 글이 상자로 시작하면(`□ 예 □ 아니요`, `[ ] 남 / [ ] 여`) 그 글 바로 앞의 상자를, 상자로 끝나면(`예 □ 아니요 □`) 바로 뒤의 상자를 고른다. 상자와 낱말 사이의 위첨자 주석(`□주)신규`)은 건너뛰고 맞춘다. `true`는 상자가 하나뿐일 때. 못 찾거나 여럿이면 게이트 실패. 문단 글머리표로 그린 상자는 글자가 아니라 바꾸지 못한다. 착상은 이음오피스(ieumoffice)의 `check_boxes`와 kordoc `src/form/match.ts`에서 얻었다(코드는 새로 썼다).
- 미리보기를 채운 글로 다시 만든다(`PrvText.txt`는 새 글, `PrvImage.*`는 같은 크기 흰 쪽). 원본 양식의 썸네일이 결과에 남지 않는다.
- 바꾼 문단의 줄 배치 캐시만 지우고, 표·글상자를 품은 문단의 캐시는 둔다.

### 표에 행 더하기 (fill_cells_hwpx.py의 rows)

명단·참석자·물품 목록이 양식 표의 행보다 많을 때 쓴다.

```json
{"cells": {"S0.T1.R2.C1": "홍길동"},
 "rows":  {"S0.T1": {"after": 2, "values": [["2", "김철수", "3-2"], ["3", "이영희", "3-1"]]}}}
```

- `after` 행(`inspect`의 `R2`)을 본떠 바로 아래에 `values`의 줄 수만큼 행을 더한다. 칸은 왼쪽부터 차례로 채우고, 값이 모자라면 빈칸이다. 새 행은 본뜬 행의 칸 너비·테두리·글자 모양을 그대로 쓴다.
- 표의 행 수(`rowCnt`), 아래 행 주소(`rowAddr`), 표 높이를 고치고 표를 담은 문단의 줄 배치 캐시를 지운다.
- 세로로 합친 칸이 그 행에 걸치거나, 그 행 칸에 표·그림·누름틀 같은 개체가 있으면 더하지 않고 exit 2(kordoc(MIT) `src/roundtrip/table-rows.ts`의 보수적 규칙).
- `replace`·`cells`를 먼저 원래 주소로 채운 뒤 행을 더한다. 더한 행 아래의 칸 주소는 그만큼 밀린다.
- 행을 더하면 표 구조가 바뀌므로 `qa_hwpx.py --origin`은 구조 차이를 알린다. 이때는 `--origin` 없이 `qa_hwpx.py 결과.hwpx --render out/`로 확인한다.
- 채운 뒤 남은 빈칸: `qa_hwpx.py 결과.hwpx --origin 양식.hwpx`의 advisory `form` 항목(`form_review.py`)이 필수 칸(`*` 범례·"필수")·서명·날인 칸·그 밖의 빈칸을 나눠 알린다. 필수 칸은 값을 사용자에게 물어 채우고, 서명·날인 칸은 비워 두며 사용자에게 직접 쓰라고 알린다. 원본에서 비어 있던 서명·날인 칸에 글이 들어가면 `personal_filled`로 알린다.
- 채운 글이 길어 쪽이 밀리는지: 같은 명령의 advisory `drift` 항목(`drift_check.py`)이 줄이 는 칸·문단, 커지는 표 행, 쪽이 하나 더 생길지(`page_spill`)를 알린다. 한 쪽짜리 서식이 두 쪽이 되면 글을 줄일지 사용자에게 묻는다.

## 누름틀을 이름으로 채우기: scripts/fill_fields_hwpx.py

한글의 누름틀(클릭하여 입력, `CLICK_HERE` 필드)이 있는 양식을 채운다. 표준 라이브러리만 쓴다.

```bash
python3 scripts/fill_fields_hwpx.py inspect 양식.hwpx                       # 누름틀 이름·안내문·현재 값
python3 scripts/fill_fields_hwpx.py fill 양식.hwpx 양식_작성.hwpx values.json [--allow-unmatched]
```

- values.json은 `{"이름": "값"}`. 같은 이름의 누름틀이 여럿이면 문자열은 모두에, 목록(`["첫째", "둘째"]`)은 차례대로 넣는다. 값 안 `\n`은 줄바꿈(`hp:lineBreak`)이 된다. 빈 문자열은 그 누름틀을 비워 안내문이 다시 보이게 둔다.
- 값은 누름틀 시작과 끝 사이에 들어가고, 누름틀 자체·안내문(Direction)·글자 모양은 그대로다. 값을 넣은 누름틀에는 한글이 쓰는 수정 표시(`dirty="1"`)를 달아 인쇄에 값이 나오게 한다. `check_hwpx.py`의 원본 대조는 이 표시를 서식 변경으로 치지 않는다.
- 없는 이름이 하나라도 있으면 아무것도 저장하지 않고 exit 2(`--allow-unmatched`로 무시). 결과 JSON의 `unfilled`는 값을 받지 못한 누름틀이다.
- 바꾼 문단의 줄 배치 캐시를 지우고 미리보기(`PrvText.txt`, `PrvImage.*`)를 새로 만든다. 고친 뒤 XML이 깨지면 저장하지 않는다.
- 동작은 kordoc `src/form/click-here.ts`(MIT)의 누름틀 읽기·채우기 규칙을 Python으로 옮겼다.

### 표준 기안문 서식: templates/standard-forms/

| 파일 | 서식 | 누름틀 | 예시 값 |
|---|---|---|---|
| `gian.hwpx` | 일반기안문(별지 제1호서식) | 행정기관명·수신자·경유·제목·본문·붙임·발신명의·수신자명단·기안자·검토자·결재권자·협조자·시행번호·시행일·접수번호·접수일·우편번호·주소·홈페이지·전화번호·팩스번호·전자우편·공개구분 | `examples/forms/gian-fields.json` |
| `gian-simple.hwpx` | 간이기안문(별지 제2호서식) | 생산등록번호·등록일·결재일·공개구분·결재직위1~4·협조자·제목·요약설명·작성일·작성기관 | `examples/forms/gian-simple-fields.json` |

`gian.hwpx`의 `붙임` 칸에는 붙임 줄 전체를 넣는다. 1개면 `계획서 1부.  끝.`, 둘 이상이면 `1. 계획서 1부.\n      2. 신청서 1부.  끝.`(둘째 줄은 `붙임  ` 자리만큼 공백으로 들인다). 붙임이 없으면 칸을 비우고 본문 끝에 `  끝.`을 붙인다(`붙임` 글자는 남으니 한글에서 그 줄을 지운다).

예시 값 파일을 복사해 고친 뒤 `fill`로 채우고 `qa_hwpx.py 결과.hwpx --origin templates/standard-forms/gian.hwpx --official`로 확인한다. 모르는 번호·이름은 `○○`로 남긴다. 서식 파일은 rhwp(MIT, Copyright 2025-2026 Edward Kim)의 표준 기안문 자산을 kordoc을 거쳐 가져왔다.

## 명단으로 여러 부 채우기: scripts/batch_fill.py

참가 신청서·상장·수료증·개인별 통지문처럼 같은 양식을 사람마다 채울 때 쓴다. 한 부를 채우는 입력(틀)을 만들고, 바뀌는 자리에 `${열이름}`을 넣는다. 틀의 모양으로 도구를 고른다(`--tool`로 정할 수도 있다).

| 틀 모양 | 부르는 도구 | 예 |
|---|---|---|
| `replace`·`cells`·`rows`·`checkboxes` 키가 있는 객체 | `fill_cells_hwpx.py fill` | `{"cells": {"S0.T0.R0.C1": "${성명}"}, "replace": {"○○○": "${성명}"}}` |
| 그 밖의 객체 | `fill_fields_hwpx.py fill` | `{"성명": "${성명}", "소속": "${학교} ${학년}학년"}` |
| 목록 | `fill_hwpx.py` | `[["○○기관", "${기관}"], {"find": "○○○", "replace": "${성명}", "occurrence": 0}]` |

```
python3 scripts/batch_fill.py 양식.hwpx 명단.xlsx out/ --map 틀.json --name "${번호}_${성명}" --qa
python3 scripts/batch_fill.py 양식.hwpx 명단.csv out/ --map 틀.json --merge 인쇄본.hwpx
```

- 명단: `.xlsx`(첫 시트, 다른 시트는 `--sheet 시트이름`), `.csv`(첫 줄이 열 이름. UTF-8이나 엑셀이 저장한 CP949), `.tsv`, `.jsonl`, `.json`(객체 목록). `.xls`는 엑셀에서 `.xlsx`로 저장한 뒤 쓴다.
- 엑셀 칸: 날짜 서식 칸은 `2026. 12. 9.` 꼴로, 정수는 소수점 없이(`95.0`이 아니라 `95`), 수식 칸은 엑셀이 마지막으로 저장한 값으로 읽는다. 앞자리 0이 있는 번호(전화번호 등)는 엑셀에서 글자 칸으로 두어야 0이 남는다. 내용이 하나도 없는 줄은 건너뛴다.
- 만들기 전에 모든 줄을 검사한다. 틀이나 `--name`이 명단에 없는 열을 쓰거나 출력 파일이 이미 있으면 아무것도 만들지 않고 exit 2다. 결과의 `problems`에 몇 번째 줄인지, `columns`에 명단의 열이 나온다. 덮어쓰려면 `--force`.
- 줄마다 도구를 따로 부른다. 한 줄이 실패해도(예: 덮어쓰기 가드) 나머지는 만들고, `failed`에 줄 번호를 모은다. 한 부라도 실패하면 exit 1.
- `--qa`: 만든 문서마다 `qa_hwpx.py --origin 양식.hwpx`를 돌려 `qa_ok`·`qa_errors`·`placeholders`(남은 빈자리 수, `qa_hwpx.py`의 `holes_total`)를 붙인다.
- `--mask-values`: 채우기 도구에 넘기고, 결과에는 도구 출력 대신 글자 수만 적는다. 파일 이름에 이름을 넣으면 결과에 그대로 남으니 개인정보 명단이면 `--name`에 번호 열만 쓴다.
- `--jobs N`: 줄 N개를 동시에 처리한다(기본 CPU 수, 최대 8). 결과와 파일 번호는 명단 차례 그대로다.
- `--merge 인쇄본.hwpx`: 만든 문서를 명단 차례로 이어 붙인 한 파일도 만든다. 부마다 새 구역이라 새 쪽에서 시작하고 쪽 번호는 부마다 1부터다. 한 부라도 실패하면 합치지 않는다(`merge.ok: false`). 합본 파일이 이미 있으면 `--force` 없이는 아무것도 만들지 않는다.
- 글 그대로 `$`를 쓰려면 `$$`로 적는다.

### 같은 양식 문서 합치기: scripts/hwpx_merge.py

```
python3 scripts/hwpx_merge.py 합본.hwpx 첫째.hwpx 둘째.hwpx [...] [--force]
```

`batch_fill.py --merge`가 부르는 도구다. 같은 양식에서 나온 문서만 합친다. 글꼴·스타일·번호 매기기 같은 서식 정의가 첫 문서와 다르면 합치지 않고 exit 2다(서로 다른 문서를 엮는 도구가 아니다). 채우기 도구가 바꾼 글자 모양·문단 모양·테두리는 합본에 더하고 번호를 다시 매기며(`added_styles`), 표·그림 id와 누름틀 id는 겹치지 않게 다시 매긴다. 그림 파일은 같은 것은 하나만 넣는다. 미리보기와 문서 정보는 첫 문서 것을 쓴다.

## 도장·서명 그림 놓기: scripts/seal_hwpx.py

```bash
python3 scripts/seal_hwpx.py 양식.hwpx 날인본.hwpx 도장.png [--anchor "(인)"] [--occurrence 0]
                             [--size-mm 15] [--mode auto|overlap|right] [--dx-mm 0] [--dy-mm 0]
```

- "(인)"·"서명 또는 인" 같은 문구를 찾아 그 문단에 글 앞에 떠 있는 그림으로 놓는다(글자처럼 취급 안 함, 글과 함께 움직이지 않음, 겹침 허용). 표 칸이나 쪽이 그림 크기만큼 늘어나지 않는다. 한컴 PUA로 저장된 네모 "(인)" 기호도 찾는다.
- 가로 자리는 글자 폭(한글 1em, 영문·숫자·빈칸 0.5em)으로 어림하고 가운데·오른쪽 정렬, 표 칸의 왼쪽 열 너비, 여러 줄 문단을 반영한다. `overlap`은 문구 위에 겹치고 `right`는 오른쪽 옆에 둔다(`auto`는 자리가 있으면 `right`).
- 표 칸 안 문구는 한컴 기준(가로 위치를 단 왼쪽에서 잼)으로 자리를 잡는다. rhwp 렌더는 칸 왼쪽에서 재므로 `--render` 그림에서는 도장이 오른쪽으로 밀려 보이거나 잘릴 수 있다. 칸 안 도장은 한컴에서 한 번 열어 확인한다.
- `--anchor`는 빈 글자일 수 없고 `--occurrence`는 0 이상이다. 값 없이 끝난 옵션(`--size-mm`만 주는 등)은 안내 메시지와 함께 멈춘다.
- 결과 JSON의 `warnings`(탭, 여러 줄, 표 안 표 등)를 보고 `--dx-mm`/`--dy-mm`로 보정한다. 크기 기본은 글자 크기의 1.6배(7~18mm), 그림 비율은 유지한다.
- 그림은 `BinData/imageN.확장자`로 넣고 `content.hpf`에 올린다. PNG·JPEG·GIF·BMP만, 파일 내용으로 형식을 확인한다. JPEG 픽셀 크기는 표준이 허용하는 채움 바이트(`FF FF …`)가 있어도 읽는다. 투명 배경 PNG를 권한다.
- 그림을 더하면 구조가 바뀌므로, 양식을 채운 결과를 `qa_hwpx.py --origin`으로 먼저 확인한 다음 도장을 놓고 `qa_hwpx.py 날인본.hwpx --render out/`로 본다.
- 도장·서명 그림은 사용자가 준 것만 쓴다.
- 배치 규칙은 kordoc(MIT) `src/form/seal.ts`와, 그것이 이식한 claw-hwp(MIT, DoHyun468)의 한컴 검증 속성 조합을 옮겼다.

## 그림 바꾸기: scripts/image_hwpx.py

```bash
python3 scripts/image_hwpx.py list 문서.hwpx                       # id·파일·형식·픽셀·문서 안 크기·설명
python3 scripts/image_hwpx.py replace 문서.hwpx 새문서.hwpx map.json  # {"image1": "우리기관_로고.png"}
```

- 그림 틀(문서 안 크기·자리·글 감싸기)은 그대로 두고 그림만 바꾼다. 형식이 바뀌면 `BinData` 파일 확장자와 `content.hpf`의 href·media-type을 함께 고친다.
- 그 그림을 쓰는 개체마다 원본 그림 크기(`imgDim`)와 자르기(`imgClip`)를 새 그림 전체로 맞추고(채움 바이트가 든 JPEG도 크기를 읽는다), 한컴이 쓰는 그림 설명("원본 그림의 이름…")도 새 파일 이름으로 바꾼다. `check_hwpx.py`의 원본 대조는 `imgDim`·`imgClip` 차이를 서식 변경으로 치지 않는다.
- 틀과 새 그림의 가로세로 비율이 2% 넘게 다르면 `warnings`로 알린다. 비율이 같은 그림을 쓰거나 한글에서 그림 비율을 다시 맞춘다.
- 보도자료 견본(`templates/press-release.hwpx`)의 회색 그림 자리(image1 로고, image2 슬로건, image3·image4 바닥 표시)는 이것으로 사용자 기관 것으로 바꾸거나, 쓸 것이 없으면 한글에서 지운다.
- 동작은 kordoc(MIT) `src/roundtrip/image-swap-hwpx.ts`를 옮겼다.
