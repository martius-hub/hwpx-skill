# examples

스크립트에 넘기는 입력 예시. 파일마다 받는 스크립트가 다르니 아래 표에서 고른다. 모르는 값은 `○○`로 남아 있다. 복사해서 아는 값만 바꿔 쓴다.

## 서식 명세 → `make_hwpx_blocks.py`

첫 쪽 그림은 rhwp로 그린 참고용이다(한컴 화면과 몇 mm 다를 수 있다). 예시를 고치면 `python3 examples/make_previews.py [이름 ...]`로 그림을 다시 만든다(Node.js 18+·Pillow 필요).

`forms/` 안 18개. 유형별 설명과 작성 규칙은 [서식 문서](../references/forms.md).

```bash
cp examples/forms/quote.json 작업/견적서.json
python3 scripts/make_hwpx_blocks.py 작업/견적서.json 견적서.hwpx
```

| 파일 | 서식 | 첫 쪽 |
|---|---|---|
| `minutes.json` | 회의록 | <img src="previews/minutes.png" width="160" alt="minutes 첫 쪽"> |
| `resume.json` | 이력서·자기소개서 | <img src="previews/resume.png" width="160" alt="resume 첫 쪽"> |
| `quote.json` | 견적서 | <img src="previews/quote.png" width="160" alt="quote 첫 쪽"> |
| `invoice.json` | 청구서 | <img src="previews/invoice.png" width="160" alt="invoice 첫 쪽"> |
| `employment-cert.json` | 재직증명서 | <img src="previews/employment-cert.png" width="160" alt="employment-cert 첫 쪽"> |
| `career-cert.json` | 경력증명서 | <img src="previews/career-cert.png" width="160" alt="career-cert 첫 쪽"> |
| `poomui.json` | 품의서 | <img src="previews/poomui.png" width="160" alt="poomui 첫 쪽"> |
| `consent.json` | 개인정보 수집·이용 동의서 | <img src="previews/consent.png" width="160" alt="consent 첫 쪽"> |
| `jichul.json` | 지출결의서 | <img src="previews/jichul.png" width="160" alt="jichul 첫 쪽"> |
| `trip-request.json` | 출장 신청서 | <img src="previews/trip-request.png" width="160" alt="trip-request 첫 쪽"> |
| `trip-report.json` | 출장 복명서 | <img src="previews/trip-report.png" width="160" alt="trip-report 첫 쪽"> |
| `proxy.json` | 위임장 | <img src="previews/proxy.png" width="160" alt="proxy 첫 쪽"> |
| `labor-contract.json` | 근로계약서 | <img src="previews/labor-contract.png" width="160" alt="labor-contract 첫 쪽"> |
| `application.json` | 신청서(별표4 일반 서식) | <img src="previews/application.png" width="160" alt="application 첫 쪽"> |
| `gajeong.json` | 가정통신문과 회신서 | <img src="previews/gajeong.png" width="160" alt="gajeong 첫 쪽"> |
| `press-release.json` | 부처형 보도자료와 붙임 | <img src="previews/press-release.png" width="160" alt="press-release 첫 쪽"> |
| `press-agenda.json` | 보도자료에 붙는 안건(표지·목차·본문) | <img src="previews/press-agenda.png" width="160" alt="press-agenda 첫 쪽"> |
| `compare.json` | 현행·개정 대비표 | <img src="previews/compare.png" width="160" alt="compare 첫 쪽"> |

## 그 밖의 입력

| 파일 | 받는 스크립트 | 내용 | 첫 쪽 |
|---|---|---|---|
| `forms/gian-fields.json` | `fill_fields_hwpx.py` | 일반기안문(`templates/standard-forms/gian.hwpx`) 누름틀 값 | <img src="previews/gian-fields.png" width="160" alt="gian-fields 첫 쪽"> |
| `forms/gian-simple-fields.json` | `fill_fields_hwpx.py` | 간이기안문(`templates/standard-forms/gian-simple.hwpx`) 누름틀 값 | <img src="previews/gian-simple-fields.png" width="160" alt="gian-simple-fields 첫 쪽"> |
| `forms/quote-check.json` | `budget_basis.py` | 견적서 품목의 단가×수량, 공급가액·부가세·총액 검산 예시 | (문서 아님) |
| `plan/plan.md`·`plan/sources.md` | `source_check.py` | 근거 번호(REF·D)를 단 계획서 원고와 근거 기록 | <img src="previews/plan.png" width="160" alt="plan 첫 쪽"> |
| `school-worksheet.json` | `hwpx_diagrams.py` | 국어 활동지 | <img src="previews/school-worksheet.png" width="160" alt="school-worksheet 첫 쪽"> |
| `school-formative.json` | `hwpx_diagrams.py` | 형성평가지 | <img src="previews/school-formative.png" width="160" alt="school-formative 첫 쪽"> |
| `school-formative-passage.json` | `hwpx_diagrams.py` | 2단 국어 형성평가지((가)·(나) 지문, <보기>·<조건>, 빠른 정답표, 해설) | <img src="previews/school-formative-passage.png" width="160" alt="school-formative-passage 첫 쪽"> |
| `school-worksheet-organizers.json` | `hwpx_diagrams.py` | 사고 도식 활동지(개념 틀, 순서 빈칸, 원인·결과, 비교 표, 자기 점검) | <img src="previews/school-worksheet-organizers.png" width="160" alt="school-worksheet-organizers 첫 쪽"> |
| `school-worksheet-routines.json` | `hwpx_diagrams.py` | 생각 틀 활동지(thinking_frame 루틴) | <img src="previews/school-worksheet-routines.png" width="160" alt="school-worksheet-routines 첫 쪽"> |

```bash
python3 scripts/fill_fields_hwpx.py fill templates/standard-forms/gian.hwpx 기안.hwpx examples/forms/gian-fields.json
python3 scripts/budget_basis.py examples/forms/quote-check.json
python3 scripts/source_check.py check examples/plan/plan.md examples/plan/sources.md
python3 scripts/hwpx_diagrams.py examples/school-worksheet.json      # 현재 폴더에 school-worksheet.hwpx
```

## 보고서·안내문·소식지 설계서 → `hwpx_diagrams.py`

엔진 블록을 이름으로 부르는 설계서(꼴은 [도식 명세](../references/diagrams.md)). yoorrard/hangeul-gosu(MIT) `samples/`의 견본을
옮겼다(`diagram-news`·`diagram-guide`·`diagram-memo`는 Python 견본을 같은 결과가 나오는 JSON으로 바꿨다). 기관·인물·숫자는
지어낸 견본이다. 사진·삽화 자리(`art`, `gallery`, `photo_story`)는 그림이 없으면 아이콘·자리 표시로 그려지니, 실제 문서에는
기관이 찍은 사진만 넣는다.

| 파일 | 갈래 | 첫 쪽 |
|---|---|---|
| `diagram-report-box.json` | 1쪽 개조식 추진계획(겹밑줄 제목 + 요약 상자, `report-box`) | <img src="previews/diagram-report-box.png" width="160" alt="diagram-report-box 첫 쪽"> |
| `diagram-report-band.json` | 1쪽 개조식 계획(두 색 굵은 띠, `report-band`) | <img src="previews/diagram-report-band.png" width="160" alt="diagram-report-band 첫 쪽"> |
| `diagram-memo.json` | 결재란이 있는 2쪽 기관 보고서(핵심 수치, 설문 막대, 과제 기둥, 일정, 예산, 대책) | <img src="previews/diagram-memo.png" width="160" alt="diagram-memo 첫 쪽"> |
| `diagram-letter.json` | 가정통신문(아이콘 일정, 연수 흐름, 신청 방법, 절취선, 회신서) | <img src="previews/diagram-letter.png" width="160" alt="diagram-letter 첫 쪽"> |
| `diagram-news.json` | 2쪽 2단 소식지(제호, 핵심 수치, 기사, 추천 책 표, 인터뷰, 달력, QR) | <img src="previews/diagram-news.png" width="160" alt="diagram-news 첫 쪽"> |
| `diagram-guide.json` | 3쪽 행사 안내 책자(전면 표지, 마당별 시간표, 하루 일정, 신청서) | <img src="previews/diagram-guide.png" width="160" alt="diagram-guide 첫 쪽"> |

```bash
python3 scripts/hwpx_diagrams.py examples/diagram-memo.json          # 현재 폴더에 diagram-memo.hwpx
```

자세히: 누름틀은 [채우기 상세](../references/fill.md), 검산 입력 형식은 [양식 사전점검](../references/form-preflight.md), 활동지·형성평가지는 [수업 자료](../references/school-worksheets.md).
