# 오류를 심어 둔 원고

yoorrard/hangeul-gosu(MIT) `samples/seeded_*`를 그대로 옮겼다(v3.9.0). 점검 도구가 심어 둔 오류를 놓치지 않는지
`tests/test_seeded.py`가 본다.

| 파일 | 심어 둔 것 | 잡는 도구 |
|---|---|---|
| `seeded_errors.txt` | 문학적 비유, 이중 피동, 줄표, 느낌표, 쌍점 앞 빈칸, 날짜 띄어쓰기, 용어 흔들림 | `slop_lint`, `munche_lint`, `gonmun_lint`, `check_terms` |
| `seeded_terms.json` | 위 원고의 용어 묶음 | `check_terms` |
| `seeded_numbers.txt` | 인원·비율 불일치, 비율 합 105%, 예산 합계 불일치, 채우지 않은 ○○ | `gosu/tools/check_numbers` |
| `seeded_official.txt` | 날짜·시각·금액 표기, '첨부', '끝.' 빠짐 | `gonmun_lint`, `gosu/tools/check_official` |

`seeded_numbers.txt`의 표는 dumptext 꼴(`▦ 칸 | 칸`)이라 Markdown 표를 읽는 `budget_lint`는 이 파일의 합계를 보지 않는다.
