#!/usr/bin/env python3
"""본문 수치 ↔ 표 수치 대조: 표를 소개·요약하는 본문이 표와 다른 숫자를 쓰지 않았는지 본다.

kordoc(MIT, chrisryugj/kordoc) src/hwpx/number-lint.ts 를 옮겼다. 오류 판정이 아니라 사람이 확인할 목록이다.
범위를 좁혀 서술용 수치가 쏟아지지 않게 한다.
  - 대상: 숫자가 5개 이상인 표의 앞뒤 3덩어리 안 본문, 그 표 가운데 하나라도 같은 단위를 쓰는 수치
  - 표의 단위: 칸 숫자에 붙은 단위("4대", "218억원") 또는 단위 표기("(억원)", "단위: 억원")
  - 빼는 것: 기준·목표값("30명 이상", "목표 20명", "약 3억원"), 단위 목록에 없는 수(날짜·차수·순번)
  - 찾기: 앞뒤 10덩어리의 표에서 같은 단위·같은 값. 소수이거나 세 자리 이상이면 단위 없는 칸과도 맞춘다

    python3 scripts/number_lint.py 원고.md|문서.hwpx [--json]

.hwpx 면 표의 '이름(개수)' 칸도 맞춰 본다(kordoc 에 없는 규칙). 부처 배치표처럼 `대전(19)` 옆에 `과학기술(8)`,
`창업(5)` …이 있고 그 옆 칸에 기관 이름이 쉼표로 이어지는 표다.
  - 묶음(대전 19) = 옆 칸 개수의 합(8+5+2+4), 작은 묶음(8) = 옆 칸에 쉼표로 적은 이름 수
  - 맨 바깥 묶음을 모두 더한 값과 문서가 두 번 넘게 말하는 '○○개 기관' 수가 조금(5% 안) 다르면 알린다.
    중복 집계(한 기관이 두 곳에 셈)일 수도 있어 오류로 보지 않는다

출력: {"checked": 대조한 수치 수, "review": [{"line", "match", "context"}], "groups": {"checked", "review", "totals"}}.
늘 종료 코드 0.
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


GROUP_CELL = re.compile(r"^(.{1,30}?)\s*[(（]\s*(\d{1,3})\s*(?:개|곳|개소|명|건)?\s*[)）]$", re.S)


def _split_names(text):
    """쉼표로 이은 이름 목록. 괄호 안 쉼표는 나누지 않는다."""
    plain = re.sub(r"[(（][^()（）]*[)）]", "", text)
    return [x for x in re.split(r"[,，、]", plain) if x.strip()]


def _hwpx_grids(path):
    """[(주소, {(행, 열): (글, 행폭, 열폭)})] 과 문서 본문 글."""
    import xml.etree.ElementTree as ET

    import zip_gate
    from hwpx_common import section_names
    hp, grids, prose = doc_lines.HP, [], []
    with zip_gate.open_zip(path) as z:
        roots = [ET.fromstring(z.read(n)) for n in section_names(z.namelist())]
    for si, root in enumerate(roots):
        names = doc_lines._table_names(root, f"S{si}")
        prose += [doc_lines._para_text(p) for p in root.findall(hp + "p")]
        for tbl in root.iter(hp + "tbl"):
            cells = {}
            for tc in tbl.findall(f"{hp}tr/{hp}tc"):
                at, span = tc.find(hp + "cellAddr"), tc.find(hp + "cellSpan")
                if at is None:
                    continue
                text = " ".join(t for t in (doc_lines._para_text(p).strip() for p in tc.iter(hp + "p")) if t)
                cells[int(at.get("rowAddr")), int(at.get("colAddr"))] = (
                    text, int(span.get("rowSpan", 1)) if span is not None else 1,
                    int(span.get("colSpan", 1)) if span is not None else 1)
            grids.append((names.get(id(tbl), f"S{si}"), cells))
    return grids, prose


def check_groups(path):
    """표의 '이름(개수)' 칸을 옆 칸과 맞춘다. {"checked", "review", "totals"}"""
    grids, prose = _hwpx_grids(path)
    checked, review, runs = 0, [], []
    for name, cells in grids:
        counts = {at: (m.group(1).strip(), int(m.group(2))) for at, (text, _, _) in cells.items()
                  for m in [GROUP_CELL.match(text)] if m}
        if len(counts) < 2:
            continue
        outer = min(c for _, c in counts)
        for (r, c), (label, n) in sorted(counts.items()):
            _, rows, cols = cells[r, c]
            side = [(rr, cc) for rr, cc in cells if cc == c + cols and r <= rr < r + rows]
            parts = [counts[at][1] for at in side if at in counts]
            if side and len(parts) == len(side):
                got, how = sum(parts), "+".join(map(str, parts))
            elif len(side) == 1:
                names = _split_names(cells[side[0]][0])
                if len(names) < 2 and n > 1:           # 이름 목록이 아닌 설명 칸
                    continue
                got, how = len(names), "옆 칸 이름 수"
            else:
                continue
            checked += 1
            if got != n:
                review.append({"address": f"{name}.R{r}.C{c}", "block": "cell", "match": f"{label}({n})",
                               "context": f"{how} = {got}", "message": f"{label}: 적은 개수 {n}, 센 개수 {got}"})
        top = [(label, n) for (r, c), (label, n) in sorted(counts.items()) if c == outer]
        head = tuple(text for (r, _), (text, _, _) in sorted(cells.items()) if r == 0)
        if runs and runs[-1]["head"] == head and not {x for x, _ in top} & {x for x, _ in runs[-1]["top"]}:
            runs[-1]["top"] += top                     # 쪽마다 나눠 그린 같은 표(머리 행이 같음)
        else:
            runs.append({"address": name, "head": head, "top": top})
    totals = []
    said = {}
    for m in re.finditer(r"(?<![\d,.~∼])(\d{2,3})개\s?(?:\*\s?)?(?:공공)?기관", " ".join(prose)):
        said[int(m.group(1))] = said.get(int(m.group(1)), 0) + 1
    seen = set()
    for run in runs:
        total = sum(n for _, n in run["top"])
        if len(run["top"]) < 3 or (total, len(run["top"])) in seen:
            continue
        seen.add((total, len(run["top"])))
        totals.append({"address": run["address"], "groups": len(run["top"]), "sum": total})
        near = [v for v, k in said.items() if k >= 2 and v != total and abs(v - total) <= max(2, total * 0.05)]
        if total not in said:
            review += [{"address": run["address"], "block": "table", "match": f"{v}개 기관",
                        "context": " + ".join(f"{a} {b}" for a, b in run["top"])[:160],
                        "message": f"묶음 {len(run['top'])}개의 합은 {total}인데 본문은 {v}개. 중복 집계인지 확인"}
                       for v in near]
    return {"checked": checked, "review": review, "totals": totals}


def main():
    ap = argparse.ArgumentParser(description="본문 수치 ↔ 표 수치 대조(kordoc number-lint 이식)")
    ap.add_argument("input", help=".md/.txt 원고 또는 .hwpx")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text_lines, addrs = doc_lines.lines_with_addresses(a.input)
    r = check(doc_lines.blocks(text_lines))
    doc_lines.add_addresses(r["review"], addrs)       # .hwpx: 문단·표 칸 주소
    if a.input.lower().endswith(".hwpx"):
        r["groups"] = check_groups(a.input)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"수치 대조: 표 근처 본문 수치 {r['checked']}개 대조, 표에서 못 찾은 것 {len(r['review'])}개")
        for x in r["review"]:
            print(f"  L{x['line']:<3} {x['match']} — {x['context']}" + doc_lines.address_suffix(x))
        if r.get("groups", {}).get("checked"):
            g = r["groups"]
            print(f"묶음 개수: '이름(개수)' 칸 {g['checked']}개 대조, 확인할 것 {len(g['review'])}개")
            for x in g["review"]:
                print(f"  {x['message']} ({x['context']})  @{x['address']}")
    return 0


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
