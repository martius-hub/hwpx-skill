#!/usr/bin/env python3
"""윤문 검수: 생성형 AI 초안이 공문서로 넘어올 때 남는 기계 문체(상투어)를 잡는다.

kordoc(MIT, chrisryugj/kordoc) src/hwpx/slop-lint.ts 의 규칙을 옮겼다. 등급은 kordoc 실측 기준:
사람이 쓴 실결재·보도자료 838건에서 0~1건인 관용구만 error, 사람도 가끔 쓰지만 AI 초안에
몰리는 표현은 warning. 내용은 보지 않고 낱말·꼴만 본다. 결과는 사람이 판단할 힌트다.

    python3 scripts/slop_lint.py 원고.md|문서.hwpx [--json]
    .hwpx 면 지적마다 address(S0.P3 문단·S0.T1.R2.C1 표 칸)와 block(para·cell·row)을 싣는다
    (para_hwpx.py --list·fill_cells_hwpx.py inspect 와 같은 주소, 사람용 출력은 줄 끝 @주소).

규칙:
  SLOP_PIVOT          error    결론적으로·요약하면·정리하면·요컨대
  SLOP_SIGNATURE      error    시사하는 바가·주목할 만하다·본질적으로·게임체인저·새로운 지평
  SLOP_HYPE           warning  패러다임 전환·한 단계 도약·획기적·극대화
  SLOP_ERA_CLICHE     warning  급변하는·중요성이 날로·시대적 요구
  SLOP_FEEL_GOOD      warning  체감도 높은·만족도 향상·삶의 질 제고
  SLOP_TRANSLATIONESE warning  에 있어서·가지고 있다·에 대해서·을 필요로 하다 (문서 안 3회 이상)
  SLOP_DOUBLE_PASSIVE warning  되어지다·보여지다·쓰여지다 같은 이중 피동(한 번이라도)
  SLOP_METAPHOR       warning  여정·로드맵의 첫발 같은 문학적 비유
  SLOP_TRIAD          warning  "A, B, 그리고 C"
  SLOP_META_LEAD      warning  줄 첫머리 이는·이를 통해·이러한 (문서 안 2회 이상)
  SLOP_AI_JARGON      warning  As-Is·To-Be·소결 같은 AI 초안 말
  SLOP_STOCK_PHRASE   warning  도모하고자·혁신적인·중요한 역할 (한 번이라도)
  SLOP_FILLER         warning  다양한·효과적으로·체계적인·적극적으로·한층·더불어·나아가·줄 첫머리 이에·~를 통해
                               (문서 안 합계 3회 이상). 더불어민주당·"앞으로 나아가"(동사)와
                               SLOP_META_LEAD 가 보는 "이에 따라"·줄 첫머리 "이를 통해"는 세지 않는다
  SLOP_EMOJI          warning  그림 문자
  SLOP_COLON_HEADING  warning  "제목: 부제" 꼴 Markdown 헤딩
  SLOP_YEAR_QUOTE_MIX warning  연도 약칭 따옴표('26 와 ’26)를 섞어 씀
  SLOP_VAGUE_OUTCOME  warning  숫자 없이 강화·제고·구축으로 끝나는 목록 줄이 15% 이상(목록 10줄 이상)
종료 코드: error 가 있으면 2, 없으면 0.
"""
import argparse
import re
import sys

import doc_lines

RULES = [
    ("SLOP_PIVOT", "error", re.compile(r"결론적으로|요약하면|정리하면|요컨대|종합해 ?보면"),
     "결산 접속어: 공문은 장 이름이 마무리를 맡음(생성형 AI 문체)", "지우고 판단·조치를 바로 적음", 0),
    ("SLOP_SIGNATURE", "error",
     re.compile(r"시사하는 바가|시사점이 크|주목할 만하|본질적으로|핵심적으로|게임 ?체인저|새로운 지평|"
                r"새로운 장을 열|의미 있는 첫걸음"),
     "평론·홍보 상투구(생성형 AI 문체)", "무엇이 달라지는지 수치·사실로", 0),
    ("SLOP_HYPE", "warning",
     re.compile(r"패러다임(?:의)? 전환|한 단계 도약|지금이야말로|초석이 될|발판이 될|획기적|압도적|파격적|"
                r"비약적|전례 ?없는|극대화"),
     "과장·홍보 상투구", "목표치·대상·기간으로 바꿔 씀", 0),
    ("SLOP_ERA_CLICHE", "warning",
     re.compile(r"중요성이 (?:날로|점차|더욱|갈수록)|(?:관심|요구|필요성)이 (?:날로|점차|더욱|갈수록) "
                r"(?:높아|커지|증대|증가)|급변하는|시대적 (?:요구|흐름|과제)|요구되는 시점|4차 산업혁명 시대|"
                r"대전환 시대|뉴노멀"),
     "시대·분위기로 여는 상투 서두: 배경은 사실로 연다",
     "예) 「○○법」 개정(2026. 3. 1. 시행), 민원 412건(전년 대비 38%↑)", 0),
    ("SLOP_FEEL_GOOD", "warning",
     re.compile(r"체감(?:도|형)? ?(?:높은|향상|제고)|만족도 (?:향상|제고|증진)|삶의 질 (?:향상|제고)|"
                r"행복 ?(?:지수 )?(?:증진|향상)"),
     "체감·만족도 상투구: 무엇이 얼마나 나아지는지 없음", "예) 대기시간 25분→10분, 민원 30% 감소", 0),
    ("SLOP_TRANSLATIONESE", "warning",
     re.compile(r"에 있어서?(?![가-힣])|함에 있어|[을를] 가지고 있|에 대해서|[을를] 필요로 하"),
     "번역투 반복", "에 있어→에서, 가지고 있다→있다, 에 대해서→를, 을 필요로 하다→이 필요하다", 3),
    # 이중 피동은 문체가 아니라 어법 오류라 한 번만 나와도 알린다(hangeul-gosu style_rules '이중 피동').
    ("SLOP_DOUBLE_PASSIVE", "warning",
     re.compile(r"되어지|되어진|되어져|보여지|보여진|보여져|쓰여지|쓰여진|읽혀지|읽혀진|잊혀지|잊혀진|불려지|불려진"),
     "이중 피동", "되어지다→되다, 보여지다→보이다, 쓰여지다→쓰이다", 0),
    ("SLOP_METAPHOR", "warning",
     re.compile(r"여정(?=[이을의에으]|$)|첫발을 (?:떼|내딛)|날개를 (?:달|펼)|씨앗을 (?:뿌리|심)|꽃을 피우"),
     "문학적 비유(생성형 AI 문체): 보고서는 사실을 직접 적음", "무엇을 언제 얼마나 바꾸는지로", 0),
    ("SLOP_TRIAD", "warning", re.compile(r", 그리고 "),
     "'A, B, 그리고 C' 나열: 영어식 3항 병렬", "A·B·C 또는 A, B 및 C", 0),
    ("SLOP_META_LEAD", "warning",
     re.compile(r"^[ \t]*(?:[-□○ㅇ❍◦ㆍ·•*>][ \t]*)?(?:이는|이를 통해|이러한|이와 같이|이에 따라|이로써)[ \t]"),
     "줄 첫머리 지시어 반복: 개조식은 줄마다 새 사실", "지시어를 지우고 주어·대상을 바로 씀", 2),
    ("SLOP_AI_JARGON", "warning",
     re.compile(r"As-Is|To-Be|환각 차단|온톨로지|근거 그래프|(?<![가-힣])소결(?![가-힣])"),
     "생성형 AI 초안에 흔한 말(사람이 쓴 보고서에는 드묾)", "현행·개선안, 결론 줄(⇒) 등 기관에서 쓰는 말로", 0),
    # 아래 두 규칙의 낱말은 사람이 쓴 공문에도 나오므로 error 로 올리지 않는다.
    ("SLOP_STOCK_PHRASE", "warning", re.compile(r"도모하고자|혁신적인|중요한 역할"),
     "흔한 상투어: 무엇을 하는지 드러나지 않음", "할 일·대상·수치로 바꿔 씀", 0),
    ("SLOP_FILLER", "warning",
     re.compile(r"(?<![가-힣])(?:다양한|체계적인|한층)(?![가-힣])|(?<![가-힣])(?:효과적으로|적극적으로)|"
                r"(?<![가-힣])더불어(?=[ \t,]|$)(?![ \t]*(?:민주당|시민당|사는|살아|잘 사는))|"
                r"(?<![가-힣])(?<!로 )(?<!향해 )(?<!길을 )(?<!걸음 )(?<!발 )(?<!함께 )나아가(?:서는)?(?=[ \t,])|"
                r"^[ \t]*(?:(?:[-□○ㅇ❍◦ㆍ·•*>]|\d+[.)]|[가-하][.)])[ \t]*)?이에(?=[ \t,])"
                r"(?![ \t,]*(?:따라|따른|따르|대한|대하|대해|관한|관하|준하|준한|해당|의거|근거|반해|반하|불구|비해))|"
                r"[을를] 통(?:해|하여)(?:서)?(?![가-힣])"),
     "상투어 반복(문서 안 합계 3회 이상)", "지우거나 종류·방법·수치로: 다양한 활동→독서 토론 등 3종", 3),
    ("SLOP_EMOJI", "warning", re.compile("[✅✨❌⭐\U0001F300-\U0001FAFF]"),
     "그림 문자는 공문서에 쓰지 않음", "지움 또는 □·ㅇ·※ 부호로", 0),
    ("SLOP_COLON_HEADING", "warning", re.compile(r"^#{1,6}[ \t]+[^\n:：]{1,19}[^\s:：][:：][ \t]+\S"),
     "'제목: 부제' 꼴 헤딩: 장 이름은 명사구 하나", "예) Ⅱ. 현황 및 문제점", 0),
]

META_LEAD = next(rx for code, _, rx, *_ in RULES if code == "SLOP_META_LEAD")
VAGUE_END = re.compile(r"(?:강화|제고|도모|증진|향상|활성화|구축|기여|확립|정착|내실화|극대화|선도|실현|조성|"
                       r"확산|고도화)[ \t]*(?:필요|추진|도모|기대)?[.。]?$")
CONCRETE = re.compile(r"\d|○○|「|[A-Z]{2,}")
BULLET = re.compile(r"^[ \t]*(?:[-□○ㅇ❍◦ㆍ·•▸*]|\d+[.)])[ \t]*(.+)$")
VAGUE_MIN_LINES = 10      # 줄이 적으면 한두 줄로 비율이 튄다
VAGUE_RATIO = 0.15        # 사람 보고서 최대 0.11, AI 초안 p90 0.13
YEAR_QUOTE = re.compile(r"([’'])\d{2}(?=[.\s년])")


def lint(text_lines):
    findings, pending = [], {}
    bullets, vague = 0, []
    quotes = {}
    for no, line, skip in doc_lines.fenced(text_lines):
        if skip:
            continue
        lead = META_LEAD.match(line)
        for code, sev, rx, msg, fix, min_count in RULES:
            for m in rx.finditer(line):
                if code == "SLOP_FILLER" and lead and m.start() < lead.end():
                    continue                    # 줄 첫머리 "이를 통해"는 SLOP_META_LEAD 몫
                hit = {"line": no, "match": m.group(0).strip() or m.group(0), "rule": code,
                       "severity": sev, "message": msg, "suggest": fix}
                (pending.setdefault(code, []) if min_count else findings).append(hit)
        for m in YEAR_QUOTE.finditer(line):
            entry = quotes.setdefault(m.group(1), {"lines": [], "first": m.group(0)})
            entry["lines"].append(no)
        if line.lstrip().startswith("|"):
            continue
        b = BULLET.match(line)
        if not b:
            continue
        body = b.group(1).replace("**", "").strip()
        if len(body) < 6:
            continue
        bullets += 1
        if VAGUE_END.search(body) and not CONCRETE.search(body):
            vague.append((no, body))
    if len(quotes) == 2:
        (major, maj), (minor, mnr) = sorted(quotes.items(), key=lambda kv: -len(kv[1]["lines"]))
        findings.append({"line": mnr["lines"][0], "match": mnr["first"], "rule": "SLOP_YEAR_QUOTE_MIX",
                         "severity": "warning",
                         "message": f"연도 약칭 따옴표를 섞어 씀('{major}' {len(maj['lines'])}곳, "
                                    f"'{minor}' {len(mnr['lines'])}곳)",
                         "suggest": f"한 가지로: {major}{mnr['first'][1:]}"})
    for code, _, _, _, _, min_count in RULES:
        hits = pending.get(code, [])
        if min_count and len(hits) >= min_count:
            findings.extend(hits)
    if bullets >= VAGUE_MIN_LINES and len(vague) >= 3 and len(vague) / bullets >= VAGUE_RATIO:
        pct = round(len(vague) / bullets * 100)
        for no, body in vague:
            findings.append({"line": no, "match": body[:60], "rule": "SLOP_VAGUE_OUTCOME", "severity": "warning",
                             "message": f"숫자·대상 없이 추상 성과로 끝나는 줄(문서 {pct}%, 실결재 보고서 최대 11%)",
                             "suggest": "무엇을·얼마나·언제까지: 예) 상습 투기지점 42곳 CCTV 설치(12월)"})
    findings.sort(key=lambda f: f["line"])
    return {"findings": findings, "summary": doc_lines.summary(findings)}


def main():
    ap = argparse.ArgumentParser(description="윤문 검수: AI 문체 상투어(kordoc slop-lint 이식)")
    ap.add_argument("input", help=".md/.txt 원고 또는 .hwpx")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text_lines, addrs = doc_lines.lines_with_addresses(a.input)
    r = lint(text_lines)
    doc_lines.add_addresses(r["findings"], addrs)     # .hwpx: 문단·표 칸 주소(para_hwpx·fill_cells_hwpx 와 같은 꼴)
    doc_lines.print_report("윤문 검수", r, a.json)
    return 0 if r["summary"]["ok"] else 2


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
