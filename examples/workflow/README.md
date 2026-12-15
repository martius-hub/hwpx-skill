# 작업 템플릿

긴 계획서·보고서를 만들고 넘길 때 곁에 두는 표. 복사해서 채운다. yoorrard/hangeul-gosu(MIT) `templates/`에서
옮기고 이 저장소의 도구 경로로 고쳤다.

| 파일 | 쓰는 때 | 함께 쓰는 도구 |
|---|---|---|
| `locked.txt` | 합의·결재를 거쳐 바꾸면 안 되는 문단 목록 | `scripts/check_locked.py` |
| `terms-table.md` | 용어의 뜻·근거와 통일할지 여부 | `scripts/check_terms.py`, `examples/terms.json` |
| `criteria-map.md` | 공모·평가 요강의 심사 기준이 문서 어디에 답했는지 | (사람이 본다) |
| `asset-ledger.md` | 넣은 그림·사진·글꼴의 출처와 이용 조건 | `redact_hwpx.py --strip-exif`(사진 정보) |
| `handoff.md` | 문서를 넘길 때 함께 주는 메모(고친 곳, 정해 줄 것, 채워야 할 것) | `scripts/difftext.py`, `scripts/qa_hwpx.py` |

근거 기록(어느 문장이 어느 자료에서 왔는지)은 [`../plan/sources.md`](../plan/sources.md)를 쓴다.
