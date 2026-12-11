# make_hwpx.py 명세: doc_type

`scripts/make_hwpx.py`의 기본 꼴(제목 + 문단 목록)은 SKILL.md에 있다. 이 문서는 `doc_type`별 필드를 정리한다.

## 정식 공문서 (두문-본문-결문): doc_type "formal"

외부 기관에 보내는 정식 공문이면 `"doc_type": "formal"`과 필드를 채운다. 모르는 값은 ○○로 둔다.

```json
{
  "output": "공문.hwpx",
  "doc_type": "formal",
  "org": "oo초등학교",
  "doc_number": "oo-2026-123호",
  "date": "2026. 12. 10.",
  "recipient": "교육장",
  "reference": "교무기획부장",
  "subject": "겨울방학 안전교육 계획 보고",
  "paragraphs": ["1. ...", "  가. ..."],
  "attachments": ["안전교육 시간표 1부"],
  "signatory": "교장 ooo"
}
```

기관명이 문서 상단 제목으로 들어가고, 문서번호·시행일자·수신·참조·제목 두문, 붙임·끝.·날짜·직인 결문이 자동으로 붙는다.

## 내부 보고자료: doc_type "report"

내부용 보고서·보고자료면 `"doc_type": "report"`. 제목 + 보고일자/보고자 머리, 본문, "끝."으로 끝난다.

```json
{
  "output": "보고서.hwpx",
  "doc_type": "report",
  "title": "겨울방학 안전교육 추진 보고서",
  "date": "2026. 12. 10.",
  "author": "김교사",
  "paragraphs": ["1. 개요", "  가. ...", "2. 추진 내용", "3. 향후 계획", "4. 특이사항: 없음"]
}
```

본문 항목은 보통 1. 개요 → 2. 추진 내용 → 3. 향후 계획 → 4. 특이사항 순서로 잡는다.
