# 도구 상세: 변환·렌더·내보내기

[도구 상세 목차](tools.md) · 가져온 코드의 출처는 `THIRD_PARTY_NOTICES.md`.

## HWP → HWPX 변환: scripts/convert_hwp.py

```bash
python3 scripts/convert_hwp.py 입력.hwp [-o 출력.hwpx] [--engine auto|hancom|python-hwpx|kordoc|rhwp] [--json] [--force]
```

- 받은 `.hwp` 양식을 HWPX로 바꾼 뒤 `fill_hwpx.py`로 채운다. 변환한 파일은 한글에서 한 번 열어 모양이 같은지 확인한다.
- 출력 `.hwpx`(기본: 입력과 같은 이름)가 이미 있으면 덮어쓰지 않고 멈춘다. 다른 출력 경로를 주고, 정말 바꿀 때만 `--force`를 붙인다.
- 배포용·암호 문서는 변환할 수 없으니 한글에서 "다른 이름으로 저장 → HWPX"를 부탁한다.
- python-hwpx 엔진만 쓰는 예전 명령 `python3 scripts/hwp2hwpx.py 양식.hwp [양식.hwpx]`도 그대로 돈다.

| 엔진 | 필요한 것 | 비고 |
|---|---|---|
| `hancom` | Windows, 한컴 한글, 자동화 보안 모듈 등록 | `convert_hwp_hancom.ps1`(한컴 COM)을 부른다. 가장 정확하다 |
| `python-hwpx` | `pip install python-hwpx` | `hwp2hwpx.py`와 같은 엔진 |
| `kordoc` | Node.js와 kordoc CLI(`npm i -g kordoc` 또는 작업 폴더에서 `npm i kordoc`) | 저장소에 넣지 않은 선택 엔진(chrisryugj/kordoc, MIT). `KORDOC_OFFLINE=1`로 부르고 npx가 내려받지 않게 한다. 없으면 건너뛴다 |
| `rhwp` | Node.js 18+, `scripts/vendor/rhwp` | 저장소의 rhwp WASM. 샘플 비교에서 차트를 빠뜨리거나 qa에 걸린 일이 있어 맨 뒤에 둔다 |

- 기본 `--engine auto`는 위 차례로 쓸 수 있는 첫 엔진을 고르고, 변환이나 구조 검증에 실패하면 다음 엔진으로 넘어간다. 고른 엔진과 건너뛴 엔진·이유를 출력(`--json`이면 `engine`, `skipped`)에 남긴다.
- python-hwpx 엔진은 원본에서 옮기지 못한 내용을 `옮기지 못한 내용: 바탕쪽 1, 변경 추적 1`처럼 알린다(`--json`이면 `lost`: 없으면 빈 글, 이것을 알 수 없는 다른 엔진은 `null`). 이 줄이 나오면 원본 `.hwp`와 견주어 보고, 필요한 내용이면 한글에서 HWPX로 저장해 달라고 한다. 문서 모양과 글에 나타나지 않는 정보(인쇄 설정, 표 이름 등)는 알리지 않는다.
- 엔진을 직접 고르면 넘어가지 않고 실패로 알린다.
- 어느 엔진이든 `validate.py`·`verify_hwpx.py`와 `check_hwpx.py` 참조 검사(서식 번호 참조·itemCnt·표 칸)를 통과해야 결과를 쓴다. 없는 `borderFillIDRef`를 가리키는 결과처럼 앞의 둘은 통과해도 한글에서 모양이 깨지는 결과를 거른다. 원본에 든 `{{…}}` 자리는 변환 잘못이 아니므로 이 검사에서 막지 않는다.
- 폴더 안 `.hwp`를 한꺼번에 바꿀 때는 `powershell -File scripts/convert_hwp_hancom.ps1 폴더 -Recurse -OutputDirectory 출력폴더`를 직접 쓴다.

**모든 엔진이 안 될 때**: 한글에서 "다른 이름으로 저장 → HWPX"를 부탁한다. kordoc 엔진으로 바꾼 결과도 다른 변환과 똑같이 `qa_hwpx.py 출력.hwpx --render out/`로 확인하고 한글에서 한 번 열어 본다.

## 페이지 렌더링 검증: scripts/render_hwpx.py

```bash
python3 scripts/render_hwpx.py 결과.hwpx --output-dir 렌더링결과/
python3 scripts/render_hwpx.py 결과.hwpx --output-dir 렌더링결과/ --highlight 홍길동 --highlight "2026. 12. 10."
python3 scripts/render_hwpx.py 결과.hwpx --output-dir 렌더링결과/ --highlights-file 값목록.json   # ["홍길동", ...]
```

쪽별 PNG를 열어 넘친 글, 깨진 표, 빈 쪽을 본다. 고치는 중간에는 `--no-png`로 PNG를 건너뛰면 SVG·`pages.html`·`page_review`만 만들어 두 배쯤 빠르다(`qa_hwpx.py --render out/ --no-png`). 마지막 확인은 `--no-png` 없이 한다. `--grid`를 붙이면 모든 쪽을 한 장에 모은 `pages-grid.png`(Pillow 필요)도 만든다. 그림 한 장으로 쪽 배치·빈 공간·표 넘침을 먼저 훑고 이상한 쪽만 쪽별 PNG로 본다(`qa_hwpx.py --render`는 늘 만든다). rhwp 렌더링은 근사치이므로 최종 확인은 항상 한컴에서 한다. 기본 rhwp 버전과 업그레이드 시험은 [rhwp 호환성](rhwp-compatibility.md).

**엔진 고르기** (`--engine auto|hancom|rhwp`, 기본 auto)

- auto: Windows에서 pywin32와 한컴 한글이 있으면 실제 한글 엔진(Hancom COM)으로 PDF를 만든다. 그 밖에는 내장 rhwp WASM(Node.js 18+ 필요)으로 쪽별 SVG·PNG·PDF를 만든다.
- pywin32는 있지만 한컴 한글이 설치되지 않은 Windows에서도 auto는 rhwp로 넘어가고, 그 이유를 render.json의 `hancom_unavailable`에 남긴다.
- hancom을 직접 고르면 한컴이 없을 때 넘어가지 않고 실패로 알린다.

**rhwp의 PDF·PNG 경로**

- PDF는 Chromium과 pdftoppm 또는 PyMuPDF가 있을 때만 만든다.
- 그 경로가 없거나 실패하면 resvg-py로 쪽 SVG를 바로 PNG로 바꾸고, render.json에 `image_engine: "resvg"`와 앞 경로가 멈춘 이유 `image_fallback`을 남긴다.
- resvg도 못 쓰면 SVG와 page_review만 나오고 status가 `partial`.

**결과 파일**

- PNG 이름은 엔진이 아니라 PDF를 그림으로 바꾸는 도구에 따라 다르다. `pdftoppm`이면 `page-1.png`(10쪽 이상이면 `page-01.png`, 쪽 수 자릿수에 맞춰 앞에 0), PyMuPDF나 rhwp의 resvg 경로면 `page-001.png`. rhwp의 SVG는 언제나 `page-001.svg`.
- 실제 파일 목록은 render.json의 `page_images`에 있다.
- render.json의 `page_review`에 쪽 채움률·꼬리줄 같은 권고 지표가 들어 있다. `findings`의 `code`:
  - `page_underfull`(마지막이 아닌 쪽이 75% 아래로 참), `page_tight`(아래 여유 3mm 미만), `tail_line`(1~3자만 다음 줄로), `last_page_nearly_empty`(마지막 쪽 8% 아래)
  - `heading_at_page_bottom`: 쪽 맨 끝 줄(실제 세로 위치로 고른다)이 제목(Ⅰ.·1.·가.·□ 꼴이나 본문보다 큰 글자)이고 본문은 다음 쪽에서 시작한다. 도형 안 글은 제목으로 보지 않고, 줄 아래에 글이 든 도형이 있어도 알리지 않는다. 그 제목에 `keep_with_next`를 주거나 제목 앞에서 쪽을 나눈다. 다음 쪽도 `2.` 같은 항목으로 시작하면(목록이 이어짐) 알리지 않는다.
  - `table_pushed_whole`: 쪽이 35mm 이상 비었는데 다음 쪽이 표로 시작한다. 표가 통째로 넘어간 것이다. 표가 행 사이에서 나뉘게(글자처럼 취급 끔, 머리 행 반복; 새 문서는 `typeset.py`, 받은 문서는 `table_flow_hwpx.py`) 하거나 앞 문단을 옮긴다. 한 행이 아주 높으면 행을 나눈다.
  - `table_overflow`: 표 칸(쪽 SVG의 `cell-clip` 사각형)의 아래 끝이 본문 아래 경계보다 1mm 넘게 내려가 행이 잘린 쪽. `overflow_mm`에 넘친 길이가 있다. 글자처럼 취급 표가 한 쪽보다 길 때 생긴다. `table_flow_hwpx.py 문서.hwpx 결과.hwpx --tables S0.Tn`(주소는 `layout_lint.py`의 `inline_table_too_tall`)이나 `--long`으로 흐름 표로 바꾼다.
  - `page_number_missing`: 두 쪽 이상인데 쪽 번호가 없다. 공문서는 아래 가운데에 둔다(`make_hwpx_blocks.py`의 `"page_number": true`).
  - 뒤의 세 가지는 BlackBuddle/hwpx-docs(AGPL-3.0) pagefit의 gongmun 프로필 착상을 따라 새로 썼다. 자동으로 고치지는 않는다(rhwp와 한컴의 쪽 나눔이 몇 mm 다르기 때문).

**형광펜**

`--highlight`(여러 번) 또는 `--highlights-file`(JSON 글 목록)은 쪽 그림에서 그 글을 반투명 노란 형광펜으로 칠한다. 채운 값·고친 문구가 어디에 들어갔는지 빨리 찾아 보려는 것이고, `.hwpx`는 건드리지 않는다(`scripts/highlight.py`).

- rhwp 엔진: 쪽 SVG의 글자(글자마다 `<text>` 하나)를 차례대로 이어 찾는다. 빈칸은 무시하고 줄이 바뀌어도 이어 찾으며, 줄마다 사각형 하나를 쪽의 맨 위에 그린다. 쪽 SVG와 `pages.html`에 함께 넣으므로 Chromium PNG와 resvg PNG 모두에 나온다. `page_review`는 칠하기 전 그림으로 잰다.
- 한컴 엔진: PyMuPDF가 있으면 PDF 글자 위치로 칠한 `highlighted.pdf`를 만들어 쪽 PNG를 그것으로 만든다(`document.pdf`는 그대로). 없으면 `highlights.unavailable`에 이유를 남긴다. PDF에서는 `found`가 칠한 자리 수라 한 번 찾은 글이 여럿으로 셀 수 있다.
- render.json의 `highlights.items`에는 찾을 글 대신 차례 번호(`index`)·글자 수·찾은 수·쪽만 적는다(값이 개인정보일 수 있다). 찾지 못한 차례는 `highlights.missing`.
- `qa_hwpx.py 결과.hwpx --render out/ --highlight 홍길동`으로 함께 돌릴 수 있다.

## Markdown으로 내보내기: scripts/export_md.py

```bash
python3 scripts/export_md.py 문서.hwpx                          # 화면에 출력
python3 scripts/export_md.py 문서.hwpx -o 문서.md --assets img --meta
python3 scripts/export_md.py 검토본.hwpx --memos                # 한글 메모를 맨 끝 절로
```

- 제목: 본문보다 25% 이상 큰 글자 문단을 크기 순서대로 `#`·`##`·`###`.
- 항목 깊이: 문단 왼쪽 여백 순서로 단계를 매겨 0단계는 문단, 그 아래는 `-` 목록(2칸씩). 한 번에 한 단계씩만 들여 써서 코드 블록이 되지 않는다. `1.` `가.` `1)`은 `1\.` `1\)`로 적어 Markdown이 번호를 다시 매기지 않게 한다.
- 표: 합친 칸이 없으면 파이프 표, 있으면 `rowspan`·`colspan`을 살린 HTML `<table>`. 칸 안 여러 문단은 `<br>`.
- 그림: `--assets`를 주면 그림 파일을 꺼내 `![설명](img/image1.png)`, 아니면 `[그림: 설명]`. 설명은 대체텍스트.
- `--meta`: 문서 정보의 제목·요지·키워드를 YAML 머리글로.
- `--memos`: 한글 메모(메모 넣기)를 맨 끝 `## 메모 (N)` 절에 `1. **쓴 사람** 「메모를 단 문구」: 메모 글` 꼴로 싣고, 맨 앞에 `<!-- 메모 N개 -->` 한 줄을 둔다. `memo_hwpx.py`로 단 검토 메모나 사람이 한글에서 단 메모를 돌려받아 읽을 때 쓴다. 메모 글은 본문에 섞지 않는다.
- 변경 추적으로 지운 글은 싣지 않는다(넣은 글은 싣는다). 지운 자리에 든 표·그림과, 문단 끝까지 지워 이어 붙은 문단은 따로 처리하지 않는다.
- 머리말·꼬리말·쪽 번호·각주는 싣지 않는다. 글자 모양(색·글꼴)과 쪽 배치는 옮기지 않는다.
- 내보낸 `.md`는 `make_hwpx_blocks.py 문서.md 새문서.hwpx`로 다시 만들 수 있다(이스케이프, 목록 안 항목 기호, 합친 칸이 있는 HTML 표를 알아듣는다).

## PDF·DOCX·XLSX·스캔 그림을 .hwpx로: scripts/source_to_hwpx.py

```bash
python3 scripts/source_to_hwpx.py 원본.pdf -o 결과.hwpx           # 원본 → 결과.md → 결과.hwpx
python3 scripts/source_to_hwpx.py 원본.docx --md 원고.md --md-only # 원고만 뽑고 다듬은 뒤 make_hwpx_blocks.py
python3 scripts/source_to_hwpx.py 스캔.png --offline               # 외부 통신 없이(OCR 모델이 캐시에 있어야 함)
```

- **내용만** 옮긴다: 글, 항목 깊이, 굵게·밑줄, 표의 칸과 합친 칸, 그림. 색·글꼴·글자 크기·칸 너비·쪽 배치·머리글은 옮기지 않아 쪽 수도 달라진다. "PDF와 똑같은 양식으로"라면 [배치를 유지한 변환](#pdf-배치를-유지한-변환-scriptspdf_layout_hwpxpy)을 쓴다. 스캔한 한 쪽짜리 빈 양식이면 쪽 그림으로 [그림 양식](image-form.md) 절차를 쓸 수 있다.
- kordoc(chrisryugj/kordoc, MIT)을 **설치돼 있을 때만** 부른다(`scripts/kordoc_bridge.py`: `KORDOC_BIN` → PATH의 `kordoc` → `npx --no -- kordoc`, 내려받지 않음). 없으면 이유를 알리고 exit 3: 그때는 원고를 직접 쓴다.
- 원고는 결과와 같은 이름 `.md`(그림은 옆 `images/<원고 이름>/`)로 남는다. 고친 뒤 `make_hwpx_blocks.py 원고.md 결과.hwpx`로 다시 만든다.
- 합친 칸이 있는 표는 kordoc이 HTML `<table>`(colspan·rowspan)로 내고 `make_hwpx_blocks.py`가 합친 칸으로 만든다. 결과의 `merged_cells`가 합친 칸 수다.
- OCR(`--ocr auto|on|off|force`, 기본 auto: 그림은 늘, PDF는 모델이 있을 때 글자층 없는 쪽만)을 쓰면 결과에 `"ocr": {"used": true, "pages": [...], "low_confidence_pages": [...]}`, 사람용 출력에 "OCR 사용"을 적는다. OCR 글은 원본과 글자·숫자를 대조한 뒤 쓴다. 글자층이 없는데 OCR을 안 했으면 `needs_ocr_pages`로 알린다.
- **가려진 글**: 불투명한 그림이나 채움 뒤에 옛 글이 남은 PDF는 kordoc이 그 글도 원고에 넣는다. 원본이 PDF면 PyMuPDF(선택 의존성)로 따로 확인해 `"covered_text": [{"page": 1, "lines": ["…"]}]`로 알린다. 가려진 글이 없으면 키도 없다. PyMuPDF가 없으면 변환은 그대로 하고 `covered_text_unchecked`에 이유를 적는다(가려진 글이 없다는 뜻이 아니다).
  - 기본은 원고를 고치지 않고 알리기만 한다. `--drop-covered`를 주면 원고의 한 줄이 가려진 줄과 통째로 같고 같은 문구가 보이는 글에 없을 때만 빼고, 나머지는 `covered_text_kept`에 `reason`과 함께 적는다. 보이는 글과 한 줄로 이어진 것, 표 안의 것은 남으니 직접 지운다.
  - `"whole_page": true`는 그 쪽 글이 모두 가려졌다는 뜻이다. 스캔 그림 뒤에 깔린 글자층일 수 있어 빼지 않는다.
  - 판정만 따로: `python3 scripts/pdf_covered.py 원본.pdf`
- 원본이 PDF면 `qa_hwpx.py 결과.hwpx --source-pdf 원본.pdf`로 빠진 글자를 확인한다([PDF 원본 대조](tools-check.md#pdf-원본-대조-scriptspdf_comparepy)).
- PNG·JPG·GIF·BMP가 아닌 그림(EMF 등)은 `[그림: 설명]` 자리로 남기고 `dropped_images`에 적는다.
- `.hwp`·`.hwpx` 원본은 받지 않는다(서식을 살리려면 `convert_hwp.py`, 이미 `.hwpx`면 그대로 고친다).
- 결과·원고·그림 폴더가 이미 있으면 멈춘다(`--force`).

## PDF 배치를 유지한 변환: scripts/pdf_layout_hwpx.py

**실험 기능.** 글자·선·색이 살아 있는 PDF를 같은 쪽 나눔과 배치로, 편집할 수 있는 문단과 표로 만든다. PyMuPDF(선택 의존성, AGPL-3.0/상용)와 Pillow가 필요하다.

```bash
python3 scripts/pdf_layout_hwpx.py 원본.pdf -o 결과.hwpx --json
python3 scripts/qa_hwpx.py 결과.hwpx --source-pdf 원본.pdf --render out/    # 글자·쪽 수 대조. 쪽 그림도 원본과 나란히 본다
```

- 만들기 전에 원래 `.hwpx`·`.hwp` 파일을 구할 수 있는지 먼저 묻는다. 있으면 그것이 가장 정확하다. 내용만 필요하면 `source_to_hwpx.py`를 쓴다: 이 도구의 결과는 쪽마다 끊겨 있어 글을 많이 고치면 배치가 어긋난다.
- 옮기는 것: 글꼴·크기·색·굵게·밑줄·취소선·형광펜·그림자, 문단(줄바꿈된 줄은 한 문단으로), 표(합친 칸·표 안의 표·칸 색·선 종류와 굵기), 그림, 쪽 크기·방향, 쪽 번호. 곡선·빗금 도형은 그 자리를 그림으로 넣는다. 나란한 단은 선 없는 표가 된다.
- 만들지 않는 것(exit 3): 글자층이 없는 스캔 PDF, 암호가 걸린 PDF, PyMuPDF·Pillow가 없을 때. 결과 파일이 이미 있으면 멈춘다(`--force`, exit 2).
- 제목·요지·키워드는 `--title`·`--summary`·`--keywords`, 없으면 PDF 정보에서 가져온다.
- 결과 JSON은 해당할 때만 다음을 적는다. 있으면 사용자에게 알린다.
  - `fonts_replaced`: 함초롬으로 바꾼 글꼴. 줄바꿈 자리가 원본과 달라질 수 있고, 글꼴 이름이 없는 PDF에서는 굵게를 알 수 없다
  - `covered_text`: 가려져 보이지 않아 뺀 글. `unreadable`: 읽을 수 없어 `○`로 둔 글자 수
  - `rotated_text`: 돌려 쓴 글이라 그림으로 넣은 것. `--source-pdf` 대조에는 빠진 글자로 나온다. `pages_without_text`: 글자층이 없어 그림으로만 넣은 쪽
  - `tight_cells`: 글이 칸보다 높아 행이 늘어날 수 있는 곳. `unresolved`: 합친 칸뿐이라 한글이 크기를 정하지 못할 수 있는 행·열
- 줄 끝에 빈칸을 남기지 않는 PDF에서는 낱말 가운데서 줄이 바뀌었는지 알 수 없어, 이은 자리에 빈칸이 하나 더 들어갈 수 있다("관계 가").
- 한컴 한글에서 연 모습은 렌더와 다를 수 있다. 전달하기 전에 한글에서 열어 보게 한다.
