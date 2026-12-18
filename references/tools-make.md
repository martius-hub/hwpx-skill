# 도구 상세: 새 문서 만들기

[도구 상세 목차](tools.md) · 가져온 코드의 출처는 `THIRD_PARTY_NOTICES.md`.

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

## 그림으로 받은 양식 다시 만들기: scripts/image_form.py

사진·스캔 양식을 재고(`measure`: 선·격자·열 너비·행 높이·여백·글 띠를 mm로), 만든 문서의 렌더와 겹쳐(`overlay`: 빨강 원본만, 파랑 만든 것만, 격자 어긋남 mm) 고친다. Pillow 필요. 절차·확인 목록·고칠 때의 원칙은 [그림 양식 재현](image-form.md).

```bash
python3 scripts/image_form.py measure 양식.png [--page-mm 210] [--json]
python3 scripts/image_form.py overlay 양식.png out/page-1.png 겹침.png [--side 나란히.png] [--json]
```
