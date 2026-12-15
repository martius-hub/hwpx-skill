# 도구 상세

SKILL.md의 라우팅 표와 요약에서 고른 도구의 자세한 사용법이다. 가져온 코드의 출처는 `THIRD_PARTY_NOTICES.md`.

- 새 문서: [예시 모양 복제](#예시-문서-모양-그대로-scriptslike_hwpxpy) · [기관 서식 팩](#기관-서식-팩-scriptspack_hwpxpy) · [유형별 생성기·템플릿](#문서-유형별-생성기와-템플릿)
- 받은 문서 고치기: [문단 더하기·지우기](#있는-문서에-문단-더하기지우기-scriptspara_hwpxpy) · [글로 뽑아 고쳐 넣기](#견본-문서를-글로-뽑아-고쳐-넣기-scriptspatch_hwpxpy) · [메모 검토본](#점검-지적을-한글-메모로-scriptsmemo_hwpxpy) · [개인정보 가리기](#개인정보-가리기-scriptsredact_hwpxpy) · [저장 무결성 검사](#저장할-때-무결성-검사-scriptsintegritypy)
- 점검·검수: [문서 점검](#문서-점검-scriptshwpx_checkpy) · [검증 도구 따로](#검증-도구를-따로-돌릴-때) · [최종화·구조 검사](#최종화네임스페이스구조-검사) · [공문서 표기](#공문서-표기문체-검수-scriptsgonmun_lintpy-scriptsmunche_lintpy) · [보고서 검수](#보고서-검수-윤문구성예산수치) · [필요할 때만](#필요할-때만-쓰는-도구)
- 변환·렌더·내보내기: [.hwp 변환](#hwp--hwpx-변환-scriptsconvert_hwppy) · [페이지 렌더](#페이지-렌더링-검증-scriptsrender_hwpxpy) · [Markdown 내보내기](#markdown으로-내보내기-scriptsexport_mdpy)

## 새 문서

### 예시 문서 모양 그대로: scripts/like_hwpx.py

```bash
python3 scripts/like_hwpx.py 예시.hwpx --show                 # 예시의 문단 종류·글꼴 보기
python3 scripts/like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx     # 예시 모양으로 새 문서
```

- "작년 보고서 모양으로", "이 양식처럼" 요청에 쓴다. 글꼴·크기·문단 모양·기호·표 모양·여백은 예시의 것을 쓰고 글만 새로 넣는다. 원본 예시는 바뀌지 않는다.
- 내용.txt는 한 줄이 한 문단이고, 줄머리 기호로 예시의 같은 종류 문단 모양을 고른다: `#` 제목, `>` 오른쪽 줄, `Ⅰ.` `1.` `가.` `1)`, `□` `ㅇ` `-` `·` `※`, `| 표 |`, `붙임`.
- 예시에 없는 종류는 가까운 종류로 대신하고 알려 준다.

### 기관 서식 팩: scripts/pack_hwpx.py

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

### 문서 유형별 생성기와 템플릿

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

### 그림으로 받은 양식 다시 만들기: scripts/image_form.py

사진·스캔 양식을 재고(`measure`: 선·격자·열 너비·행 높이·여백·글 띠를 mm로), 만든 문서의 렌더와 겹쳐(`overlay`: 빨강 원본만, 파랑 만든 것만, 격자 어긋남 mm) 고친다. Pillow 필요. 절차·확인 목록·고칠 때의 원칙은 [그림 양식 재현](image-form.md).

```bash
python3 scripts/image_form.py measure 양식.png [--page-mm 210] [--json]
python3 scripts/image_form.py overlay 양식.png out/page-1.png 겹침.png [--side 나란히.png] [--json]
```

## 받은 문서 고치기

### 있는 문서에 문단 더하기·지우기: scripts/para_hwpx.py

```bash
python3 scripts/para_hwpx.py 문서.hwpx --list                  # 본문 문단 주소(S0.P5)·기호·글
python3 scripts/para_hwpx.py 문서.hwpx 결과.hwpx ops.json
```

ops.json은 위에서부터 차례로 하고, 주소는 모두 원본 기준이다.

```json
[{"after": {"find": "1차: 3월"}, "text": ["○ 2차: 5월", "- 결과 보고: 6월"]},
 {"before": "S0.P3", "text": "□ 추진 배경"},
 {"delete": "S0.P20"}]
```

- 다 채운 문서에서 "○ 하나 더", "이 줄 빼 줘"를 부탁받을 때 쓴다. 새 문서를 견본 모양으로 처음부터 쓸 때는 `like_hwpx.py`를 쓴다.
- 새 문단은 같은 기호 부류의 본문 문단 가운데 가장 가까운 것을 복제해 글만 바꾼다. 기호 부류는 `□`, `○`(`ㅇ`·`◦`·`❍`), `-`, `ㆍ`, `※`, `1.`, `가.`, `1)`, `①`, `붙임` 등이다.
  - 문단 모양·글자 모양·run이 그대로라 옆 줄과 같은 들여쓰기·글꼴·굵기로 나온다.
  - 같은 부류가 없으면 기준 문단을 본뜬다. 결과의 `style_from`에 본뜬 문단이 나온다.
- 지우기: 표·그림·글상자·구역 정의·컨트롤이 든 문단이나 쪽 나눔 문단은 통째로 지우지 않고 그 문단 자신의 글만 비운다(`cleared`). 표 칸·글상자 안의 글은 그대로 두고, 표를 품은 문단의 줄 배치 캐시도 지우지 않는다.
- 표 칸 안 문단은 다루지 않는다. 표 행은 `fill_cells_hwpx.py`의 `rows`로 더한다.
- `find`가 여러 문단에 맞거나 주소가 없으면 아무것도 저장하지 않고 exit 2.
- kordoc(MIT) `src/roundtrip/structure-edit.ts`의 문단 추가·삭제 규칙을 옮겼다.

### 견본 문서를 글로 뽑아 고쳐 넣기: scripts/patch_hwpx.py

```bash
python3 scripts/patch_hwpx.py export 문서.hwpx 편집.md          # 주소 표지를 단 편집용 글
python3 scripts/patch_hwpx.py apply 문서.hwpx 편집.md 결과.hwpx --dry-run   # 바꿀 것만 보기
python3 scripts/patch_hwpx.py apply 문서.hwpx 편집.md 결과.hwpx
```

- 견본 문서 전체를 고쳐 쓸 때 쓴다(문구 몇 개만 바꾸면 `fill_hwpx.py`, 줄 몇 개만 더하면 `para_hwpx.py`).
- `export`는 문단마다 `<!-- @S0.P3 -->`, 표 칸마다 `<!-- @S0.T0.R1.C2 칸 -->` 표지를 달고 그 아래에 글을 적는다(Markdown 이스케이프 없는 맨 글). 주소는 `fill_cells_hwpx.py inspect`·`para_hwpx.py --list`와 같다.
- 편집 규칙:
  - 표지 바로 아래 줄(빈 줄 전까지)이 그 문단의 글이다. 줄을 바꿔 적으면 문단 안 줄 나눔이다.
  - 문단 표지 아래에 빈 줄을 두고 적은 줄은 그 문단 뒤에 더할 새 문단이다(한 줄 = 한 문단). `○ 새 항목`처럼 기호를 쓰면 같은 기호 문단의 서식을 본뜬다.
  - 문단을 지우려면 표지 줄과 글을 함께 지운다.
  - 칸 표지 아래 글 전체가 그 칸의 글이다. 칸은 지우지 못한다(글만 비운다).
  - `고정` 표지(표·그림·글상자를 품은 문단, 빈 줄 나눔이 있는 문단)의 글은 고치지 않는다. 표 뒤에 문단을 넣으려면 그 표지 아래에 빈 줄을 두고 적는다.
- 글 수정은 글자 단위로 견주어(difflib) 바뀐 조각만 바꾼다. 그대로인 글자는 원래 run(굵기·글꼴)을 지키고, 굵은 run 안에 넣은 글은 굵게 남는다. 탭·줄 나눔이 걸린 조각을 고치면 문단 글을 통째로 바꾸고(첫 run 서식) 결과 JSON의 `whole_text`에 알린다. 줄 끝 빈칸·끝 빈 줄만 다른 것은 바뀐 것으로 보지 않는다.
- 문단 더하기·지우기는 `para_hwpx.py` ops로 바꿔 이어서 실행한다(결과 JSON의 `ops`·`para`). 표를 품은 문단 뒤에 더한 문단은 다음 글 문단 앞에 넣어 본뜰 서식을 찾는다.
- 문제가 하나라도 있으면 아무것도 저장하지 않고 exit 2: 없는 주소, 지운 칸, 고친 고정 문단, 차례가 바뀌거나 두 번 나온 표지, export 뒤에 바뀐 원본(편집 글 머리의 sha256으로 확인).
- 결과 확인은 `qa_hwpx.py 결과.hwpx`. 문단을 더하거나 지웠으면 구조가 바뀌므로 `--origin` 없이 본다. 글만 고쳤으면 `--origin 문서.hwpx`.

### 점검 지적을 한글 메모로: scripts/memo_hwpx.py

```bash
python3 scripts/memo_hwpx.py 문서.hwpx 검토본.hwpx --lint [--writing] [--author 검토자]
python3 scripts/memo_hwpx.py 문서.hwpx 검토본.hwpx memos.json   # [{"anchor": "문구", "text": "메모", "occurrence": 0}]
```

- 본문 글·서식은 그대로 두고 문구 앞뒤에 한글 메모 필드를 끼운다. 받는 사람은 한글의 메모 창에서 지적과 제안을 본다. "이 문서 점검해 줘"에 JSON 목록 대신 검토본으로 답할 때 쓴다.
- `--lint`는 `gonmun_lint.py`(공문 표기) 지적을, `--writing`을 더하면 `slop_lint.py`(AI 문체) 지적도 그 문구에 단다. 찾지 못한 지적은 `skipped`로 알린다. 직접 준 memos.json에서 문구를 찾지 못하면 저장하지 않고 exit 2.
- 메모 모양이 없는 문서에는 한글 기본 메모 모양을 넣는다. 메모를 단 문단은 줄 배치 캐시를 지운다. 메모가 구조를 바꾸므로 `qa_hwpx.py --origin` 대신 `qa_hwpx.py 검토본.hwpx`로 확인한다. 메모 글은 검수기·미리보기 글에 섞이지 않는다.
- 같은 문구가 문서에 여러 번 있는데 `occurrence`를 주지 않으면, 자리마다 앞뒤 글을 보여 주고 저장하지 않는다(exit 2). `seal_hwpx.py`도 같다(`--occurrence N`). 신청인·보증인처럼 "(인)"이 여럿인 양식에서 엉뚱한 자리에 찍지 않게 한다.
- 메모 XML 꼴은 kordoc(MIT) `src/form/memo.ts`(한글 저장본과 같은 꼴)를 옮겼다.

### 개인정보 가리기: scripts/redact_hwpx.py

```bash
python3 scripts/redact_hwpx.py 문서.hwpx --dry-run [--names]       # 가릴 곳만 보기
python3 scripts/redact_hwpx.py 문서.hwpx 가린본.hwpx [--names] [--rules rrn,phone,email,card,account,passport,driver,brn,crn,name,address] [--mask ●] [--strip-exif]
python3 scripts/redact_hwpx.py 문서.hwpx 사본.hwpx --exif-only       # 사진 정보만 지우기(글은 그대로)
```

- `--strip-exif`: 문서 안 JPEG·PNG 사진의 사진 정보(찍은 곳 GPS·기기·날짜 EXIF, XMP, IPTC)도 지운다. 그림은 다시 압축하지 않고(화질 그대로) 정보 덩이만 떼며, JPEG 방향 값은 남겨 보이는 모양이 같다. 저장 뒤 다시 읽어 남았으면 결과 파일을 지우고 exit 2. 휴대전화 사진을 한글에서 바로 넣은 문서는 밖으로 보내기 전에 쓴다(`qa_hwpx.py`·`check_privacy.py`가 GPS 정보를 알려 준다).

- 서식을 그대로 두고 번호의 숫자·글자만 같은 수의 `●`로 바꾼다. 주민·외국인등록번호는 뒤 7자리, 전화는 가운데 자리, 전자우편은 첫 글자 뒤 로컬 부분, 카드는 가운데 8자리, 계좌는 끝 묶음 앞, 사업자번호는 뒤 5자리.
- 본문·표·글상자·머리말·꼬리말·각주·메모, 문단 밖 글(문서 정보), 모든 속성값(누름틀 안내문, 하이퍼링크)을 본다. run이 갈라 놓은 번호도 문단 글을 이어서 찾는다.
- 표 칸은 병합을 센 실제 열의 머리를 문맥으로 본다. 맨 위 제목 행, 두 줄 머리, 세로로 병합한 부서 칸이 있어도 `성명`·`주민등록번호`·`계좌번호` 열 아래 값을 가린다. 열 머리가 계좌면 붙여 쓴 번호도 계좌로 본다.
- 칸 글을 이어서도 찾는다.
  - 좁은 칸에서 줄이 바뀐 번호: `900101-⏎1234568`, `010-2345-⏎6789`, `gildong@⏎example.kr`(문단 사이와 강제 줄 나눔 모두).
  - 칸을 나눠 적은 번호: `주민등록번호 | 900101 | 1234568`, 열 머리가 `주민등록번호(앞) | 주민등록번호(뒤)`인 표.
  - 별지 서식처럼 한 칸에 한 글자씩 적은 번호(한 글자 칸이 다섯 넘게 이어질 때).
  - 은행별 건수처럼 번호 이름표가 없는 통계 행은 그대로 둔다.
- 이름표가 있으면 표기가 달라도 잡는다: 하이픈 앞뒤를 띄운 번호(`010 - 2345 - 6789`, 계좌·카드·사업자·면허), 구분자가 하나뿐인 전화(`010-34567891`, `전화 02-4501299`), 이름표에 붙은 전화(`TEL02-450-1234`), `(+82)`, 엑셀에서 앞 0 이 빠진 번호(`연락처 1023456789`), 외국 여권(`여권번호 E12345678`). `콜센터 예산 1120000000`, `관리번호 2019-141-0002`, `민원여권과` 같은 부서 이름은 가리지 않는다.
- 미리보기 그림(`Preview/PrvImage.*`)은 형식(PNG·JPEG·GIF·BMP)과 상관없이 같은 크기의 흰 그림으로 바꾼다. 형식을 모르는 미리보기 그림이 있으면 저장하지 않고 exit 2(결과의 `unchecked`).
- 본문을 고쳤으면 미리보기 글은 새로 만든다. 본문은 그대로인데 옛 미리보기 글(`Preview/PrvText.txt`)에만 번호가 남은 문서는 미리보기 글을 직접 가린다(결과 `found`의 `entry`가 `Preview/PrvText.txt`).
- `crn`(법인등록번호)은 등기로 공개되는 번호라 기본에서 빠져 있다. `--rules`에 넣으면 `법인(등록)번호` 이름표 옆에서 검증 숫자가 맞는 번호의 뒤 7자리를 가린다(`--rules rrn,phone,…,crn`처럼 다른 규칙과 함께 적는다).
- `--names`(또는 `--rules`에 `name`·`address`)를 주면 사람 이름과 주소도 가린다. 기본은 꺼져 있다. 모양만으로는 사람 이름과 낱말이 갈리지 않아서, 문맥이 있을 때만 잡는다.
  - 이름: 아래 문맥이 있을 때만 잡고 성은 남긴다(`홍●●`, 겹성 `남궁●●`).
    - 이름표: `성명:`, `이름:`
    - 서명란: `홍길동 (인)`, `홍 길 동 ㊞`, `서명: 홍길동`, 동의자·위임인·수임인·서약자·확인자 뒤 이름
    - 표 문맥: 머리칸이 `성명`·`담당자`·`예금주`인 열, `성명 | 홍길동`처럼 옆 칸 이름표, 결재란 `주무관 | 김서준`
    - 당사자 역할어: 신청인·보호자·피해자·예금주 …
    - 직함: `과장 홍길동`, `홍길동 과장`
    - 호칭: `씨`, `님`
    - 연락처·나이 괄호: `유다온(010-…)`, `박도현(만 52세)`
    - 이름 나열과 회의록 화자 표지: `○위원장 한도윤`
  - 걸러 내는 것: `교장 공모제`, `안전성 검사`, `김해김씨`처럼 이름이 아닌 것은 낱말 사전과 꼴 규칙으로 걸러 낸다. 문맥 없는 맨 이름(`이수아는 …`)은 못 잡는다.
  - 주소: 시·도·시·군·구 사전으로 시작해 도로명+건물번호, 동·리+번지, `N동 N호`로 끝날 때만 잡는다.
    - 시·도·시·군·구는 남기고 그 뒤를 가린다: `서울특별시 강남구 ●●●● ●●●, ●●`.
    - `주소:`·`소재지` 이름표 뒤, `주소` 열 아래 칸, `도봉로 1234(쌍문동)`처럼 참고 항목 괄호가 있으면 행정구역 없이도 잡는다.
    - `창녕군 길곡면 전역`처럼 행정구역만 있는 글과 `자양로 000` 같은 자리 표시 번호는 주소가 아니다.
  - 먼저 `--dry-run --names`로 잡힌 것과 빠진 것을 확인한다. 빠진 이름은 사람이 따로 알린다.
- 저장한 뒤 다시 읽어 검사하고, 남은 것이 있으면 결과를 지우고 exit 2. 저장할 때 무결성 검사(아래)도 한다.
- 그림 속 글자는 가리지 않는다(결과의 `images` 수를 보고 사람이 본다).
- `hwpx_check.py`의 `privacy` 점검은 찾기만 하고, 이 도구는 가린 사본을 만든다.
- 규칙은 kordoc(MIT) `src/redact-rules.ts`·`src/redact-name-address.ts`, 표 문맥은 `src/redact-table.ts`·`src/redact-cells.ts`, 동작은 `src/redact-hwpx.ts`를 간추려 옮겼다(`scripts/pii_rules.py`, `scripts/pii_names.py`, `scripts/pii_table.py`, v4.25.88 기준). kordoc 4.25.86 이하 규칙으로 가린 파일(이 저장소의 예전 판 포함)은 다시 가리기를 권한다.

### 글꼴 바꾸기: scripts/replace_font.py

```bash
python3 scripts/replace_font.py 문서.hwpx --list                                   # 쓰인 글꼴과 글 조각 수
python3 scripts/replace_font.py 문서.hwpx 결과.hwpx --hangul-only [--serif 함초롬바탕] [--sans 함초롬돋움]
python3 scripts/replace_font.py 문서.hwpx 결과.hwpx --map "휴먼명조=함초롬바탕" [--map "옛=새" …]
```

- `layout_lint.py`의 `hangul_only_font` 힌트(한컴 한글에만 딸린 글꼴)를 고치는 짝이다. `--hangul-only`는 같은 기준으로 글꼴을 골라, 이름에 명조·바탕·신명·세명이 들면 `--serif`, 아니면 `--sans`로 바꾼다.
- header.xml의 글꼴 목록만 고친다. 같은 언어 목록에 새 이름이 이미 있으면 글자 모양의 글꼴 번호만 그쪽으로 옮기고, 없으면 그 자리 글꼴의 이름을 바꾼다(옛 글꼴의 대체 글꼴·유형 정보·넣은 글꼴 표시는 지운다). 본문·표·서식 번호는 그대로다.
- `--map`의 옛 이름이 문서에 없으면 저장하지 않고 exit 2. 결과는 header.xml이 원본과 달라 `qa_hwpx.py --origin` 대신 `qa_hwpx.py 결과.hwpx`로 확인한다.

### 저장할 때 무결성 검사: scripts/integrity.py

고쳐서 새 파일로 저장하는 도구들은 저장 직후 결과를 원본과 바이트·구조로 견준다. 이런 도구들이다.
- 채우기: `fill_hwpx.py`, `fill_cells_hwpx.py`, `fill_fields_hwpx.py`
- 편집: `redact_hwpx.py`, `memo_hwpx.py`, `seal_hwpx.py`, `image_hwpx.py`, `para_hwpx.py`, `patch_hwpx.py`, `replace_font.py`

견주는 것은 다섯 가지다.
- 원본 파일 목록과 순서가 그대로인가(도구가 일부러 더하거나 뺀 것만 다르다)
- 손대지 않은 파일이 바이트까지 같은가(미리보기는 새로 만드니 뺀다)
- 바꾼 XML이 엄격하게 읽히는가
- 글만 고치는 도구(`fill_hwpx.py`, `redact_hwpx.py`)는 구역의 태그 순서가 원본과 같은가
- 본문 구역의 표·그림·도형·수식·OLE·차트·누름틀·메모·하이퍼링크·책갈피·각주·미주·머리말·꼬리말 수가 줄지 않았는가(편집 도중 개체를 통째로 잃지 않게. 일부러 지우는 도구는 `may_drop`으로 종류를 밝힌다)

- 어긋나면 결과를 지우고 exit 2 한다. 도구 버그이니 메시지를 그대로 알린다.
- 따로 확인할 때는 `python3 scripts/integrity.py 원본.hwpx 결과.hwpx`를 쓴다. 이때는 바뀐·더해진·없어진 파일 목록도 보여 준다.
- `check_hwpx.py 결과.hwpx 원본.hwpx`(`qa_hwpx.py --origin`)도 원본에 있던 파일이 없어지면 오류로, 본문·서식 밖에서 달라진 파일은 목록으로 알린다.
- kordoc(MIT) `src/roundtrip/integrity.ts`를 옮겼다.

## 점검·검수

### 문서 점검: scripts/hwpx_check.py

만들거나 채운 문서, 또는 받은 문서를 점검한다. 결과는 '다시 볼 곳' 목록이며 최종 판단은 사람이 한다.

```bash
python3 scripts/hwpx_check.py FILE.hwpx [--letter] [--only structure,layout,numbers,privacy,official]
```

- `structure`: 표 안의 표, 좁은 칸, 칸보다 넓은 그림, 도형 밖으로 넘치는 글, 겹친 도형(.hwpx만)
- `layout`(`layout_lint.py`, 표준 라이브러리만): 세로로 3행 이상 합쳤거나 합친 칸이 1/3을 넘는 표, 빈 문단 5개 이상 연속, 한컴 한글에만 딸린 글꼴(한양·휴먼·신명·HCI·`#`·`-`로 시작하는 글꼴 등, 다른 프로그램에서 다른 글꼴로 바뀜), 본문 높이를 넘는데 제목 줄 반복이 꺼진 표. 병합 점유율은 `sum(행폭×열폭−1)/(행×열)`. 모두 힌트이며 구조 점검 통과·실패에 영향이 없다. 결과의 `address`는 `fill_cells_hwpx.py inspect`와 같은 주소(`S0.T2`, `S0.P12`). 따로 돌릴 때 `python3 scripts/layout_lint.py FILE.hwpx [--json]`
- `numbers`: 인원·비율 짝 대조, 표 합계 대조, 채우지 않은 자리(○○, [확인])
- `privacy`: 주민·외국인등록번호 꼴(생년월일 검증), 전화번호(+82 포함), 전자우편, 카드번호(Luhn), 계좌번호(계좌·은행 이름표 옆), 여권·운전면허·사업자등록번호, 학년·반과 함께 적힌 이름, 생년월일, 주소, 사진의 GPS 정보. 주민번호·카드번호는 반드시 지움(exit 1), 나머지는 살펴봄
- `official`: 항목 기호 차례, 날짜·시간 표기. `--letter`를 붙이면 공문 꼴 문서의 금액 한글 병기·붙임·끝. 표시도 본다

사용자가 넣으라고 준 문장이나 양식 원래의 표기에서 나온 것은 고치지 않고 목록으로만 알린다.

### 검증 도구를 따로 돌릴 때

`qa_hwpx.py`가 아래 둘을 한 번에 돌린다. 따로 돌릴 때:

1. `python3 scripts/verify_hwpx.py FILE.hwpx`(표준 라이브러리만): `VALID HWPX`가 나와야 한다. zip 구조, mimetype(맨 앞·무압축), 필수 파트, XML 파싱, 본문 텍스트를 확인한다. 도식 문서는 `hwpx_diagrams.py`의 lint 결과도 함께 본다.
2. `python3 scripts/check_hwpx.py FILE.hwpx [원본.hwpx]`: `확인 통과`가 나와야 한다.
   - 서식 번호(charPr·paraPr·borderFill·style) 참조가 header.xml에 모두 있는지, 표 칸 수가 맞는지 본다(verify·validate로는 잡히지 않는 서식 번호 오류).
   - 남은 `○○` 자리도 목록으로 나온다. 양식을 채웠으면 원본을 함께 주어 서식·표 구조가 바뀌지 않았는지 비교한다.
   - 빈 ZIP, UTF-8이 아닌 mimetype, 칸 주소(`cellAddr`)가 없는 표 칸도 멈추지 않고 `오류:`로 보고한다.

설명(대체텍스트, 한글의 개체 설명문)이 없거나 한글 기본값("그림입니다.", "사각형입니다.", "원본 그림의 이름: …")뿐인 그림·도형도 `대체텍스트를 확인할 그림·도형` 아래 `  * ` 줄로 알린다(`qa_hwpx.py`의 `alt_text`). 오류는 아니다. 화면낭독기가 읽으므로 무엇을 보여 주는지 짧게 적는다(예: "학교 전경 사진", "2026년 예산 추이 그래프"). 글이 든 글상자와 선은 보지 않는다.

### AI 친화 보고서 (행정안전부, 2026. 8.)

행정안전부는 2026. 8. 24. 보도자료(혁신행정담당관, 「복잡한 표·그림 대신 고품질 텍스트로 행안부, 인공지능(AI) 친화적 보고서 전면 도입」)로 실·국장 보고서까지 AI 친화적 작성을 넓혔다. 핵심 원칙은 둘이다.

1. 표·그림 데이터의 구조 명확화: 표·그림은 상단에 제목을 표기하고 번호 등으로 순서 표시, 셀은 단순하게 병합
2. 보고서 맥락의 명확화: 문장은 서술식으로 작성, 항목 표시 표준화(Ⅰ., 1., 가., 1), 가)), 불필요한 시각적 꾸미기 지양

```bash
python3 scripts/layout_lint.py 보고서.hwpx --ai-friendly [--strict] [--json]   # qa_hwpx.py --ai-friendly 와 같다
```

| 규칙 | 켜짐 | 원문 근거 |
|---|---|---|
| `nested_table` 표 안의 표 | `--ai-friendly` | 원칙 1, 예시 "표 안의 표 등 복잡한 구조" |
| `table_caption` 3행 이상 표 위에 `< ○○ >`·`[표 1]`·`표 1.` 꼴 제목이 없음. `보도시점`·`배포`·`엠바고` 칸이 있거나 `담당 부서`와 `책임자`·`담당자` 칸이 함께 있는 머리말·담당 표는 뺀다 | `--ai-friendly` | 원칙 1, 예시 "표 제목 부재" |
| `heading_table` 번호 칸 + 짧은 제목 칸뿐인 1행 표, `서면보고 \| 날짜 \| 부서` 머리정보 표 | `--ai-friendly` | 원칙 2, 예시 "디자인 표를 활용한 제목·목차 꾸미기" |
| `period_abbrev` `'25하)`·`'26상)` | `--ai-friendly` | 예시 적용 후 "'25년 하반기" |
| `title_box` 글이 든 1칸 표 | `--strict` | 예시의 제목 상자. 법정 간이기안문·보도자료 제목 상자도 이 꼴이라 기본은 끔 |
| `letter_spacing` `내  용`처럼 낱자 사이 띄움 | `--strict` | 예시 "적용 전" 표 머리. 서식 라벨(`성   명`)도 걸림 |
| `noun_ending` ○·- 항목이 명사로 끝남(`… 개선 요구 지속`) | `--strict` | 원칙 2 "서술식" |

- 원문의 "서술식"은 `~합니다`가 아니다. 예시의 적용 후 문장은 `… 제기되고 있음`, `… 응답함`, `… 마련할 예정임`처럼 주어와 서술어를 갖춘 문장이다. 그래서 어미(서술식·개조식) 혼용은 보지 않고, 명사로 끝나 서술어가 빠진 항목만 본다.
- 셀 병합은 예시의 적용 후 표에도 본문 행 세로 병합 2칸이 있다. 병합 과다는 기본 규칙의 `deep_merge`(세로 3행 이상 또는 점유율 1/3 이상)로만 본다.
- 한컴 전용 글꼴·빈 줄 연속은 원칙에 없는 일반 호환성 힌트다(기본 규칙). 원문 보도자료도 휴먼명조를 쓴다.
- HY 글꼴(HY견명조·HY헤드라인M 등)은 MS Office 한국어판에도 함께 설치되므로 한컴 전용으로 보지 않는다. 이음오피스(pblsketch/ieumoffice)의 행정문서 점검은 HY 글꼴도 한글 전용으로 본다. 둘 다 공식 목록은 아니다.
- 기준값은 이음오피스가 행안부 보도자료 40개·보고서 18개로 잰 결과(`docs/plans/ai-friendly-docs.md` 8.1·8.2절)와 맞춰 보았다. 빈 줄 기준 5(3이면 40/40 문서에서 걸림), 표 제목 규칙에서 머리말 표 제외(보도자료 "표 제목 없음" 131곳 중 119곳이 머리말 표)가 그 결과다.
- 보도자료·기안문·서식 문서에는 쓰지 않는다(표 제목이 없는 머리 표가 정상이다).
- 원칙과 예시는 행정안전부 보도자료(2026. 8. 24.)에서 옮겼다. "가이드라인 2.0"이라는 이름이나 금지 글꼴 목록은 보도자료에 없다.

### 잔존 예시·금지어: scripts/residue_check.py

작년 문서를 복제해 올해 문서를 만들 때 남은 문구를 문서 전체(본문·표 칸·머리말·꼬리말·각주·글상자·누름틀 글·문서 정보·미리보기 글)에서 찾는다. 표준 라이브러리만 쓴다.

```bash
python3 scripts/residue_check.py 결과.hwpx --forbid 2025년 --forbid 김전임 [--forbid-file 목록.json] [--mask-values]
```

- `--forbid`로 준 글이 하나라도 남으면 exit 1(`qa_hwpx.py --forbid`면 `ok`가 false). 공백과 눈에 안 띄는 문자 차이는 무시하고 견준다.
- 기본 잔존 예시 패턴 `□□`·`OOO`·`(예시)`·`YYYY`는 참고로만 알린다(`--no-defaults`로 끔). `○○`는 `check_hwpx.py`가 따로 알린다. `홍길동` 같은 예시 이름은 실제 이름일 수 있어 기본 목록에 없으니 필요하면 `--forbid`로 준다.

### 채운 양식의 남은 빈칸: scripts/form_review.py

양식을 채운 뒤 아직 비어 있는 칸을 이름표(왼쪽 칸, 또는 머리 행)로 나눠 알린다. `qa_hwpx.py --origin`이 advisory `form` 항목으로 부른다. 표준 라이브러리만 쓴다.

```bash
python3 scripts/form_review.py 채운양식.hwpx [--origin 원본양식.hwpx] [--mask-values]
```

- `required`: 이름표에 "필수"가 있거나, 문서에 "* 표시는 필수"·"*는 반드시 기입" 같은 범례가 있고 이름표에 `*`가 붙은 빈칸. 범례가 없는 문서의 `*`(각주 표시 등)는 필수로 보지 않는다. 남아 있으면 exit 1.
- `personal`: 서명·날인·결재·자필·"직접 기입"·(인) 칸. 본인이 직접 쓰거나 도장을 찍을 자리라 채우지 않는다. 부서명·문서명·도서명의 "서명"은 서명이 아니다.
- `blank`: 그 밖에 성명·연락처·주소·일자 같은 이름표 옆 빈칸(참고).
- `--origin`: 원본에서 비어 있던 직접 기입 칸에 글이 들어가면 `personal_filled`로 알리고 exit 1. "(서명 또는 인)"만 든 성명 칸에 그 표시를 남긴 채 이름을 앞에 쓴 것은 알리지 않는다.
- 머리 칸·보호 칸, 체크 상자(□)가 든 칸, 표·그림이 든 칸, 통계표처럼 이름표가 없는 칸은 보지 않는다.
- 착상은 이음오피스(pblsketch/ieumoffice) v0.14.2 「양식 점검」(`apps/hwp/studio-plugin/form-review.mjs`)에서 얻었다. 코드는 새로 썼다.

### 채운 뒤 쪽 밀림: scripts/drift_check.py

양식을 채운 뒤 글이 길어져 늘어난 줄, 커지는 표 행, 더 생길 쪽을 미리 알린다. 구조는 그대로라 `check_hwpx.py --origin`은 통과해도 줄이 늘면 뒤 내용이 다음 쪽으로 밀린다. `qa_hwpx.py --origin`이 advisory `drift` 항목으로 부른다. 표준 라이브러리만 쓴다.

```bash
python3 scripts/drift_check.py 채운양식.hwpx --origin 원본양식.hwpx [--mask-values]
```

- 글이 바뀐 문단마다 채우기 전 줄 수(원본의 줄 배치 캐시 `hp:linesegarray`, 없으면 어림)와 채운 뒤 어림 줄 수(`glyph_width.py`의 글자 폭 표, 글자 크기·장평·자간, 글자/어절 줄 나눔, 줄 폭)를 견준다. 어림은 일부러 넓게 잡으므로 원본 줄 수와 원본 어림 둘 다보다 클 때만 `grown`에 넣는다.
- 표 칸은 칸 안 글 높이가 원본 칸 높이를 넘을 때만 `row_grows: true`. `fill_cells_hwpx.py`의 `rows`로 더한 행은 `rows_added`.
- `page_spill`: 원본 마지막 쪽에 남은 빈 높이(그 쪽 문단 모두에 캐시가 있을 때 `last_page_slack_mm`)보다 늘어난 높이 합(`total_added_mm`)이 크거나, 늘어난 높이가 본문 한 쪽 이상이면 true, exit 1.
- 늘어난 칸은 글을 줄이거나(사용자에게 물어서) `render_hwpx.py`로 그려 실제 쪽 수를 확인한다. 어림이라 몇 mm는 다를 수 있다.
- 착상은 BlackBuddle/hwpx-docs 의 `hd guard` BUDGET 점검에서 얻었다. 코드는 새로 썼다(그 저장소는 AGPL-3.0).

### 입력 zip 안전 검사: scripts/zip_gate.py

받은 `.hwpx`를 여는 도구(검증·채우기·편집·내보내기·렌더)는 먼저 `zip_gate`로 거른다. zip 헤더의 크기를 믿지 않고 실제로 풀면서 바이트를 세다가 파트 수(4096개)·파트 크기(256 MiB)·전체 크기(1024 MiB)·비정상 압축률을 넘으면 멈춘다. `../`·절대 경로·역슬래시 이름, 같은 이름 파트 두 개, CRC 오류도 막는다. 상한은 `HWPX_ZIP_MAX_ENTRIES`·`HWPX_ZIP_MAX_ENTRY_MB`·`HWPX_ZIP_MAX_TOTAL_MB` 환경 변수로 바꾼다. 따로 확인할 때 `python3 scripts/zip_gate.py FILE.hwpx`.

### 최종화·네임스페이스·구조 검사

```bash
python3 scripts/fix_namespaces.py 결과.hwpx                          # ns0 프리픽스 → hh/hp 표준 프리픽스
python3 scripts/finalize_hwpx.py 결과.hwpx --strip-linesegarray --layout  # 줄배치 캐시 제거 + 레이아웃 위험 점검
python3 scripts/validate.py 결과.hwpx                                # 구조 검사(verify_hwpx보다 상세)
```

python-hwpx로 만든 파일은 한글 뷰어에서 빈 페이지로 보일 수 있으니 fix_namespaces.py를 거친다. XML을 직접 고친 뒤에는 finalize_hwpx.py로 줄 배치 캐시(hp:linesegarray)를 지워 한컴 손상 경고를 피한다. `fill_hwpx.py`·`fill_cells_hwpx.py`는 바꾼 문단의 캐시를 스스로 지우므로 그 결과에는 따로 할 필요가 없다.

### 공문서 표기·문체 검수: scripts/gonmun_lint.py, scripts/munche_lint.py

```bash
python3 scripts/gonmun_lint.py --hwpx 문서.hwpx     # 날짜·시간·금액·붙임 표기 (2025 행정업무운영 편람)
                                                    # + 요일 대조, 금액 한글 병기 대조, 기간 대시·물결표 띄움, 두음법칙,
                                                    #   외래어·맞춤법·차별 표현·공공언어, '끝.'·붙임 2타 (kordoc 이식)
                                                    # + 옛 규정 이름(OLD_LAW_NAME), 개인정보 동의서 고지 4항목
                                                    #   (CONSENT_NOTICE_MISSING), 문서 정보의 문서요지·키워드
                                                    #   (DOC_SUMMARY_MISSING·DOC_KEYWORD_MISSING, --hwpx 일 때만)
python3 scripts/munche_lint.py 본문.txt              # 문체(종결·사역·피동 등) 검문
```

공문서를 만들거나 채운 뒤 돌려서 표기법 오류를 잡는다. 문서 전체에 대한 지적(문서 정보·동의서 고지)은 `"scope": "document"`가 붙고, `memo_hwpx.py --lint`는 이것을 메모로 달지 않는다.

**문서요지·키워드**

- 근거: 「행정업무의 운영 및 혁신에 관한 규정」 제5조제2항제1호(2026. 5. 19. 개정, 2026. 10. 2. 시행)는 전자문서를 "개방형 문서 형식으로 문서요지와 키워드를 포함하여" 작성하라고 한다.
- 자리: 한글의 파일 > 문서 정보 > 설명·키워드 칸이 `Contents/content.hpf`의 `description`·`keyword`다.
- 넣는 방법: `make_hwpx_blocks.py`·`make_hwpx.py` 명세의 `"summary"`, `"keywords"`(목록 또는 쉼표 글, 한글 키 `"요지"`·`"키워드"`도 받는다), `make_hwpx_blocks.py --summary … --keywords 가,나`, `build_hwpx.py --summary … --keywords …`.
- 채우기 도구는 원본의 문서 정보를 그대로 둔다.

### 보고서 검수 (윤문·구성·예산·수치)

[kordoc](https://github.com/chrisryugj/kordoc)(MIT)의 검수 규칙을 Python으로 옮겼다. 네 도구 모두 표준 라이브러리만 쓰고, `.md`/`.txt` 원고와 `.hwpx`를 받는다(.hwpx 는 문단 단계를 들여쓰기로, 표를 `| 칸 |` 줄로 읽는다). `--json` 으로 기계용 출력. 한 번에 돌리려면 `qa_hwpx.py 문서.hwpx --review --writing`.

| 도구 | 보는 것 | 종료 코드 |
|---|---|---|
| `slop_lint.py` | 결론적으로·요컨대(error), 시사하는 바가·게임체인저(error), 획기적·극대화, 급변하는·중요성이 날로, 만족도 향상·체감도 높은, 번역투 반복, "A, B, 그리고 C", 줄 첫머리 이는·이를 통해 반복, 이모지, 숫자 없이 강화·제고로 끝나는 줄이 15% 이상 | error 있으면 2 |
| `logic_lint.py` | 장 이름에 역할(배경·현황·문제·방안·실행·효과)을 매겨 왜 → 무엇을 → 어떻게 흐름을 본다. 서론·본론·결론 장 이름(error), 방안만 있고 배경·근거가 없음(error), 일정·예산 장 없음, 배경에 수치·법령·날짜·○○ 없음, 짝 없는 문제점, 기대효과에 목표치 없음 | error 있으면 2 |
| `budget_lint.py` | `단가 × 수량 × 기간 = 금액` 식 검산, 표 합계 행 = 항목(또는 소계) 합(비율·단가 열 제외), $·USD 표기, 원화 없는 달러, 환율 기준 누락, 증감 기준(본예산·추경) 누락 | error 있으면 1 |
| `number_lint.py` | 표 앞뒤 본문의 수치("218억원", "1,250명")가 근처 표에 있는지. 기준·목표값("이상", "목표")은 뺀다. 오류가 아니라 확인 목록 | 늘 0 |

- 구성 검수는 장이 셋 이상인 보고서·계획서만 판정한다. 기안문·통지문은 거의 걸리지 않는다.
- 문제점과 방안의 짝은 낱말 대조라 같은 뜻 다른 낱말은 놓친다. 방안 첫머리에 `(○○ 공백 해소)`처럼 어느 문제에 답하는지 적으면 검수기와 결재권자 모두에게 짝이 보인다.
- 사용자가 준 문장에서 나온 지적은 고치지 말고 알리기만 한다(SKILL.md 검증 절).
- 수치·이름·일자는 지어내지 않는다. 배경·기대효과에 사실이 없다는 지적은 `○○` 자리표시로 두고 채울 곳으로 안내해도 통과한다.

### 계획서 근거 번호: scripts/source_check.py

받은 자료와 정할 것이 많은 계획서·보고서는 쓰기 전에 **근거 기록**(`근거기록.md`)을 만든다. 받은 자료마다 `REF-1`, 정할 것마다 `D-1` 번호를 붙여 표로 적고, 원고의 문장·항목 끝에 `(REF-1)`, `(D-2)`로 근거를 밝힌다. 그러면 결재권자가 "이 숫자 어디서 나왔어?"라고 물을 때 바로 답할 수 있고, 아직 정하지 않은 것을 정한 것처럼 쓰는 일을 막는다. 예시는 `examples/plan/sources.md`(기록)와 `examples/plan/plan.md`(원고).

```bash
python3 scripts/source_check.py check 원고.md 근거기록.md [--json]     # 원고 대신 결과.hwpx 도 된다
python3 scripts/source_check.py strip 원고.md 보낼원고.md              # 근거 표시만 지운 사본
```

- 근거 기록의 표는 첫 칸이 번호인 행만 읽는다. 자료 표는 `| REF-1 | 자료 | 받은 날 | 쓴 내용 |`, 결정 표는 `| D-1 | 결정할 것 | 결과 | 근거(REF 번호) |`.
- 오류(exit 1): 기록에 없는 번호를 부름(`missing_ref`·`missing_decision`), 결과가 비었거나 "미정"인 결정을 부름(`undecided`), 결과는 있는데 근거 칸이 비었거나 없는 REF를 부름(`decision_basis`).
- 알림: 부르지 않은 자료(`unused_ref`), 남은 결정 거리(`open_decision`), 수치가 있는데 근거 번호가 없는 줄(`uncited_numbers`, 날짜·시각 제외, 표는 바로 아래 ※ 줄에 근거가 있으면 된다).
- 미정 결정을 원고에 쓰려면 사용자에게 먼저 물어 기록의 결과 칸을 채운다. 지어내지 않는다.
- 받는 사람에게 보낼 문서는 `strip`한 원고로 만든다(`make_hwpx_blocks.py 보낼원고.md 결과.hwpx`). 기관이 근거 표시를 남기라고 하면 그대로 둔다. 근거 기록은 사용자에게 함께 준다.
- 착상은 BlackBuddle/hwpx-docs(AGPL-3.0)의 `examples/plan-workflow`에서 얻었다. 코드와 예시 글은 새로 썼다.

### 필요할 때만 쓰는 도구

| 상황 | 명령 | 자세히 |
|---|---|---|
| 확정 문구가 빠지거나 바뀌지 않았는지 | `python3 scripts/check_locked.py 수정본.hwpx locked.txt` | [글 점검](text-review.md) |
| 고친 곳 전후 비교표 | `python3 scripts/difftext.py 원본.hwpx 수정본.hwpx -o 변경표.md` | [글 점검](text-review.md) |
| 본문 인용과 참고문헌 대조 | `python3 scripts/check_refs.py 수정본.hwpx` | [글 점검](text-review.md) |
| 같은 대상을 다른 표현·띄어쓰기로 섞어 썼는지 | `python3 scripts/check_terms.py 문서.hwpx [terms.json]` | [글 점검](text-review.md) |
| 예산 산출근거(단가 × 수량 × 기간) 검산 | `python3 scripts/budget_basis.py budget.json` | [양식 사전점검](form-preflight.md) |
| 완성 원고·문서 안의 산출근거 식·표 합계 재계산 | `python3 scripts/budget_lint.py 문서.hwpx` | 아래 [보고서 검수](#보고서-검수-윤문구성예산수치) |
| AI 문체 상투어(윤문)·보고서 구성 검수 | `python3 scripts/slop_lint.py 원고.md` / `python3 scripts/logic_lint.py 원고.md` | 아래 [보고서 검수](#보고서-검수-윤문구성예산수치) |
| 본문 수치가 표와 맞는지 | `python3 scripts/number_lint.py 문서.hwpx` | 아래 [보고서 검수](#보고서-검수-윤문구성예산수치) |
| 활동지·형성평가지 | `python3 scripts/hwpx_diagrams.py examples/school-worksheet.json` | [수업 자료](school-worksheets.md) |
| 새로 만든 문서 자동 조판 | `python3 scripts/typeset.py 새문서.hwpx -o 조판본.hwpx --new-document` | [자동 조판](typesetting.md) |

자동 조판은 새로 만든 문서에만 쓴다. 받은 양식이나 편집 제한이 있는 문서에 쓰면 서식·위치가 바뀌어 양식 보존 원칙(규칙 1)을 어긴다.

## 변환·렌더·내보내기

### HWP → HWPX 변환: scripts/convert_hwp.py

```bash
python3 scripts/convert_hwp.py 입력.hwp [-o 출력.hwpx] [--engine auto|hancom|rhwp|python-hwpx] [--json] [--force]
```

- 받은 `.hwp` 양식을 HWPX로 바꾼 뒤 `fill_hwpx.py`로 채운다. 변환한 파일은 한글에서 한 번 열어 모양이 같은지 확인한다.
- 출력 `.hwpx`(기본: 입력과 같은 이름)가 이미 있으면 덮어쓰지 않고 멈춘다. 다른 출력 경로를 주고, 정말 바꿀 때만 `--force`를 붙인다.
- 배포용·암호 문서는 변환할 수 없으니 한글에서 "다른 이름으로 저장 → HWPX"를 부탁한다.
- python-hwpx 엔진만 쓰는 예전 명령 `python3 scripts/hwp2hwpx.py 양식.hwp [양식.hwpx]`도 그대로 돈다.

| 엔진 | 필요한 것 | 비고 |
|---|---|---|
| `hancom` | Windows, 한컴 한글, 자동화 보안 모듈 등록 | `convert_hwp_hancom.ps1`(한컴 COM)을 부른다. 가장 정확하다 |
| `rhwp` | Node.js 18+, `scripts/vendor/rhwp` | 저장소의 rhwp WASM |
| `python-hwpx` | `pip install python-hwpx` | `hwp2hwpx.py`와 같은 엔진 |

- 기본 `--engine auto`는 위 차례로 쓸 수 있는 첫 엔진을 고르고, 변환이나 구조 검증에 실패하면 다음 엔진으로 넘어간다. 고른 엔진과 건너뛴 엔진·이유를 출력(`--json`이면 `engine`, `skipped`)에 남긴다.
- 엔진을 직접 고르면 넘어가지 않고 실패로 알린다.
- 어느 엔진이든 `validate.py`·`verify_hwpx.py`를 통과해야 결과를 쓴다.
- 폴더 안 `.hwp`를 한꺼번에 바꿀 때는 `powershell -File scripts/convert_hwp_hancom.ps1 폴더 -Recurse -OutputDirectory 출력폴더`를 직접 쓴다.

**세 엔진 모두 안 될 때**: 모두 실패하거나 모양이 크게 어긋나면 외부 도구 kordoc(MIT, 이 저장소의 의존성이 아님)을 시도해 볼 수 있다: `npx kordoc to-hwpx 입력.hwp -o 출력.hwpx`(Node.js 필요, 첫 실행에 npm에서 내려받음). kordoc은 속성 일치율 99.21%를 내세우지만 자체 측정이다. 결과는 다른 변환과 똑같이 `qa_hwpx.py 출력.hwpx --render out/`로 확인하고 한글에서 한 번 열어 본다. 받은 문서를 외부 패키지로 처리하는 것이므로 민감한 문서는 사용자에게 먼저 묻는다.

### 페이지 렌더링 검증: scripts/render_hwpx.py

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
  - `heading_at_page_bottom`: 쪽 맨 끝 줄이 제목(Ⅰ.·1.·가.·□ 꼴이나 본문보다 큰 글자)이고 본문은 다음 쪽에서 시작한다. 그 제목에 `keep_with_next`를 주거나 제목 앞에서 쪽을 나눈다. 다음 쪽도 `2.` 같은 항목으로 시작하면(목록이 이어짐) 알리지 않는다.
  - `table_pushed_whole`: 쪽이 35mm 이상 비었는데 다음 쪽이 표로 시작한다. 표가 통째로 넘어간 것이다. 표가 행 사이에서 나뉘게(글자처럼 취급 끔, 머리 행 반복; `typeset.py`가 긴 표에 해 준다) 하거나 앞 문단을 옮긴다. 한 행이 아주 높으면 행을 나눈다.
  - `page_number_missing`: 두 쪽 이상인데 쪽 번호가 없다. 공문서는 아래 가운데에 둔다(`make_hwpx_blocks.py`의 `"page_number": true`).
  - 뒤의 세 가지는 BlackBuddle/hwpx-docs(AGPL-3.0) pagefit의 gongmun 프로필 착상을 따라 새로 썼다. 자동으로 고치지는 않는다(rhwp와 한컴의 쪽 나눔이 몇 mm 다르기 때문).

**형광펜**

`--highlight`(여러 번) 또는 `--highlights-file`(JSON 글 목록)은 쪽 그림에서 그 글을 반투명 노란 형광펜으로 칠한다. 채운 값·고친 문구가 어디에 들어갔는지 빨리 찾아 보려는 것이고, `.hwpx`는 건드리지 않는다(`scripts/highlight.py`).

- rhwp 엔진: 쪽 SVG의 글자(글자마다 `<text>` 하나)를 차례대로 이어 찾는다. 빈칸은 무시하고 줄이 바뀌어도 이어 찾으며, 줄마다 사각형 하나를 쪽의 맨 위에 그린다. 쪽 SVG와 `pages.html`에 함께 넣으므로 Chromium PNG와 resvg PNG 모두에 나온다. `page_review`는 칠하기 전 그림으로 잰다.
- 한컴 엔진: PyMuPDF가 있으면 PDF 글자 위치로 칠한 `highlighted.pdf`를 만들어 쪽 PNG를 그것으로 만든다(`document.pdf`는 그대로). 없으면 `highlights.unavailable`에 이유를 남긴다. PDF에서는 `found`가 칠한 자리 수라 한 번 찾은 글이 여럿으로 셀 수 있다.
- render.json의 `highlights.items`에는 찾을 글 대신 차례 번호(`index`)·글자 수·찾은 수·쪽만 적는다(값이 개인정보일 수 있다). 찾지 못한 차례는 `highlights.missing`.
- `qa_hwpx.py 결과.hwpx --render out/ --highlight 홍길동`으로 함께 돌릴 수 있다.

### Markdown으로 내보내기: scripts/export_md.py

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
- 머리말·꼬리말·쪽 번호·각주는 싣지 않는다. 글자 모양(색·글꼴)과 쪽 배치는 옮기지 않는다.
- 내보낸 `.md`는 `make_hwpx_blocks.py 문서.md 새문서.hwpx`로 다시 만들 수 있다(이스케이프와 목록 안 항목 기호를 알아듣는다).
