---
name: hwpx
description: 한글 문서(.hwpx) 생성·양식 채우기·점검·도식. "한글로 만들어 줘", hwp, hwpx, 기안문·가정통신문·계획서·보고서·회의록 작성 요청, 한글 양식 파일의 빈칸 채우기 요청, 한글 문서 점검 요청, SWOT·조직도·로드맵·그래프 같은 도식이 들어간 한글 문서 요청에 사용.
---

# 한글(HWPX) 문서 만들기

한컴 한글에서 열리는 진짜 `.hwpx` 파일을 만들거나, 받은 양식 `.hwpx`의 빈칸을 채우거나, 문서를 점검한다.

## 언제 쓰는가

- "한글로 만들어 줘", "hwp로", "hwpx로"
- 기안문, 가정통신문, 계획서, 보고서, 회의록 등 공문 요청
- 한글 양식 파일을 받고 빈칸 채우기 요청
- "이 문서 점검해 줘", "공문서 표기 맞는지 봐 줘" 같은 검토 요청
- SWOT, 조직도, 로드맵, 일정표, 막대·꺾은선 그래프처럼 **도식·그래프를 명시적으로 요청**받았을 때
- 구형 `.hwp` 양식을 받았을 때(HWPX로 변환)
- "작년 문서 모양 그대로", "이 예시처럼" 요청(예시 모양 복제)

## 규칙 (사용자 지정)

1. 양식 파일을 받으면 서식·표·기호는 그대로 두고 글자만 바꾼다. 원본은 덮어쓰지 않고 새 파일로 저장한다.
2. 양식이 없으면 학교 공문 꼴로 새로 만든다. 항목 기호는 `1.` → `가.` → `1)` → `가)` 순서, 날짜는 `2026. 12. 9.` 꼴, 본문 끝에는 `끝.`을 붙인다.
3. 모르는 날짜·숫자·이름은 지어내지 말고 `○○`로 비워 두고, 완성 후 채울 곳을 목록으로 알려 준다.
4. 글은 짧은 개조식으로 쓰고, AI 티 나는 상투어와 이모지는 쓰지 않는다.
5. 파일은 한컴 한글에서 열리는 진짜 `.hwpx`로 만들어 내려받게 하고, 만든 뒤 깨지지 않았는지 반드시 검증한다.
6. 도식·그래프·프리셋 디자인은 사용자가 명시적으로 요청할 때만 쓴다. 요청이 없으면 기존 고정 서식(본문 12pt, 제목 16pt 굵게 가운데, 대항목 굵게+빈 줄)으로 만든다.

## 준비

- 스크립트 경로 `scripts/...` 는 이 저장소 루트 기준이다. 작업 폴더가 다르면 절대 경로로 쓴다.
- 대부분의 도구는 처음 한 번 `pip install lxml Pillow resvg-py python-hwpx` 가 필요하다(시스템 Python이면 `--break-system-packages`). `make_hwpx_blocks.py`, `fill_cells_hwpx.py`, `check_hwpx.py` 는 표준 라이브러리만 쓴다.
- 렌더링(`render_hwpx.py`)과 HWP 변환(`convert_hwp.py`)은 Node.js 18+ 가 필요하다. rhwp 렌더에서 쪽별 PNG까지 얻으려면 Chromium(또는 `HWPX_CHROME`으로 지정)과 `pdftoppm`(Poppler) 또는 PyMuPDF도 있어야 한다. 한국어 글꼴이 없는 리눅스에서는 PNG의 숫자·기호가 이모지 글꼴로 찌그러져 보이므로 `fonts-noto-cjk`를 설치한다([rhwp 호환성](references/rhwp-compatibility.md)).
- `convert_hwp_hancom.ps1`, `hancom_worker.py` 는 Windows + 한컴 설치 환경 전용이다.
- Windows에서 깊은 폴더(전체 경로 약 180자 이상)에 받으면 git 내부 파일(`.git/objects/pack/pack-<해시>.keep`, 저장소 폴더 기준 약 80자) 경로가 260자를 넘어 `Filename too long`으로 clone이 실패한다. `C:\work`처럼 짧은 경로에 받거나 `git -c core.longpaths=true clone --depth 1 ...`로 받는다(저장소 안 파일 경로는 가장 긴 것이 44자다).

## 스크립트

### 새 문서 만들기: scripts/make_hwpx.py

첫 실행 때 한/글 호환 뼈대 파일(Skeleton.hwpx)을 한 번 구해 `~/.cache/hwpx-skill/`에 캐시한다. GitHub 고정 커밋 → 설치된 python-hwpx → PyPI wheel(python-hwpx 7.3.1) 순서로 시도하므로 GitHub이 막힌 작업 공간에서도 pip만 되면 동작한다.

```json
{
  "output": "기안문.hwpx",
  "title": "기안문",
  "paragraphs": ["기안문", "", "1. 목적: ...", "  가. ...", "    1) ...", "", "2026. 12. 10.", "", "끝."]
}
```

`python3 scripts/make_hwpx.py spec.json` → output 경로에 생성. 한 줄 = 한 문단, `""`는 빈 줄. 들여쓰기는 공백 두 칸으로 단계를 표현한다.

대항목(`1.`, `2.` ...)은 굵게 처리되고 앞에 빈 줄이 자동으로 들어간다. 문단 서식: 문자열 대신 `{"text": "...", "style": "title"}`로 지정. `title`(16pt 굵게, 가운데, 문서 제목용), `bold`(본문 굵게, 항목 머리용), `center`(본문 가운데), 생략 시 본문 12pt. 제목 문단에는 반드시 `title`을 쓴다.

### 정식 공문서 (두문-본문-결문): doc_type "formal"

외부 기관에 보내는 정식 공문이면 `"doc_type": "formal"`과 필드를 채운다. 모르는 값은 ○○로 둔다.

```json
{
  "output": "공문.hwpx",
  "doc_type": "formal",
  "org": "oo초등학교",
  "doc_number": "oo-2026-123호",
  "date": "2026. 12. 10.",
  "recipient": "교육장",
  "reference": "교무기획부장",
  "subject": "겨울방학 안전교육 계획 보고",
  "paragraphs": ["1. ...", "  가. ..."],
  "attachments": ["안전교육 시간표 1부"],
  "signatory": "교장 ooo"
}
```

기관명이 문서 상단 제목으로 들어가고, 문서번호·시행일자·수신·참조·제목 두문, 붙임·끝.·날짜·직인 결문이 자동으로 붙는다.

### 내부 보고자료: doc_type "report"

내부용 보고서·보고자료면 `"doc_type": "report"`. 제목 + 보고일자/보고자 머리, 본문, "끝."으로 끝난다.

```json
{
  "output": "보고서.hwpx",
  "doc_type": "report",
  "title": "겨울방학 안전교육 추진 보고서",
  "date": "2026. 12. 10.",
  "author": "김교사",
  "paragraphs": ["1. 개요", "  가. ...", "2. 추진 내용", "3. 향후 계획", "4. 특이사항: 없음"]
}
```

본문 항목은 보통 1. 개요 → 2. 추진 내용 → 3. 향후 계획 → 4. 특이사항 순서로 잡는다.

### 표·단계가 있는 글 문서: scripts/make_hwpx_blocks.py

표, 칸 합치기, 항목 깊이(내어쓰기), 쪽 나누기, 글자 크기·글꼴을 문단마다 정해야 하는 글 문서에 쓴다. 표준 라이브러리만 쓰고 인터넷이 필요 없다. 기안문·가정통신문·계획서·보고서·회의록·정식 공문·보도자료의 뼈대와 명세 예시는 `references/gongmun.md` 에 있다.

```bash
python3 scripts/make_hwpx_blocks.py spec.json 문서이름.hwpx
```

- 맨 바깥은 `{"blocks": [...]}`. 문자열 하나가 본문 한 문단. 제목은 `{"text":..., "align":"center", "size":18, "bold":true, "font":1}`.
- 하위 항목은 `"level": 1, 2, 3…`. 줄 앞 기호(1. 가. 1) 가) …) 뒤에서 줄이 넘어가면 자동으로 내어쓰기된다.
- 표는 `{"table": {"widths": [...], "header_row": true, "rows": [[...], ...]}}`. 칸 합치기는 `{"text":..., "colspan":2}` / `"rowspan"`. 쪽을 넘는 긴 표는 칸 단위로 나뉘고, `header_row`면 머리 행이 쪽마다 되풀이된다.
- 빈 줄 `{"blank": 1}`, 쪽 나누기 `{"page_break": true}`. 전체 형식은 스크립트 맨 위 설명.
- 기본값: A4, 본문 함초롬바탕 12pt, 제목용 글꼴(font 1) 함초롬돋움, 줄 간격 160%.

### 도식·그래프 문서: scripts/hwpx_diagrams.py (명시 요청 시에만)

SWOT, 조직도, 로드맵, 월별 일정표, 막대·꺾은선 그래프, 순환 도식, 피라미드, 흐름도, 카드, 깔때기, 2×2 매트릭스, 벤, 구성비 띠를 **한글 표·도형 개체**로 그린다. 그림을 붙이는 것이 아니라 받는 사람이 한글에서 글자·값·색을 직접 고칠 수 있다. 그래프 막대 길이는 값에 비례한다.

처음 한 번 `pip install Pillow resvg-py`(아이콘·그림 없이 도식만 쓰면 Pillow만으로 되는 경우가 많지만, 둘 다 설치해 두는 것이 안전).

```bash
python3 scripts/hwpx_diagrams.py spec.json
```

spec 형식·블록 종류·옵션은 스크립트 맨 위 docstring에 전부 있다. 뼈대:

```json
{
  "output": "계획.hwpx",
  "preset": "formal",
  "theme": "navy-amber",
  "running_head": "2027 ○○ 사업 계획",
  "blocks": [
    {"type": "cover", "title": "문서 제목", "org": "기관", "date": "2027. 2."},
    {"type": "page_break"},
    {"type": "chapter", "num": "Ⅰ", "title": "사업 개요"},
    {"type": "section", "num": 1, "title": "추진 체계"},
    {"type": "org", "top": ["운영 위원회", "교장, 교감"], "children": [["실행 팀", "▸⇥할 일"]]},
    {"type": "swot", "s": ["강점"], "w": ["약점"], "o": ["기회"], "t": ["위협"],
     "strategy": {"SO": "...", "ST": "...", "WO": "...", "WT": "..."}},
    {"type": "roadmap", "phases": [["3~4월", "준비", ["할 일"], "이정표"], ["5~7월", "운영", ["할 일"], "이정표"]]},
    {"type": "gantt", "months": ["3", "4", "5"], "rows": [["준비", "내용", ["3", "4"]]]},
    {"type": "bars", "items": [["3~4학년", [46.0, 63.0]]], "unit": "%", "series": ["3월", "12월"]},
    {"type": "colchart", "labels": ["2025", "2026"], "series": [[41.3, 40.2]], "kind": "line", "ymin": 30}
  ]
}
```

- 도식 블록마다 `"caption": "[그림 1] ..."`을 달면 아래에 캡션이 붙는다.
- `roadmap`의 `phases`와 `colchart`의 `labels`는 2개 이상이어야 한다.
- `preset`은 `formal`(계획서·공문서형, 기본), `refined`(결과·정책 보고서), `plain`(꾸밈 없이), `casual`(안내문), `report-box`(개조식 보고서, 요약 상자형), `report-band`(개조식 보고서, 굵은 띠형), `school`(활동지·형성평가지, 예제는 `examples/`). `theme`은 32가지 이름 또는 `["#주색", "#강조색"]`.
- 표지(cover)를 쓰면 뒤에 `page_break`를 넣어 본문을 새 쪽에서 시작한다. 쪽이 많이 비거나 넘치면 `page_break` 위치를 조정한다.
- 수치는 받은 자료의 숫자만 쓴다. 없는 값은 `○○`.
- 저장 뒤 구조 점검(lint)이 자동으로 돌고 결과가 JSON으로 나온다. `lint`가 FAIL이면 출력의 `lint_output`을 보고 고친다. 옆에 생기는 `.heads.json`, `.marks.json`은 쪽 채움용 부산물이니 지워도 된다.
- **도식 요청이 아니면 이 스크립트를 쓰지 않는다.** 글만 있는 문서는 `make_hwpx_blocks.py`(표·단계가 있으면) 또는 `make_hwpx.py`.

### 문서 점검: scripts/hwpx_check.py

만들거나 채운 문서, 또는 받은 문서를 점검한다. 결과는 '다시 볼 곳' 목록이며 최종 판단은 사람이 한다.

```bash
python3 scripts/hwpx_check.py FILE.hwpx [--letter] [--only structure,numbers,privacy,official]
```

- `structure`: 표 안의 표, 좁은 칸, 칸보다 넓은 그림, 도형 밖으로 넘치는 글, 겹친 도형(.hwpx만)
- `numbers`: 인원·비율 짝 대조, 표 합계 대조, 채우지 않은 자리(○○, [확인])
- `privacy`: 주민등록번호 꼴, 전화번호, 전자우편, 학년·반과 함께 적힌 이름, 생년월일, 주소, 사진의 GPS 정보
- `official`: 항목 기호 차례, 날짜·시간 표기. `--letter`를 붙이면 공문 꼴 문서의 금액 한글 병기·붙임·끝. 표시도 본다

사용자가 넣으라고 준 문장이나 양식 원래의 표기에서 나온 것은 고치지 않고 목록으로만 알린다.

### 구형 .hwp 양식 변환: scripts/hwp2hwpx.py

```bash
python3 scripts/hwp2hwpx.py 양식.hwp [양식.hwpx]   # 첫 실행: pip install python-hwpx
```

받은 `.hwp` 양식을 HWPX로 바꾼 뒤 `fill_hwpx.py`로 채운다. 같은 이름의 `.hwpx`(출력 경로)가 이미 있으면 덮어쓰지 않고 멈춘다. 다른 출력 경로를 주고, 정말 바꿀 때만 `--force`를 붙인다. 배포용·암호 문서는 변환할 수 없으니 한글에서 "다른 이름으로 저장 → HWPX"를 부탁한다. 변환한 파일은 한글에서 한 번 열어 모양이 같은지 확인한다.

### 예시 문서 모양 그대로: scripts/like_hwpx.py

```bash
python3 scripts/like_hwpx.py 예시.hwpx --show                 # 예시의 문단 종류·글꼴 보기
python3 scripts/like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx     # 예시 모양으로 새 문서
```

"작년 보고서 모양으로", "이 양식처럼" 요청에 쓴다. 글꼴·크기·문단 모양·기호·표 모양·여백은 예시의 것을 쓰고 글만 새로 넣는다. 내용.txt는 한 줄이 한 문단이고 줄머리 기호(`#` 제목, `>` 오른쪽 줄, `Ⅰ.` `1.` `가.` `1)`, `□` `ㅇ` `-` `·` `※`, `| 표 |`, `붙임`)로 예시의 같은 종류 문단 모양을 고른다. 예시에 없는 종류는 가까운 종류로 대신하고 알려 준다. 원본 예시는 바뀌지 않는다.

### 양식 빈칸 채우기: scripts/fill_hwpx.py

`python3 scripts/fill_hwpx.py INPUT.hwpx replacements.json OUTPUT.hwpx [--allow-unmatched]`

replacements.json: `[["○○기관", "oo초등학교"], ...]`

- 원본은 절대 덮어쓰지 않는다(INPUT ≠ OUTPUT).
- 문단 전체 텍스트를 이어 붙여 치환하므로 한/글이 텍스트를 여러 run으로 쪼개 둔 경우에도 동작한다. `<hp:fwSpace/>`(고정폭 빈칸)·`<hp:tab/>`·`<hp:lineBreak/>` 같은 인라인 컨트롤 뒤의 글도 찾는다. 컨트롤은 글자 수 0으로 치므로 키는 `map_preflight.py dump`에 보이는 그대로 쓴다.
- 바뀐 부분만 고친다. 새 글은 일치가 시작된 run의 서식을 따르고, 다른 run의 글·서식과 일치 밖의 컨트롤은 그대로 남는다(일치 안에 낀 컨트롤은 바뀐 글과 함께 빠진다).
- 바꾼 문단의 줄 배치 캐시(`hp:linesegarray`)를 지운다. 바꾸지 않은 문단과 표를 담은 문단의 캐시는 그대로 두고, 칸 안 문단은 그 문단만 지운다. 지운 개수는 결과 JSON의 `lineseg_removed`로 알려 준다. 그래서 `fill_hwpx.py` 결과에는 `finalize_hwpx.py --strip-linesegarray`를 따로 돌릴 필요가 없다.
- 무언가 바뀌면 미리보기도 새로 만든다. `Preview/PrvText.txt`는 채운 본문으로(한컴과 같은 꼴, 앞 1024자), `Preview/PrvImage.png`는 같은 크기의 흰 쪽으로 바꿔 원래 글·그림이 남지 않게 한다. 실제 미리보기 그림은 한글에서 한 번 저장하면 다시 그려진다.
- **치환 게이트**: 키가 하나라도 문서에 없으면 아무것도 쓰지 않고 exit 2로 실패한다. `·/‧`, 따옴표, 대시처럼 눈에 띄지 않는 문자 차이가 원인이면 실제 원문을 제안해 준다. 무시하고 진행하려면 `--allow-unmatched`. 쓰기 뒤에는 출력에 원본 문구 잔재가 없는지도 검사한다(잔재가 있으면 exit 2).
- 키를 뽑을 때는 `python3 scripts/map_preflight.py dump 양식.hwpx`로 문단 텍스트를 그대로 본다. 키가 맞는지 미리 검증하려면 `map_preflight.py check 양식.hwpx --map map.json`.
- 양식의 표·서식·기호는 그대로 유지된다.

### 표 칸·문단을 주소로 채우기: scripts/fill_cells_hwpx.py

자리 표시 글자가 없는 빈 표 칸(예: "성명" 옆 빈칸)을 채울 때 쓴다.

```bash
python3 scripts/fill_cells_hwpx.py inspect 양식.hwpx                       # 문단 S0.P3, 표 칸 S0.T1.R2.C1 같은 주소와 글자
python3 scripts/fill_cells_hwpx.py preview 양식.hwpx labels.json           # 라벨("성명" 등) 옆·아래 칸 주소 후보(읽기 전용)
python3 scripts/fill_cells_hwpx.py fill 양식.hwpx 양식_작성.hwpx map.json
```

labels.json 형식과 후보를 자동으로 고르지 않는 경우는 [양식 사전점검](references/form-preflight.md)을 본다.

map.json: `{"cells": {"S0.T0.R1.C1": "3학년 2반", "S0.P5": "문단 전체를 이 글로"}, "replace": {"○○○": "홍길동"}}`. 라벨 칸이 아니라 그 옆 빈칸 주소에 넣는다. 자리 표시 글자 치환만 할 때는 위의 `fill_hwpx.py`(치환 게이트·잔재 검사)를 먼저 쓴다.

- 줄바꿈은 `\n`. 칸 문단에 한 줄씩 넣고, 문단보다 줄이 많으면 남는 줄은 마지막 문단 안에 줄 나눔(`hp:lineBreak`)으로 넣는다. 문단을 새로 만들지 않으므로 `check_hwpx.py 결과 원본` 구조 비교를 통과한다.
- **게이트**: 없는 주소나 찾지 못한 `replace` 키가 하나라도 있으면 아무것도 저장하지 않고 exit 2(혼동 문자 때문이면 실제 글자를 알려 준다). 그래도 저장하려면 맨 뒤에 `--allow-unmatched`.
- 미리보기를 채운 글로 다시 만든다(`PrvText.txt`는 새 글, `PrvImage.png`는 같은 크기 흰 쪽). 원본 양식의 썸네일이 결과에 남지 않는다.
- 바꾼 문단의 줄 배치 캐시만 지우고, 표·글상자를 품은 문단의 캐시는 둔다.

### 검증: scripts/qa_hwpx.py (verify + check 한 번에)

만들거나 채운 뒤 반드시 검증한다. 한 번에 돌리려면:

```bash
python3 scripts/qa_hwpx.py FILE.hwpx [--origin 원본.hwpx] [--official [--letter]] [--review] [--render out/ [--expected-pages N]]
```

JSON 하나로 나온다. `"ok": true`여야 전달한다. `ok`는 필수 검증(`verify_hwpx.py`, `check_hwpx.py`)만으로 정하고, 실패 이유는 `errors`, 남은 `○○` 자리는 `placeholders`에 모인다. `--official`(공문 표기), `--review`(구조·수치·개인정보), `--render`(쪽별 그림)는 `advisory`에 참고로만 담기며 `ok`를 바꾸지 않는다. 양식을 채웠으면 `--origin`을 꼭 준다. 표준 라이브러리만 쓴다(선택 점검이 부르는 도구는 각자의 의존성이 필요).

따로 돌릴 때는 `python3 scripts/verify_hwpx.py FILE.hwpx`(표준 라이브러리만)에서 `VALID HWPX`가 나와야 한다. zip 구조, mimetype(맨 앞·무압축), 필수 파트, XML 파싱, 본문 텍스트를 확인한다. 도식 문서는 `hwpx_diagrams.py`의 lint 결과도 함께 본다.

이어서 `python3 scripts/check_hwpx.py FILE.hwpx [원본.hwpx]` 로 서식 번호(charPr·paraPr·borderFill·style) 참조가 header.xml 에 모두 있는지, 표 칸 수가 맞는지 본다. `확인 통과` 가 나와야 한다. 남은 `○○` 자리도 목록으로 나온다. 양식을 채웠으면 원본을 함께 주어 서식·표 구조가 바뀌지 않았는지 비교한다. (verify·validate 로는 잡히지 않는 서식 번호 오류를 잡는다.)

표·도식이 있거나 쪽 수가 중요한 문서는 아래 "페이지 렌더링 검증" 으로 쪽별 PNG 를 만들어 직접 눈으로 본다.

### 필요할 때만 쓰는 도구

| 상황 | 명령 | 자세히 |
|---|---|---|
| 확정 문구가 빠지거나 바뀌지 않았는지 | `python3 scripts/check_locked.py 수정본.hwpx locked.txt` | [글 점검](references/text-review.md) |
| 고친 곳 전후 비교표 | `python3 scripts/difftext.py 원본.hwpx 수정본.hwpx -o 변경표.md` | [글 점검](references/text-review.md) |
| 본문 인용과 참고문헌 대조 | `python3 scripts/check_refs.py 수정본.hwpx` | [글 점검](references/text-review.md) |
| 예산 산출근거(단가 × 수량 × 기간) 검산 | `python3 scripts/budget_basis.py budget.json` | [양식 사전점검](references/form-preflight.md) |
| 활동지·형성평가지 | `python3 scripts/hwpx_diagrams.py examples/school-worksheet.json` | [수업 자료](references/school-worksheets.md) |
| 새로 만든 문서 자동 조판 | `python3 scripts/typeset.py 새문서.hwpx -o 조판본.hwpx --new-document` | [자동 조판](references/typesetting.md) |

자동 조판은 새로 만든 문서에만 쓴다. 받은 양식이나 편집 제한이 있는 문서에 쓰면 서식·위치가 바뀌어 양식 보존 원칙(규칙 1)을 어긴다.

## jkf87/hwpx-skill 이식 도구 (MIT, THIRD_PARTY_NOTICES.md 참조)

아래 도구들은 jkf87/hwpx-skill(github.com/jkf87/hwpx-skill, MIT)에서 가져왔다.

### 문서 유형별 생성기 (templates/ 사용)

```bash
python3 scripts/gonmun.py --sample --output 기안문.hwpx        # 행안부 표준 기안문(별지 제1호서식)
python3 scripts/yoyak.py --sample -o 요약보고.hwpx              # 요약보고(결재선 포함)
python3 scripts/geomto.py --sample -o 기본계획.hwpx             # 기본계획·검토보고(장 배너형)
python3 scripts/build_problem_answer_sheet.py --input-json 문제.json --output 문제지.hwpx  # 문제지 1장 + 답안지 1장
python3 scripts/build_hwpx.py --template minutes --output 회의록.hwpx  # 템플릿 직접 조립
```

`--sample` 없이 쓰려면 각 스크립트의 `--help`와 입력 형식을 본다. 샘플의 가상 기관·사업 내용은 사용자 문서에 남기지 않는다. 문제지 생성기는 scenes 가 3개 이상이어야 하고, 빠진 항목을 기본 문장으로 채우므로 입력 항목을 모두 채운다. build_hwpx.py의 `--template`에는 templates/ 아래 폴더명(gonmun, gonmun2025, minutes, proposal, report, yoyak, geomto)을 쓴다. make_hwpx.py/gosu는 일반 문서·도식용이고, 이 생성기들은 공문서 유형에 특화되어 있다.

템플릿별 주의:
- `gonmun`, `gonmun2025`, `minutes`, `report`: 본문이 `{{제목}}` 같은 자리 표시다. 조립한 뒤 `fill_hwpx.py`로 `{{…}}`를 모두 바꾸고, `check_hwpx.py`로 남은 자리가 없는지 본다. `minutes`·`report`의 `{{YYYY년 MM월 DD일}}` 꼴 자리에도 날짜는 `2026. 12. 10.` 꼴로 넣는다.
- `yoyak`, `geomto`: 서식(header.xml)만 있어 `build_hwpx.py`로 조립하면 본문이 빈 문서가 된다. `yoyak.py`, `geomto.py`로 만든다.
- `proposal`: 자리 표시가 아니라 실제 사업 제안서(2021년 서울특별시교육청 협력종합예술활동 위탁 용역) 본문이 들어 있다. 모양 참고용으로만 쓰고, 쓸 때는 사업명·기간·예산·근거 문서를 포함한 모든 글을 바꾼다.
- `press-release.hwpx`: 실제 행정안전부 보도자료(공공누리 제1유형)다. 담당자 이름·연락처는 `○○○`로 비워 두었다. 머리의 행정안전부 상징과 정부 슬로건 로고는 공공누리 대상이 아니므로, 행정안전부 문서가 아니면 반드시 지우거나 사용자 기관 것으로 바꾼다. 본문·표도 모두 바꾸고, 전달 전에 `python3 scripts/hwpx_check.py 결과.hwpx --only privacy,numbers`로 원래 글이 남지 않았는지 본다.

### 최종화·네임스페이스·구조 검사

```bash
python3 scripts/fix_namespaces.py 결과.hwpx                          # ns0 프리픽스 → hh/hp 표준 프리픽스
python3 scripts/finalize_hwpx.py 결과.hwpx --strip-linesegarray --layout  # 줄배치 캐시 제거 + 레이아웃 위험 점검
python3 scripts/validate.py 결과.hwpx                                # 구조 검사(verify_hwpx보다 상세)
```

python-hwpx로 만든 파일은 한글 뷰어에서 빈 페이지로 보일 수 있으니 fix_namespaces.py를 거친다. XML을 직접 고친 뒤에는 finalize_hwpx.py로 줄 배치 캐시(hp:linesegarray)를 지워 한컴 손상 경고를 피한다. `fill_hwpx.py`·`fill_cells_hwpx.py`는 바꾼 문단의 캐시를 스스로 지우므로 그 결과에는 따로 할 필요가 없다.

### 페이지 렌더링 검증: scripts/render_hwpx.py

기본 rhwp 버전과 업그레이드 시험은 [rhwp 호환성](references/rhwp-compatibility.md)을 참고한다.

```bash
python3 scripts/render_hwpx.py 결과.hwpx --output-dir 렌더링결과/
```

기본(engine=auto)은 Windows에서 pywin32가 있으면 실제 한글 엔진(Hancom COM)으로 PDF를 만들고, pywin32가 없거나 그 외 환경에서는 내장 rhwp WASM(Node.js 18+ 필요)으로 쪽별 SVG·PNG·PDF를 만든다(PDF·PNG는 Chromium과 pdftoppm 또는 PyMuPDF가 있을 때만; 없으면 SVG와 page_review만 나오고 render.json의 status가 `partial`). `--engine hancom|rhwp`로 엔진을 직접 고를 수도 있다. 쪽별 PNG를 열어 넘친 글, 깨진 표, 빈 쪽을 본다. PNG 이름은 엔진이 아니라 PDF를 그림으로 바꾸는 도구에 따라 다르다: `pdftoppm`이면 `page-1.png`(10쪽 이상이면 `page-01.png`, 쪽 수 자릿수에 맞춰 앞에 0), `pdftoppm`이 없어 PyMuPDF로 바꾸면(rhwp 엔진만) `page-001.png`. rhwp의 SVG는 언제나 `page-001.svg`. 실제 파일 목록은 render.json의 `page_images`에 있다. render.json의 page_review에 쪽 채움률·꼬리줄 같은 권고 지표가 들어 있다. rhwp 렌더링은 근사치이므로 최종 확인은 항상 한컴에서 한다.

### HWP → HWPX 변환: scripts/convert_hwp.py

```bash
python3 scripts/convert_hwp.py 입력.hwp -o 출력.hwpx    # Node.js 18+ (내장 rhwp WASM)
```

출력 `.hwpx`(기본: 입력과 같은 이름)가 이미 있으면 덮어쓰지 않고 멈춘다. 덮어쓰려면 `--force`를 붙인다.

Windows에 한컴이 설치되어 있으면 `powershell -File scripts/convert_hwp_hancom.ps1 입력.hwp -OutputDirectory 출력폴더`가 한컴 COM으로 더 정확하게 변환한다. 기존 hwp2hwpx.py(python-hwpx 사용)도 그대로 쓸 수 있다.

### 공문서 표기·문체 검수: scripts/gonmun_lint.py, scripts/munche_lint.py

```bash
python3 scripts/gonmun_lint.py --hwpx 문서.hwpx     # 날짜·시간·금액·붙임 표기 (2025 행정업무운영 편람)
python3 scripts/munche_lint.py 본문.txt              # 문체(종결·사역·피동 등) 검문
```

공문서를 만들거나 채운 뒤 돌려서 표기법 오류를 잡는다.

## 공문서 작성 규칙 (법령 + 행안부 편람, 2025 기준)

- 항목 기호: `1.` → `가.` → `1)` → `가)` → `(1)` → `(가)` → `①` → `㉮`. 대등 병렬 강조는 `□` → `○` → `-` → `•`. 하위 단계마다 오른쪽 2타(한글 1자), 기호 뒤 1타. 항목이 하나뿐이면 기호 생략.
- 날짜: `2026. 12. 10.` (월·일 앞 0 생략, 일 뒤 온점 필수). 요일은 `2026. 12. 10.(목)`. 연도만 쓰면 `2026년`. 기간은 물결표를 양옆 붙여 `4. 23.~6. 15.`.
- 시간: 24시간제 콜론, 10 미만은 앞에 0 (`09:00`). 시만 쓰면 `09시`. `오후 13:00`, `13 : 20`, `24시` 같은 표기는 틀림.
- 숫자·금액: 아라비아 숫자. 금액은 `금13,500원(금일만삼천오백원)`처럼 숫자 다음 괄호에 한글 병기, 금과 숫자·원 사이는 붙임.
- 표기: 간결·명확하게, 일반화되지 않은 약어·전문용어 지양. `항목명: 값`은 콜론 앞 붙이고 뒤 한 칸. 문장 종결은 `-다`, 내부결재는 `-함` 등 명사형도 가능.
- 두문: 기관명 → 수신/(경유)/제목. 내부결재는 수신란에 `내부결재`, 발신명의는 생략. 민원 회신은 성명 뒤 `귀하`. 수신자가 많으면 수신란에 `수신자 참조` 후 발신명의 아래 명단.
- 제목: 1안건 1기안, 간단·명확하게. 관련 문서는 문서명과 날짜 빠른 순.
- 붙임: 본문 다음 줄, 1개면 번호 생략, 둘 이상이면 항목 구분. 마지막에 `끝.`
- 결문: 발신명의, 직위·성명(직인), `처리과명-연도별 일련번호(시행일)`. 문서번호·등록번호는 지어내지 말고 `○○`로 비워 둔다.
- 쪽번호: 2쪽 이상이면 쪽 아래 가운데.

## 보도자료

구조: 헤더(`보도자료` + 보도시점: 온라인/지면 시각) → 제목(헤드라인) → `- ` 글머리 요약 2~3줄 → 본문(`>>` 소제목 단위, `*` 각주) → 담당 부서 연락처 표.

실제 행안부 보도자료 샘플이 `templates/press-release.hwpx`에 있다. 표가 많은 문서라 새로 만들기보다 그 파일을 열어 구조를 참고하고, 가능하면 fill 방식으로 텍스트만 바꾼다.

## 전달

완성 파일은 사용자에게 파일로 전달한다. `○○`로 비워 둔 곳이 있으면 채울 곳 목록을 함께 알려 준다.

## 주의

- 출력은 항상 `.hwpx`. `.hwp` 변환은 만들지 않는다(읽기는 `hwp2hwpx.py`·`convert_hwp.py`로 HWPX로 바꿔서 한다).
- `scripts/gosu/`는 hangeul-gosu(MIT, github.com/yoorrard/hangeul-gosu)에서 가져온 도식 엔진·점검 도구다. 라이선스는 그 폴더의 LICENSE를 따른다.
- `scripts/map_preflight.py`, `scripts/finalize_hwpx.py`, `scripts/fix_namespaces.py`, `scripts/gonmun_lint.py`, `scripts/munche_lint.py`, `scripts/render_hwpx.py`, `scripts/convert_hwp.py` 등 이식 도구와 `templates/`, `scripts/vendor/rhwp/`는 jkf87/hwpx-skill과 edwardkim/rhwp(둘 다 MIT)에서 가져왔다. 저작권 표시와 라이선스 전문은 THIRD_PARTY_NOTICES.md와 licenses/를 따른다.
- `scripts/gosu/engine/hwpx.py`는 python-hwpx 꾸러미와 이름이 같다. 엔진 폴더를 sys.path에 넣은 채 python-hwpx를 import하지 않는다(hwp2hwpx.py는 알아서 분리한다).
