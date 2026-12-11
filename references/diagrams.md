# hwpx_diagrams.py 명세 요약

도식·그래프는 사용자가 **명시적으로 요청할 때만** 쓴다. 전체 형식은 `scripts/hwpx_diagrams.py` 맨 위 docstring이 기준이다.

SWOT, 조직도, 로드맵, 월별 일정표, 막대·꺾은선 그래프, 순환 도식, 피라미드, 흐름도, 카드, 깔때기, 2×2 매트릭스, 벤, 구성비 띠를 **한글 표·도형 개체**로 그린다. 그림을 붙이는 것이 아니라 받는 사람이 한글에서 글자·값·색을 직접 고칠 수 있고, 그래프 막대 길이는 값에 비례한다. Pillow가 필요하고, 아이콘·그림을 쓰면 resvg-py도 필요하다.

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
