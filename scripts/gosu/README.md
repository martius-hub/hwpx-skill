# gosu (vendored)

이식 출처: https://github.com/yoorrard/hangeul-gosu (MIT License, 저작권은 원저작자에게 있음).
v3.8.0에서 가져왔고 v3.9.0(2026-12-11)과 대조했다: v3.9.0은 Windows 렌더러 준비(setup_renderer.py,
render.py, install.py)만 바뀌어, 아래 가져온 파일은 v3.9.0과 같다(로컬 수정 제외).
라이선스 전문은 이 폴더의 LICENSE 파일을 따른다.

가져온 것:
- `engine/`, `presets/` — 한글 표·도형으로 된 편집 가능한 도식·그래프 엔진
- `assets/lucide.json`, `assets/LUCIDE-LICENSE.txt` — 엔진(`engine/art.py`)이 쓰는 Lucide 아이콘(ISC License).
  v3.9.0에서 가져왔다. 없으면 `icons`·`voices` 같은 아이콘 블록이 FileNotFoundError로 멈춘다
- `tools/` 가운데 점검·변환 도구: lint_hwpx, lint_fit, check_numbers, check_privacy,
  check_official, dumptext, utf8io, hwp2hwpx, like

로컬 수정(원저장소와 다른 곳, 2026-12-23에 v3.9.0과 파일마다 대조). 새 버전을 가져올 때 덮어쓰지 말고 다시 넣는다:
- `engine/` — 도식·그래프의 대체텍스트: 도형·묶음·그림마다 명세의 글과 값으로 설명을 짓고(`shapes.py`의 `alt_plain`·`alt_item`·`alt_list`·
  `with_alt`, `deco.py`의 `_chart_alt`), 부품에 `alt=`를 주면 그 글을 쓴다(`gosu.py`의 `ALT_PARTS`·`_alt_parts`).
  아이콘·표지 바탕 같은 꾸밈에는 고정 설명을 넣는다. `hwpx.py`는 대체텍스트를 문서 미리보기 글에서 뺀다
  (`blocks.py`·`deco.py`·`gosu.py`·`hwpx.py`·`shapes.py`·`show.py`·`thinking.py`)
- `engine/shapes.py`의 `num` — 그래프 값이 여섯 자리를 넘어도 `1.23457e+06`으로 쓰거나 반올림하지 않는다(`blocks`·`deco`·`gosu`·`show`가 부른다)
- `engine/gosu.py`(bars)·`engine/blocks.py`(prepost) — 값 글자가 길면 막대 너비를 줄여 글자 자리를 남긴다
- `engine/blocks.py`·`engine/show.py` — SWOT `labels`에 칸 일부만 주거나 글 하나만 줘도 된다(`_swot_label`). 꽃잎·원형에도 넘긴다
- `engine/gosu.py` — `colchart`도 `caption=`·`source=`를 받는다
- `tools/lint_hwpx.py`, `tools/lint_fit.py` — 주석·처리 명령 노드(태그가 문자열이 아닌 것)를 건너뛴다
- `tools/lint_hwpx.py` — `section0.xml`만이 아니라 모든 본문 구역(`section0`, `section1` …)을 본다
  (`make_hwpx_blocks.py`의 `section` 블록으로 만든 가로 구역 문서). 글 상자 겹침은 원이면 네모 모서리를 빼고 잰다(`_shared`)
- `tools/hwp2hwpx.py` — 출력 .hwpx가 이미 있으면 덮어쓰지 않고 멈춘다(`--force`로 덮어씀).
  원본에서 옮기지 못한 내용이 있으면 `옮기지 못한 내용: …` 줄로 알린다(`convert_report`. `convert_hwp.py`가 이 줄을 읽는다)
- `tools/check_privacy.py` — kordoc(MIT) `src/redact-rules.ts`의 번호 무늬를 보탰다: 주민·외국인등록번호의
  생년월일 자리 검증(성별 5~8 포함), 붙여 쓴·뒷자리를 일부 가린 주민번호, 카드번호(Luhn), 계좌번호(이름표 옆),
  여권·운전면허·사업자등록번호(검증 숫자), +82 전화번호
  생년월일·Luhn·사업자 검증 함수는 따로 두지 않고 `scripts/pii_rules.py`의 것을 불러 쓴다(번호 무늬 정규식은 그대로).
  은행 이름 뒤의 접수번호·문서번호 등은 계좌로 보지 않는다(`_account`)
- `tools/check_privacy.py` — 사진 위치 정보를 지우는 방법으로 원저장소의 `tools/strip_exif.py`(가져오지 않음) 대신
  `scripts/redact_hwpx.py --exif-only`를 안내한다
- `tools/dumptext.py` — 본문 글을 돌려주는 `extract(path, pics=False)`를 두었다(명령줄 출력은 같다).
  `check_numbers`·`check_official`·`check_privacy`는 dumptext를 따로 실행하지 않고 이 함수를 부른다
- `tools/check_official.py` — 표 칸의 `350만원`은 지적하지 않고, 같은 지적은 한 줄로 묶어 횟수를 적는다
- `tools/like.py` — `Ref.groups`(종류별 문단 전부)와 `build(..., ref=)`를 더했다(`pack_hwpx.py`가 쓴다). 내용 표의 칸 안 `\|`를 칸 구분이 아니라 글자 `|`로 읽는다

가져오지 않은 것(원저장소에만 있음): 렌더러·쪽 채움과 준비 도구(autofit, render, flowfit, setup_renderer 등),
그림 생성(images, preview_pdf), MCP 서버, 학교 활동지 설계서, check_all 나머지 항목.
의존성: Pillow, resvg-py(아이콘·그림을 쓸 때만), lxml, python-hwpx(hwp2hwpx 변환에만).
