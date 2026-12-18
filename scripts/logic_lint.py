#!/usr/bin/env python3
"""구성 검수: 보고서·계획서가 왜 → 무엇을 → 어떻게 흐름을 갖췄는지 본다.

kordoc(MIT, chrisryugj/kordoc) src/hwpx/logic-lint.ts 를 옮겼다. 장 이름마다 역할(배경·현황·문제·
방안·실행·효과)을 매기고, 역할이 붙는 장이 셋 이상인 원고(보고서·계획서 꼴)만 판정한다.
장 이름은 `##` 이하 헤딩, `□` 줄, `Ⅰ.`·맨 앞 `1.` 로 시작하는 짧은 줄이다(`#` 은 문서 제목).

    python3 scripts/logic_lint.py 원고.md|문서.hwpx [--json]
    .hwpx 면 지적마다 address(S0.P3 문단·S0.T1.R2.C1 표 칸)와 block(para·cell·row)을 싣는다
    (para_hwpx.py --list·fill_cells_hwpx.py inspect 와 같은 주소, 사람용 출력은 줄 끝 @주소).

규칙:
  LOGIC_ESSAY_HEADING      error    장 이름이 서론·본론·결론·맺음말
  LOGIC_NO_WHY             error    방안 장은 있는데 배경·근거·현황·문제점 장도, 목적 문장(…하고자 함)도 없음
  LOGIC_NO_HOW             warning  방안 장은 있는데 일정·예산·향후계획·행정사항 장이 없음
  LOGIC_ORDER              warning  배경·현황이 방안 장 뒤에 옴
  LOGIC_BASIS_NO_FACT      warning  배경·현황 장에 수치·법령·날짜·자리표시(○○)가 없음
  LOGIC_PROBLEM_UNANSWERED warning  문제점 항목의 핵심 낱말이 방안·실행 장 어디에도 없음
  LOGIC_UNGROUNDED         warning  개선방안 장은 있는데 현황·문제점 장이 없음
  LOGIC_EFFECT_VAGUE       warning  기대효과 장에 목표치가 없음
  LOGIC_EXEC_VAGUE         warning  일정·예산 장에 날짜·금액·기한이 없음
종료 코드: error 가 있으면 2, 없으면 0.
"""
import argparse
import re
import sys

import doc_lines

ESSAY = re.compile(r"^(?:서론|본론|결론|맺음말|맺는말|들어가며|들어가는 ?말|나가며|나오며|마치며|결어|요약 ?및 ?결론)$")
ROLE_RE = [
    ("exec", re.compile(r"일정|예산|재원|소요|행정사항|협조|조치계획|향후|추진체계|역할|건의|사후관리|성과관리")),
    ("effect", re.compile(r"기대효과|효과")),
    ("basis", re.compile(r"배경|근거|필요성|목적|경위|경과|계기")),
    ("problem", re.compile(r"문제|한계|애로")),
    ("status", re.compile(r"현황|실태|여건|진단|분석")),
    ("plan", re.compile(r"방안|대책|개선|방향|목표|전략|과제|세부|내용|추진계획|운영계획|사업계획|기본계획|개요|"
                        r"검토의견|대안|결과|실적")),
]
HEAD_START = re.compile(r"^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*(?:[.．]\s*)?|\d{1,2}\s*[.．]\s*)[^\s\d]")
HEAD_NUMBER = re.compile(r"^\s*(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*[.．]?|(?:\d{1,2}|[가-하])\s*[.．)])\s*")
PURPOSE = re.compile(r"(?:고자|려고)\s*함\.?$|보고(?:드림|함)\.?$")
FACT = re.compile(r"\d|「|○○|○[가-힣%]|\[\s*\]")
STOP = set("""문제 문제점 부족 미흡 한계 곤란 필요 증가 감소 발생 현황 위한 대한 관련 개선 강화 운영 추진 확대 체계
관리 지원 우려 저하 어려움 부재 중심 위주 있음 없음 대응 실시 기존 현행 따른 인한 통한 등의""".split())
JOSA = re.compile(r"(?:으로|에서|에게|까지|부터|이나|과의|와의|으로의|에의|의|은|는|이|가|을|를|에|로|과|와|도|만)$")
TOP_BULLET = re.compile(r"^(?:[-□○ㅇ❍◦•*]|\d+[.)])\s*(.+)$")
SCHEDULE_HEAD = re.compile(r"^\s*\|(?=[^\n]*(?:시\s*기|일\s*정|기\s*간|추진\s*시기|추진\s*일정))")
RULE_ROW = re.compile(r"^\s*\|(?:\s*:?-{2,}:?\s*\|)+\s*$")
PROPOSAL = re.compile(r"방안|대책|방향|전략|과제|세부|추진계획|운영계획|사업계획|기본계획|대안|검토의견|추진내용|주요내용")


def heading_text(raw):
    t = raw.strip()
    bold = re.fullmatch(r"\*\*(.+)\*\*", t)
    if bold:
        t = bold.group(1)
    if re.match(r"^#\s", t):
        return None
    md = re.match(r"^#{2,6}\s+(.+)$", t)
    if md:
        t = md.group(1)
    elif t.startswith("□"):
        t = t[1:]
    elif not HEAD_START.match(t) or re.match(r"^\s", raw):
        return None
    t = HEAD_NUMBER.sub("", t.replace("**", "").replace("__", ""), count=1).strip()
    if len(t) < 2 or len(t) > 24 or re.search(r"[.。]$|다$|함$|음$|,", t):
        return None
    return t


def roles_of(title):
    c = re.sub(r"\s", "", title)
    roles = {r for r, rx in ROLE_RE if rx.search(c)}
    if "exec" in roles and not re.search(r"방안|대책|전략|과제|내용", c):
        roles.discard("plan")
    return roles


def split_sections(text_lines):
    sections, essay, purpose = [], [], False
    for no, raw, skip in doc_lines.fenced(text_lines):
        if skip or not raw.strip():
            continue
        h = None if raw.lstrip().startswith("|") else heading_text(raw)
        if h is not None:
            if ESSAY.match(re.sub(r"\s+", " ", h)):
                essay.append(finding(no, h, "LOGIC_ESSAY_HEADING", "error",
                                     "장 이름을 서론·본론·결론으로 적음: 공문은 그 흐름을 실무 장 이름으로 드러냄",
                                     "왜: 추진배경·관련근거·현황 및 문제점 → 무엇: 추진개요·개선방안·세부내용 → "
                                     "어떻게: 추진일정·소요예산·향후계획"))
            roles = roles_of(h)
            if roles:
                sections.append({"line": no, "title": h, "roles": roles, "body": []})
                continue
        if not sections and PURPOSE.search(re.sub(r"^\s*>\s*|\*\*", "", raw).strip()):
            purpose = True
        if sections:
            sections[-1]["body"].append((no, raw))
    return sections, essay, purpose


def key_terms(s):
    out = []
    for w in re.split(r"[^가-힣]+", re.sub(r"\*\*|\([^)]*\)", " ", s)):
        if len(w) > 2:
            w = JOSA.sub("", w)
        if len(w) >= 2 and w not in STOP:
            out.append(w)
    return out


def problem_items(sections):
    items = []
    for s in sections:
        pure = "problem" in s["roles"] and "status" not in s["roles"]
        in_problem, mark_indent, base, col = pure, (-1 if pure else -2), -1, -1
        for no, t in s["body"]:
            if t.lstrip().startswith("|"):
                cells = doc_lines.split_row(t)
                if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    continue
                hc = next((i for i, c in enumerate(cells) if "문제" in c and len(c) <= 8), -1)
                if hc >= 0:
                    col = hc
                    continue
                if col >= 0 and col < len(cells) and cells[col]:
                    items.append((no, cells[col]))
                continue
            col = -1
            indent = len(t) - len(t.lstrip())
            if (not pure and re.search(r"문제점|\(문제\)|<\s*문제", t)
                    and len(re.sub(r"[^가-힣]", "", t)) <= 8):
                in_problem, mark_indent, base = True, indent, -1
                continue
            if not in_problem:
                continue
            m = TOP_BULLET.match(t.strip())
            if not m:
                continue
            if indent <= mark_indent:
                in_problem = False
                continue
            if base < 0:
                base = indent
            item = m.group(1).replace("*", "").strip()
            if (indent == base and not re.fullmatch(r"[【\[<(].*[】\]>)]", item)
                    and len(re.sub(r"[^가-힣]", "", item)) >= 4):
                items.append((no, item))
    return items


def body_text(ss):
    return "\n".join(x for s in ss for x in [s["title"], *(t for _, t in s["body"])])


def finding(line, match, rule, sev, message, suggest=""):
    return {"line": line, "match": match[:60], "rule": rule, "severity": sev, "message": message,
            "suggest": suggest}


def lint(text_lines):
    sections, essay, purpose = split_sections(text_lines)
    findings = list(essay)
    if len(sections) >= 3:
        findings += structure(sections, purpose)
    findings.sort(key=lambda f: f["line"])
    return {"findings": findings, "summary": doc_lines.summary(findings),
            "sections": [{"line": s["line"], "title": s["title"], "roles": sorted(s["roles"])} for s in sections]}


def structure(sections, purpose):
    out = []
    has = lambda s, *rs: any(r in s["roles"] for r in rs)

    def scheduled(s):
        body = [t for _, t in s["body"]]
        return any(SCHEDULE_HEAD.match(t) and i + 1 < len(body) and RULE_ROW.match(body[i + 1])
                   for i, t in enumerate(body))

    why = [s for s in sections if has(s, "basis", "status", "problem")]
    what = [s for s in sections if has(s, "plan")]
    how = [s for s in sections if has(s, "exec") or (has(s, "plan") and scheduled(s))]
    effect = [s for s in sections if has(s, "effect")]
    proposal = next((s for s in what if PROPOSAL.search(s["title"])), None)

    if proposal and not why and not purpose:
        out.append(finding(proposal["line"], proposal["title"], "LOGIC_NO_WHY", "error",
                           "왜 해야 하는지(추진배경·관련근거·현황·문제점) 장이 없음: 방안부터 내밀면 결재권자가 설득되지 않음",
                           "첫 장에 추진배경(계기·법령·지시·수치) 또는 현황 및 문제점"))
    if proposal and not how:
        out.append(finding(what[-1]["line"], what[-1]["title"], "LOGIC_NO_HOW", "warning",
                           "어떻게·언제·얼마(추진일정·소요예산·향후계획·행정사항) 장이 없음: 결재 뒤 실행이 안 보임",
                           "마지막 장에 추진일정·소요예산·향후계획(담당·기한)"))
    if why and proposal and why[0]["line"] > proposal["line"]:
        out.append(finding(why[0]["line"], why[0]["title"], "LOGIC_ORDER", "warning",
                           f"'{why[0]['title']}'이(가) '{proposal['title']}' 뒤에 옴: 왜(배경·현황)를 먼저 세우고 "
                           "무엇(방안)을 냄"))
    if why and not FACT.search(body_text(why)):
        out.append(finding(why[0]["line"], why[0]["title"], "LOGIC_BASIS_NO_FACT", "warning",
                           "배경·현황 장에 사실(수치·법령·지시·날짜)이 없음: 왜 지금 해야 하는지가 안 보임",
                           "예) 「○○법」 개정(2026. 3. 1. 시행), 최근 3년 민원 1,240건(연 18%↑)"))
    problems = problem_items(sections)
    if problems and what:
        sol = body_text(what + how + effect)
        for no, text in problems:
            terms = key_terms(text)
            if terms and not any(t in sol for t in terms):
                out.append(finding(no, text, "LOGIC_PROBLEM_UNANSWERED", "warning",
                                   "이 문제점에 대응하는 방안이 보이지 않음: 문제점과 방안은 짝을 이룸",
                                   "방안 장에 이 문제의 해법을 한 줄 이상(방안 첫머리에 '(○○ 해소)'처럼 짝을 적으면 보임)"))
    if problems and not what:
        out.append(finding(problems[0][0], problems[0][1], "LOGIC_PROBLEM_UNANSWERED", "warning",
                           "문제점만 있고 방안·대책 장이 없음", "개선방안 장을 문제점 순서대로"))
    remedy = next((s for s in what if re.search(r"개선|대책|방안", s["title"])), None)
    if remedy and not any(has(s, "status", "problem") for s in sections):
        out.append(finding(remedy["line"], remedy["title"], "LOGIC_UNGROUNDED", "warning",
                           "개선방안의 근거(현황·문제점) 장이 없음: 무엇을 고치는지 먼저 보여야 함",
                           "개선방안 앞에 현황 및 문제점"))
    for s in effect:
        if s["body"] and not FACT.search(body_text([s])):
            out.append(finding(s["line"], s["title"], "LOGIC_EFFECT_VAGUE", "warning",
                               "기대효과에 목표치가 없음: 문제점에서 든 지표가 얼마나 나아지는지로",
                               "예) 상습 투기지점 민원 연 412건 → 200건(51%↓)"))
    for s in how:
        if s["body"] and not FACT.search(body_text([s])) and not re.search(r"협조|역할|체계|건의|행정", s["title"]):
            out.append(finding(s["line"], s["title"], "LOGIC_EXEC_VAGUE", "warning",
                               "일정·예산 장에 날짜·금액·기한이 없음", "예) 2026. 11.∼12. 설치, 총 84,000,000원"))
    return out


def main():
    ap = argparse.ArgumentParser(description="구성 검수: 보고서·계획서의 왜→무엇→어떻게(kordoc logic-lint 이식)")
    ap.add_argument("input", help=".md/.txt 원고 또는 .hwpx")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text_lines, addrs = doc_lines.lines_with_addresses(a.input)
    r = lint(text_lines)
    doc_lines.add_addresses(r["findings"], addrs)     # .hwpx: 문단·표 칸 주소(para_hwpx·fill_cells_hwpx 와 같은 꼴)
    doc_lines.print_report("구성 검수", r, a.json)
    return 0 if r["summary"]["ok"] else 2


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
