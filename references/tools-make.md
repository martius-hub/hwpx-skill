# 도구 상세: 새 문서 만들기

[도구 상세 목차](tools.md) · 가져온 코드의 출처는 `THIRD_PARTY_NOTICES.md`.

## 블록 명세 키: scripts/make_hwpx_blocks.py

전체 형식과 주석 달린 예는 `python3 scripts/make_hwpx_blocks.py --help`. 모르는 키(오타)는 비슷한 키를 알려 주고 exit 2로 끝난다(`_`·`$`로 시작하는 키는 메모).

| 무엇 | 쓰는 법 |
|---|---|
| 문단 | 문자열은 본문 한 문단. 제목 `{"text":..., "align":"center", "size":18, "bold":true, "font":1}`, 항목 깊이 `"level"`, 빈 줄 `{"blank": 1}`, 쪽 나눔 `{"page_break": true}`. 제목·짧은 굵은 줄과, 표·그림 바로 앞의 소개 줄("아래 표는 …", "다음과 같음", `(단위: 천원)`, `<표 1> …`, `…:`)은 다음 문단과 같은 쪽에 놓인다(`"keep_with_next": false`로 끈다) |
| 표 | `{"table": {"widths": [...], "header_row": true, "rows": [[...]]}}`. 칸 합치기 `colspan`·`rowspan`, 표 너비·자리·행 높이 `width_mm`·`position`·`heights_mm`, 칸 글자색·바탕색·세로 정렬 `color`·`fill`·`valign`, 별표 서식 선 `"lines": "form"`([표 선택 키](forms.md#표-선택-키)). 긴 표는 쪽마다 나뉘고 머리 행이 되풀이된다 |
| 쪽 번호 | `"page_number": true`(아래 가운데 `1`), 자리는 `"bottom_right"`·`"top_right"` 등, 보고서 꼴 `- 1 -`은 `"page_number_style": "dash"` |
| 머리말·꼬리말 | `"header": "기관 · 문서 제목"`, `"footer": "대외비"`(또는 `{"text":..., "align":"left", "size":9}`). 쪽 번호가 아래 가운데면 꼬리말은 왼쪽에 놓인다 |
| 표지 | `"hide_first": true`면 첫 쪽에 머리말·꼬리말·쪽 번호를 숨긴다. 일부만이면 `["page_number"]`(`"header"`·`"footer"`·`"page_number"`). 문서 맨 위에 주면 첫 구역에만, `section` 블록에 주면 그 구역의 첫 쪽에 적용된다. rhwp 미리보기는 숨긴 쪽 번호를 그대로 그리므로 한컴에서 확인한다 |
| 다단 | `"columns": 2` 또는 `{"count": 2, "gap_mm": 8, "line": true}`(1~6단, 단 간격 기본 8mm, `line`은 단 사이 구분선). 표·그림 너비는 한 단 폭에 맞춘다. 소식지처럼 일부만 다단이면 `section` 블록에 준다 |
| 용지·여백 | `"landscape": true`(A4 가로), `"margins_mm": {"top": 20, "bottom": 15, "left": 20, "right": 20, "header": 10, "footer": 10}` |
| 구역 | `{"section": {"landscape": true, "header": "붙임 1"}}`부터 새 쪽·새 구역이다. 본문은 세로, 붙임 대형 표만 가로처럼 쓴다. 이 구역에만 용지 방향·`margins_mm`·`header`·`footer`·`page_number`·`hide_first`·`columns`를 따로 주고(`false`면 끔), 안 준 것은 문서 설정을 따른다 |
| 쪽 번호 다시 매기기 | `section` 블록에 `"start_page": 1`(표지·목차 뒤 본문부터 1쪽). 표지 구역은 `"page_number": false` |
| 보도자료·안건 부품 | `{"part": "title_band", "label": "붙임 1", "text": "…"}`처럼 쓰면 보통 문단·표로 펼친다(머리 상자, 담당 부서 표, 표지, 목차, 장 띠, 요지 상자, 결합 표, 절차 흐름, 대비표). [부품 표](forms.md#보도자료안건대비표) |
| 그림 | `{"image": {"path": "logo.png", "width_mm": 40, "alt": "기관 로고", "caption": "그림 1. …"}}`(PNG·JPG·GIF·BMP, 경로는 명세 파일 기준, 높이는 그림 비율대로, 본문 폭을 넘으면 줄인다). Markdown에서는 그림만 있는 줄 `![설명](그림.png)` |
| 흐름도·담당 띠·어골도 | `{"mermaid": {"source": ["flowchart TD", "  A[접수] --> B{검토}"], "caption": "그림 2. …", "lanes": false, "width_mm": 150, "size": 9, "alt": "…"}}`. 고칠 수 있는 한글 도형 묶음(흐름도는 Node.js 20+, 어골도는 `ishikawa` 원문). Markdown에서는 ` ```mermaid ` 펜스(` ```mermaid lanes `는 담당 띠, 바로 뒤 `그림 n. …` 줄은 캡션). [Mermaid 흐름도](diagrams.md#mermaid-흐름도) |
| 문서 정보 | 문서요지 `"summary"`, 키워드 `"keywords"`(한글 키 `"요지"`·`"키워드"`, 또는 `--summary`, `--keywords 가,나`), 제목 `"title"` |
| 글꼴·크기 | `"font"`(본문), `"title_font"`(`"font": 1`로 고르는 글꼴), `"size"`(pt), `"line_spacing"`(%) |

## Markdown 원고: scripts/make_hwpx_blocks.py 원고.md

```bash
python3 scripts/make_hwpx_blocks.py 원고.md 결과.hwpx [--title 제목] [--summary 요지] [--keywords 가,나]
python3 scripts/make_hwpx_blocks.py 원고.md --print-spec      # 바꾼 블록 명세(JSON)만 보기
```

- `#` 제목(가운데 16pt 굵게, 문서 정보 제목), `##`·`###` 굵은 문단, `1.` `가.` `1)` `가)` `(1)` `(가)` `①`로 항목 깊이, `- 항목`(공백 2칸마다 한 단계), `**굵게**`, `<u>밑줄</u>`(굵게와 겹쳐도 됨. 표 칸은 칸 전체일 때만), 파이프 표(칸 안 `\|`·`<br>`, 합친 칸은 HTML `<table>`), 그림만 있는 줄 `![설명](그림.png)`, `<!-- pagebreak -->`로 쪽 나눔.
- 글자로 찍히지 않게 푸는 문법: `[글](주소)`·`[글][이름]`은 글만 넣고 뺀 웹 주소를 만들 때 알려 준다(출처로 남겨야 하면 원고에 주소를 글로 적는다), `<주소>`는 꺾쇠만 빼고, `- [ ]`·`- [x]`는 `□`·`■`, `> 인용`은 본문 문단, `<!-- 주석 -->`은 넣지 않는다. 여러 줄에 걸친 `**굵게**`와 양끝 `|`가 없는 표도 읽는다. `[추진계획](안)`처럼 괄호 안이 주소가 아니면 글자 그대로 두고, `>>`는 보도자료 소제목 기호라 남긴다.
- `` ``` ``·`~~~` 코드 블록 안 줄은 그대로 본문 문단이 된다. ` ```mermaid ` 펜스(흐름도·어골도)는 고칠 수 있는 한글 도형이 된다.
- 공문 꼴로 저절로 고친다: 정렬 표시(`:`) 없는 표 열은 칸이 모두 숫자(금액·수량·비율)면 오른쪽 정렬, `## 1. 추진 배경` 같은 번호 소제목 바로 아래 `- 항목`은 한 단계 안으로, 따로 쓴 `끝.`은 마지막 문단 뒤에 두 칸 띄워 붙임(앞이 표면 그대로), 날짜·시각 사이 ` ~ `는 붙여 쓴 `∼`.
- 날짜로 시작하는 줄(`2026. 3. 2.(월) …`, `3. 2.(월) …`)은 항목 번호로 보지 않는다(`1. 3. 2.(월) 개학`은 1번 항목). 가린 번호·이름의 별(`010-****-1234`, `홍**, 김**`)은 글자로 남는다.
- 칸 합치기·열 너비가 필요하면 `--print-spec`으로 바꾼 명세를 JSON으로 다듬어 다시 만든다.

## 예시 문서 모양 그대로: scripts/like_hwpx.py

```bash
python3 scripts/like_hwpx.py 예시.hwpx --show                 # 예시의 문단 종류·글꼴 보기
python3 scripts/like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx     # 예시 모양으로 새 문서
```

- "작년 보고서 모양으로", "이 양식처럼" 요청에 쓴다. 글꼴·크기·문단 모양·기호·표 모양·여백은 예시의 것을 쓰고 글만 새로 넣는다. 원본 예시는 바뀌지 않는다.
- 내용.txt는 한 줄이 한 문단이고, 줄머리 기호로 예시의 같은 종류 문단 모양을 고른다: `#` 제목, `>` 오른쪽 줄, `Ⅰ.` `1.` `가.` `1)`, `□` `ㅇ` `-` `·` `※`, `| 표 |`, `붙임`.
- 예시에 없는 종류는 가까운 종류로 대신하고 알려 준다.

## 기관 서식 팩: scripts/pack_hwpx.py

```bash
python3 scripts/pack_hwpx.py build 팩.kpack 문서1.hwpx 문서2.hwpx 문서3.hwpx --name 평생학습과 [--guide 요령.md]
python3 scripts/pack_hwpx.py info 팩.kpack            # 종류별 모양·문서 수·다른 점(JSON)
python3 scripts/pack_hwpx.py info 팩.kpack --guide    # 사람이 읽는 작성 요령
python3 scripts/pack_hwpx.py write 팩.kpack 내용.txt 결과.hwpx
```

"우리 과 문서는 늘 이 모양"처럼 같은 기관 문서가 여러 편 있을 때 쓴다. 한 편만 본뜨면 그 문서만의 버릇(한 번 키운 제목 등)까지 따라 오므로, 문단 종류(like_hwpx.py와 같은 분류)마다 글꼴·크기·굵게·정렬·들여쓰기·줄 간격을 견주어 가장 많은 문서가 쓴 모양을 고른다. 그 모양을 가장 많이 따르는 문서가 견본의 바탕이 된다.

- `.kpack`은 zip이다: `sample.hwpx`(글을 모두 지운 견본, 종류마다 한 문단과 첫 표), `pack.json`(종류별 다수 모양·같은 모양 문서 수, 문서마다 다른 점, 날짜 꼴, 붙임·'끝.' 쓰임, 흔한 차례), `guide.md`(작성 요령, `--guide` 파일 내용을 끝에 덧붙임).
- 입력 파일 이름은 팩에 넣지 않는다(`문서1`, `문서2`…; build 출력에만 대응표가 나온다). 작성자·날짜 문서 정보도 비운다.
- 머리말·꼬리말은 남기되 전화번호·전자우편·주민번호·이름·주소 같은 개인정보는 값 전체를 ○ 로 가린다. `check_hwpx.py`가 결과에서 '채울 곳'으로 알려 준다.
- 바탕 문서에 없는 종류는 견본에 넣지 못한다(다른 문서의 글자 모양 번호를 옮기면 깨진다). `missing`에 적히고, 쓸 때는 가까운 종류 모양으로 대신한다.
- 문서가 한 편이면 멈춘다(`like_hwpx.py`를 쓴다). `.hwp`도 받는다.

## 문서 유형별 생성기와 템플릿

```bash
python3 scripts/gonmun.py --sample --output 기안문.hwpx        # 행안부 표준 기안문(별지 제1호서식)
python3 scripts/yoyak.py --sample -o 요약보고.hwpx              # 요약보고(결재선 포함)
python3 scripts/geomto.py --sample -o 기본계획.hwpx             # 기본계획·검토보고(장 배너형)
python3 scripts/build_problem_answer_sheet.py --input-json 문제.json --output 문제지.hwpx  # 문제지 1장 + 답안지 1장
python3 scripts/build_hwpx.py --template minutes --output 회의록.hwpx  # 템플릿 직접 조립
```

- `--sample` 없이 쓰려면 각 스크립트의 `--help`와 입력 형식을 본다. 샘플의 가상 기관·사업 내용은 사용자 문서에 남기지 않는다.
- 문서요지·키워드는 `gonmun.py` 입력 JSON의 `"요지"`·`"키워드"`, `yoyak.py`·`geomto.py` Markdown 머리글의 `요지:`·`키워드:`, 또는 세 도구 모두 `--summary`·`--keywords`로 넣는다.
- 문제지 생성기는 scenes 가 3개 이상이어야 하고, 빠진 항목을 기본 문장으로 채우므로 입력 항목을 모두 채운다.
- build_hwpx.py의 `--template`에는 본문까지 있는 폴더(gonmun2025, gonmun, minutes, report, proposal)를 쓴다. yoyak·geomto는 `--section`을 함께 줄 때만 받는다.
- `templates/proposal`·`report`는 아래 가운데 `- 1 -` 쪽 번호 컨트롤이 들어 있어 쪽이 늘어도 번호가 맞는다.
- make_hwpx.py/gosu는 일반 문서·도식용이고, 이 생성기들은 공문서 유형에 특화되어 있다.

**템플릿별 주의**

- `gonmun`, `gonmun2025`, `minutes`, `report`: 본문이 `{{제목}}` 같은 자리 표시다. 조립한 뒤 `map_preflight.py dump`로 키를 보고 `fill_hwpx.py`로 `{{…}}`를 모두 바꾼다(모르는 값은 `○○`). `{{…}}`가 하나라도 남으면 `check_hwpx.py`·`qa_hwpx.py`가 실패한다. 날짜 자리(`{{YYYY. MM. DD.}}` 꼴)에는 `2026. 12. 10.` 꼴로 넣는다.
- `gonmun`은 옛 꼴(`수 신 :`, `- 아 래 -`, `시행 : … ( … )`)이다. 새 기안문은 `gonmun2025`나 `gonmun.py`를 쓰고, `gonmun`은 받은 문서가 그 꼴일 때만 쓴다.
- `yoyak`, `geomto`: 서식(header.xml)만 있다. `build_hwpx.py`는 `--section` 없이 조립하면 빈 문서를 만들지 않고 멈춘다. `yoyak.py`, `geomto.py`로 만든다.
- `standard-forms`: 조립용이 아니라 완성된 표준 기안문 서식이다. `build_hwpx.py`는 거절하고, `fill_fields_hwpx.py`로 바로 채운다.
- `proposal`: 장 배너·절 번호 모양의 사업 계획 견본이다. 사업명·기간·예산·계약 방법과 추진 배경·근거가 `{{사업명}}`, `{{추진 배경1}}` 같은 자리 표시다. 항목이 더 필요하면 채운 뒤 `para_hwpx.py`로 줄을 더한다.
- `press-release.hwpx`: 보도자료 견본(머리 상자, 보도시점, 제목 상자, `>>` 소제목, `*` 설명, 담당 부서 표, 참고 사례 표 3행)이다. 글은 모두 `{{본문 문단1}}`, `{{기관1}}` 같은 자리 표시이고, 머리·바닥의 그림 4개는 회색 빈 그림이다. 그림 자리는 `image_hwpx.py replace`로 사용자 기관 로고·슬로건으로 바꾸거나 한글에서 지운다. 같은 종류 자리에는 번호가 붙어 있어 `fill_hwpx.py` 키가 문단 하나씩 맞는다. 쓰지 않는 문단은 `para_hwpx.py`로 지운다.

### 계획서 책자·한 쪽 현황 보고 견본

- `templates/plan-book.hwpx`(17쪽): 표지, 목차, Ⅰ~Ⅴ장(장 번호 띠, 소제목 띠, 단계 상자, 두 해 비교표, 세부 내용 표). 파란 계열.
- `templates/brief-table.hwpx`(1쪽): 제목 띠, `□`·`❍`·`-` 항목, 표 3개.

글은 `{{…}}`가 아니라 `○○ 내용 입력`, `○○` 같은 자리 표시이고 같은 글이 여러 번 나온다. `fill_hwpx.py`에 `○○`를 그대로 넣으면 모든 자리가 한꺼번에 바뀌므로 주소로 채운다.

```bash
python3 scripts/fill_hwpx.py templates/plan-book.hwpx 기관명.json 1차.hwpx    # [{"find": "○○ 기관명", "replace": "…", "expect": 1}]
python3 scripts/patch_hwpx.py export 1차.hwpx 편집.md                       # 표지 줄 아래 글만 고친다
python3 scripts/patch_hwpx.py apply 1차.hwpx 편집.md 결과.hwpx
python3 scripts/qa_hwpx.py 결과.hwpx --origin templates/plan-book.hwpx --render out/
```

- 기관명을 먼저 넣는 까닭: 글상자나 그림을 품은 문단이라 `편집.md`에서는 `고정`이다. 안에 표가 든 칸도 `고정`이니 그 글은 `fill_hwpx.py`의 `occurrence`로 바꾼다.
- `○○`가 남아도 `ok`는 true다. 다 채웠는지는 `holes`로 본다.
- `plan-book`: 목차의 장 제목과 본문 장 제목은 이어져 있지 않아 둘 다 고친다. 로고 두 곳(`image1` 표지 오른쪽 위, `image5` 기관명 옆)은 `image_hwpx.py replace`로 바꾸거나 한글에서 지운다. 쓰지 않는 장·표는 한글에서 지운다(`para_hwpx.py`는 표가 든 문단을 지우지 못한다).
- `brief-table`: 기관명 글상자는 용지 오른쪽 바깥에 있어 보이지도 인쇄되지도 않는다. 글로는 읽히므로 채우거나 한글에서 지운다.
- 두 견본에는 빨간 글자, 노란 형광 같은 강조 서식이 남아 있다. 필요 없으면 한글에서 푼다.

## 그림으로 받은 양식 다시 만들기: scripts/image_form.py

사진·스캔 양식을 재고(`measure`: 선·격자·열 너비·행 높이·여백·글 띠를 mm로), 만든 문서의 렌더와 겹쳐(`overlay`: 빨강 원본만, 파랑 만든 것만, 격자 어긋남 mm) 고친다. Pillow 필요. 절차·확인 목록·고칠 때의 원칙은 [그림 양식 재현](image-form.md).

```bash
python3 scripts/image_form.py measure 양식.png [-o 측정.json] [--page-mm 210] [--json]
python3 scripts/image_form.py overlay 양식.png out/page-1.png 겹침.png [--side 나란히.png] [--json]     # 겹침.png 는 -o 로 주어도 된다
```
