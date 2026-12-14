# hwpx-skill

한컴 한글에서 열리는 진짜 `.hwpx` 문서를 만들고, 받은 양식을 채우고, 문서를 점검하고, 편집 가능한 도식·그래프를 넣는 스킬.

## 환경별 사용 안내

### 셸/터미널이 있는 코딩 에이전트 (Claude Code 등)

저장소를 `git clone`한 뒤 `SKILL.md`를 따르면 된다. 별도 제약은 없다.

### 가벼운 클론 (매번 새로 받는 샌드박스)

저장소 전송량의 95%는 렌더·`.hwp` 변환 전용 `scripts/vendor/`(rhwp WASM과 번들 글꼴)다. 매 태스크마다 새로 받는 환경에서는 이것을 빼고 받으면 약 17 MB 대신 1 MB 안쪽만 받는다.

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/martius-hub/hwpx-skill.git
cd hwpx-skill
git sparse-checkout set --no-cone '/*' '!/scripts/vendor/'
```

문서 만들기·채우기·점검은 그대로 돈다. rhwp 렌더(`render_hwpx.py`)나 rhwp 변환이 필요해지면 `git sparse-checkout add scripts/vendor`로 그때 받는다(무결성은 git이 확인한다). vendor 없이 부르면 두 도구가 이 명령을 알려 주고, `convert_hwp.py`는 다른 엔진(한컴, python-hwpx)이 있으면 그것으로 바꾼다.

### Windows 환경 (Antigravity 등)

`render_hwpx.py`는 `pywin32`와 한컴 한글이 있으면 한컴 COM으로 실제 렌더링하고, 없으면 `rhwp` WASM으로 폴백한다(`--engine auto`, 기본값). `pywin32`만 있고 한컴 한글이 없는 Windows에서도 rhwp로 넘어가며, 결과 `render.json`의 `hancom_unavailable`에 이유가 남는다. `--engine hancom`으로 직접 고르면 넘어가지 않고 실패로 알린다. 구형 `.hwp`는 `convert_hwp.py`가 한컴 한글이 있으면 한컴 COM(`scripts/convert_hwp_hancom.ps1`)으로 바꾼다(`--engine auto`, 기본값). 검증·점검 도구(`verify_hwpx.py`, `check_hwpx.py`, `hwpx_check.py`, `validate.py`, `gonmun_lint.py`, `slop_lint.py`, `logic_lint.py`, `budget_lint.py`, `number_lint.py`, `map_preflight.py`, `fill_cells_hwpx.py`, `fill_fields_hwpx.py`, `redact_hwpx.py`, `memo_hwpx.py`, `seal_hwpx.py`, `image_hwpx.py`, `para_hwpx.py`, `patch_hwpx.py`, `integrity.py`, `difftext.py`, `export_md.py`)는 화면 출력을 UTF-8로 바꾸므로 콘솔이 cp949여도 `PYTHONUTF8=1` 없이 돈다.

Windows에서 깊은 폴더(전체 경로 약 180자 이상)에 받으면 git 내부 파일(`.git/objects/pack/pack-<해시>.keep`, 저장소 폴더 기준 약 80자) 경로가 260자를 넘어 `Filename too long`으로 clone이 실패한다. `C:\work`처럼 짧은 경로에 받거나 `git -c core.longpaths=true clone --depth 1 ...`로 받는다(저장소 안 파일 경로는 가장 긴 것이 44자다).

### 코드 실행이 없는 채팅 전용 환경

스크립트는 실행할 수 없으므로, 파일 첨부로 규칙 문서와 템플릿을 전달하는 방식만 가능하다.

### Google Gemini 웹

일반 채팅에서는 이 저장소의 스크립트를 실행할 수 없다. 입력창 아래 `채팅 / 태스크` 토글에서 **태스크**를 선택하고 시작한다.

태스크 모드에서는 `git clone`을 바로 실행할 수 있다. 태스크마다 샌드박스가 새로 열릴 수 있으므로 이전 태스크의 파일에 의존하지 말고, 매 태스크 첫머리에 저장소를 클론한 뒤 `SKILL.md`를 읽는다.

```sh
git clone --depth 1 https://github.com/martius-hub/hwpx-skill.git
cd hwpx-skill
```

## 참고 문서

`SKILL.md`는 꼭 필요한 것만 담고, 세부 내용은 `references/`에 있다.

| 문서 | 내용 |
|---|---|
| [tools.md](references/tools.md) | 점검·변환·예시 복제·렌더·린트, 공문서 유형별 생성기와 템플릿별 주의 |
| [fill.md](references/fill.md) | 양식 채우기(`fill_hwpx.py`, `fill_cells_hwpx.py`, `fill_fields_hwpx.py`)와 표준 기안문 서식 상세 동작 |
| [official-rules.md](references/official-rules.md) | 공문서 작성 규칙 전체, 보도자료 구조 |
| [gongmun.md](references/gongmun.md) | 기안문·가정통신문·계획서·보고서·회의록 뼈대와 명세 예시 |
| [forms.md](references/forms.md) | 서식 문서 15종(회의록·이력서·견적서·청구서·재직/경력증명서·품의서·지출결의서·출장 신청서/복명서·위임장·근로계약서·신청서·개인정보 동의서·가정통신문) 명세와 작성 규칙 |
| [make-hwpx-spec.md](references/make-hwpx-spec.md) | `make_hwpx.py`의 정식 공문·내부 보고(`doc_type`) 명세 |
| [gongmun-typography.md](references/gongmun-typography.md) | 글꼴·크기·여백·표 모양: 법정값과 실제 결재 문서 실측값, 두문·결문 표 |
| [diagrams.md](references/diagrams.md) | 도식·그래프 종류와 명세 뼈대 |

선택 점검: [확정 문구·수정 전후 비교·참고문헌](references/text-review.md).

양식 작성 전에 [라벨로 주소 찾기·예산 산출근거 검산](references/form-preflight.md).

수업 자료: [활동지·형성평가지 JSON 예제와 실행법](references/school-worksheets.md).

새로 만든 문서의 [선택 자동 조판](references/typesetting.md).

렌더링 엔진: [rhwp 버전별 검증과 네이티브 CLI 호환성](references/rhwp-compatibility.md).

## 구조

```
SKILL.md                  스킬 정의(규칙, 요청→스크립트 라우팅, 도구 요약, 검증). 상세는 references/
scripts/
  make_hwpx.py            새 문서 생성(고정 서식: 본문 12pt, 제목 16pt 굵게, doc_type 생략(기본)/formal/report, formal은 붙임이 없어도 본문 끝에 "  끝." 표시)
  fill_hwpx.py            양식 빈칸 채우기(원본 불변, 런 분할·빈칸 컨트롤 무관, 치환 사전검증 게이트, occurrence·expect로 같은 글자 중 하나만, --mask-values, 미리보기 갱신)
  make_hwpx_blocks.py     표·항목 깊이·쪽 나누기가 있는 글 문서 생성, Markdown 원고도 받음(``` ·~~~ 코드 블록), 쪽 번호·문서요지·키워드(summary·keywords 또는 요지·키워드 키), 칸 글자색·바탕색·세로 정렬, 별표 서식 선(표준 라이브러리만)
  export_md.py            .hwpx → Markdown(제목·항목 깊이·합친 칸 표·그림 대체텍스트, --memos면 한글 메모 절, 다시 make_hwpx_blocks로 되돌릴 수 있음, 표준 라이브러리만)
  fill_cells_hwpx.py      표 칸·문단을 주소(S0.T1.R2.C1)로 채우기(inspect는 묶음 빈칸·탭 뒤 글까지 보여 줌, 표준 라이브러리만, 실패 시 저장 안 함, 미리보기 갱신)
  fill_fields_hwpx.py     누름틀(클릭하여 입력)을 이름으로 채우기(표준 라이브러리만, 실패 시 저장 안 함, 미리보기 갱신)
  redact_hwpx.py          개인정보를 서식 그대로 가린 사본(주민·전화·전자우편·카드·계좌·여권·면허·사업자, 법인번호는 --rules crn, --names면 이름·주소, 본문이 그대로일 때 옛 미리보기 글도 가림, 다시 검사)
  memo_hwpx.py            문구에 한글 메모 달기, 공문 표기·AI 문체 지적을 메모로 단 검토본(--lint)
  seal_hwpx.py            "(인)" 자리에 도장·서명 그림을 글 앞 개체로 놓기(표·쪽이 늘지 않음)
  image_hwpx.py           문서 안 그림 목록·바꾸기(틀 유지, 원본 크기·자르기 맞춤)
  integrity.py            고친 결과를 원본과 견주는 저장 무결성 검사(채우기·편집 도구가 저장 직후 호출)
  check_hwpx.py           서식 번호 참조·표 칸 수·남은 ○○ 목록(빈 ZIP·깨진 mimetype·칸 주소 없는 표도 오류로 보고), 채우지 않은 템플릿 자리 {{…}}는 오류, 대체텍스트 없는 그림·도형 알림(표준 라이브러리만)
  verify_hwpx.py          패키지·XML 검증(표준 라이브러리만)
  qa_hwpx.py              verify+check(+선택 점검)를 한 번에 돌려 JSON 보고서 하나로(표준 라이브러리만)
  hwpx_diagrams.py        도식·그래프 문서 생성(명시 요청 시에만)
  hwpx_check.py           점검 스위트(구조/수치/개인정보/공문서 표기)
  hwp2hwpx.py             구형 .hwp → .hwpx 변환(python-hwpx; convert_hwp.py --engine python-hwpx와 같은 엔진)
  like_hwpx.py            예시 문서 모양 그대로 새 문서
  pack_hwpx.py            기관 서식 팩: 문서 여러 편의 다수 모양으로 견본·작성 요령을 묶고(.kpack) 그 모양으로 새 문서
  para_hwpx.py            있는 문서에 같은 기호 문단을 본떠 문단 더하기·지우기(표·그림을 품은 문단은 바깥 글만 비우고 표 칸 글은 둠)
  patch_hwpx.py           견본 문서를 주소 표지 단 글로 뽑아 고친 뒤 되돌려 넣기(글 수정은 바뀐 조각만, 칸 수정, 문단 더하기·지우기는 para_hwpx로, 표준 라이브러리만)
  map_preflight.py        치환 맵 사전검증(채우기 전에 안 맞을 키·헷갈리는 키·잔여 플레이스홀더 탐지)
  build_hwpx.py           템플릿 + XML 오버라이드로 문서 조립(본문 없는 서식 폴더는 빈 문서를 만들지 않고 멈춤)
  validate.py             HWPX 구조 검증(선택: 레이아웃·한컴 검사)
  finalize_hwpx.py        생성·치환 후 최종 품질 점검(구조/레이아웃/표기)
  fix_namespaces.py       템플릿 XML 네임스페이스 접두어 정규화(ns0 → hp 등)
  render_hwpx.py          페이지 렌더링(한컴 있으면 한컴 PDF, pdftoppm 또는 PyMuPDF 있으면 PNG까지; 없으면 rhwp SVG와 PNG(Chromium 있으면 PDF도, 없으면 resvg로 PNG), 번들 글꼴도 한국어 글꼴도 없으면 warnings로 안내)
  highlight.py            렌더 쪽 그림에 찾을 글을 형광펜으로 칠하기(render_hwpx.py --highlight가 호출)
  page_review.py          렌더된 페이지 사실 추출(채움률·하단 여백·꼬리 줄; render_hwpx.py가 호출)
  typeset.py              새로 만든 문서의 선택 자동 조판
  check_locked.py         확정 문구 누락·변경 점검
  difftext.py             두 판의 글 수정 전후 비교표
  check_refs.py           본문 인용과 참고문헌 대조
  budget_basis.py         예산 산출근거 검산(단가 × 수량 × 기간, 공급가액·부가세·총액)
  convert_hwp.py          .hwp → .hwpx 변환(--engine auto: 한컴 → rhwp → python-hwpx)
  gonmun_lint.py          공문서 작성법 자동 검수(2025 행정업무운영 편람 기준, 요일·금액 한글 병기·맞춤법 대조, 옛 규정 이름, 문서요지·키워드, 개인정보 동의서 고지 4항목)
  munche_lint.py          개조식 보고서 원고 문체 검수
  slop_lint.py            윤문 검수: 생성형 AI 문체 상투어(결론적으로·획기적·만족도 향상 등)
  logic_lint.py           구성 검수: 보고서·계획서의 왜 → 무엇을 → 어떻게, 문제점↔방안 짝, 기대효과 목표치
  budget_lint.py          원고·문서 안 산출근거 식(단가 × 수량 = 금액)·표 합계 재계산, 외화·증감 기준 표기
  number_lint.py          본문 수치 ↔ 표 수치 대조(확인 목록)
  gonmun.py / yoyak.py / geomto.py / build_problem_answer_sheet.py  양식별 문서 생성기
  hwpx_helpers.py / hwpx_common.py / hwpx_edit.py / pii_rules.py / pii_names.py / pua.py / document_model.py / doc_lines.py / atomic_io.py /
  typeset_checks.py / review_text.py / package_inspection.py /
  hancom_worker.py / hwpx_export_patch.py   내부 라이브러리
  rhwp_render.mjs / rhwp_convert.mjs   rhwp WASM 렌더·변환 래퍼(node)
  convert_hwp_hancom.ps1               Windows 한컴 COM .hwp → .hwpx 변환(convert_hwp.py가 부름, 폴더 일괄 변환은 직접 실행)
  vendor/rhwp/            rhwp 0.9.2 WASM 렌더러·변환기(아래 라이선스 참조)
  vendor/fonts/           렌더용 대체 글꼴 RHWP Public Batang·Pretendard·나눔명조 Bold(OFL-1.1)
  gosu/                   hangeul-gosu에서 가져온 도식 엔진·점검 도구(아래 라이선스 참조)
    engine/  presets/  template/  tools/  LICENSE  README.md
templates/
  base/                   모든 양식이 깔고 쓰는 빈 문서 바탕(build_hwpx.py가 사용, --template로 고르지 않음)
  gonmun2025/             기안문 양식({{…}} 자리 표시, gonmun.py도 이 서식을 씀)
  gonmun/                 옛 꼴 기안문(수 신 :, - 아 래 -). 받은 문서가 그 꼴일 때만
  minutes/ report/ proposal/   회의록·보고서·사업 계획 양식({{…}} 자리 표시)
  yoyak/ geomto/          요약보고·기본계획 서식(header.xml)만. yoyak.py·geomto.py로 만듦
  press-release.hwpx      보도자료 견본(글은 {{…}} 자리 표시, 로고 자리는 회색 빈 그림)
  standard-forms/         누름틀이 든 표준 일반기안문·간이기안문 서식(fill_fields_hwpx.py로 채움, 일반기안문 붙임 칸에는 붙임 줄 전체를 넣음)
assets/
  problem-answer-reference.hwpx   문제-답안지 참조 문서
references/               도구 상세·양식 채우기·공문서 규칙·서식 문서·명세 예시·사전점검·글 점검·조판·rhwp 호환성
examples/                 활동지·형성평가지 JSON 예제
  forms/                  서식 문서 명세 15종(회의록·이력서·견적서·청구서·재직/경력증명서·품의서·지출결의서·출장 신청서/복명서·위임장·근로계약서·신청서·개인정보 동의서·가정통신문), 견적 검산 예시, 표준 기안문 누름틀 예시 값
tests/                    회귀 테스트(python -m unittest discover -s tests). Node가 있으면 서식 예시 15종의 렌더 쪽 수도 고정해 본다
licenses/  THIRD_PARTY_NOTICES.md   가져온 코드의 라이선스·출처
```

## 사용법 요약

| 일 | 명령 |
|---|---|
| 새 문서 | `python3 scripts/make_hwpx.py spec.json` |
| 양식 채우기 | `python3 scripts/fill_hwpx.py 양식.hwpx replacements.json 결과.hwpx` |
| 치환 사전검증만 | `python3 scripts/map_preflight.py check --map replacements.json 양식.hwpx` |
| 표·단계 문서 | `python3 scripts/make_hwpx_blocks.py spec.json 결과.hwpx` (예시는 `references/gongmun.md`) |
| 서식 문서 | `python3 scripts/make_hwpx_blocks.py examples/forms/quote.json 견적서.hwpx` (유형·규칙은 `references/forms.md`. 표에 `"lines": "form"`을 주면 별표 서식처럼 안쪽 회색 선, 칸에 `"color"`·`"fill"`·`"valign"`) |
| Markdown 원고로 | `python3 scripts/make_hwpx_blocks.py 원고.md 결과.hwpx` (`--print-spec`으로 바꾼 명세 미리 보기) |
| Markdown으로 내보내기 | `python3 scripts/export_md.py 문서.hwpx -o 문서.md [--assets 그림폴더] [--meta] [--memos]` |
| 주소로 칸 채우기 | `python3 scripts/fill_cells_hwpx.py inspect 양식.hwpx` → `fill 양식.hwpx 결과.hwpx map.json` |
| 개인정보 가린 사본 | `python3 scripts/redact_hwpx.py 문서.hwpx 가린본.hwpx [--names]` (`--dry-run`으로 미리 보기) |
| 점검 지적 메모 검토본 | `python3 scripts/memo_hwpx.py 문서.hwpx 검토본.hwpx --lint` |
| 도장 놓기·그림 바꾸기 | `python3 scripts/seal_hwpx.py 양식.hwpx 날인본.hwpx 도장.png` · `python3 scripts/image_hwpx.py list 문서.hwpx` |
| 누름틀 채우기 | `python3 scripts/fill_fields_hwpx.py fill templates/standard-forms/gian.hwpx 기안.hwpx examples/forms/gian-fields.json` |
| 검증(한 번에) | `python3 scripts/qa_hwpx.py 결과.hwpx [--origin 원본.hwpx] [--official] [--review] [--writing] [--render out/]` |
| 검증(따로) | `python3 scripts/verify_hwpx.py 결과.hwpx` 후 `python3 scripts/check_hwpx.py 결과.hwpx [원본.hwpx]` |
| 템플릿으로 조립 | `python3 scripts/build_hwpx.py --template gonmun2025 --output 틀.hwpx` → `map_preflight.py dump 틀.hwpx`로 `{{…}}` 키 확인 → `fill_hwpx.py`로 모두 채움(남으면 검증 실패) |
| 구조 검증·마무리 | `python3 scripts/validate.py 결과.hwpx` / `python3 scripts/finalize_hwpx.py 결과.hwpx --strip-linesegarray --layout` (편집·치환 뒤 줄 배치 캐시 제거) |
| 페이지 렌더 검증 | `python3 scripts/render_hwpx.py 결과.hwpx --output-dir out/` (쪽별 PNG와 `out/render.json`의 `page_review` 확인) |
| 넣은 값 형광펜 확인 | `python3 scripts/render_hwpx.py 결과.hwpx --output-dir out/ --highlight 홍길동` (`render.json`의 `highlights`) |
| 공문서 검수 | `python3 scripts/gonmun_lint.py --hwpx 결과.hwpx` |
| 보고서 문체 검수 | `python3 scripts/munche_lint.py 원고.md` |
| 보고서 윤문·구성 검수 | `python3 scripts/slop_lint.py 원고.md` / `python3 scripts/logic_lint.py 원고.md` (`.hwpx`도 받음) |
| 문서 안 예산 식·표 합계, 본문↔표 수치 | `python3 scripts/budget_lint.py 문서.hwpx` / `python3 scripts/number_lint.py 문서.hwpx` |
| .hwp 변환 | `python3 scripts/convert_hwp.py 양식.hwp` (쓸 수 있는 엔진을 골라 바꾸고 알려 줌, 같은 이름의 `.hwpx`가 있으면 멈춤, 덮어쓰기는 `--force`) |
| 도식 문서 | `python3 scripts/hwpx_diagrams.py spec.json` (spec 형식은 스크립트 docstring) |
| 점검 | `python3 scripts/hwpx_check.py 결과.hwpx [--letter] [--only structure,numbers,privacy,official]` |
| 확정 문구·전후 비교·참고문헌 | `python3 scripts/check_locked.py 수정본.hwpx locked.txt` / `python3 scripts/difftext.py 원본.hwpx 수정본.hwpx -o 변경표.md` / `python3 scripts/check_refs.py 수정본.hwpx` |
| 예산·견적 검산 | `python3 scripts/budget_basis.py budget.json` (단가×수량, 공급가액·부가세·총액. 형식은 `references/form-preflight.md`) |
| 자동 조판(새 문서만) | `python3 scripts/typeset.py 새문서.hwpx -o 조판본.hwpx --new-document` |
| 예시 모양 복제 | `python3 scripts/like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx` |
| 기관 서식 팩 | `python3 scripts/pack_hwpx.py build 팩.kpack 문서1.hwpx 문서2.hwpx` → `pack_hwpx.py write 팩.kpack 내용.txt 결과.hwpx` |
| 문단 더하기·지우기 | `python3 scripts/para_hwpx.py 문서.hwpx 결과.hwpx ops.json` (`--list`로 주소 보기) |
| 견본 전체 고쳐 쓰기 | `python3 scripts/patch_hwpx.py export 문서.hwpx 편집.md` → 고침 → `patch_hwpx.py apply 문서.hwpx 편집.md 결과.hwpx` |

의존성: python3 + lxml(기본; `make_hwpx_blocks.py`·`fill_cells_hwpx.py`·`check_hwpx.py`·`verify_hwpx.py`·`qa_hwpx.py`와 윤문·구성·예산·수치 검수기는 표준 라이브러리만). 도식은 Pillow(아이콘·그림을 쓰면 resvg-py도), `convert_hwp.py`는 한컴 한글(Windows), Node.js 18+(scripts/vendor/rhwp), python-hwpx 가운데 하나, `hwp2hwpx.py`는 python-hwpx, rhwp 페이지 렌더는 Node.js 18+(scripts/vendor/rhwp 사용). rhwp 렌더는 Chromium(또는 `HWPX_CHROME`으로 지정)과 `pdftoppm`(Poppler) 또는 PyMuPDF가 있으면 PDF를 거쳐 쪽별 PNG를 만들고, 없거나 실패하면 resvg-py로 쪽 SVG를 바로 PNG로 바꾼다(PDF는 없음, `font-weight`만으로 굵게 적힌 바탕 계열 글자는 굵은 바탕 글꼴이 설치돼 있지 않으면 보통 굵기로 그려짐). resvg 경로는 번들 글꼴을 fonttools로 한 번 TTF로 풀어 캐시(`HWPX_FONT_CACHE`, 기본 `~/.cache/hwpx-skill/fonts`)에 둔다. 한컴 렌더도 PDF를 PNG로 바꿀 때 `pdftoppm`, 없으면 PyMuPDF를 쓴다. 한국어 글꼴이 없는 컴퓨터에서도 바탕 계열은 저장소에 든 RHWP Public Batang, 고딕 계열은 Pretendard(둘 다 OFL-1.1)로 그리므로 따로 글꼴을 설치하지 않아도 된다. 한 번에 설치하려면 `pip install -r requirements.txt`. `make_hwpx.py`는 저장소의 `assets/Skeleton.hwpx`(python-hwpx 7.3.1, Apache-2.0)를 뼈대로 쓰므로 네트워크가 필요 없다.

도식(SWOT, 조직도, 로드맵, 간트, 순환, 피라미드, 막대·꺾은선 그래프 등)은 그림이 아니라 한글 표·도형 개체라서 받는 사람이 한글에서 글자·값·색을 고칠 수 있다. 막대 길이는 값에 비례한다.

### 예시: 기관 서식 팩 만들고 쓰기

같은 과에서 낸 보고서 세 편으로 "늘 쓰는 모양"을 묶고, 그 모양으로 새 보고서를 쓴다.

```bash
# 1) 팩 만들기: 문서는 둘 이상(.hwp도 됨). --guide 파일은 작성 요령 끝에 덧붙는다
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

```bash
# 2) 작성 요령 읽기(사람이 읽는 글) / 요약 JSON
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

```bash
# 3) 새 문서 쓰기: 내용.txt 줄머리는 like_hwpx.py와 같다
cat > 내용.txt <<'EOF'
# 2027년 독서 마라톤 계획
> 2027. 1. 5.(화) 평생학습과

□ (목적) 시민 독서 습관 만들기
ㅇ 대상: 시민 500명
※ 예산은 별도 보고
| 구분 | 신청 | 참여 |
| 1주차 | 10 | 9 |
| 계 | 10 | 9 |
붙임 1. 세부 계획 1부.  끝.
EOF
python3 scripts/pack_hwpx.py write 평생학습과.kpack 내용.txt 계획.hwpx
python3 scripts/qa_hwpx.py 계획.hwpx
```

머리말·꼬리말의 전화번호·전자우편·이름 같은 개인정보는 팩에서 ○ 로 가려져 있다. `check_hwpx.py`(`qa_hwpx.py`)가 '채울 곳'으로 알려 주니 결과에서 실제 값으로 바꾼다. 바탕 문서에 없는 종류(예: `Ⅰ.`)는 `missing`에 나오고, 쓰면 가까운 종류 모양으로 대신하며 알림을 띄운다.

## 라이선스·출처

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.

- `scripts/gosu/` 아래 엔진·도구는 [hangeul-gosu](https://github.com/yoorrard/hangeul-gosu) v3.9.0(MIT License)과 같다(v3.8.0에서 가져왔고, v3.9.0은 렌더러 준비만 바뀌어 가져온 파일에 차이가 없다). 저작권은 원저작자에게 있으며 라이선스 전문은 `scripts/gosu/LICENSE`를 따른다.
- 치환 사전검증·렌더 검증·변환·린트·템플릿 도구 상당수(`map_preflight.py`, `build_hwpx.py`, `validate.py`, `finalize_hwpx.py`, `fix_namespaces.py`, `render_hwpx.py`, `page_review.py`, `convert_hwp.py`, `gonmun_lint.py`, `munche_lint.py`, 양식별 생성기와 관련 라이브러리)와 `templates/`, `assets/problem-answer-reference.hwpx`는 [jkf87/hwpx-skill](https://github.com/jkf87/hwpx-skill)(MIT License, Copyright (c) 2026 jkf87)에서 가져왔다. 라이선스 전문은 `licenses/jkf87-hwpx-skill-LICENSE.txt`, 가져온 항목·제외 항목·수정 내역은 `THIRD_PARTY_NOTICES.md`에 있다.
- 윤문·구성·예산·수치 검수(`slop_lint.py`, `logic_lint.py`, `budget_lint.py`, `number_lint.py`), `gonmun_lint.py`의 보탠 규칙과 낱말표, 생성기의 묶음 빈칸 규칙, `fill_cells_hwpx.py preview`의 라벨 정규화, `fill_fields_hwpx.py`의 누름틀 처리, `scripts/gosu/tools/check_privacy.py`의 번호 무늬 일부, `redact_hwpx.py`·`pii_rules.py`·`pii_names.py`의 가리기(이름·주소 포함), `integrity.py`의 저장 무결성 검사, `para_hwpx.py`의 문단 더하기·지우기, `references/gongmun-typography.md`·`references/form-preflight.md`의 서식 수치와 양식 판독 사례, `memo_hwpx.py`의 메모, `seal_hwpx.py`의 도장 배치, `image_hwpx.py`의 그림 바꾸기, `fill_cells_hwpx.py`의 행 더하기, `make_hwpx_blocks.py`의 붙여 넣은 원고 정리, `pua.py`의 한컴 기호 표는 [kordoc](https://github.com/chrisryugj/kordoc)(MIT License, Copyright (c) 2026 chrisryugj)의 TypeScript 규칙을 Python으로 옮긴 것이다. 라이선스 전문은 `licenses/kordoc-LICENSE.txt`, 항목별 출처는 `THIRD_PARTY_NOTICES.md`에 있다.
- `templates/press-release.hwpx`는 공공누리 제1유형(출처표시) 행정안전부 보도자료에서 모양만 남긴 견본이다. 글은 모두 자리 표시로, 공공누리 대상이 아닌 상징·슬로건 등 그림은 회색 빈 그림으로 바꿨다(`THIRD_PARTY_NOTICES.md`).
- `assets/Skeleton.hwpx`는 [python-hwpx](https://github.com/airmang/python-hwpx) 7.3.1의 뼈대 파일 그대로이며(Apache-2.0, Copyright 2025-2026 airmang), 라이선스와 NOTICE는 `licenses/python-hwpx-LICENSE.txt`, `licenses/python-hwpx-NOTICE.txt`에 있다.
- `templates/standard-forms/`의 일반기안문·간이기안문 서식과 `examples/forms/gian*-fields.json` 예시 값은 [rhwp](https://github.com/edwardkim/rhwp)(MIT License, Copyright 2025-2026 Edward Kim)의 표준 기안문 자산으로, kordoc 저장소를 거쳐 가져왔다. 일반기안문은 붙임 칸 뒤 고정 글 "1부.  끝."을 빼 붙임 줄 전체를 칸 값으로 받게 고쳤다(`THIRD_PARTY_NOTICES.md`). 라이선스 전문은 `licenses/rhwp-forms-LICENSE.txt`.
- `scripts/vendor/rhwp/`는 rhwp 0.9.2의 WASM 빌드(npm `@rhwp/core`)로, 라이선스는 `scripts/vendor/rhwp/LICENSE`, WASM에 들어간 서드파티 고지는 `scripts/vendor/rhwp/notices/`를 따른다. 다만 이 WASM과 저장소에 들어 있지 않은 Cafe24 써라운드·슈퍼매직, 해피니스 산스 글꼴의 라이선스 PDF 3개(약 4 MB)는 뺐다. `notices/` 안의 `font-notices.json`·`THIRD_PARTY_LICENSES.md`가 가리키는 이 PDF들은 rhwp 원저장소에서 볼 수 있다.
- `scripts/vendor/fonts/RHWPPublicBatang-Regular.woff2`는 googlefonts/batang의 바탕 호환 글꼴을 rhwp가 이름만 바꿔 WOFF2로 만든 것으로, OFL-1.1(`scripts/vendor/fonts/RHWPPublicBatang-OFL.txt`)을 따른다. `scripts/vendor/fonts/Pretendard-Regular.woff2`·`Pretendard-Bold.woff2`는 Pretendard 공식 배포 파일 그대로이며 OFL-1.1(`scripts/vendor/fonts/Pretendard-OFL.txt`, 예약 글꼴 이름 Pretendard)을 따른다. `scripts/vendor/fonts/NanumMyeongjo-Bold.woff2`는 굵은 바탕 글자용으로, 나눔명조 Bold 공식 TTF를 rhwp가 바꾸지 않고 WOFF2로만 압축한 것이며 OFL-1.1(`scripts/vendor/fonts/NanumMyeongjo-OFL.txt`, 예약 글꼴 이름 Nanum·NanumMyeongjo 등)을 따른다.
- hangeul-gosu에서 가져오지 않은 부분(렌더러·쪽 채움과 그 준비 도구 `setup_renderer`, 그림 생성, MCP 서버, 활동지 설계서, extract.py)과 선별 이유는 커밋 기록과 `scripts/gosu/README.md`에 있다.
