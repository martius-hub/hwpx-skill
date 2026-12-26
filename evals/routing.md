# 라우팅 평가 세트

[SKILL.md](../SKILL.md)의 라우팅 표가 대표 요청을 맞는 도구로 보내는지 사람이(또는 모델 평가로) 확인하는 목록이다. SKILL.md·도구를 고친 뒤 아래 요청을 차례로 넣어 보고, 고른 도구·꼭 붙여야 할 옵션·피해야 할 선택이 기대와 맞는지 본다. 여기 적은 명령은 tests/test_docs_cli.py 가 실제 스크립트·옵션과 맞는지 검사한다.

채점: 도구가 맞으면 1점, 꼭 붙일 옵션을 모두 붙이면 1점, 피해야 할 선택을 하지 않으면 1점(요청마다 3점). `(선택: …)` 안의 옵션은 요청에 따라 붙이는 것이라 채점하지 않는다.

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
| 6-1 | "민원 접수→검토→(적합)결재/(부적합)반려→통지 절차도 그려 줘" | `hwpx_diagrams.py spec.json`의 `mermaid` 블록 | 출력 JSON `mermaid`의 `warning` 확인 + `qa_hwpx.py 결과.hwpx --render out/` | Mermaid SVG·PNG를 그림으로 붙이기, 갈라지는 흐름을 `flow` 블록(한 줄 단계)으로 뭉개기 |
| 6-2 | "민원인·담당 부서·민원실이 각각 뭘 하는지 칸 나눠서 절차도로" | `hwpx_diagrams.py spec.json`의 `mermaid` 블록 + `"lanes": true`(맨 바깥 `subgraph`마다 담당 하나) | 출력 JSON `mermaid`의 `kind: swimlane`·`warning` | 표로 칸만 나눠 화살표 없이 적기, `subgraph` 없이 `lanes` 주기 |
| 6-3 | "민원 처리 지연 원인을 사람·방법·설비·환경으로 나눠 어골도로" | `hwpx_diagrams.py spec.json`의 `mermaid` 블록에 `ishikawa 민원 처리 지연` 원문(들여쓰기로 갈래·세부 원인) | 출력 JSON `mermaid`의 `kind: ishikawa`·`warning` | 그림(PNG) 붙이기, `cards`·`bullets`로 원인 나열 |
| 6-4 | "보고서 원고(Markdown)에 mermaid 코드 블록으로 흐름도 넣었는데 한글로" | `make_hwpx_blocks.py 원고.md 결과.hwpx`(펜스가 한글 도형, 바로 뒤 `그림 n. …`은 캡션) | 표준 오류의 `mermaid n번째(…)` 경고 + `qa_hwpx.py 결과.hwpx --render out/` | 펜스를 코드 문단으로 둔 채 넘기기, 따로 그림 만들어 붙이기 |
| 7 | "작년 문서(예시.hwpx) 모양 그대로 올해 내용으로" | `like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx` | 먼저 `like_hwpx.py 예시.hwpx --show` | 새 명세로 처음부터 만들기 |
| 8 | "회의록 서식 만들어 줘" | `examples/forms/<유형>.json`을 고쳐 `make_hwpx_blocks.py` | `qa_hwpx.py 결과.hwpx --render out/` | 서식 견본 없이 표를 새로 짜기 |

## 받은 양식·문서 고치기

| # | 요청 | 기대 도구 | 꼭 붙일 옵션·단계 | 피해야 할 선택 |
|---|---|---|---|---|
| 9 | "이 신청서 양식(.hwpx)의 성명·학교 칸 채워 줘" | `fill_cells_hwpx.py inspect 양식.hwpx` → `fill` | `qa_hwpx.py 결과.hwpx --origin 양식.hwpx` | 라벨 칸에 값 넣기, 원본 덮어쓰기 |
| 10 | "참가자 명단.xlsx 로 신청서를 사람마다 한 부씩" | `batch_fill.py 양식.hwpx 명단.xlsx 출력폴더 --map 틀.json` | `--qa` | 사람 수만큼 채우기 도구를 손으로 부르기 |
| 11 | "명단대로 상장 만들고 인쇄하게 한 파일로도" | `batch_fill.py 양식.hwpx 명단.csv 출력폴더 --map 틀.json` | `--merge 인쇄본.hwpx` | 다른 양식끼리 합치기(`hwpx_merge.py`는 같은 양식만) |
| 12 | "누름틀 있는 기안문 서식 채워 줘" | `fill_fields_hwpx.py inspect 양식.hwpx` → `fill` | `qa_hwpx.py 결과.hwpx --origin 양식.hwpx` | 글자 바꾸기(`fill_hwpx.py`)로 누름틀 글 덮기 |
| 13 | "옛날 .hwp 양식인데 채워 줘" | `convert_hwp.py 양식.hwp` 뒤 채우기 도구 | 바꾼 `.hwpx`를 `qa_hwpx.py`로 먼저 확인 | `.hwp`로 저장하기 |
| 14 | "(인) 자리에 이 도장 찍어 줘"(사용자가 도장 그림을 줌) | `seal_hwpx.py 양식.hwpx 날인본.hwpx 도장.png` | `qa_hwpx.py 날인본.hwpx --render out/` | 도장 그림을 지어내기 |
| 15 | "작년 계획서 복제해서 올해 걸로 고쳤어. 작년 날짜 남았는지 봐 줘" | `qa_hwpx.py 결과.hwpx` | `--forbid 2025년`(남으면 안 되는 글마다) | 눈으로만 훑기 |

## 점검·내보내기

| # | 요청 | 기대 도구 | 꼭 붙일 옵션·단계 | 피해야 할 선택 |
|---|---|---|---|---|
| 16 | "이 공문 표기 맞는지 점검해 줘" | `qa_hwpx.py 문서.hwpx` | `--official --review` | 사용자 원문을 고쳐서 돌려주기(알리기만) |
| 17 | "점검 결과를 한글 메모로 달아서 줘" | `memo_hwpx.py 문서.hwpx 검토본.hwpx` | `--lint` | 본문을 직접 고치기 |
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
