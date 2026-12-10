# hwpx-skill

한컴 한글에서 열리는 진짜 `.hwpx` 문서를 만들고, 받은 양식을 채우고, 문서를 점검하고, 편집 가능한 도식·그래프를 넣는 스킬.

## 구조

```
SKILL.md                  스킬 정의(언제 쓰는가, 규칙, 스크립트 사용법, 공문서 표기 규칙)
scripts/
  make_hwpx.py            새 문서 생성(고정 서식: 본문 12pt, 제목 16pt 굵게, doc_type simple/formal/report)
  fill_hwpx.py            양식 빈칸 채우기(원본 불변, 런 분할 무관)
  verify_hwpx.py          패키지·XML 검증
  hwpx_diagrams.py        도식·그래프 문서 생성(명시 요청 시에만)
  hwpx_check.py           점검 스위트(구조/수치/개인정보/공문서 표기)
  hwp2hwpx.py             구형 .hwp → .hwpx 변환
  like_hwpx.py            예시 문서 모양 그대로 새 문서
  gosu/                   hangeul-gosu에서 가져온 도식 엔진·점검 도구(아래 라이선스 참조)
    engine/  presets/  template/  tools/  LICENSE  README.md
```

## 사용법 요약

| 일 | 명령 |
|---|---|
| 새 문서 | `python3 scripts/make_hwpx.py spec.json` |
| 양식 채우기 | `python3 scripts/fill_hwpx.py 양식.hwpx replacements.json 결과.hwpx` |
| 검증 | `python3 scripts/verify_hwpx.py 결과.hwpx` |
| 도식 문서 | `python3 scripts/hwpx_diagrams.py spec.json` (spec 형식은 스크립트 docstring) |
| 점검 | `python3 scripts/hwpx_check.py 결과.hwpx [--letter] [--only structure,numbers,privacy,official]` |
| .hwp 변환 | `python3 scripts/hwp2hwpx.py 양식.hwp` |
| 예시 모양 복제 | `python3 scripts/like_hwpx.py 예시.hwpx 내용.txt 결과.hwpx` |

의존성: python3 + lxml(기본). 도식은 Pillow(아이콘·그림을 쓰면 resvg-py도), .hwp 변환은 python-hwpx.

도식(SWOT, 조직도, 로드맵, 간트, 순환, 피라미드, 막대·꺾은선 그래프 등)은 그림이 아니라 한글 표·도형 개체라서 받는 사람이 한글에서 글자·값·색을 고칠 수 있다. 막대 길이는 값에 비례한다.

## 라이선스·출처

- `scripts/gosu/` 아래 엔진·도구는 [hangeul-gosu](https://github.com/yoorrard/hangeul-gosu) v3.8.0(MIT License)에서 가져왔다. 저작권은 원저작자에게 있으며 라이선스 전문은 `scripts/gosu/LICENSE`를 따른다.
- 가져오지 않은 부분(렌더러·쪽 채움, 그림 생성, MCP 서버, 활동지 설계서, extract.py)과 선별 이유는 커밋 기록과 `scripts/gosu/README.md`에 있다.
