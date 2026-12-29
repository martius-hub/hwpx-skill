# hwpx-skill

한컴 한글에서 열리는 진짜 `.hwpx` 문서를 다루는 에이전트 스킬.

- **만들기** — 기안문·보고서·계획서·회의록·서식 문서 18종, Markdown 원고, 예시 문서 모양 그대로, 사진·스캔으로 받은 양식 다시 짜기
- **채우기** — 받은 양식의 빈칸·표 칸·누름틀, 도장·그림 넣기
- **점검하기** — 구조 검증, 공문서 표기·문체·수치·예산 검수, 계획서 근거 번호, 채운 뒤 쪽 밀림 예측, 개인정보 가리기, 쪽 렌더
- **도식 넣기** — SWOT·조직도·간트·그래프 등을 그림이 아닌 한글 표·도형으로(받는 사람이 고칠 수 있음)

에이전트는 [`SKILL.md`](SKILL.md)를 따르고, 세부 내용은 [`references/`](references/)에 있다.

현재 버전은 `0.21.0`이다(`SKILL.md` 머리말 `metadata.version` 기준). 바뀐 내용은 [`CHANGELOG.md`](CHANGELOG.md)에 적는다.

## 목차

- [빠른 시작](#빠른-시작)
- [자주 쓰는 명령](#자주-쓰는-명령)
- [환경별 안내](#환경별-안내)
- [의존성](#의존성)
- [참고 문서](#참고-문서)
- [예시: 기관 서식 팩](#예시-기관-서식-팩)
- [저장소 구조](#저장소-구조)
- [라이선스·출처](#라이선스출처)

## 빠른 시작

```sh
git clone --depth 1 https://github.com/martius-hub/hwpx-skill.git
cd hwpx-skill
pip install -r requirements.txt   # 선택: 많은 도구가 표준 라이브러리만으로 돈다
```

```sh
# 새 문서 만들고 검증
python3 scripts/make_hwpx_blocks.py examples/forms/quote.json 견적서.hwpx
python3 scripts/qa_hwpx.py 견적서.hwpx
```

## 자주 쓰는 명령

모든 명령은 저장소 폴더에서 `python3 scripts/…`로 실행한다.

### 만들기

| 일 | 명령 |
|---|---|
| 새 문서 | `make_hwpx.py spec.json` |
| 표·단계 문서 | `make_hwpx_blocks.py spec.json 결과.hwpx` (예시: [gongmun.md](references/gongmun.md)) |
| 서식 문서 | `make_hwpx_blocks.py examples/forms/quote.json 견적서.hwpx` (유형·규칙: [forms.md](references/forms.md)) |
| Markdown 원고로 | `make_hwpx_blocks.py 원고.md 결과.hwpx` (`--print-spec`으로 바꾼 명세 미리 보기) |
| 예시 모양 복제 | `like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx` |
| 기관 서식 팩 | `pack_hwpx.py build 팩.kpack 문서1.hwpx 문서2.hwpx` → `pack_hwpx.py write 팩.kpack 내용.txt 결과.hwpx` ([예시](#예시-기관-서식-팩)) |
| 템플릿으로 조립 | `build_hwpx.py --template gonmun2025 --output 틀.hwpx` → `map_preflight.py dump 틀.hwpx`로 `{{…}}` 키 확인 → `fill_hwpx.py`로 모두 채움 |
| 계획서 책자·한 쪽 현황 보고 | `templates/plan-book.hwpx`·`brief-table.hwpx`를 `fill_hwpx.py`(기관명) → `patch_hwpx.py`(나머지)로 채움 ([차례](references/tools-make.md#계획서-책자한-쪽-현황-보고-견본)) |
| 도식 문서 | `hwpx_diagrams.py spec.json 결과.hwpx` (spec 형식은 스크립트 docstring, [diagrams.md](references/diagrams.md)) |
| 자동 조판(새 문서만) | `typeset.py 새문서.hwpx -o 조판본.hwpx --new-document` (짧은 끝 줄 자간 조정은 `--no-tail-spacing`으로 끔) |
| 그림으로 받은 양식 | `image_form.py measure 양식.png` → 명세 → `make_hwpx_blocks.py` → `image_form.py overlay 양식.png 렌더.png 겹침.png` ([image-form.md](references/image-form.md)) |

표에 `"lines": "form"`을 주면 별표 서식처럼 안쪽 회색 선이 되고, 칸에는 `"color"`·`"fill"`·`"valign"`을 줄 수 있다. 표 앞뒤 간격은 `"space_before"`·`"space_after"`(pt)로 준다.

### 채우기·고치기

| 일 | 명령 |
|---|---|
| 양식 채우기 | `fill_hwpx.py 양식.hwpx replacements.json 결과.hwpx` |
| 치환 사전검증만 | `map_preflight.py check --map replacements.json 양식.hwpx` |
| 주소로 칸 채우기 | `fill_cells_hwpx.py inspect 양식.hwpx` → `fill_cells_hwpx.py fill 양식.hwpx 결과.hwpx map.json` |
| 누름틀 채우기 | `fill_fields_hwpx.py fill templates/standard-forms/gian.hwpx 기안.hwpx examples/forms/gian-fields.json` |
| 명단으로 여러 부 | `batch_fill.py 양식.hwpx 명단.xlsx 출력폴더 --map 틀.json --merge 인쇄본.hwpx` |
| 문단 더하기·지우기 | `para_hwpx.py 문서.hwpx 결과.hwpx ops.json` (`--list`로 주소 보기) |
| 견본 전체 고쳐 쓰기 | `patch_hwpx.py export 문서.hwpx 편집.md` → 고침 → `patch_hwpx.py apply 문서.hwpx 편집.md 결과.hwpx` |
| 도장 놓기 | `seal_hwpx.py 양식.hwpx 날인본.hwpx 도장.png` |
| 그림 목록·바꾸기 | `image_hwpx.py list 문서.hwpx` |
| 글꼴 바꾼 사본 | `replace_font.py 문서.hwpx 결과.hwpx --hangul-only` 또는 `--map "휴먼명조=함초롬바탕"` (`--list`로 쓰인 글꼴 보기) |
| 받은 문서의 긴 표를 쪽에서 나뉘게 | `table_flow_hwpx.py 문서.hwpx 결과.hwpx --tables S0.T6` 또는 `--long` (`--list`로 표 높이 보기) |
| 개인정보 가린 사본 | `redact_hwpx.py 문서.hwpx 가린본.hwpx [--names] [--strip-exif]` (`--dry-run`으로 미리 보기, 사진 정보만 지우려면 `--exif-only`) |
| 점검 지적 메모 검토본 | `memo_hwpx.py 문서.hwpx 검토본.hwpx --lint` |

### 검증·검수

| 일 | 명령 |
|---|---|
| **검증(한 번에)** | `qa_hwpx.py 결과.hwpx [--origin 원본.hwpx] [--official] [--review] [--writing] [--render out/] [--source-pdf 원본.pdf]` |
| 채운 뒤 쪽 밀림 예측 | `drift_check.py 결과.hwpx --origin 원본.hwpx` (`qa_hwpx.py --origin`도 부름) |
| 예시 값·작년 문구 남음 | `residue_check.py 결과.hwpx [--forbid "작년 행사명"]` |
| 검증(따로) | `verify_hwpx.py 결과.hwpx` 후 `check_hwpx.py 결과.hwpx [원본.hwpx]` |
| 구조 검증·마무리 | `validate.py 결과.hwpx` / `finalize_hwpx.py 결과.hwpx --strip-linesegarray --layout` |
| 빠진 구성 파일 보정(kordoc 출력 등) | `finalize_hwpx.py 받은.hwpx --repair-package -o 보정.hwpx [--title …] [--summary …] [--keywords …]` |
| 날짜 표기 한 번에 고치기 | `gonmun_lint.py --hwpx 문서.hwpx --fix 결과.hwpx` (`'25.12.31.`·`2014.07.10.`·날짜 사이 `~`) |
| 점검 스위트 | `hwpx_check.py 결과.hwpx [--letter] [--only structure,numbers,privacy,official]` |
| 공문서 검수 | `gonmun_lint.py --hwpx 결과.hwpx` |
| 보고서 문체·윤문·구성 | `munche_lint.py 원고.md` / `slop_lint.py 원고.md` / `logic_lint.py 원고.md` (`.hwpx`도 받음) |
| 지적을 그 자리에서 고치기 | 검수기에 `.hwpx`를 주면 `--json` 지적마다 `address`(`S0.P3`·`S0.T1.R2.C1`)가 붙는다 → 그 주소로 `fill_cells_hwpx.py fill` ([tools-check.md](references/tools-check.md#보고서-검수-윤문구성예산수치)) |
| 예산 식·표 합계, 본문↔표 수치 | `budget_lint.py 문서.hwpx` / `number_lint.py 문서.hwpx` |
| 예산·견적 검산 | `budget_basis.py budget.json` (형식: [form-preflight.md](references/form-preflight.md)) |
| 계획서 근거 번호 | `source_check.py check 원고.md 근거기록.md` → 보낼 원고는 `source_check.py strip 원고.md 보낼원고.md` (예시: [examples/plan](examples/plan)) |
| 표·문단 구조 힌트 | `layout_lint.py 결과.hwpx` (합친 칸 과다·빈 줄 연속·한컴 전용 글꼴 등) |
| 확정 문구·전후 비교·참고문헌 | `check_locked.py 수정본.hwpx locked.txt` / `difftext.py 원본.hwpx 수정본.hwpx -o 변경표.md` / `check_refs.py 수정본.hwpx` |
| 용어·띄어쓰기 흔들림 | `check_terms.py 문서.hwpx [terms.json]` (보기: [examples/terms.json](examples/terms.json)) |

### 변환·렌더

| 일 | 명령 |
|---|---|
| .hwp → .hwpx | `convert_hwp.py 양식.hwp` (쓸 수 있는 엔진을 골라 바꿈, 같은 이름 `.hwpx`가 있으면 멈춤, 덮어쓰기는 `--force`) |
| .hwpx → Markdown | `export_md.py 문서.hwpx -o 문서.md [--assets 그림폴더] [--meta] [--memos]` |
| PDF·DOCX·XLSX·스캔 그림 → .hwpx | `source_to_hwpx.py 원본.pdf -o 결과.hwpx [--md-only] [--ocr on] [--offline] [--drop-covered]` (**내용만** 옮김, 색·글꼴·쪽 배치는 옮기지 않음. 설치된 kordoc으로 `결과.md`를 뽑아 `make_hwpx_blocks.py`로 만듦, 합친 칸 유지, OCR을 쓰면 결과에 표시) |
| PDF → 배치를 유지한 .hwpx(실험) | `pdf_layout_hwpx.py 원본.pdf -o 결과.hwpx [--title 제목]` (글·표·색·그림·쪽 나눔을 편집 가능한 문단과 표로. 스캔 PDF는 안 됨. PyMuPDF 필요) |
| 페이지 렌더 | `render_hwpx.py 결과.hwpx --output-dir out/` (쪽별 PNG와 `out/render.json`의 `page_review`) |
| 쪽 점검만(그림 없이) | `render_hwpx.py 결과.hwpx --output-dir out/ --no-png` (`qa_hwpx.py --render out/ --no-png`) |
| 넣은 값 형광펜 확인 | `render_hwpx.py 결과.hwpx --output-dir out/ --highlight 홍길동` (`render.json`의 `highlights`) |

## 환경별 안내

| 환경 | 방법 |
|---|---|
| 셸이 있는 코딩 에이전트(Claude Code 등) | `git clone` 후 `SKILL.md`를 따른다. 제약 없음 |
| 매번 새로 받는 샌드박스 | 아래 [가벼운 클론](#가벼운-클론)으로 18 MB 대신 1 MB 안쪽만 받는다 |
| Windows(Antigravity 등) | 그대로 돈다. 한컴 한글이 있으면 렌더·변환에 한컴 COM을 쓴다. [자세히](#windows) |
| Google Gemini 웹 | 입력창 아래 `채팅 / 태스크`에서 **태스크**를 고른 뒤, 매 태스크 첫머리에 클론하고 `SKILL.md`를 읽는다(태스크마다 샌드박스가 새로 열릴 수 있음) |
| 코드 실행이 없는 채팅 | 스크립트는 못 돌린다. 규칙 문서와 템플릿을 파일로 첨부해 전달한다 |

### 가벼운 클론

저장소 전송량의 90% 넘게는 렌더·`.hwp` 변환 전용 `scripts/vendor/`(rhwp WASM과 번들 글꼴)다. 이것과 예시 미리보기 그림(`examples/previews/`)을 빼고 받는다.

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/martius-hub/hwpx-skill.git
cd hwpx-skill
git sparse-checkout set --no-cone '/*' '!/scripts/vendor/' '!/examples/previews/'
```

문서 만들기·채우기·점검은 그대로 돈다. rhwp 렌더(`render_hwpx.py`)나 rhwp 변환, 도식의 `mermaid` 블록(`scripts/vendor/mermaid`)이 필요해지면 그때 받는다(무결성은 git이 확인한다).

```sh
git sparse-checkout add scripts/vendor
```

vendor 없이 부르면 두 도구가 이 명령을 알려 주고, `convert_hwp.py`는 다른 엔진(한컴, python-hwpx, kordoc)이 있으면 그것으로 바꾼다.

### Windows

- **렌더**: `render_hwpx.py`는 `pywin32`와 한컴 한글이 있으면 한컴 COM으로 실제 렌더링하고, 없으면 rhwp WASM으로 넘어간다(`--engine auto`, 기본값). 넘어간 이유는 `render.json`의 `hancom_unavailable`에 남는다. `--engine hancom`으로 고르면 넘어가지 않고 실패로 알린다.
- **변환**: 구형 `.hwp`는 한컴 한글이 있으면 `convert_hwp.py`가 한컴 COM(`scripts/convert_hwp_hancom.ps1`)으로 바꾼다.
- **콘솔 인코딩**: 검증·점검·채우기 도구(`verify_hwpx.py`, `check_hwpx.py`, `hwpx_check.py`, `validate.py`, `gonmun_lint.py`, `slop_lint.py`, `logic_lint.py`, `budget_lint.py`, `number_lint.py`, `map_preflight.py`, `fill_cells_hwpx.py`, `fill_fields_hwpx.py`, `redact_hwpx.py`, `memo_hwpx.py`, `seal_hwpx.py`, `image_hwpx.py`, `para_hwpx.py`, `patch_hwpx.py`, `integrity.py`, `difftext.py`, `export_md.py`, `drift_check.py`, `source_check.py`, `residue_check.py`, `layout_lint.py`, `replace_font.py`, `table_flow_hwpx.py` 등 거의 모든 도구)는 화면 출력을 UTF-8로 바꾸므로 콘솔이 cp949여도 `PYTHONUTF8=1` 없이 돈다.
- **긴 경로**: 깊은 폴더(폴더 경로 약 160자 이상)에 받으면 파일 경로가 260자를 넘어 `Filename too long`으로 clone이 실패한다. `C:\work`처럼 짧은 경로에 받거나 `git -c core.longpaths=true clone --depth 1 ...`로 받는다(저장소 안 파일 경로는 가장 긴 것이 `scripts/vendor/` 아래 98자다. 가벼운 클론이면 그 밖에서 가장 긴 것).

## 의존성

채우기·편집·점검 도구 대부분은 **표준 라이브러리만으로** 돈다. 새 문서 생성·양식 치환·변환 등 일부가 lxml을 쓴다. 한 번에 설치하려면 `pip install -r requirements.txt`. 도구별 목록은 [`requirements.txt`](requirements.txt) 주석에 있다.

| 필요한 것 | 쓰는 곳 |
|---|---|
| (없음, 표준 라이브러리만) | `qa_hwpx.py`를 비롯한 점검·검수기(`drift_check.py`, `source_check.py`, `residue_check.py`, `layout_lint.py` 포함), `replace_font.py`, `table_flow_hwpx.py`, `make_hwpx_blocks.py`, `fill_cells_hwpx.py`·`fill_fields_hwpx.py`, 편집 도구(`para`·`patch`·`redact`·`memo`·`seal`·`image`), `export_md.py` 등 |
| lxml | `fill_hwpx.py`, `make_hwpx.py`, `build_hwpx.py`·`gonmun.py`, `like_hwpx.py`, `pack_hwpx.py`, `validate.py`, `finalize_hwpx.py`, `typeset.py`, `convert_hwp.py` |
| Pillow (아이콘·그림을 쓰면 resvg-py도) | 도식(`hwpx_diagrams.py`) |
| Pillow | 그림 양식 재현(`image_form.py`), 예시 미리보기 다시 만들기(`examples/make_previews.py`) |
| 한컴 한글(Windows), Node.js 18+, python-hwpx, kordoc CLI 중 하나 | `.hwp` 변환(`convert_hwp.py`) |
| kordoc CLI(선택, 설치하지 않음: `npm i -g kordoc`) | `convert_hwp.py --engine kordoc`, `source_to_hwpx.py`. 없으면 건너뛰거나 이유를 알린다 |
| python-hwpx | `hwp2hwpx.py` |
| Node.js 18+ | rhwp 페이지 렌더(`scripts/vendor/rhwp`) |
| Node.js 20+ | 도식의 Mermaid 흐름도·담당 띠 배치(`hwpx_diagrams.py`의 `mermaid` 블록, Markdown ` ```mermaid ` 펜스, `scripts/vendor/mermaid`). 어골도는 필요 없음 |
| Chromium(또는 `HWPX_CHROME`) + `pdftoppm`(Poppler) 또는 PyMuPDF | 렌더 PDF와 쪽별 PNG |
| PyMuPDF + Pillow | PDF 배치를 유지한 변환(`pdf_layout_hwpx.py`, 실험 기능) |
| resvg-py, fonttools | Chromium이 없을 때 쪽 SVG → PNG |

- **렌더 경로**: rhwp 렌더는 Chromium과 `pdftoppm`/PyMuPDF가 있으면 PDF를 거쳐 PNG를 만들고, 없거나 실패하면 resvg-py로 SVG를 바로 PNG로 바꾼다(PDF는 없음. `font-weight`만으로 굵게 적힌 바탕 계열 글자는 굵은 바탕 글꼴이 설치돼 있지 않으면 보통 굵기로 그려짐). resvg 경로는 번들 글꼴을 fonttools로 TTF로 풀어 캐시(`HWPX_FONT_CACHE`, 기본 `~/.cache/hwpx-skill/fonts`)에 둔다. 한컴 렌더도 PDF → PNG에 `pdftoppm`, 없으면 PyMuPDF를 쓴다.
- **글꼴**: 한국어 글꼴이 없는 컴퓨터에서도 바탕·궁서 계열은 RHWP Public Batang, 고딕 계열은 Pretendard, 옛한글 자모(ᄒᆞᆫ글 등)는 RHWP Old Hangul로 그리므로 따로 설치하지 않아도 된다. 모두 OFL-1.1이고 rhwp 원저장소의 파일을 바꾸지 않고 `scripts/vendor/fonts/`에 두었다(출처·라이선스는 [라이선스·출처](#라이선스출처)).
- **네트워크**: `make_hwpx.py`는 저장소의 `assets/Skeleton.hwpx`(python-hwpx 7.4.0, Apache-2.0)를 뼈대로 쓰므로 네트워크가 필요 없다.

## 참고 문서

| 문서 | 내용 |
|---|---|
| [tools.md](references/tools.md) | 도구 상세 목차. 본문은 [tools-make.md](references/tools-make.md)(예시 복제·서식 팩·유형별 생성기와 템플릿별 주의) · [tools-edit.md](references/tools-edit.md)(받은 문서 고치기) · [tools-check.md](references/tools-check.md)(점검·린트) · [tools-convert.md](references/tools-convert.md)(변환·렌더) |
| [fill.md](references/fill.md) | 양식 채우기(`fill_hwpx.py`, `fill_cells_hwpx.py`, `fill_fields_hwpx.py`, `batch_fill.py`)와 표준 기안문 서식 상세 동작 |
| [official-rules.md](references/official-rules.md) | 공문서 작성 규칙 전체, 보도자료 구조 |
| [gongmun.md](references/gongmun.md) | 기안문·가정통신문·계획서·보고서·회의록 뼈대와 명세 예시 |
| [forms.md](references/forms.md) | 서식 문서 18종(회의록·이력서·견적서·청구서·재직/경력증명서·품의서·지출결의서·출장 신청서/복명서·위임장·근로계약서·신청서·개인정보 동의서·가정통신문·보도자료·안건·대비표) 명세와 작성 규칙 |
| [make-hwpx-spec.md](references/make-hwpx-spec.md) | `make_hwpx.py`의 정식 공문·내부 보고(`doc_type`) 명세 |
| [gongmun-typography.md](references/gongmun-typography.md) | 글꼴·크기·여백·표 모양: 법정값과 실제 결재 문서 실측값, 두문·결문 표 |
| [diagrams.md](references/diagrams.md) | 도식·그래프 종류와 명세 뼈대 |
| [form-preflight.md](references/form-preflight.md) | 양식 작성 전 라벨로 주소 찾기·예산 산출근거 검산 |
| [text-review.md](references/text-review.md) | 선택 점검: 확정 문구·수정 전후 비교·참고문헌 |
| [school-worksheets.md](references/school-worksheets.md) | 수업 자료: 활동지·형성평가지 JSON 예제와 실행법 |
| [typesetting.md](references/typesetting.md) | 새로 만든 문서의 선택 자동 조판(짧은 끝 줄 자간 포함) |
| [image-form.md](references/image-form.md) | 사진·스캔으로 받은 양식을 재서 한글 표로 다시 짜고 겹쳐 맞추기 |
| [rhwp-compatibility.md](references/rhwp-compatibility.md) | 렌더링 엔진: rhwp 버전별 검증과 네이티브 CLI 호환성 |

## 예시: 기관 서식 팩

같은 과에서 낸 보고서 세 편으로 "늘 쓰는 모양"을 묶고, 그 모양으로 새 보고서를 쓴다.

<details>
<summary>1) 팩 만들기 → 2) 작성 요령 읽기 → 3) 새 문서 쓰기</summary>

**1) 팩 만들기** — 문서는 둘 이상(.hwp도 됨). `--guide` 파일은 작성 요령 끝에 덧붙는다.

```bash
python3 scripts/pack_hwpx.py build 평생학습과.kpack 1월보고.hwpx 2월보고.hwpx 3월보고.hwpx --name 평생학습과
```

```json
{
  "documents": {"문서1": "1월보고.hwpx", "문서2": "2월보고.hwpx", "문서3": "3월보고.hwpx"},
  "base": "문서2",
  "roles": {"title": "2/3", "meta": "3/3", "b1": "3/3", "b2": "3/3", "note": "3/3", "table": "3/3", "att": "3/3"},
  "missing": [], "lost_in_sample": [], "deviations": 1, "masked_in_header_footer": 2
}
```

`roles`의 `2/3`은 제목을 쓴 3편 가운데 2편이 같은 모양이라는 뜻이다. 다수 모양을 가장 많이 따르는 `문서2`가 견본의 바탕이 됐다. 파일 이름과 `문서N`의 대응은 이 출력에만 나오고 팩에는 들어가지 않는다.

**2) 작성 요령 읽기** — `--guide`는 사람이 읽는 글, 없으면 요약 JSON.

```bash
python3 scripts/pack_hwpx.py info 평생학습과.kpack --guide
python3 scripts/pack_hwpx.py info 평생학습과.kpack
```

```text
# 평생학습과 작성 요령
| 문단 | 모양 | 쓴 문서 | 같은 모양 |
| 제목 | 함초롬돋움 18pt 굵게 가운데 정렬 줄 간격 160% | 3/3 | 2/3 |
| □ 항목 | 함초롬바탕 12pt 양쪽 정렬 들여쓰기 -18pt 줄 간격 160% | 3/3 | 3/3 |
…
## 흔한 차례
제목 → 날짜·부서 줄 → □ 항목 → ㅇ 항목 → ※ 참고 → 표 → 붙임
## 날짜·붙임·끝
- 날짜: YYYY. M. D.(요일) (3편)
## 문서마다 다른 점
- 문서1 제목: 크기 16pt(다수 18pt)
```

**3) 새 문서 쓰기** — `내용.txt` 줄머리는 `like_hwpx.py`와 같다.

```bash
cat > 내용.txt <<'TXT'
# 2027년 독서 마라톤 계획
> 2027. 1. 5.(화) 평생학습과

□ (목적) 시민 독서 습관 만들기
ㅇ 대상: 시민 500명
※ 예산은 별도 보고
| 구분 | 신청 | 참여 |
| 1주차 | 10 | 9 |
| 계 | 10 | 9 |
붙임 1. 세부 계획 1부.  끝.
TXT
python3 scripts/pack_hwpx.py write 평생학습과.kpack 내용.txt 계획.hwpx
python3 scripts/qa_hwpx.py 계획.hwpx
```

머리말·꼬리말의 전화번호·전자우편·이름 같은 개인정보는 팩에서 ○ 로 가려져 있다. `check_hwpx.py`(`qa_hwpx.py`)가 '채울 곳'으로 알려 주니 결과에서 실제 값으로 바꾼다. 바탕 문서에 없는 종류(예: `Ⅰ.`)는 `missing`에 나오고, 쓰면 가까운 종류 모양으로 대신하며 알림을 띄운다.

</details>

## 저장소 구조

```
SKILL.md          스킬 정의(규칙, 요청→스크립트 라우팅, 도구 요약, 검증)
CHANGELOG.md      버전별 변경 기록
references/       도구 상세·양식 채우기·공문서 규칙·서식 문서·명세 예시·사전점검·조판·rhwp 호환성
scripts/          도구(아래 목록)
templates/        문서 양식
assets/           Skeleton.hwpx, 문제-답안지 참조 문서
examples/         활동지·형성평가지 JSON, forms/ 서식 문서 명세 18종·견적 검산·누름틀 예시 값,
                  plan/ 계획서 원고·근거 기록, previews/ 예시마다 첫 쪽 그림(make_previews.py로 다시 만듦)
tests/            회귀 테스트(python -m unittest discover -s tests)
evals/            라우팅 평가 세트(대표 요청 → 기대 도구·옵션)와 자동 채점(run_routing.py)
licenses/  THIRD_PARTY_NOTICES.md   가져온 코드의 라이선스·출처
```

<details>
<summary><code>scripts/</code> 도구 전체 목록</summary>

**만들기**

| 스크립트 | 하는 일 |
|---|---|
| `make_hwpx.py` | 새 문서 생성(고정 서식: 본문 12pt, 제목 16pt 굵게, `doc_type` 생략(기본)/formal/report, formal은 붙임이 없어도 본문 끝에 "  끝." 표시) |
| `make_hwpx_blocks.py` | 표·항목 깊이·쪽 나누기가 있는 글 문서, Markdown 원고(코드 블록, 합친 칸이 있는 HTML 표 포함), 쪽 번호·문서요지·키워드, 칸 글자색·바탕색·세로 정렬, 별표 서식 선(표준 라이브러리만) |
| `like_hwpx.py` | 예시 문서 모양 그대로 새 문서 |
| `pack_hwpx.py` | 기관 서식 팩: 문서 여러 편의 다수 모양으로 견본·작성 요령을 묶고(.kpack) 그 모양으로 새 문서 |
| `build_hwpx.py` | 템플릿 + XML 오버라이드로 문서 조립(본문 없는 서식 폴더는 빈 문서를 만들지 않고 멈춤) |
| `hwpx_diagrams.py` | 도식·그래프 문서 생성(명시 요청 시에만). 엔진 블록 118개(`--parts`), 차례 쪽 번호 채우기(`--toc-pages`), Mermaid 흐름도·담당 띠(스윔레인)·어골도를 한글 도형으로(`mermaid` 블록, 흐름도는 Node.js 20+) |
| `mermaid_layout.mjs`·`mermaid_hwpx.py` | `mermaid` 블록의 배치(Mermaid 13.0.0, `scripts/vendor/mermaid`), 담당 띠 배치·어골도 읽기, 한글 도형 그리기(`make_hwpx_blocks.py`의 ` ```mermaid ` 펜스도) |
| `typeset.py` | 새로 만든 문서의 선택 자동 조판(짧은 끝 줄은 자간을 조금 줄이거나 늘려 맞춤) |
| `gonmun.py` · `yoyak.py` · `geomto.py` · `build_problem_answer_sheet.py` | 양식별 문서 생성기 |

**채우기·고치기**

| 스크립트 | 하는 일 |
|---|---|
| `fill_hwpx.py` | 양식 빈칸 채우기(원본 불변, 런 분할·빈칸 컨트롤 무관, 치환 사전검증 게이트, `occurrence`·`expect`로 같은 글자 중 하나만, `--mask-values`, 미리보기 갱신) |
| `fill_cells_hwpx.py` | 표 칸·문단을 주소(S0.T1.R2.C1)로 채우기(inspect는 묶음 빈칸·탭 뒤 글까지 보여 줌, 실패 시 저장 안 함, 표준 라이브러리만) |
| `form_review.py` | 채운 양식의 남은 빈칸을 필수(`*` 범례·"필수")·직접 기입(서명·날인)·그 밖으로 나누고, `--origin`이면 서명란에 들어간 글을 알림(`qa_hwpx.py --origin`이 부름) |
| `fill_fields_hwpx.py` | 누름틀(클릭하여 입력)을 이름으로 채우기(실패 시 저장 안 함, 표준 라이브러리만) |
| `batch_fill.py` | 명단(엑셀·CSV·JSONL) 한 줄마다 양식 한 부씩 채우기, `--merge`로 인쇄용 한 파일(표준 라이브러리만) |
| `hwpx_merge.py` | 같은 양식에서 나온 문서 여러 개를 구역으로 이어 붙이기(표준 라이브러리만) |
| `map_preflight.py` | 치환 맵 사전검증(안 맞을 키·헷갈리는 키·잔여 플레이스홀더 탐지) |
| `para_hwpx.py` | 같은 기호 문단을 본떠 문단 더하기·지우기(표·그림을 품은 문단은 바깥 글만 비움) |
| `patch_hwpx.py` | 견본을 주소 표지 단 글로 뽑아 고친 뒤 되돌려 넣기(바뀐 조각만, 표준 라이브러리만) |
| `redact_hwpx.py` | 개인정보를 서식 그대로 가린 사본(주민·전화·전자우편·카드·계좌·여권·면허·사업자, `--rules crn`으로 법인번호, `--names`면 이름·주소, `--strip-exif`면 사진의 EXIF·GPS) |
| `memo_hwpx.py` | 문구에 한글 메모 달기, 공문 표기·AI 문체 지적을 메모로 단 검토본(`--lint`) |
| `seal_hwpx.py` | "(인)" 자리에 도장·서명 그림을 글 앞 개체로 놓기(표·쪽이 늘지 않음) |
| `image_hwpx.py` | 문서 안 그림 목록·바꾸기(틀 유지, 원본 크기·자르기 맞춤) |
| `replace_font.py` | 글꼴을 이름으로 바꾼 사본(header.xml만 고침, `--hangul-only`로 한컴 전용 글꼴을 함초롬 계열로) |
| `table_flow_hwpx.py` | 받은 문서의 글자처럼 취급 표를 흐름 표로(쪽에서 나뉨·머리 행 반복, 고른 표만, 표 글자·서식 그대로) |
| `fix_namespaces.py` | 템플릿 XML 네임스페이스 접두어 정규화(ns0 → hp 등) |

**검증·검수**

| 스크립트 | 하는 일 |
|---|---|
| `qa_hwpx.py` | verify + check(+선택 점검)를 한 번에, JSON 보고서 하나로(표준 라이브러리만) |
| `verify_hwpx.py` | 패키지·XML 검증(표준 라이브러리만) |
| `check_hwpx.py` | 서식 번호 참조·표 칸 수·남은 ○○, 깨진 패키지, 채우지 않은 `{{…}}`는 오류, 대체텍스트 없는 그림·도형 알림(표준 라이브러리만) |
| `drift_check.py` | 채운 결과를 원본과 견줘 늘어난 줄·칸 높이를 어림하고 다음 쪽으로 밀릴지 알림(`qa_hwpx.py --origin`이 부름) |
| `residue_check.py` | 본문·표·머리말·누름틀·문서 정보·미리보기 글까지 예시 값·작년 문구가 남았는지 찾기 |
| `layout_lint.py` | 읽기 어려운 표·문단 구조 힌트(합친 칸 과다·빈 줄 연속·한컴 전용 글꼴 등, `qa_hwpx.py --review`가 부름) |
| `source_check.py` | 계획서 원고의 REF·D 근거 번호를 근거 기록과 맞추고, 보낼 원고에서 표시를 지움 |
| `integrity.py` | 고친 결과를 원본과 견주는 저장 무결성 검사(채우기·편집 도구가 저장 직후 호출) |
| `validate.py` | HWPX 구조 검증(선택: 레이아웃·한컴 검사) |
| `finalize_hwpx.py` | 생성·치환 후 최종 품질 점검(구조/레이아웃/표기), `--repair-package`로 빠진 구성 파일·문서 정보 보정 |
| `hwpx_check.py` | 점검 스위트(구조/수치/개인정보/공문서 표기) |
| `gonmun_lint.py` | 공문서 작성법 자동 검수(2025 행정업무운영 편람 기준, 요일·금액 한글 병기·맞춤법, 옛 규정 이름, 문서요지·키워드, 개인정보 동의서 고지 4항목) |
| `munche_lint.py` | 개조식 보고서 원고 문체 검수(마크다운 목록과 □ ○ ❍ ⇒ 부호 줄을 함께 읽고, 따옴표·괄호 안과 코드 펜스는 빼고, 부호 줄로 된 `>` 성과 요약 상자는 리드문 규칙 밖) |
| `slop_lint.py` | 윤문 검수: 생성형 AI 문체 상투어 |
| `logic_lint.py` | 구성 검수: 왜 → 무엇을 → 어떻게, 문제점↔방안 짝, 기대효과 목표치 |
| `budget_lint.py` | 산출근거 식(단가 × 수량 = 금액)·표 합계 재계산, 외화·증감 기준 표기 |
| `number_lint.py` | 본문 수치 ↔ 표 수치 대조 |
| `budget_basis.py` | 예산 산출근거 검산(단가 × 수량 × 기간, 공급가액·부가세·총액) |
| `check_locked.py` · `difftext.py` · `check_refs.py` | 확정 문구 누락·변경 / 수정 전후 비교표 / 본문 인용과 참고문헌 대조 |
| `check_terms.py` | 한 문서 안의 용어 흔들림(용어 묶음 JSON)과 띄어쓰기 흔들림 |

**변환·렌더**

| 스크립트 | 하는 일 |
|---|---|
| `convert_hwp.py` | .hwp → .hwpx(`--engine auto`: 한컴 → python-hwpx → kordoc → rhwp. kordoc은 설치돼 있을 때만, `KORDOC_OFFLINE=1`로 부름) |
| `hwp2hwpx.py` | .hwp → .hwpx(python-hwpx 엔진) |
| `convert_hwp_hancom.ps1` | Windows 한컴 COM 변환(`convert_hwp.py`가 부름, 폴더 일괄 변환은 직접 실행) |
| `export_md.py` | .hwpx → Markdown(제목·항목 깊이·합친 칸 표·그림 대체텍스트, `--memos`, 다시 `make_hwpx_blocks.py`로 되돌릴 수 있음) |
| `source_to_hwpx.py` | PDF·DOCX·XLSX·스캔 그림 → Markdown 원고 → .hwpx(내용만. kordoc CLI가 있을 때만, OCR 사용·가려진 글 표시) |
| `pdf_layout_hwpx.py` | 글자·선·색이 살아 있는 PDF → 배치를 유지한 .hwpx(실험 기능. PyMuPDF·Pillow가 있을 때만, 스캔은 안 됨) |
| `pdf_layout_read.py` | PDF 한 쪽을 글자·선·채움·그림으로 읽는 모듈(`pdf_layout_hwpx.py`가 씀) |
| `pdf_covered.py` | PDF에서 불투명한 그림·채움에 가려 보이지 않는 글 찾기(PyMuPDF가 있을 때만, `source_to_hwpx.py`가 부름) |
| `pdf_compare.py` | PDF 원본과 결과 .hwpx의 글자 대조: 빠진·더해진 글자, 쪽 수(PyMuPDF가 있을 때만, `qa_hwpx.py --source-pdf`가 부름) |
| `kordoc_bridge.py` | 설치된 kordoc CLI 찾기(`KORDOC_BIN` → PATH → `npx --no`, 내려받지 않음) |
| `render_hwpx.py` | 페이지 렌더(한컴 → PDF/PNG, 없으면 rhwp SVG/PNG/PDF, `--no-png`면 쪽 점검만) |
| `image_form.py` | 양식 그림에서 선·칸 크기 재기, 대상 그림과 렌더를 겹쳐 어긋남 재기 |
| `highlight.py` | 렌더 쪽 그림에 찾을 글 형광펜(`render_hwpx.py --highlight`가 호출) |
| `page_review.py` | 렌더된 페이지 사실 추출(채움률·하단 여백·꼬리 줄, 쪽 끝 제목·통째로 밀린 표·쪽 번호 없음 알림) |
| `rhwp_render.mjs` · `rhwp_convert.mjs` | rhwp WASM 렌더·변환 래퍼(node) |

**내부 라이브러리·번들**

- `hwpx_helpers.py`, `hwpx_common.py`, `glyph_width.py`, `zip_gate.py`, `hwpx_edit.py`, `pii_rules.py`, `pii_names.py`, `pii_table.py`, `pua.py`, `photo_meta.py`(사진 EXIF·GPS 떼기, `redact_hwpx.py --strip-exif`), `toc_pages.py`(차례 쪽 번호, `hwpx_diagrams.py --toc-pages`), `document_model.py`, `doc_lines.py`(문서 줄 읽기와 지적의 블록 주소), `atomic_io.py`, `typeset_checks.py`, `review_text.py`, `package_inspection.py`, `hancom_worker.py`, `hwpx_export_patch.py`
- `vendor/rhwp/` — rhwp 0.9.3 WASM 렌더러·변환기
- `vendor/fonts/` — 렌더용 대체 글꼴 RHWP Public Batang·Pretendard·나눔명조 Bold·RHWP Old Hangul(OFL-1.1)
- `gosu/` — hangeul-gosu에서 가져온 도식 엔진·점검 도구(`engine/`, `presets/`, `template/`, `tools/`)

</details>

<details>
<summary><code>templates/</code> 양식 목록</summary>

| 폴더·파일 | 내용 |
|---|---|
| `base/` | 모든 양식이 깔고 쓰는 빈 문서 바탕(`build_hwpx.py`가 사용, `--template`로 고르지 않음) |
| `gonmun2025/` | 기안문 양식(`{{…}}` 자리 표시, `gonmun.py`도 이 서식을 씀) |
| `gonmun/` | 옛 꼴 기안문(수 신 :, - 아 래 -). 받은 문서가 그 꼴일 때만 |
| `minutes/` `report/` `proposal/` | 회의록·보고서·사업 계획 양식(`{{…}}` 자리 표시) |
| `yoyak/` `geomto/` | 요약보고·기본계획 서식(header.xml)만. `yoyak.py`·`geomto.py`로 만듦 |
| `press-release.hwpx` | 보도자료 견본(글은 `{{…}}` 자리 표시, 로고 자리는 회색 빈 그림) |
| `plan-book.hwpx` | 표지·목차·Ⅰ~Ⅴ장으로 된 계획서 책자 견본(17쪽, 글은 `○○` 자리 표시, 로고 자리는 회색 그림) |
| `brief-table.hwpx` | 표 위주 한 쪽 현황 보고 견본(`○○` 자리 표시) |
| `standard-forms/` | 누름틀이 든 표준 일반기안문·간이기안문(`fill_fields_hwpx.py`로 채움, 일반기안문 붙임 칸에는 붙임 줄 전체를 넣음) |

</details>

테스트는 `python -m unittest discover -s tests`. Node가 있으면 서식 예시 18종의 렌더 쪽 수도 고정해 본다. SKILL.md의 라우팅 표를 고쳤으면 [라우팅 평가 세트](evals/routing.md)의 요청 29개로 고른 도구·옵션을 확인한다. `python3 evals/run_routing.py`가 Claude Code CLI(`claude -p`)로 모델에 돌려 채점한다(29건 87점 만점, `--skill 다른판.md`로 두 판 견주기).

## 라이선스·출처

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.

| 가져온 곳 | 라이선스 | 이 저장소에서 |
|---|---|---|
| [hangeul-gosu](https://github.com/yoorrard/hangeul-gosu) v3.9.0 | MIT | `scripts/gosu/` |
| [jkf87/hwpx-skill](https://github.com/jkf87/hwpx-skill) | MIT | 렌더·변환·린트·템플릿 도구 상당수, `templates/`, `assets/problem-answer-reference.hwpx` |
| [kordoc](https://github.com/chrisryugj/kordoc) | MIT | 윤문·구성·예산·수치 검수, 가리기, 메모·도장·그림 등(TypeScript 규칙을 Python으로 옮김) |
| claw-hwp(kordoc을 거쳐) | MIT | `seal_hwpx.py`의 도장 그림 속성 조합 |
| [python-hwpx](https://github.com/airmang/python-hwpx) 7.4.0 | Apache-2.0 | `assets/Skeleton.hwpx` |
| [rhwp](https://github.com/edwardkim/rhwp) | MIT | `scripts/vendor/rhwp/`(0.9.3 WASM), `templates/standard-forms/` |
| [Mermaid](https://github.com/mermaid-js/mermaid) 13.0.0 | MIT | `scripts/vendor/mermaid/`(흐름도 배치 번들, 바꾸지 않음) |
| 행정안전부 보도자료 | 공공누리 제1유형 | `templates/press-release.hwpx`(모양만) |
| RHWP Public Batang · Pretendard · 나눔명조 Bold · RHWP Old Hangul | OFL-1.1 | `scripts/vendor/fonts/` |

<details>
<summary>항목별 상세</summary>

- `scripts/gosu/` 아래 엔진·도구는 [hangeul-gosu](https://github.com/yoorrard/hangeul-gosu) v3.9.0(MIT License)과 같다(v3.8.0에서 가져왔고, v3.9.0은 렌더러 준비만 바뀌어 가져온 파일에 차이가 없다). 저작권은 원저작자에게 있으며 라이선스 전문은 `scripts/gosu/LICENSE`를 따른다.
- 치환 사전검증·렌더 검증·변환·린트·템플릿 도구 상당수(`map_preflight.py`, `build_hwpx.py`, `validate.py`, `finalize_hwpx.py`, `fix_namespaces.py`, `render_hwpx.py`, `page_review.py`, `convert_hwp.py`, `gonmun_lint.py`, `munche_lint.py`, 양식별 생성기와 관련 라이브러리)와 `templates/`, `assets/problem-answer-reference.hwpx`는 [jkf87/hwpx-skill](https://github.com/jkf87/hwpx-skill)(MIT License, Copyright (c) 2026 jkf87)에서 가져왔다. 라이선스 전문은 `licenses/jkf87-hwpx-skill-LICENSE.txt`, 가져온 항목·제외 항목·수정 내역은 `THIRD_PARTY_NOTICES.md`에 있다.
- 윤문·구성·예산·수치 검수(`slop_lint.py`, `logic_lint.py`, `budget_lint.py`, `number_lint.py`), `gonmun_lint.py`의 보탠 규칙과 낱말표, 생성기의 묶음 빈칸 규칙, `fill_cells_hwpx.py preview`의 라벨 정규화, `fill_fields_hwpx.py`의 누름틀 처리, `scripts/gosu/tools/check_privacy.py`의 번호 무늬 일부, `redact_hwpx.py`·`pii_rules.py`·`pii_names.py`·`pii_table.py`의 가리기(이름·주소 포함), `integrity.py`의 저장 무결성 검사, `para_hwpx.py`의 문단 더하기·지우기, `references/gongmun-typography.md`·`references/form-preflight.md`의 서식 수치와 양식 판독 사례, `memo_hwpx.py`의 메모, `seal_hwpx.py`의 도장 배치, `image_hwpx.py`의 그림 바꾸기, `fill_cells_hwpx.py`의 행 더하기, `make_hwpx_blocks.py`의 붙여 넣은 원고 정리, `pua.py`의 한컴 기호 표는 [kordoc](https://github.com/chrisryugj/kordoc)(MIT License, Copyright (c) 2026 chrisryugj)의 TypeScript 규칙을 Python으로 옮긴 것이다. 라이선스 전문은 `licenses/kordoc-LICENSE.txt`, 항목별 출처는 `THIRD_PARTY_NOTICES.md`에 있다.
- `seal_hwpx.py`의 글 앞 그림 속성 조합은 kordoc이 claw-hwp(MIT License, Copyright (c) 2026 DoHyun468)에서 옮긴 것을 다시 옮겼다. 라이선스 전문은 `licenses/claw-hwp-LICENSE.txt`.
- `templates/press-release.hwpx`는 공공누리 제1유형(출처표시) 행정안전부 보도자료에서 모양만 남긴 견본이다. 글은 모두 자리 표시로, 공공누리 대상이 아닌 상징·슬로건 등 그림은 회색 빈 그림으로 바꿨다(`THIRD_PARTY_NOTICES.md`).
- `assets/Skeleton.hwpx`는 [python-hwpx](https://github.com/airmang/python-hwpx) 7.4.0의 뼈대 파일 그대로이며(Apache-2.0, Copyright 2025-2026 airmang), 라이선스와 NOTICE는 `licenses/python-hwpx-LICENSE.txt`, `licenses/python-hwpx-NOTICE.txt`에 있다.
- `templates/standard-forms/`의 일반기안문·간이기안문 서식과 `examples/forms/gian*-fields.json` 예시 값은 [rhwp](https://github.com/edwardkim/rhwp)(MIT License, Copyright 2025-2026 Edward Kim)의 표준 기안문 자산으로, kordoc 저장소를 거쳐 가져왔다. 일반기안문은 붙임 칸 뒤 고정 글 "1부.  끝."을 빼 붙임 줄 전체를 칸 값으로 받게 고쳤다(`THIRD_PARTY_NOTICES.md`). 라이선스 전문은 `licenses/rhwp-forms-LICENSE.txt`.
- `scripts/vendor/rhwp/`는 rhwp 0.9.3의 WASM 빌드(npm `@rhwp/core`)로, 라이선스는 `scripts/vendor/rhwp/LICENSE`, WASM에 들어간 서드파티 고지는 `scripts/vendor/rhwp/notices/`를 따른다. 다만 이 WASM과 저장소에 들어 있지 않은 Cafe24 써라운드·슈퍼매직, 해피니스 산스 글꼴의 라이선스 PDF 3개(약 4 MB)는 뺐다. `notices/` 안의 `font-notices.json`·`THIRD_PARTY_LICENSES.md`가 가리키는 이 PDF들은 rhwp 원저장소에서 볼 수 있다.
- `scripts/vendor/fonts/RHWPPublicBatang-Regular.woff2`는 googlefonts/batang의 바탕 호환 글꼴을 rhwp가 이름만 바꿔 WOFF2로 만든 것으로, OFL-1.1(`scripts/vendor/fonts/RHWPPublicBatang-OFL.txt`)을 따른다. `scripts/vendor/fonts/Pretendard-Regular.woff2`·`Pretendard-Bold.woff2`는 Pretendard 공식 배포 파일 그대로이며 OFL-1.1(`scripts/vendor/fonts/Pretendard-OFL.txt`, 예약 글꼴 이름 Pretendard)을 따른다. `scripts/vendor/fonts/NanumMyeongjo-Bold.woff2`는 굵은 바탕 글자용으로, 나눔명조 Bold 공식 TTF를 rhwp가 바꾸지 않고 WOFF2로만 압축한 것이며 OFL-1.1(`scripts/vendor/fonts/NanumMyeongjo-OFL.txt`, 예약 글꼴 이름 Nanum·NanumMyeongjo 등)을 따른다. `scripts/vendor/fonts/RHWPOldHangul-Regular.woff2`는 옛한글 자모·합자용으로, Adobe Source Han Serif K에서 옛한글 부분만 뽑아 rhwp가 이름을 `RHWP Old Hangul`로 바꾼 것이며 OFL-1.1(`scripts/vendor/fonts/SourceHanSerifK-OFL.txt`, 예약 글꼴 이름 Source)을 따른다. 바탕 호환 글꼴 이름의 "Batang", 옛한글 글꼴 원본 이름의 "Source"는 예약 글꼴 이름이라 rhwp가 바꾼 이름(`RHWP Public Batang`·`RHWP Old Hangul`)을 그대로 쓴다.
- `drift_check.py`, `image_form.py`, `source_check.py`, `typeset.py`의 끝 줄 자간, `make_hwpx_blocks.py`의 표 앞뒤 간격, `page_review.py`의 쪽 맞춤 알림, 예시 미리보기는 [hwpx-docs](https://github.com/BlackBuddle/hwpx-docs)(AGPL-3.0)의 착상만 빌려 새로 썼다. 코드·글은 가져오지 않았다(`THIRD_PARTY_NOTICES.md`).
- hangeul-gosu에서 가져오지 않은 부분(렌더러·쪽 채움과 그 준비 도구 `setup_renderer`, 그림 생성, MCP 서버, 활동지 설계서, extract.py)과 선별 이유는 커밋 기록과 `scripts/gosu/README.md`에 있다.

</details>
