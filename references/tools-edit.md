# 도구 상세: 받은 문서 고치기

[도구 상세 목차](tools.md) · 가져온 코드의 출처는 `THIRD_PARTY_NOTICES.md`.

## 있는 문서에 문단 더하기·지우기: scripts/para_hwpx.py

```bash
python3 scripts/para_hwpx.py 문서.hwpx --list                  # 본문 문단 주소(S0.P5)·기호·글
python3 scripts/para_hwpx.py 문서.hwpx 결과.hwpx ops.json
```

ops.json은 위에서부터 차례로 하고, 주소는 모두 원본 기준이다.

```json
[{"after": {"find": "1차: 3월"}, "text": ["○ 2차: 5월", "- 결과 보고: 6월"]},
 {"before": "S0.P3", "text": "□ 추진 배경"},
 {"delete": "S0.P20"}]
```

- 다 채운 문서에서 "○ 하나 더", "이 줄 빼 줘"를 부탁받을 때 쓴다. 새 문서를 견본 모양으로 처음부터 쓸 때는 `like_hwpx.py`를 쓴다.
- 새 문단은 같은 기호 부류의 본문 문단 가운데 가장 가까운 것을 복제해 글만 바꾼다. 기호 부류는 `□`, `○`(`ㅇ`·`◦`·`❍`), `-`, `ㆍ`, `※`, `1.`, `가.`, `1)`, `①`, `붙임` 등이다.
  - 문단 모양·글자 모양·run이 그대로라 옆 줄과 같은 들여쓰기·글꼴·굵기로 나온다.
  - 같은 부류가 없으면 기준 문단을 본뜬다. 결과의 `style_from`에 본뜬 문단이 나온다.
- 지우기: 표·그림·글상자·구역 정의·컨트롤이 든 문단이나 쪽 나눔 문단은 통째로 지우지 않고 그 문단 자신의 글만 비운다(`cleared`). 표 칸·글상자 안의 글은 그대로 두고, 표를 품은 문단의 줄 배치 캐시도 지우지 않는다.
- 표 칸 안 문단은 다루지 않는다. 표 행은 `fill_cells_hwpx.py`의 `rows`로 더한다.
- `find`가 여러 문단에 맞거나 주소가 없으면 아무것도 저장하지 않고 exit 2.
- kordoc(MIT) `src/roundtrip/structure-edit.ts`의 문단 추가·삭제 규칙을 옮겼다.

## 견본 문서를 글로 뽑아 고쳐 넣기: scripts/patch_hwpx.py

```bash
python3 scripts/patch_hwpx.py export 문서.hwpx 편집.md          # 주소 표지를 단 편집용 글
python3 scripts/patch_hwpx.py apply 문서.hwpx 편집.md 결과.hwpx --dry-run   # 바꿀 것만 보기
python3 scripts/patch_hwpx.py apply 문서.hwpx 편집.md 결과.hwpx
```

- 견본 문서 전체를 고쳐 쓸 때 쓴다(문구 몇 개만 바꾸면 `fill_hwpx.py`, 줄 몇 개만 더하면 `para_hwpx.py`).
- `export`는 문단마다 `<!-- @S0.P3 -->`, 표 칸마다 `<!-- @S0.T0.R1.C2 칸 -->` 표지를 달고 그 아래에 글을 적는다(Markdown 이스케이프 없는 맨 글). 주소는 `fill_cells_hwpx.py inspect`·`para_hwpx.py --list`와 같다.
- 편집 규칙:
  - 표지 바로 아래 줄(빈 줄 전까지)이 그 문단의 글이다. 줄을 바꿔 적으면 문단 안 줄 나눔이다.
  - 문단 표지 아래에 빈 줄을 두고 적은 줄은 그 문단 뒤에 더할 새 문단이다(한 줄 = 한 문단). `○ 새 항목`처럼 기호를 쓰면 같은 기호 문단의 서식을 본뜬다.
  - 문단을 지우려면 표지 줄과 글을 함께 지운다.
  - 칸 표지 아래 글 전체가 그 칸의 글이다. 칸은 지우지 못한다(글만 비운다).
  - `고정` 표지(표·그림·글상자를 품은 문단, 빈 줄 나눔이 있는 문단)의 글은 고치지 않는다. 표 뒤에 문단을 넣으려면 그 표지 아래에 빈 줄을 두고 적는다.
- 글 수정은 글자 단위로 견주어(difflib) 바뀐 조각만 바꾼다. 그대로인 글자는 원래 run(굵기·글꼴)을 지키고, 굵은 run 안에 넣은 글은 굵게 남는다. 탭·줄 나눔이 걸린 조각을 고치면 문단 글을 통째로 바꾸고(첫 run 서식) 결과 JSON의 `whole_text`에 알린다. 줄 끝 빈칸·끝 빈 줄만 다른 것은 바뀐 것으로 보지 않는다.
- 문단 더하기·지우기는 `para_hwpx.py` ops로 바꿔 이어서 실행한다(결과 JSON의 `ops`·`para`). 표를 품은 문단 뒤에 더한 문단은 다음 글 문단 앞에 넣어 본뜰 서식을 찾는다.
- 문제가 하나라도 있으면 아무것도 저장하지 않고 exit 2: 없는 주소, 지운 칸, 고친 고정 문단, 차례가 바뀌거나 두 번 나온 표지, export 뒤에 바뀐 원본(편집 글 머리의 sha256으로 확인).
- 결과 확인은 `qa_hwpx.py 결과.hwpx`. 문단을 더하거나 지웠으면 구조가 바뀌므로 `--origin` 없이 본다. 글만 고쳤으면 `--origin 문서.hwpx`.

## 점검 지적을 한글 메모로: scripts/memo_hwpx.py

```bash
python3 scripts/memo_hwpx.py 문서.hwpx 검토본.hwpx --lint [--writing] [--author 검토자]
python3 scripts/memo_hwpx.py 문서.hwpx 검토본.hwpx memos.json   # [{"anchor": "문구", "text": "메모", "occurrence": 0}]
```

- 본문 글·서식은 그대로 두고 문구 앞뒤에 한글 메모 필드를 끼운다. 받는 사람은 한글의 메모 창에서 지적과 제안을 본다. "이 문서 점검해 줘"에 JSON 목록 대신 검토본으로 답할 때 쓴다.
- `--lint`는 `gonmun_lint.py`(공문 표기) 지적을, `--writing`을 더하면 `slop_lint.py`(AI 문체) 지적도 그 문구에 단다. 찾지 못한 지적은 `skipped`로 알린다. 직접 준 memos.json에서 문구를 찾지 못하면 저장하지 않고 exit 2.
- 메모 모양이 없는 문서에는 한글 기본 메모 모양을 넣는다. 메모를 단 문단은 줄 배치 캐시를 지운다. 메모가 구조를 바꾸므로 `qa_hwpx.py --origin` 대신 `qa_hwpx.py 검토본.hwpx`로 확인한다. 메모 글은 검수기·미리보기 글에 섞이지 않는다.
- 같은 문구가 문서에 여러 번 있는데 `occurrence`를 주지 않으면, 자리마다 앞뒤 글을 보여 주고 저장하지 않는다(exit 2). `seal_hwpx.py`도 같다(`--occurrence N`). 신청인·보증인처럼 "(인)"이 여럿인 양식에서 엉뚱한 자리에 찍지 않게 한다.
- 메모 XML 꼴은 kordoc(MIT) `src/form/memo.ts`(한글 저장본과 같은 꼴)를 옮겼다.

## 개인정보 가리기: scripts/redact_hwpx.py

```bash
python3 scripts/redact_hwpx.py 문서.hwpx --dry-run [--names]       # 가릴 곳만 보기
python3 scripts/redact_hwpx.py 문서.hwpx 가린본.hwpx [--names] [--rules rrn,phone,email,card,account,passport,driver,brn,crn,name,address] [--mask ●] [--strip-exif]
python3 scripts/redact_hwpx.py 문서.hwpx 사본.hwpx --exif-only       # 사진 정보만 지우기(글은 그대로)
```

- `--strip-exif`: 문서 안 JPEG·PNG 사진의 사진 정보(찍은 곳 GPS·기기·날짜 EXIF, XMP, IPTC)도 지운다. 그림은 다시 압축하지 않고(화질 그대로) 정보 덩이만 떼며, JPEG 방향 값은 남겨 보이는 모양이 같다. 저장 뒤 다시 읽어 남았으면 결과 파일을 지우고 exit 2. 휴대전화 사진을 한글에서 바로 넣은 문서는 밖으로 보내기 전에 쓴다(`qa_hwpx.py`·`check_privacy.py`가 GPS 정보를 알려 준다).

- 서식을 그대로 두고 번호의 숫자·글자만 같은 수의 `●`로 바꾼다. 주민·외국인등록번호는 뒤 7자리, 전화는 가운데 자리, 전자우편은 첫 글자 뒤 로컬 부분, 카드는 가운데 8자리, 계좌는 끝 묶음 앞, 사업자번호는 뒤 5자리.
- 본문·표·글상자·머리말·꼬리말·각주·메모, 문단 밖 글(문서 정보), 모든 속성값(누름틀 안내문, 하이퍼링크)을 본다. run이 갈라 놓은 번호도 문단 글을 이어서 찾는다.
- 표 칸은 병합을 센 실제 열의 머리를 문맥으로 본다. 맨 위 제목 행, 두 줄 머리, 세로로 병합한 부서 칸이 있어도 `성명`·`주민등록번호`·`계좌번호` 열 아래 값을 가린다. 열 머리가 계좌면 붙여 쓴 번호도 계좌로 본다.
- 칸 글을 이어서도 찾는다.
  - 좁은 칸에서 줄이 바뀐 번호: `900101-⏎1234568`, `010-2345-⏎6789`, `gildong@⏎example.kr`(문단 사이와 강제 줄 나눔 모두).
  - 칸을 나눠 적은 번호: `주민등록번호 | 900101 | 1234568`, 열 머리가 `주민등록번호(앞) | 주민등록번호(뒤)`인 표.
  - 별지 서식처럼 한 칸에 한 글자씩 적은 번호(한 글자 칸이 다섯 넘게 이어질 때).
  - 은행별 건수처럼 번호 이름표가 없는 통계 행은 그대로 둔다.
- 이름표가 있으면 표기가 달라도 잡는다: 하이픈 앞뒤를 띄운 번호(`010 - 2345 - 6789`, 계좌·카드·사업자·면허), 구분자가 하나뿐인 전화(`010-34567891`, `전화 02-4501299`), 이름표에 붙은 전화(`TEL02-450-1234`), `(+82)`, 엑셀에서 앞 0 이 빠진 번호(`연락처 1023456789`), 외국 여권(`여권번호 E12345678`), 지역번호 없는 전화(`☎2345-6789`, `총무과장(2345-1450)`). `콜센터 예산 1120000000`, `관리번호 2019-141-0002`, `민원여권과` 같은 부서 이름은 가리지 않는다.
- 이름표가 없어도 잡는다: 끝 번호 범위(`02-2345-7521-3`, 꼬리 `-3`은 남는다), `82-2-3456-1060`, 0을 O로 친 `O2-6345-3473`, 한글 도메인 전자우편, 붙여 쓴 16자리 카드번호(발급 머리와 검증 숫자가 맞을 때). `송장번호` 같은 이름표 뒤나 누리집 주소 안의 16자리는 두고, 표 칸 하나가 16자리뿐이면 카드 이름표가 있을 때만 가린다.
- 변경 추적으로 지운 글도 파일에 남아 있으므로 함께 가린다. 번호 가운데를 고친 자리(지운 글이 낀 번호)는 지운 글을 뺀 글로도 본다.
- 미리보기 그림(`Preview/PrvImage.*`)은 형식(PNG·JPEG·GIF·BMP)과 상관없이 같은 크기의 흰 그림으로 바꾼다. 형식을 모르는 미리보기 그림이 있으면 저장하지 않고 exit 2(결과의 `unchecked`).
- 본문을 고쳤으면 미리보기 글은 새로 만든다. 본문은 그대로인데 옛 미리보기 글(`Preview/PrvText.txt`)에만 번호가 남은 문서는 미리보기 글을 직접 가린다(결과 `found`의 `entry`가 `Preview/PrvText.txt`).
- `crn`(법인등록번호)은 등기로 공개되는 번호라 기본에서 빠져 있다. `--rules`에 넣으면 `법인(등록)번호` 이름표 옆에서 검증 숫자가 맞는 번호의 뒤 7자리를 가린다(`--rules rrn,phone,…,crn`처럼 다른 규칙과 함께 적는다).
- `--names`(또는 `--rules`에 `name`·`address`)를 주면 사람 이름과 주소도 가린다. 기본은 꺼져 있다. 모양만으로는 사람 이름과 낱말이 갈리지 않아서, 문맥이 있을 때만 잡는다.
  - 이름: 아래 문맥이 있을 때만 잡고 성은 남긴다(`홍●●`, 겹성 `남궁●●`).
    - 이름표: `성명:`, `이름:`
    - 서명란: `홍길동 (인)`, `홍 길 동 ㊞`, `서명: 홍길동`, 동의자·위임인·수임인·서약자·확인자 뒤 이름
    - 표 문맥: 머리칸이 `성명`·`담당자`·`예금주`인 열, `성명 | 홍길동`처럼 옆 칸 이름표, 결재란 `주무관 | 김서준`
    - 당사자 역할어: 신청인·보호자·피해자·예금주 …
    - 직함: `과장 홍길동`, `홍길동 과장`
    - 호칭: `씨`, `님`
    - 연락처·나이 괄호: `유다온(010-…)`, `박도현(만 52세)`
    - 이름 나열과 회의록 화자 표지: `○위원장 한도윤`
  - 걸러 내는 것: `교장 공모제`, `안전성 검사`, `김해김씨`처럼 이름이 아닌 것은 낱말 사전과 꼴 규칙으로 걸러 낸다. 문맥 없는 맨 이름(`이수아는 …`)은 못 잡는다.
  - 주소: 시·도·시·군·구 사전으로 시작해 도로명+건물번호, 동·리+번지, `N동 N호`로 끝날 때만 잡는다.
    - 시·도·시·군·구는 남기고 그 뒤를 가린다: `서울특별시 강남구 ●●●● ●●●, ●●`.
    - `주소:`·`소재지` 이름표 뒤, `주소` 열 아래 칸, `도봉로 1234(쌍문동)`처럼 참고 항목 괄호가 있으면 행정구역 없이도 잡는다.
    - 동·호까지 가린다: `자양로 117, 101-1004`, `자양로 117 (자양동, 광진아파트) 101동 1004호`. `광진구 새로 3 개 사업`처럼 세는 글은 주소가 아니다.
    - `창녕군 길곡면 전역`처럼 행정구역만 있는 글과 `자양로 000` 같은 자리 표시 번호는 주소가 아니다.
  - 먼저 `--dry-run --names`로 잡힌 것과 빠진 것을 확인한다. 빠진 이름은 사람이 따로 알린다.
- 저장한 뒤 다시 읽어 검사하고, 남은 것이 있으면 결과를 지우고 exit 2. 저장할 때 무결성 검사(아래)도 한다.
- 그림 속 글자는 가리지 않는다(결과의 `images` 수를 보고 사람이 본다).
- `hwpx_check.py`의 `privacy` 점검은 찾기만 하고, 이 도구는 가린 사본을 만든다.
- 규칙은 kordoc(MIT) `src/redact-rules.ts`·`src/redact-name-address.ts`, 표 문맥은 `src/redact-table.ts`·`src/redact-cells.ts`, 동작은 `src/redact-hwpx.ts`를 간추려 옮겼다(`scripts/pii_rules.py`, `scripts/pii_names.py`, `scripts/pii_table.py`, v4.26.30 기준). 이 저장소 0.20.0 이하로 가린 파일은 다시 가리기를 권한다.

## 긴 표를 흐름 표로: scripts/table_flow_hwpx.py

```bash
python3 scripts/table_flow_hwpx.py 문서.hwpx --list                          # 표 주소·높이(mm)·본문 대비·글자처럼 취급 여부
python3 scripts/table_flow_hwpx.py 문서.hwpx 결과.hwpx --tables S0.T6,S0.T72  # 고른 표만
python3 scripts/table_flow_hwpx.py 문서.hwpx 결과.hwpx --long [--min-ratio 0.5] [--dry-run] [--header-rows 1]   # 결과는 -o 결과.hwpx 로 주어도 된다
```

- 받은 문서의 표가 글자처럼 취급(`treatAsChar="1"`)이면 쪽 경계에서 나뉘지 않는다. 남은 자리에 안 들어가면 표가 다음 쪽으로 통째로 넘어가 앞 쪽이 비고(`page_review`의 `table_pushed_whole`), 한 쪽보다 긴 표는 아래 행이 본문 밖으로 잘린다(`table_overflow`, `layout_lint.py`의 `inline_table_too_tall`). `typeset.py`는 새로 만든 문서 전용이라 받은 문서는 이 도구로 고른 표만 바꾼다.
- `--long`은 표 높이(`hp:sz`)가 본문 높이(용지 높이 − 위·아래·머리말·꼬리말 여백)의 50% 이상인 표를 모두 고른다. 다른 표의 칸 안에 든 표는 빼고, `--tables`로 주면 저장하지 않고 exit 2(칸 안의 표는 쪽에서 나뉘지 않는다). 없는 주소도 exit 2.
- 바꾸는 값은 `make_hwpx_blocks.py`의 흐름 표와 같다.
  - `hp:pos`: `treatAsChar="0"`, `flowWithText="1"`, `horzRelTo="COLUMN"`, `vertRelTo="PARA"`, `allowOverlap="0"`(글자처럼 취급이던 표는 쓰이지 않던 `vertAlign`·`vertOffset`·`horzOffset`도 `TOP`·0으로)
  - `hp:tbl`: `textWrap="TOP_AND_BOTTOM"`, `textFlow="BOTH_SIDES"`, `repeatHeader="1"`, `pageBreak="NONE"`이면 `"CELL"`
  - `hp:outMargin` 위·아래: 283(1mm)보다 작으면 283, 더 크면 앞뒤 간격으로 준 값이라 그대로
  - 표를 품은 문단 자신의 줄 배치 캐시: 표 높이가 한 줄 높이로 들어 있어 지운다(한글이 다시 계산). 칸 안 문단의 캐시는 그대로
- 표 글자·칸 너비·칸 높이·테두리·글자 모양은 바꾸지 않는다.
- 머리 행 반복은 칸의 `header="1"`로 표시한 행만 되풀이한다. 표시가 없는 표는 결과의 `header_rows`가 0이고 `hint`가 붙는다. `--header-rows N`을 주면 그런 표의 위 N행에만 표시를 단다.
- 표 속성이 바뀌므로 `qa_hwpx.py --origin`은 구조가 달라졌다고 알린다. `qa_hwpx.py 결과.hwpx --render out/`으로 확인한다: `page_review.findings`에 `table_overflow`가 없고, 나뉜 쪽마다 머리 행이 다시 나와야 한다. 흐름 표는 쪽에서 나뉘므로 쪽 수가 달라진다.

## 글꼴 바꾸기: scripts/replace_font.py

```bash
python3 scripts/replace_font.py 문서.hwpx --list                                   # 쓰인 글꼴과 글 조각 수
python3 scripts/replace_font.py 문서.hwpx 결과.hwpx --hangul-only [--serif 함초롬바탕] [--sans 함초롬돋움]
python3 scripts/replace_font.py 문서.hwpx 결과.hwpx --map "휴먼명조=함초롬바탕" [--map "옛=새" …]
```

- `layout_lint.py`의 `hangul_only_font` 힌트(한컴 한글에만 딸린 글꼴)를 고치는 짝이다. `--hangul-only`는 같은 기준으로 글꼴을 골라, 이름에 명조·바탕·신명·세명이 들면 `--serif`, 아니면 `--sans`로 바꾼다.
- header.xml의 글꼴 목록만 고친다. 같은 언어 목록에 새 이름이 이미 있으면 글자 모양의 글꼴 번호만 그쪽으로 옮기고, 없으면 그 자리 글꼴의 이름을 바꾼다(옛 글꼴의 대체 글꼴·유형 정보·넣은 글꼴 표시는 지운다). 본문·표·서식 번호는 그대로다.
- `--map`의 옛 이름이 문서에 없으면 저장하지 않고 exit 2. 결과는 header.xml이 원본과 달라 `qa_hwpx.py --origin` 대신 `qa_hwpx.py 결과.hwpx`로 확인한다.

## 저장할 때 무결성 검사: scripts/integrity.py

고쳐서 새 파일로 저장하는 도구들은 저장 직후 결과를 원본과 바이트·구조로 견준다. 이런 도구들이다.
- 채우기: `fill_hwpx.py`, `fill_cells_hwpx.py`, `fill_fields_hwpx.py`
- 편집: `redact_hwpx.py`, `memo_hwpx.py`, `seal_hwpx.py`, `image_hwpx.py`, `para_hwpx.py`, `patch_hwpx.py`, `replace_font.py`, `table_flow_hwpx.py`, `gonmun_lint.py --fix`

견주는 것은 다섯 가지다.
- 원본 파일 목록과 순서가 그대로인가(도구가 일부러 더하거나 뺀 것만 다르다). 이름이 `/`로 끝나는 폴더 항목(`Contents/`·`META-INF/`·`Preview/`)은 파일이 아니라 견주지 않는다. `qa_hwpx.py --origin`(`check_hwpx.py`에 원본을 함께 줄 때)의 "원본에 있던 파일이 없어졌습니다"도 같다
- 손대지 않은 파일이 바이트까지 같은가(미리보기는 새로 만드니 뺀다)
- 바꾼 XML이 엄격하게 읽히는가
- 글만 고치는 도구(`fill_hwpx.py`, `redact_hwpx.py`)는 구역의 태그 순서가 원본과 같은가
- 본문 구역의 표·그림·도형·수식·OLE·차트·누름틀·메모·하이퍼링크·책갈피·각주·미주·머리말·꼬리말 수가 줄지 않았는가(편집 도중 개체를 통째로 잃지 않게. 일부러 지우는 도구는 `may_drop`으로 종류를 밝힌다)

- 어긋나면 결과를 지우고 exit 2 한다. 도구 버그이니 메시지를 그대로 알린다.
- 따로 확인할 때는 `python3 scripts/integrity.py 원본.hwpx 결과.hwpx`를 쓴다. 이때는 바뀐·더해진·없어진 파일 목록도 보여 준다.
- `check_hwpx.py 결과.hwpx 원본.hwpx`(`qa_hwpx.py --origin`)도 원본에 있던 파일이 없어지면 오류로, 본문·서식 밖에서 달라진 파일은 목록으로 알린다.
- kordoc(MIT) `src/roundtrip/integrity.ts`를 옮겼다.
