# rhwp 렌더·변환 엔진 호환성

기본 번들은 **0.9.3**이다(2026-12-23, 공식 npm `@rhwp/core@0.9.3`의 `rhwp.js`·`rhwp_bg.wasm`·`LICENSE`·`notices/`를 넣었다. `notices/`에서는 번들에 없는 글꼴의 라이선스 PDF 3개만 뺐다). `rhwp`는 페이지 확인을 돕는 근사 렌더러이며, 최종 판정은 한컴에서 한다.

- 버전 확인: Node로 렌더했을 때 `render.json`의 `rhwp_version`. `scripts/vendor/rhwp/package.json`의 `version`과 같아야 한다.
- 렌더 경로와 결과 파일은 [도구 상세](tools-convert.md#페이지-렌더링-검증-scriptsrender_hwpxpy).

## 렌더가 이상해 보일 때

| 보이는 것 | 까닭 | 할 일 |
|---|---|---|
| 숫자가 가늘게 찌그러지고 `▶`가 색 아이콘 | 한국어 글꼴이 하나도 없어 이모지 글꼴로 그림 | `scripts/vendor/fonts/`가 있는지 본다. 없으면 리눅스는 `fonts-noto-cjk` 설치. [아래](#한국어-글꼴이-없을-때-숫자기호) |
| 긴 표가 다음 쪽에 통째로 가고 넘친 행이 안 보임 | 글자처럼 취급(treatAsChar) 표는 쪽에서 나뉘지 않음 | 한컴도 같다. 흐름 표로 만든다(`make_hwpx_blocks.py`는 이미 그렇게 만듦, 받은 문서는 `table_flow_hwpx.py`). `page_review`의 `table_overflow`가 잘린 쪽을 알린다. [아래](#글자처럼-취급-표는-쪽에서-나뉘지-않는다) |
| `finalize_hwpx.py --repair-package` 뒤 쪽 수가 달라짐 | rhwp가 `version.xml`의 appVersion으로 조판 프로필을 고름 | 문서 문제가 아니다. 보정본으로 다시 렌더해 본다. [아래](#versionxml의-appversion과-쪽-수) |
| 굵어야 할 글자가 보통 굵기(PNG) | resvg 경로에서 굵은 모양이 없는 글꼴 | 문서 문제가 아니다. Chromium 경로면 굵게 나온다. [아래](#chromium-없이-png-resvg-경로) |
| 쪽 수가 한컴과 다름 | 근사 렌더러 | 한컴에서 최종 확인 |

## 0.9.x의 동작

### 한국어 글꼴이 없을 때 숫자·기호

- 0.9.2·0.9.3의 SVG는 글꼴 목록 끝(일반 `serif`/`sans-serif` 앞)에 `Segoe UI Emoji`·`Noto Emoji`·`Noto Color Emoji`를 넣고, 숫자에는 `textLength`를 붙인다.
- 목록의 한국어 글꼴이 하나도 없으면 Chromium이 숫자와 `▶` 같은 기호를 컬러 이모지 글꼴에서 가져와, PNG에서 숫자가 가늘게 찌그러지고 `▶`가 색 아이콘으로 보인다. 문서 오류가 아니다.
- 이제는 아래 [번들 글꼴](#번들-글꼴-rhwp-public-batangpretendard나눔명조-boldrhwp-old-hangul)이 바탕·고딕 계열 목록에 모두 들어가므로 저장소의 `scripts/vendor/fonts/`가 있으면 생기지 않는다.
- 번들 글꼴을 지운 설치에서 이런 글꼴이 하나도 없으면 `render_hwpx.py` 결과의 `warnings`에 안내가 나온다. 리눅스에서는 `fonts-noto-cjk`(Debian·Ubuntu)를 설치하면 맞게 그려진다. `fonts-nanum`은 설치 이름(`NanumMyeongjo`)이 목록의 이름(`Nanum Myeongjo`)과 달라 도움이 되지 않는다.
- 쪽 수·쪽 나눔은 rhwp 자체 글꼴 치수로 계산하므로 글꼴 설치와 상관없다.

### 글자처럼 취급 표는 쪽에서 나뉘지 않는다

- 한 쪽보다 긴 글자처럼 취급(treatAsChar) 표는 표 앞 문단만 남긴 채 다음 쪽에 통째로 놓이고, 쪽 밖으로 넘친 행은 그려지지 않는다(0.7.12는 쪽마다 나눠 그렸다).
- 한컴도 이런 표를 나누지 않고 머리 행도 되풀이하지 않는다(`typeset.py` 설명, hangeul-gosu의 한컴 2022 측정).
- 그래서 `make_hwpx_blocks.py`는 표를 글자처럼 취급하지 않는 흐름 표(`treatAsChar="0"`, 위아래 바깥 여백 1mm)로 만든다. 한컴이 쪽을 넘는 표를 저장하는 꼴(보도자료 참조본의 11행 표)과 같고, 95행 표가 4쪽에 나뉘며 쪽마다 머리 행이 되풀이된다. 짧은 표의 모양은 거의 같다.

- 받은 문서의 글자처럼 취급 표는 `table_flow_hwpx.py`가 같은 흐름 표 값으로 바꾼다(고른 표만, 표 글자·칸 너비·서식은 그대로).

### version.xml의 appVersion과 쪽 수

- 0.9.2는 `version.xml`의 `appVersion`으로 조판 프로필을 고른다. 같은 문서(97쪽 업무 매뉴얼, 표 125개)가 `version.xml` 없음·appVersion 10에서는 97쪽, appVersion 12·13에서는 108쪽으로 나왔다. 0.9.3에서 rhwp 샘플 14건(35~115쪽)으로 다시 재니 10·12·13은 모두 같았고, `version.xml`을 빼면 3건에서 1쪽 늘었다.
- `make_hwpx_blocks.py`와 `finalize_hwpx.py --repair-package`는 `appVersion="12, 0, 0, 0"`을 쓴다. `version.xml`이 없던 받은 문서(kordoc 출력 등)를 보정하면 렌더 쪽 수가 바뀔 수 있으니, 보정본으로 다시 렌더해 쪽 수를 확인한다. 있던 `version.xml`은 보정해도 그대로 둔다.
- 한컴의 실제 쪽 수는 appVersion과 상관없이 한컴에서 확인한다.

### 0.7.12와 달라진 그 밖의 점

- **긴 문단 뒤에 쪽이 나뉘지 않는다.** 0.7.12는 다섯 줄 이상인 문단 뒤에서 쪽을 넘겼다(`page_review.py` 설명 참고). 0.9.2는 같은 입력을 한 쪽에 그린다.
- **글자 뒤 글자처럼 취급 표가 두 번 그려지던 문제가 없어졌다.** `yoyak.py --sample`의 결재선 표(기관명 글자 뒤에 붙여 배분 정렬로 벌린 표)를 0.7.12는 위아래로 두 번 그렸다. 0.9.2는 한 번만, 기관명 오른쪽 끝에 그린다(yoyak이 의도한 배치).

## 번들 글꼴: RHWP Public Batang·Pretendard·나눔명조 Bold·RHWP Old Hangul

2026-12-13에 Pretendard Bold·나눔명조 Bold를, 2026-12-16에 RHWP Old Hangul을 더했다.

공식 npm `@rhwp/core`에는 글꼴 파일이 없다. rhwp 안에는 `RHWP Public Batang`(googlefonts/batang의 바탕 메트릭 호환 OFL 글꼴을 이름만 바꾼 것) 대체 규칙이 있지만 SVG의 글꼴 목록에는 이 이름이 나오지 않고, 고딕 목록에 든 `Pretendard`도 설치돼 있어야 쓰인다. 그래서 저장소가 rhwp 원본의 글꼴 파일 다섯 개를 `scripts/vendor/fonts/`에 둔다(SHA-256은 `notices/`의 `font-notices.json`과 같다).

| 파일 | 크기 | 쓰이는 곳 |
|---|---|---|
| `RHWPPublicBatang-Regular.woff2` | 2,832,012바이트 | 바탕 계열(끝이 `serif`) 목록의 `Batang`·`바탕` 바로 뒤. 고딕 계열 목록의 이모지 글꼴 바로 앞(Pretendard에 없는 `∼`·`◎` 같은 기호용) |
| `Pretendard-Regular.woff2` | 765,892바이트 | 고딕 계열(끝이 `sans-serif`) 목록에 rhwp가 이미 적어 둔 `Pretendard` 자리(맑은 고딕·Noto Sans CJK KR 뒤) |
| `Pretendard-Bold.woff2` | 791,156바이트 | 같은 `Pretendard` 자리의 굵은 글자(`font-weight="bold"`) |
| `NanumMyeongjo-Bold.woff2` | 608,768바이트 | 굵은(`font-weight="bold"`) 바탕 계열 목록에서 `RHWP Public Batang` 바로 앞(`NanumMyeongjo`). 보통 굵기 목록에는 넣지 않는다 |
| `RHWPOldHangul-Regular.woff2` | 239,732바이트 | 옛한글 자모가 든 글자의 목록 맨 앞에 rhwp가 이미 적어 둔 `RHWP Old Hangul` 자리(목록은 고치지 않고 파일만 댄다). Source Han Serif K의 옛한글 부분(첫가끝 자모와 합자 규칙, 현대 완성형 음절은 없음) |

**쓰는 방식**

- `rhwp_render.mjs`는 쪽 SVG의 글꼴 목록을 위 표대로 고치고, `pages.html`에 이 파일들을 가리키는 `@font-face`를 넣는다.
- 실제 바탕·맑은 고딕이 설치된 컴퓨터(한국어 Windows 등)에서는 그 글꼴이 먼저 쓰인다. 함초롬바탕·한컴바탕처럼 목록에 바탕이 든 명조 계열도 마찬가지다.
- 파일 주소는 절대 경로라 `pages.html`을 다른 컴퓨터로 옮기면 목록의 다음 글꼴로 그려진다.
- `render.json`의 `bundled_fonts`에 쓴 글꼴 이름이 남는다.
- 궁서: rhwp의 궁서 목록에도 `Batang`·`바탕`이 들어 있어 그 뒤에 `RHWP Public Batang`이 들어간다. 궁서가 설치되지 않은 컴퓨터에서 궁서 글자는 바탕 모양으로 그려진다(위치는 rhwp가 궁서 기준으로 정한다). rhwp 원저장소는 궁서 대체로 고운바탕을 쓰지만 저장소에는 넣지 않았다.
- 옛한글: `나랏 말ᄊᆞ미`·`ᄒᆞᆫ글`처럼 첫가끝 자모로 적은 글자는 RHWP Old Hangul의 합자 규칙으로 한 음절로 모여 그려진다. 이 글꼴이 없을 때는 자모를 가진 다른 글꼴(시험 컴퓨터에서는 Unifont)로 낱자가 흩어져 그려졌다. Chromium·resvg 두 경로 모두 확인했다. 방점(U+302E·302F)은 이 글꼴에 없어 다음 글꼴로 그린다.

**쪽 배치에 주는 영향**

- 글자마다 rhwp가 위치를 정해 SVG에 적으므로 글꼴은 글자 모양만 바꾸고 줄·쪽 나눔은 바꾸지 않는다.
- 보도자료 견본(3쪽)과 문제지/답안지 참조본(3쪽)은 번들 글꼴이 있을 때와 없을 때 쪽 수가 같다. 보도자료 PNG에서는 바탕 본문·부제와 고딕 제목·표의 숫자가 이모지 글꼴 대신 제 모양으로 그려진다.

**굵은 글자**

- 고딕 계열 굵은 글자는 Pretendard Bold로 그린다.
- 바탕 메트릭 호환 글꼴은 공개된 Bold가 없어(googlefonts/batang은 Regular뿐) 굵은 바탕 글자는 rhwp가 함께 둔 나눔명조 Bold로 그린다. 같은 명조 계열이지만 바탕과 글자 모양·폭이 조금 다르다. 위치는 rhwp가 정하므로 줄·쪽은 그대로이고, 문제지/답안지 참조본의 굵은 바탕 글자 92자(쪽마다 머리 표의 단원명)가 Chromium·resvg 모두 이 글꼴로 굵게 나온다.
- 나눔명조 Bold에는 `∼`가 없어 그 글자만 다음 글꼴(바탕 대체 글꼴)로 그린다.
- resvg 경로의 굵은 글자는 [아래](#chromium-없이-png-resvg-경로)에 있다.

**넣지 않은 글꼴**

- rhwp의 Noto Sans KR은 `※`·`「」`이 빠진 부분 글꼴이라 고딕 대체로 쓰지 않았다.
- 궁서 대체 글꼴(rhwp의 고운바탕)과 영문 메트릭 호환 글꼴(Carlito·Caladea·Arimo·Tinos·Cousine)은 넣지 않았다. 위치가 고정이라 효과가 글자 모양뿐인데 크기가 크기 때문이다.

## Chromium 없이 PNG: resvg 경로

2026-12-13에 더했다.

- Chrome·Edge가 없거나 그 경로(PDF 출력, `pdftoppm`/PyMuPDF 변환)가 실패하면 `render_hwpx.py`가 rhwp의 쪽 SVG를 resvg-py로 바로 PNG로 바꾼다(긴 변 1600px, `page-001.png`…).
- `render.json`에는 `image_engine: "resvg"`와 앞 경로가 멈춘 이유 `image_fallback`이 남고, PDF(`document.pdf`·`pdf_sha256`)는 없다.
- resvg는 WOFF2를 읽지 못하므로 번들 글꼴 다섯 개를 fonttools(`fonttools[woff]`)로 TTF(CFF 윤곽인 RHWP Old Hangul은 OTF)로 풀어 글꼴 캐시(`HWPX_FONT_CACHE`, 기본 Linux·macOS `~/.cache/hwpx-skill/fonts`, Windows `%LOCALAPPDATA%\hwpx-skill\fonts`)에 둔다. 처음 한 번 약 12초 걸리고 그 뒤에는 보도자료 견본 3쪽이 약 1초다.
- 풀지 못하면 설치된 글꼴로 그리고 `warnings`에 알린다. 설치된 바탕·맑은 고딕도 그대로 쓴다.

**Chromium 경로와 다른 점**: 보도자료 견본으로 비교하면 글자 위치·표·숫자와 쪽 나눔(SVG 그대로)은 같다. 다른 점은 굵은 글자 일부다. rhwp SVG는 굵은 글자를 두 가지로 적는다.

- 글자에 같은 색 외곽선(`stroke-width`)을 둘러 굵게 보이게 한 글자(보도자료 견본의 「보도시점」·빨간 보도 일시 등)는 resvg도 Chromium과 똑같이 굵게 그린다.
- `font-weight="bold"`만 붙은 글자는 그 글꼴에 굵은 모양이 있어야 굵게 나온다.
  - 고딕 계열은 번들 Pretendard Bold가 있어 resvg도 Chromium처럼 굵게 그린다(견본 1쪽 제목 28자로 확인).
  - 굵은 바탕 글자는 나눔명조 Bold가 있어 resvg도 굵게 그린다(참조본 1쪽 단원명으로 확인).
  - 번들 글꼴에도 굵은 모양이 없는 글자는 Chromium은 굵게 흉내 내지만 resvg는 보통 굵기로 그린다.
  - 설치된 글꼴에 굵은 모양이 있으면(예: Windows의 맑은 고딕 Bold) resvg도 그것으로 굵게 그린다.

## 선택 네이티브 CLI

- [v0.9.2 릴리스](https://github.com/edwardkim/rhwp/releases/tag/v0.9.2)의 Linux x86-64 배포 바이너리는 `GLIBC_2.39`가 필요하다. 릴리스 SHA-256과 대조한 바이너리도 glibc 2.35에서는 `--version`부터 실행되지 않았다. 0.9.3 바이너리는 시험하지 않았다.
- 호환 환경에서만 별도로 설치해 `rhwp --version`과 PDF 샘플을 확인한다. 이 저장소는 네이티브 CLI를 설치하거나 호출하지 않는다.
- `export-pdf`의 사용법은 [업스트림 PDF 안내](https://github.com/edwardkim/rhwp/blob/v0.9.3/mydocs/manual/pdf_developer_onboarding.md)를 본다.

## 이력

### 0.9.2 → 0.9.3 교체 (2026-12-23)

| 비교 | 0.9.2 | 0.9.3 |
|---|---|---|
| rhwp 저장소의 .hwpx 샘플 가운데 한컴 등으로 만든 PDF가 함께 있는 문서 313건의 쪽 수 일치 | 304건 | 306건(나빠진 것 없음) |
| 같은 자료의 `docs1094/82846.hwpx`(PDF 20쪽) | 50초 안에 끝나지 않음 | 20쪽, 약 2초 |
| 글자 크기 값이 범위를 벗어난 문서(`charpr_height_out_of_range.hwpx`, 29쪽) | 오류로 멈춤 | 29쪽 |
| 같은 문서들의 쪽 계산 시간 합 | 151초 | 45초 |
| .hwp 50건 변환 뒤 `check_hwpx.py` 결과 | — | 50건 모두 0.9.2와 같음 |

- 누름틀 안내문이 제 글자 크기·굵기로 그려진다. `templates/standard-forms/gian.hwpx`의 기관명·발신명의가 크게 나오고, 결재선·주소 줄에서 안내문이 옆 글자와 겹치던 것이 없어졌다. 줄 끝 `접수일`은 여전히 괄호와 조금 겹친다.
- 저장소의 견본·생성기 출력 24건은 쪽 수가 모두 같다. 그 밖의 차이는 보도자료 견본의 칸 안 번호 위치, 근로계약서 영문 제목 자간처럼 작다.
- WASM은 29,232,856→30,321,619바이트로 약 1 MB 커졌다.

### 0.7.12 → 0.9.2 교체 (2026-12-11)

`render_hwpx.py`의 표 보정(머리 행을 되풀이하는 흐름 표를 미리보기 사본에서 글자처럼 취급 표로 바꾸는 것)은 0.7.12의 흐름 표 배치 결함에 맞춘 것이다. 0.9.2에 그대로 쓰면 오히려 쪽이 늘어난다(2026-12-10 시험의 원인). 그래서 이제 번들 버전이 `0.7.`로 시작할 때만 보정한다(`package.json`의 `version`으로 판단).

같은 입력을 Node SVG 직접(`rhwp_render.mjs`)과 Python 렌더 경로(`render_hwpx.py --engine rhwp`)로 쪽 수를 쟀다.

| 입력 | 0.7.12 (보정 적용) | 0.9.2, 0.7 보정 그대로 | 0.9.2 (보정 없음) |
|---|---|---|---|
| 보도자료 참조본 `templates/press-release.hwpx`(자리 표시로 바꾸기 전 원문, 지금 견본은 3쪽) | 5쪽 | 6쪽 | 5쪽 |
| 문제지/답안지 참조본 `assets/problem-answer-reference.hwpx` | 3쪽 | 6쪽 | 3쪽 |
| 머리 행 되풀이 흐름 표 95행(합성) | 4쪽 | 3쪽(첫 쪽 채움 2%) | 4쪽 |
| 활동지·형성평가지 예제, 공문(`gonmun.py`)·요약보고(`yoyak.py`)·기본계획(`geomto.py`) 샘플, 표 든 글 문서 | 같음 | 같음 | 같음(1·1·1·1·3·1쪽) |

- 보도자료: 0.7.12는 넷째 쪽 참고 표를 한 쪽에 몰아넣고 다섯째 쪽을 비웠다. 0.9.2는 표를 넷째·다섯째 쪽에 나누고 머리 행을 되풀이한다.
- 문제지: 쪽 수·배치는 같고, 0.7.12에서 잘리던 셋째 쪽 아래 표가 끝까지 그려진다.
- HWP 변환: 표준근로계약서 샘플(`tests/fixtures/labor_template.hwp`)을 `convert_hwp.py`로 바꾸면 `verify_hwpx.py`·`check_hwpx.py`를 통과한다. 회귀 테스트 19개도 통과한다.
- 크기: WASM이 4,536,690→29,232,856바이트(약 4.3→27.9 MiB)로, `scripts/vendor/rhwp/` 전체가 약 34 MiB로 커졌다. `notices/`(약 4.9 MiB)는 WASM에 들어간 서드파티 코드·글꼴 자료의 라이선스 고지라서 함께 둔다.

### 0.7.12로 되돌리기

0.7.12 파일은 커밋 기록에 있다(`git show e3b268e:scripts/vendor/rhwp/rhwp_bg.wasm` 등). `rhwp.js`·`rhwp_bg.wasm`·`package.json`을 함께 되돌리면 `render_hwpx.py`가 버전을 보고 표 보정을 다시 쓴다.

### 재현 자료

[공식 npm 0.9.3](https://registry.npmjs.org/@rhwp/core/-/core-0.9.3.tgz), [0.9.2](https://registry.npmjs.org/@rhwp/core/-/core-0.9.2.tgz), [변환용 근로계약서 샘플](../tests/fixtures/labor_template.hwp)(jkf87/hwpx-skill에서 가져옴, 회귀 테스트에서 사용).
