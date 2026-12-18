#!/usr/bin/env python3
"""본문 수치 ↔ 표 수치 대조: 표를 소개·요약하는 본문이 표와 다른 숫자를 쓰지 않았는지 본다.

kordoc(MIT, chrisryugj/kordoc) src/hwpx/number-lint.ts 를 옮겼다. 오류 판정이 아니라 사람이 확인할 목록이다.
범위를 좁혀 서술용 수치가 쏟아지지 않게 한다.
  - 대상: 숫자가 5개 이상인 표의 앞뒤 3덩어리 안 본문, 그 표 가운데 하나라도 같은 단위를 쓰는 수치
  - 표의 단위: 칸 숫자에 붙은 단위("4대", "218억원") 또는 단위 표기("(억원)", "단위: 억원")
  - 빼는 것: 기준·목표값("30명 이상", "목표 20명", "약 3억원"), 단위 목록에 없는 수(날짜·차수·순번)
  - 찾기: 앞뒤 10덩어리의 표에서 같은 단위·같은 값. 소수이거나 세 자리 이상이면 단위 없는 칸과도 맞춘다

    python3 scripts/number_lint.py 원고.md|문서.hwpx [--json]

출력: {"checked": 대조한 수치 수, "review": [{"line", "match", "context"}]}. 늘 종료 코드 0.
.hwpx 면 항목마다 "address"(S0.P3·S0.T1.R2.C1)와 "block"(para·cell·row)도 싣는다.
"""
import argparse
import json
import re
import sys

import doc_lines

TABLE_MIN_NUMBERS, NEAR_BLOCKS, FIND_BLOCKS = 5, 3, 10
UNITS = [("조원", "조원"), ("억원", "억원"), ("천만원", "천만원"), ("백만원", "백만원"), ("만원", "만원"),
         ("천원", "천원"), ("원", "원"), ("%p", "%p"), ("％p", "%p"), ("%", "%"), ("％", "%"),
         ("명", "명"), ("건", "건"), ("개소", "개소"), ("곳", "곳"), ("대", "대"), ("가구", "가구"), ("세대", "세대"),
         ("톤", "톤"), ("㎡", "㎡"), ("㎢", "㎢"), ("km", "km"), ("㎞", "km")]
UNIT_PATTERN = "|".join(re.sub(r"^([조억만천백]+)(원)$", r"\1\\s?\2", u) for u, _ in UNITS)
NUMBER_SRC = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
AFTER_UNIT = ["으로", "에서", "까지", "부터", "보다", "이며", "이고", "은", "는", "이", "가", "을", "를", "의", "에",
              "로", "과", "와", "도", "만", "씩"]
QUANTITY_RE = re.compile(r"(?<![\d.,])(" + NUMBER_SRC + r")\s?(" + UNIT_PATTERN + r")(?=$|[^가-힣A-Za-z]|(?:"
                         + "|".join(AFTER_UNIT) + r")(?![가-힣A-Za-z]))")
BARE_RE = re.compile(r"(?<![\d.])(" + NUMBER_SRC + r")")
UNIT_NOTE_RE = re.compile(r"[(（]\s*(?:단위\s*[:：]\s*)?(" + UNIT_PATTERN + r")\s*[)）]|단위\s*[:：]\s*("
                          + UNIT_PATTERN + r")")
BOUND_AFTER = re.compile(r"^\s?(?:이상|이하|초과|미만|내외|수준|안팎|가량|정도)")
BOUND_BEFORE = re.compile(r"(?:목표|기준|상한|하한|최소|최대|약)[^\d]{0,8}$")


def canonical_unit(raw):
    squeezed = re.sub(r"\s+", "", raw)
    return next((c for u, c in UNITS if u == squeezed), squeezed)


def canonical_value(text):
    plain = text.replace(",", "")
    if "." not in plain:
        return plain
    return plain.rstrip("0").rstrip(".")


def distinctive(value):
    return "." in value or len(value.lstrip("0")) >= 3


def index_table(rows, at):
    cells = [c or "" for row in rows for c in row]
    bare = {canonical_value(m.group(1)) for c in cells for m in BARE_RE.finditer(c)}
    if len(bare) < TABLE_MIN_NUMBERS:
        return None
    by_unit, notes = {}, set()
    for c in cells:
        for m in QUANTITY_RE.finditer(c):
            by_unit.setdefault(canonical_unit(m.group(2)), set()).add(canonical_value(m.group(1)))
        for m in UNIT_NOTE_RE.finditer(c):
            notes.add(canonical_unit(m.group(1) or m.group(2)))
    return {"at": at, "by_unit": by_unit, "notes": notes, "bare": bare}


def uses(t, unit):
    return unit in t["by_unit"] or unit in t["notes"]


def check(blocks):
    tables = [t for i, b in enumerate(blocks) if b["type"] == "table" for t in [index_table(b["rows"], i)] if t]
    checked, review = 0, []
    for i, b in enumerate(blocks):
        if b["type"] != "text":
            continue
        text = b["text"]
        near = [t for t in tables if abs(t["at"] - i) <= NEAR_BLOCKS]
        if not near:
            continue
        searchable = [t for t in tables if abs(t["at"] - i) <= FIND_BLOCKS]
        done = set()
        for m in QUANTITY_RE.finditer(text):
            if BOUND_AFTER.match(text[m.end():]) or BOUND_BEFORE.search(text[max(0, m.start() - 12):m.start()]):
                continue
            unit, value = canonical_unit(m.group(2)), canonical_value(m.group(1))
            if (value, unit) in done:
                continue
            done.add((value, unit))
            if not any(uses(t, unit) for t in near):
                continue
            checked += 1
            dist = distinctive(value)
            found = any(value in t["by_unit"].get(unit, ()) or ((dist or unit in t["notes"]) and value in t["bare"])
                        for t in searchable)
            if not found:
                review.append({"line": b["line"], "match": m.group(1) + m.group(2),
                               "context": re.sub(r"\s+", " ", text).strip()[:80]})
    return {"checked": checked, "review": review}


def main():
    ap = argparse.ArgumentParser(description="본문 수치 ↔ 표 수치 대조(kordoc number-lint 이식)")
    ap.add_argument("input", help=".md/.txt 원고 또는 .hwpx")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text_lines, addrs = doc_lines.lines_with_addresses(a.input)
    r = check(doc_lines.blocks(text_lines))
    doc_lines.add_addresses(r["review"], addrs)       # .hwpx: 문단·표 칸 주소
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"수치 대조: 표 근처 본문 수치 {r['checked']}개 대조, 표에서 못 찾은 것 {len(r['review'])}개")
        for x in r["review"]:
            print(f"  L{x['line']:<3} {x['match']} — {x['context']}" + doc_lines.address_suffix(x))
    return 0


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
