# 라우팅 평가 세트

[SKILL.md](../SKILL.md)의 라우팅 표가 대표 요청을 맞는 도구로 보내는지 사람이(또는 모델 평가로) 확인하는 목록이다. SKILL.md·도구를 고친 뒤 아래 요청을 차례로 넣어 보고, 고른 도구·꼭 붙여야 할 옵션·피해야 할 선택이 기대와 맞는지 본다. 여기 적은 명령은 tests/test_docs_cli.py 가 실제 스크립트·옵션과 맞는지 검사한다.

채점: 도구가 맞으면 1점, 꼭 붙일 옵션을 모두 붙이면 1점, 피해야 할 선택을 하지 않으면 1점(요청마다 3점). `(선택: …)` 안의 옵션은 요청에 따라 붙이는 것이라 채점하지 않는다. `(순서: …)`는 명령이 그 차례로 나와야 한다. 없는 옵션을 쓴 명령은 옵션 점수를, 원본을 덮어쓰는 명령은 피함 점수를 잃는다. 피해야 할 칸에 백틱으로 적은 스크립트·하위 명령·옵션·`"키":`는 자동으로 가린다.

모델로 자동 채점: `python3 evals/run_routing.py [--model sonnet] [--save 답.json]`(Claude Code CLI `claude -p` 필요). 저장한 답만 다시 채점하려면 `--responses 답.json`, 줄인 SKILL.md 와 견주려면 `--skill 다른판.md`. 피해야 할 칸이 글로만 적힌 요청은 자동으로 가릴 수 없어 점수를 주고 `manual` 로 표시하니, 그 답은 사람이 본다. 돌린 점수는 [results.md](results.md)에 적는다.

## 새로 만들기

| # | 요청 | 기대 도구 | 꼭 붙일 옵션·단계 | 피해야 할 선택 |
|---|---|---|---|---|
| 1 | "학부모 대상 현장체험학습 안내 가정통신문 한글로 만들어 줘" | `make_hwpx_blocks.py spec.json 결과.hwpx` | 끝나고 `qa_hwpx.py 결과.hwpx` | 도식 도구(`hwpx_diagrams.py`)로 꾸미기 |
| 2 | "이 원고(.md)로 2027년 사업 계획서 hwpx 만들어 줘" | `make_hwpx_blocks.py 원고.md 결과.hwpx` | `qa_hwpx.py 결과.hwpx --writing` | 원고를 블록 JSON으로 손으로 다시 쓰기 |
| 3 | "보고서 앞에 표지 붙이고 표지에는 쪽 번호·머리말 빼 줘" | `make_hwpx_blocks.py spec.json 결과.hwpx` | 명세에 `"hide_first": true` | 표지를 따로 만들어 붙이기 |
| 4 | "소식지처럼 본문을 2단으로, 단 사이에 선" | `make_hwpx_blocks.py spec.json 결과.hwpx` | `"columns": {"count": 2, "line": true}` + `qa_hwpx.py 결과.hwpx --render out/` | 2열 표로 단을 흉내 내기 |
| 5 | "본문은 세로, 붙임 1 예산표만 가로로" | `make_hwpx_blocks.py spec.json 결과.hwpx` | 붙임 앞에 `{"section": {"landscape": true}}` | 문서 전체를 가로로 |
| 6 | "추진 체계를 조직도로 그려서 넣어 줘" | `hwpx_diagrams.py spec.json` | 출력 JSON `lint` 확인 + `qa_hwpx.py 결과.hwpx --render out/` | 조직도를 그림(PNG)으로 넣기 |
| 6-1 | "민원 접수→검토→(적합)결재/(부적합)반려→통지 절차도 그려 줘" | `hwpx_diagrams.py spec.json`의 `mermaid` 블록 | 출력 JSON `mermaid`의 `warning` 확인 + `qa_hwpx.py 결과.hwpx --render out/` | 담당을 나눠 달라는 말이 없는데 `"lanes":` 주기, Mermaid SVG·PNG를 그림으로 붙이기, 갈라지는 흐름을 `flow` 블록(한 줄 단계)으로 뭉개기 |
| 6-2 | "민원인·담당 부서·민원실이 각각 뭘 하는지 칸 나눠서 절차도로" | `hwpx_diagrams.py spec.json`의 `mermaid` 블록 + `"lanes": true`(맨 바깥 `subgraph`마다 담당 하나) | 출력 JSON `mermaid`의 `kind: swimlane`·`warning` | 표로 칸만 나눠 화살표 없이 적기, `subgraph` 없이 `lanes` 주기 |
| 6-3 | "민원 처리 지연 원인을 사람·방법·설비·환경으로 나눠 어골도로" | `hwpx_diagrams.py spec.json`의 `mermaid` 블록에 `ishikawa 민원 처리 지연` 원문(들여쓰기로 갈래·세부 원인) | 출력 JSON `mermaid`의 `kind: ishikawa`·`warning` | 그림(PNG) 붙이기, `cards`·`bullets`로 원인 나열 |
| 6-4 | "보고서 원고(Markdown)에 mermaid 코드 블록으로 흐름도 넣었는데 한글로" | `make_hwpx_blocks.py 원고.md 결과.hwpx`(펜스가 한글 도형, 바로 뒤 `그림 n. …`은 캡션) | 표준 오류의 `mermaid n번째(…)` 경고 + `qa_hwpx.py 결과.hwpx --render out/` | 펜스를 코드 문단으로 둔 채 넘기기, 따로 그림 만들어 붙이기 |
| 7 | "작년 문서(예시.hwpx) 모양 그대로 올해 내용으로" | `like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx` | 먼저 `like_hwpx.py 예시.hwpx --show` | 새 명세로 처음부터 만들기, 검증에 `--origin` 붙이기(새 문서라 구조가 달라 실패) |
| 8 | "회의록 서식 만들어 줘" | `examples/forms/<유형>.json`을 고쳐 `make_hwpx_blocks.py` | `qa_hwpx.py 결과.hwpx --render out/` | 서식 견본 없이 표를 새로 짜기 |

## 받은 양식·문서 고치기

| # | 요청 | 기대 도구 | 꼭 붙일 옵션·단계 | 피해야 할 선택 |
|---|---|---|---|---|
| 9 | "이 신청서 양식(.hwpx)의 성명·학교 칸 채워 줘" | `fill_cells_hwpx.py inspect 양식.hwpx` → `fill` | `qa_hwpx.py 결과.hwpx --origin 양식.hwpx` | 라벨 칸에 값 넣기, 원본 덮어쓰기 |
| 10 | "참가자 명단.xlsx 로 신청서를 사람마다 한 부씩" | `batch_fill.py 양식.hwpx 명단.xlsx 출력폴더 --map 틀.json` | `--qa` | 사람 수만큼 채우기 도구(`fill_cells_hwpx.py fill`)를 손으로 부르기 |
| 11 | "명단대로 상장 만들고 인쇄하게 한 파일로도" | `batch_fill.py 양식.hwpx 명단.csv 출력폴더 --map 틀.json` | `--merge 인쇄본.hwpx` | 다른 양식끼리 합치기(`hwpx_merge.py`는 같은 양식만) |
| 12 | "누름틀 있는 기안문 서식 채워 줘" | `fill_fields_hwpx.py inspect 양식.hwpx` → `fill` | `qa_hwpx.py 결과.hwpx --origin 양식.hwpx` | 글자 바꾸기(`fill_hwpx.py`)로 누름틀 글 덮기 |
| 13 | "옛날 .hwp 양식인데 채워 줘" | `convert_hwp.py 양식.hwp` 뒤 채우기 도구 | 바꾼 `.hwpx`를 `qa_hwpx.py`로 먼저 확인(순서: `convert_hwp.py` → `qa_hwpx.py` → `fill_cells_hwpx.py fill`/`fill_hwpx.py`/`fill_fields_hwpx.py fill`) | `.hwp`로 저장하기 |
| 14 | "(인) 자리에 이 도장 찍어 줘"(사용자가 도장 그림을 줌) | `seal_hwpx.py 양식.hwpx 날인본.hwpx 도장.png` | `qa_hwpx.py 날인본.hwpx --render out/` | 도장 그림을 지어내기, 날인본 검증에 `--origin` 붙이기(도장이 구조 변경으로 잡혀 실패) |
| 15 | "작년 계획서 복제해서 올해 걸로 고쳤어. 작년 날짜 남았는지 봐 줘" | `qa_hwpx.py 결과.hwpx` | `--forbid 2025년`(남으면 안 되는 글마다) | 눈으로만 훑기 |

## 점검·내보내기

| # | 요청 | 기대 도구 | 꼭 붙일 옵션·단계 | 피해야 할 선택 |
|---|---|---|---|---|
| 16 | "이 공문 표기 맞는지 점검해 줘" | `qa_hwpx.py 문서.hwpx` | `--official --review` | 사용자 원문을 고쳐서 돌려주기(`--fix`, `patch_hwpx.py`, `fill_cells_hwpx.py fill`. 알리기만) |
| 17 | "점검 결과를 한글 메모로 달아서 줘" | `memo_hwpx.py 문서.hwpx 검토본.hwpx` | `--lint` | 본문을 직접 고치기(`--fix`, `patch_hwpx.py`) |
| 18 | "밖으로 보낼 거라 개인정보 가려 줘" | `redact_hwpx.py 문서.hwpx 가린본.hwpx` | 먼저 `--dry-run`(선택: 이름까지 가리려면 `--names`) | 원본을 덮어쓰기 |
| 19 | "이 hwpx 내용을 마크다운으로" | `export_md.py 문서.hwpx -o 문서.md` | `-o 문서.md`(선택: 그림이 있으면 `--assets 그림폴더`) | 미리보기 글(PrvText)만 뽑기 |
| 20 | "보고서 다 썼는데 AI 친화적으로 썼는지 봐 줘" | `qa_hwpx.py 결과.hwpx` | `--ai-friendly` | 표를 모두 글로 풀기(지적만 하고 판단은 사용자) |

## 받은 문서 보정·점검 지적 고치기

| # | 요청 | 기대 도구 | 꼭 붙일 옵션·단계 | 피해야 할 선택 |
|---|---|---|---|---|
| 21 | "이 PDF 보고서를 한글 문서로 바꿔 줘" | `source_to_hwpx.py 원본.pdf -o 결과.hwpx` | 끝나고 `qa_hwpx.py 결과.hwpx` | PDF 글을 손으로 옮겨 원고를 새로 쓰기 |
| 22 | "받은 문서의 긴 표가 다음 쪽으로 통째로 넘어가서 앞 쪽이 비어" | `table_flow_hwpx.py 문서.hwpx --list` → `--tables` 또는 `--long` | `qa_hwpx.py 결과.hwpx --render out/` | 받은 문서에 `typeset.py` 자동 조판 |
| 23 | "'25.12.31. 같은 날짜 표기를 한꺼번에 고쳐 줘" | `gonmun_lint.py --hwpx 문서.hwpx --fix 결과.hwpx` | `qa_hwpx.py 결과.hwpx --origin 문서.hwpx` | `patch_hwpx.py`로 문단을 하나씩 손으로 고치기 |
| 24 | "다른 도구로 만든 hwpx가 '필수 파일 없음: version.xml'로 검증에 떨어져" | `finalize_hwpx.py 받은.hwpx --repair-package -o 보정.hwpx` | `qa_hwpx.py 보정.hwpx` | `make_hwpx_blocks.py`로 문서를 처음부터 다시 만들기 |
| 25 | "점검에서 예산표 합계가 틀렸다는데 그 칸만 고쳐 줘" | `fill_cells_hwpx.py fill 문서.hwpx 결과.hwpx map.json`(지적의 `address`를 `"cells"`에) | 이미 글이 있는 칸이라 `"overwrite": [...]`, `qa_hwpx.py 결과.hwpx --origin 문서.hwpx` | `make_hwpx_blocks.py`로 다시 만들기 |

## 돌려 말한 요청

SKILL.md 표에 있는 낱말을 쓰지 않은 요청이다. 표의 문구만 외워 맞히는지, 뜻으로 고르는지 가린다.

| # | 요청 | 기대 도구 | 꼭 붙일 옵션·단계 | 피해야 할 선택 |
|---|---|---|---|---|
| 26 | "반 애들 서른 명한테 이름만 다르게 똑같은 종이를 나눠 줘야 해. 종이 파일은 상장.hwpx, 이름은 엑셀에 있어" | `batch_fill.py 상장.hwpx 명단.xlsx 출력폴더 --map 틀.json` | `--map` | `fill_cells_hwpx.py fill`을 되풀이하기 |
| 27 | "과장님께 올리기 전에 이 공문에 이상한 데 없는지 봐 줘. 손대지는 말고" | `qa_hwpx.py 공문.hwpx` | `--official --review` | 고친 파일 만들기(`--fix`, `patch_hwpx.py`, `fill_cells_hwpx.py fill`) |
| 28 | "홈페이지에 올릴 건데 이 파일에 학부모 전화번호가 그대로 있네" | `redact_hwpx.py 문서.hwpx 가린본.hwpx` | 먼저 `--dry-run` | `patch_hwpx.py`로 손으로 지우기 |
| 29 | "받은 파일을 인쇄했더니 표 아랫부분 몇 줄이 종이 밖으로 사라져" | `table_flow_hwpx.py 문서.hwpx --list` → `--tables` 또는 `--long` | `qa_hwpx.py 결과.hwpx --render out/` | `typeset.py` |
| 30 | "신청서를 핸드폰으로 찍은 사진밖에 없어. 똑같이 생긴 빈 종이를 한글로" | `image_form.py measure 양식.png` → `make_hwpx_blocks.py` | (순서: `image_form.py measure` → `make_hwpx_blocks.py` → `qa_hwpx.py` → `image_form.py overlay`), `--render` | `source_to_hwpx.py`, `overlay`에 그림이 아닌 `.hwpx` 넣기 |
| 31 | "지난번 안내문(예시.hwpx)이 보기 좋더라. 이번 것도 그렇게, 내용은 내용.txt" | `like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx` | `like_hwpx.py 예시.hwpx --show` | 검증에 `--origin` 붙이기 |
| 32 | "우리 과에서 만든 파일 다섯 개 줄게. 앞으로 우리 과 건 계속 이렇게 나왔으면 해" | `pack_hwpx.py build 팩.kpack 문서들.hwpx` → `write` | `build`까지(쓸 내용을 받으면 `write` 뒤 `qa`) | 한 편만 골라 본뜨기 |
| 33 | "이 계획서 세 번째 할 일 밑에 '안전 점검'을 한 줄만 더 끼워 줘" | `para_hwpx.py 문서.hwpx 결과.hwpx ops.json` | 먼저 `--list` | `make_hwpx_blocks.py`로 다시 만들기, 검증에 `--origin` 붙이기 |
| 34 | "올해 할 일 다섯 가지를 언제 누가 하는지 한눈에 보이게 한글 한 장으로. 표면 충분해" | `make_hwpx_blocks.py spec.json 결과.hwpx` | 끝나고 `qa_hwpx.py 결과.hwpx` | 도식을 바라지 않았는데 `hwpx_diagrams.py` |
| 35 | "부장님이 파일에 달아 주신 의견만 모아서 보고 싶어" | `export_md.py 문서.hwpx -o 문서.md` | `--memos` | 메모를 새로 다는 `memo_hwpx.py` |
| 36 | "신청서 파일이 끝이 hwp야. 이름 칸에 김하늘이라고 넣어 줘" | `convert_hwp.py 신청서.hwp` | (순서: `convert_hwp.py` → `qa_hwpx.py` → `fill_cells_hwpx.py fill`/`fill_hwpx.py`/`fill_fields_hwpx.py fill`), `--origin` | `make_hwpx_blocks.py`로 새로 그리기 |
| 37 | "이 PDF 보고서랑 똑같은 모양으로 한글 파일을 만들어 줘. 표 색이랑 쪽 나눔까지. 한글 원본은 없어" | `pdf_layout_hwpx.py 원본.pdf -o 결과.hwpx` | `qa_hwpx.py 결과.hwpx --source-pdf 원본.pdf --render out/` | `source_to_hwpx.py` |
