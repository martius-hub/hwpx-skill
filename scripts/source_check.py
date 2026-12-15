#!/usr/bin/env python3
"""source_check.py - 계획서·보고서의 근거 번호(REF-n 자료, D-n 결정)를 근거 기록과 맞춘다 (표준 라이브러리만 사용).

사용:
  python3 source_check.py check 원고.md|결과.hwpx 근거기록.md [--json]
  python3 source_check.py strip 원고.md 내보낼원고.md

근거 기록(Markdown)은 표 두 개로 쓴다. 첫 칸이 번호인 행만 읽고, 머리 행·구분 행은 건너뛴다.
  | 번호 | 자료 | 받은 날 | 계획서에 쓴 내용 |        ← 자료: 첫 칸 REF-1, REF-2 …
  | 번호 | 결정할 것 | 결과 | 근거 |                  ← 결정: 첫 칸 D-1, D-2 …, 셋째 칸 결과, 넷째 칸 근거(REF 번호)
원고는 문장·항목 끝에 "(REF-1)", "(REF-2, REF-4)", "(D-1)"처럼 근거를 밝힌다.

check  오류(exit 1):
  missing_ref        원고가 부른 REF 번호가 기록에 없다
  missing_decision   원고가 부른 D 번호가 기록에 없다
  undecided          원고가 부른 결정의 결과가 비었거나 미정(미정·검토 중·?·○○·-)이다
  decision_basis     결정의 근거 칸이 비었거나, 기록에 없는 REF 번호를 부른다
       알림(참고):
  unused_ref         기록에 있는데 원고·결정 어디에서도 부르지 않은 자료
  open_decision      원고가 부르지 않았고 결과도 없는 결정(남은 결정 거리)
  uncited_numbers    수치(%, 명, 원, 건, 점, 회, 대, 개 …)가 있는데 근거 번호가 없는 줄. 날짜·시각은 수치로
                     보지 않는다. 표는 표 전체와 바로 아래 ※ 줄 가운데 한 곳에 근거가 있으면 된다.
strip  원고에서 "(REF-1)" 같은 근거 표시만 지운 사본을 쓴다. 근거 번호는 쓰는 동안의 장치이므로, 받는 사람에게
       보낼 문서는 strip 한 원고로 만든다(기관이 근거 표시를 남기라고 하면 그대로 둔다). 원본은 덮지 않는다.
착상은 BlackBuddle/hwpx-docs 의 examples/plan-workflow(참고자료 기록·미결 결정)에서 얻었다(코드는 새로 썼다).
"""
import argparse
import json
import os
import re
import sys

from hwpx_common import utf8_stdio
from review_text import read_text

ID = r"(?:REF|D)-\d+"
CITED = re.compile(r"\b(REF|D)-(\d+)\b")
UNDECIDED = {"", "미정", "검토 중", "검토중", "?", "○○", "-", "—", "tbd", "TBD"}
NUMBER = re.compile(r"\d[\d,.]*\s*(?:%|퍼센트|명|원|천\s?원|만\s?원|억\s?원|건|점|회|대|개|곳|가구|시간|배|위)")
DATE = re.compile(r"\d{4}\.\s*\d{1,2}\.(?:\s*\d{1,2}\.)?(?:\([^)]{1,3}\))?|\d{1,2}:\d{2}(?:~\d{1,2}:\d{2})?|\d{4}년")


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_record(text):
    refs, decisions = {}, {}
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _cells(line)
        key = cells[0] if cells else ""
        if re.fullmatch(r"REF-\d+", key):
            refs[key] = cells[1] if len(cells) > 1 else ""
        elif re.fullmatch(r"D-\d+", key):
            decisions[key] = {
                "what": cells[1] if len(cells) > 1 else "",
                "result": cells[2] if len(cells) > 2 else "",
                "basis": cells[3] if len(cells) > 3 else "",
            }
    return refs, decisions


def _ids(text):
    return {f"{kind}-{num}" for kind, num in CITED.findall(text)}


def _is_row(line):
    """표 행: Markdown 의 | 줄, .hwpx 에서 뽑은 글의 ▦ 줄."""
    return line.lstrip().startswith(("|", "▦"))


def _units(lines):
    """줄 묶음: 표(이어진 표 행)는 바로 아래 ※ 줄(빈 줄 하나는 건너뜀)과 함께 한 묶음, 그 밖은 한 줄씩."""
    units, i = [], 0
    while i < len(lines):
        if _is_row(lines[i]):
            j = i
            while j < len(lines) and _is_row(lines[j]):
                j += 1
            k = j + 1 if j < len(lines) and not lines[j].strip() else j
            if k < len(lines) and lines[k].lstrip().startswith("※"):
                j = k + 1
            units.append((i + 1, lines[i:j]))
            i = j
        else:
            units.append((i + 1, [lines[i]]))
            i += 1
    return units


def check(plan_text, record_text):
    refs, decisions = parse_record(record_text)
    cited = _ids(plan_text)
    errors, notes = [], []
    for ref in sorted(i for i in cited if i.startswith("REF-")):
        if ref not in refs:
            errors.append({"code": "missing_ref", "id": ref, "message": f"{ref}: 근거 기록에 없는 자료 번호"})
    for d in sorted(i for i in cited if i.startswith("D-")):
        if d not in decisions:
            errors.append({"code": "missing_decision", "id": d, "message": f"{d}: 근거 기록에 없는 결정 번호"})
        elif decisions[d]["result"].strip() in UNDECIDED:
            errors.append({"code": "undecided", "id": d,
                           "message": f"{d}({decisions[d]['what']}): 결과가 정해지지 않았는데 원고가 부른다"})
    basis_refs = set()
    for d, item in sorted(decisions.items()):
        used = _ids(item["basis"])
        basis_refs |= used
        decided = item["result"].strip() not in UNDECIDED
        if decided and not used:
            errors.append({"code": "decision_basis", "id": d, "message": f"{d}: 결과는 있는데 근거 칸에 REF 번호가 없다"})
        for ref in sorted(u for u in used if u.startswith("REF-") and u not in refs):
            errors.append({"code": "decision_basis", "id": d, "message": f"{d}: 근거 {ref}가 기록에 없다"})
        if not decided and d not in cited:
            notes.append({"code": "open_decision", "id": d, "message": f"{d}({item['what']}): 아직 결정하지 않았다"})
    for ref in sorted(refs, key=lambda r: int(r.split("-")[1])):
        if ref not in cited and ref not in basis_refs:
            notes.append({"code": "unused_ref", "id": ref, "message": f"{ref}({refs[ref]}): 원고에서 부르지 않았다"})
    for line_no, unit in _units(plan_text.splitlines()):
        joined = " ".join(unit)
        if re.match(r"\s*#", joined) or _ids(joined):
            continue
        plain = DATE.sub(" ", joined)
        if NUMBER.search(plain):
            notes.append({"code": "uncited_numbers", "line": line_no,
                          "message": f"{line_no}행: 수치에 근거 번호가 없다: {unit[0].strip()[:50]}"})
    return {"ok": not errors, "refs": len(refs), "decisions": len(decisions),
            "cited": sorted(cited, key=lambda i: (i[0], int(i.split("-")[1]))),
            "errors": errors, "notes": notes}


def strip(text):
    """근거 표시만 지운다: "(REF-1)", "(REF-1, D-2)" 묶음은 통째로, "(응답 312명, REF-2)" 안의 번호는 번호만."""
    sep = r"\s*[,;·]\s*"
    text = re.sub(r"\s*\(\s*" + ID + r"(?:" + sep + ID + r")*\s*\)", "", text)
    text = re.sub(sep + ID + r"(?=[^()]*\))", "", text)
    text = re.sub(r"(?<=\()" + ID + sep, "", text)
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("plan")
    c.add_argument("record")
    c.add_argument("--json", action="store_true")
    s = sub.add_parser("strip")
    s.add_argument("plan")
    s.add_argument("output")
    a = ap.parse_args()
    if a.cmd == "strip":
        if a.plan.lower().endswith(".hwpx"):
            sys.exit("strip 은 Markdown·텍스트 원고만 받는다. 원고에서 지운 뒤 다시 만든다.")
        if os.path.abspath(a.output) == os.path.abspath(a.plan) or os.path.exists(a.output):
            sys.exit("출력은 원고와 다른 새 파일이어야 한다.")
        with open(a.plan, encoding="utf-8-sig") as f:
            text = f.read()
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(strip(text))
        print(f"저장했습니다: {a.output} (지운 근거 번호 {len(CITED.findall(text)) - len(CITED.findall(strip(text)))}개)")
        return 0
    report = check(read_text(a.plan), read_text(a.record))
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"자료 {report['refs']}개, 결정 {report['decisions']}개, 원고가 부른 번호 {len(report['cited'])}개")
        for e in report["errors"]:
            print(f"오류: [{e['code']}] {e['message']}")
        for n in report["notes"]:
            print(f"알림: [{n['code']}] {n['message']}")
        print("OK" if report["ok"] else f"FAIL {len(report['errors'])}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
