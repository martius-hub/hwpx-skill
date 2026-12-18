# hwpx_diagrams.py 명세 요약

도식·그래프는 사용자가 **명시적으로 요청할 때만** 쓴다. 전체 형식은 `scripts/hwpx_diagrams.py` 맨 위 docstring이 기준이다.

SWOT, 조직도, 로드맵, 월별 일정표, 막대·꺾은선 그래프, 순환 도식, 피라미드, 흐름도(Mermaid 문법으로 갈라지는 흐름도도), 카드, 깔때기, 2×2 매트릭스, 벤, 구성비 띠를 **한글 표·도형 개체**로 그린다. 그림을 붙이는 것이 아니라 받는 사람이 한글에서 글자·값·색을 직접 고칠 수 있고, 그래프 막대 길이는 값에 비례한다. Pillow가 필요하고, 아이콘·그림을 쓰면 resvg-py도 필요하다.

```bash
python3 scripts/hwpx_diagrams.py spec.json
```

## 뼈대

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

## Mermaid 흐름도

업무 처리 절차·결재 흐름처럼 갈라지고 합쳐지는 흐름도는 Mermaid 문법으로 적으면 자리를 자동으로 잡는다. 배치는 Mermaid 13.0.0(MIT, `scripts/vendor/mermaid`)이 Node.js 20 이상에서 하고, 결과는 그림이 아니라 한글 도형(사각형·마름모·타원·다각형·선을 묶은 개체)이라 받은 사람이 글자·색·자리를 고칠 수 있다.

```json
{"type": "mermaid", "caption": "[그림 1] 민원 처리 절차",
 "source": ["flowchart TD",
            "  A[신청서 접수] --> B{요건 검토}",
            "  B -->|적합| C(담당자 결재)",
            "  B -.->|부적합| D[반려 통보]",
            "  C --> E[[결과 통지]]",
            "  D --> E"]}
```

- `flowchart`·`graph`만 그린다(방향 `TD`·`LR`·`BT`·`RL`). 순서도·간트·마인드맵 등 다른 Mermaid 도식은 exit하며 알린다. 단계가 한 줄로만 이어지면 `flow`·`chevrons` 블록이 더 낫다.
- 노드 모양: `[사각]`, `(둥근)`, `([경기장])`, `((원))`, `{마름모}`, `{{육각}}`, `[[하위 절차]]`, `[/평행/]`, `[\평행\]`, `[/사다리/]`, `>깃발]`, `[(원통)]`(둥근 사각으로 근사). 글 안 줄바꿈은 `["첫 줄<br>둘째 줄"]`.
- 연결선: `-->` 화살표, `---` 화살표 없음, `-.->` 점선, `==>` 굵은 선, `<-->` 양쪽, `--o`·`--x` 끝 모양. 글은 `-->|적합|` 또는 `-- 적합 -->`.
- `subgraph 이름[제목] … end`는 점선 테 묶음이 된다. 색은 문서 `theme`을 따르고 Mermaid의 `style`·`classDef`는 쓰지 않는다.
- 본문 폭에 맞춰 줄인다(원래 크기의 0.9배보다 키우지 않는다). `"width_mm"`로 폭을, `"size"`로 글자 크기(pt)를 정한다. 결과 JSON의 `mermaid`에 그린 크기·글자 크기가 나오고, 넓은 `LR` 흐름도라 글자가 7.5pt 아래로 내려갈 자리면 `warning`이 붙는다(방향을 `TD`로 바꾸거나 노드를 줄인다).
- 대체텍스트는 노드 글을 차례로 이은 "흐름도: 신청서 접수 → 요건 검토 → …"가 들어간다. `"alt"`로 바꾼다.
- Node.js가 없거나 20보다 낮으면 블록 번호와 함께 멈춘다. 연결선 경로는 Mermaid 그대로라 한컴에서 노드를 옮기면 선은 따라오지 않는다(연결선 개체가 아니라 선 도막).

## 엔진 블록 전체

위 블록 말고도 `scripts/gosu/engine`의 `Book` 블록(118개)을 이름 그대로 쓸 수 있다. 목록과 인자는:

```bash
python3 scripts/hwpx_diagrams.py --parts
```

- 꼴: `{"type": "radial", "center": "독서 문화", "items": [["학급 문고", "설명"], ...]}`처럼 인자 이름을 키로 쓰거나, `["keyline", "핵심 한 줄"]`처럼 `[이름, 위치 인자…, {이름 인자}]`로 적는다. 인자가 맞지 않으면 블록 번호와 꼴을 알려 주고 멈춘다.
- 자주 쓰는 것: 도식 `radial`·`ring`·`hexagons`·`combine`·`system`·`timeline`·`compare`, 그래프 `linechart`·`donuts`·`likert`·`prepost`·`tiles`, 보고서 머리 `rule_title`·`band_title`·`lead_box`·`byline`·`keyline`·`summary`·`outline`, 안내문 `calendar`·`qr`(qrcode 필요)·`cutline`·`slip`(회신서)·`voices`, 학습지 `sheet_card`·`instruction`·`bogi`·`answer_grid`·`answer_key`·`self_check`·`poem`·`cause_effect`·`compare_grid`·`concept_frame`·`claim_frame`·`venn_blank`·`idea_web`.
- 글 안에 `[[확인]]`, `[[확인: 12월 설문]]`, `[[○○]]`을 적으면 빨간 확인 표시가 된다(받은 자료에 없는 숫자를 지어내지 않는다).
- 설계서에 `"fonts"`(글꼴 짝 이름: `basic`·`classic`·`modern`·`myeongjo` 등 13가지, 또는 다섯 글꼴), `"margins"`(위, 아래, 왼쪽, 오른쪽 mm), `"overrides"`, `"tabs"`를 줄 수 있다. `fonts: "basic"`은 함초롬 글꼴만 써서 한컴독스·맥·모바일에서도 모양이 같다.
- 아이콘 이름(`icons`, `voices`의 첫 값 등)은 Lucide(ISC) 이름이다(`scripts/gosu/assets/lucide.json`).

완성 예시: `examples/diagram-*.json`(1쪽 보고서 2종, 결재란 보고서, 가정통신문, 소식지, 행사 안내)과
`examples/school-*.json`(활동지·형성평가지). 미리보기는 [examples/README.md](../examples/README.md).

## 차례 쪽 번호

`toc` 블록이 있는 문서는 `--toc-pages`(또는 설계서의 `"toc_pages": true`)로 차례의 쪽 번호를 채운다.

```bash
python3 scripts/hwpx_diagrams.py spec.json --toc-pages
```

- 만들고 → rhwp로 쪽을 나눠 장·절 제목이 놓인 쪽을 찾고 → `<출력>.toc.json`에 적은 뒤 → 다시 만든다. Node.js가 필요하다. 렌더러가 없으면 쪽 번호를 비운 채 만들고 결과 JSON의 `toc_note`로 알린다.
- 쪽 번호 1쪽은 표지가 있으면 표지 다음 쪽이다. 렌더러가 나눈 쪽은 한글과 다를 수 있으니 `page_break`로 쪽을 정해 두지 않은 문서는 한글에서 대조한다. `toc_warning`이 나오면 한 번 더 돌린다.
