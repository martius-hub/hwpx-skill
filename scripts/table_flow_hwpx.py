#!/usr/bin/env python3
"""받은 문서(.hwpx)의 긴 표를 쪽 경계에서 나뉘는 흐름 표로 바꾼다 (표준 라이브러리만 사용).

글자처럼 취급(treatAsChar="1")한 표는 쪽 경계에서 나뉘지 않는다. 쪽에 다 안 들어가면 다음 쪽으로 통째로
넘어가 앞 쪽에 빈 곳이 생기고, 한 쪽보다 긴 표는 아래 행이 본문 밖으로 잘려 보이지 않는다.
typeset.py 도 긴 표를 흐름 표로 바꾸지만 새로 만든 문서(--new-document) 전용이라, 받은 문서는 이 도구로
고른 표만 바꾼다.

  python3 table_flow_hwpx.py 문서.hwpx --list                         # 표 주소·높이·글자처럼 취급 여부(읽기만)
  python3 table_flow_hwpx.py 문서.hwpx 결과.hwpx --tables S0.T6,S0.T72  # 고른 표만
  python3 table_flow_hwpx.py 문서.hwpx 결과.hwpx --long [--min-ratio 0.5] # 본문 높이의 50% 이상인 표 모두
  python3 table_flow_hwpx.py 문서.hwpx 결과.hwpx --long --dry-run       # 무엇을 바꿀지만 보기
  결과 파일은 -o 결과.hwpx 로 주어도 된다.

바꾸는 값(make_hwpx_blocks.py 의 흐름 표와 같다):
  hp:pos       treatAsChar="0" flowWithText="1" horzRelTo="COLUMN" vertRelTo="PARA" allowOverlap="0"
               (글자처럼 취급이던 표는 vertAlign="TOP"·vertOffset="0"·horzOffset="0" 도. 그때까지 쓰이지 않던 값이다)
  hp:tbl       textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" repeatHeader="1",
               pageBreak="NONE"(나누지 않음)이면 "CELL"(칸 단위로 나눔)
  hp:outMargin 위·아래가 283(1mm)보다 작으면 283. 더 크면 그대로 둔다(앞뒤 간격으로 준 값)
  표를 품은 문단의 줄 배치 캐시(linesegarray): 표 높이가 한 줄 높이로 들어 있어 지운다(한글이 다시 계산)
표 글자·칸 너비·칸 높이·테두리·글자 모양은 바꾸지 않는다.

머리 행 반복: repeatHeader 는 칸의 header="1" 로 표시한 행만 다음 쪽에 되풀이한다. 머리 행 표시가 없는
표는 결과의 header_rows 가 0 이고, --header-rows N 을 주면 그런 표의 위 N 행에만 표시를 단다.

- 주소는 fill_cells_hwpx.py inspect·layout_lint.py 와 같은 S0.T6 꼴이다. 없는 주소, 다른 표의 칸 안에 든
  표(쪽에서 나뉘지 않는다)를 주면 아무것도 저장하지 않고 exit 2.
- --long 은 본문 높이(용지 높이 − 위·아래·머리말·꼬리말 여백)와 표 높이(hp:sz)를 견준다. 칸 안의 표는 뺀다.
- 원본은 덮어쓰지 않는다. 저장 뒤 integrity 검사로 표·그림 같은 개체가 줄지 않았는지 본다.
- 바꾼 뒤 qa_hwpx.py 결과.hwpx --render out/ 으로 쪽이 어떻게 나뉘는지 확인한다(쪽 수가 달라진다).
출력: JSON {"output", "saved", "body_mm", "changed": [{"address", "height_mm", "ratio", "was_inline",
       "changes", "header_rows"}], "skipped": [...]}
"""
import json
import os
import sys

from fill_cells_hwpx import walk
from hwpx_common import utf8_stdio
from hwpx_edit import Package, Q
from layout_lint import body_height

MM = 7200 / 25.4
MIN_MARGIN = 283          # 1mm: make_hwpx_blocks.py 흐름 표의 위아래 바깥 여백
DEFAULT_RATIO = 0.5

USAGE = __doc__


def section_tables(pkg):
    """[(주소, 표, 칸 안 표 여부, 품은 맨 위 문단 또는 칸 문단, 본문 높이)]"""
    out = []
    for si, name in enumerate(pkg.sections()):
        root = pkg.tree(name)
        tables = {}
        walk(root, f"S{si}", [], None, tables)
        parents = {c: p for p in root.iter() for c in p}
        body = body_height(root)
        for addr, tbl in tables.items():
            node, nested, holder = parents.get(tbl), False, None
            while node is not None:
                if node.tag == Q("p") and holder is None:
                    holder = node                       # 표를 바로 품은 문단
                if node.tag == Q("tc"):
                    nested = True
                node = parents.get(node)
            out.append((addr, tbl, nested, holder, body, name))
    return out


def table_height(tbl):
    sz = tbl.find(Q("sz"))
    h = sz.get("height", "") if sz is not None else ""
    return int(h) if h.isdigit() else 0


def header_rows(tbl):
    n = 0
    for tr in tbl.findall(Q("tr")):
        cells = tr.findall(Q("tc"))
        if cells and all(tc.get("header") == "1" for tc in cells):
            n += 1
        else:
            break
    return n


def describe(addr, tbl, nested, body):
    pos = tbl.find(Q("pos"))
    h = table_height(tbl)
    return {"address": addr, "rows": len(tbl.findall(Q("tr"))), "height_mm": round(h / MM, 1),
            "ratio": round(h / body, 2) if body else None,
            "inline": pos is not None and pos.get("treatAsChar") == "1",
            "repeat_header": tbl.get("repeatHeader") == "1", "header_rows": header_rows(tbl),
            "nested": nested}


def set_attr(el, key, value, changes, label):
    if el.get(key) != value:
        changes.append(f"{label}{key}: {el.get(key)} → {value}")
        el.set(key, value)


def to_flow(tbl, holder, header_n):
    """표 하나를 흐름 표로. 바꾼 내용 목록."""
    changes = []
    pos = tbl.find(Q("pos"))
    was_inline = pos is not None and pos.get("treatAsChar") == "1"
    if pos is not None:
        for key, value in (("treatAsChar", "0"), ("flowWithText", "1"), ("horzRelTo", "COLUMN"),
                           ("vertRelTo", "PARA"), ("allowOverlap", "0")):
            set_attr(pos, key, value, changes, "pos.")
        if was_inline:
            for key, value in (("vertAlign", "TOP"), ("vertOffset", "0"), ("horzOffset", "0")):
                set_attr(pos, key, value, changes, "pos.")
    for key, value in (("textWrap", "TOP_AND_BOTTOM"), ("textFlow", "BOTH_SIDES"), ("repeatHeader", "1")):
        set_attr(tbl, key, value, changes, "tbl.")
    if tbl.get("pageBreak") == "NONE":
        set_attr(tbl, "pageBreak", "CELL", changes, "tbl.")
    margin = tbl.find(Q("outMargin"))
    if margin is not None:
        for key in ("top", "bottom"):
            v = margin.get(key, "0")
            if not v.isdigit() or int(v) < MIN_MARGIN:
                set_attr(margin, key, str(MIN_MARGIN), changes, "outMargin.")
    if header_n and header_rows(tbl) == 0:
        for tr in tbl.findall(Q("tr"))[:header_n]:
            for tc in tr.findall(Q("tc")):
                tc.set("header", "1")
        changes.append(f"머리 행 표시: 위 {header_n}행")
    if holder is not None and changes:
        segs = holder.findall(Q("linesegarray"))      # 이 문단 자신의 캐시만(칸 안 문단의 캐시는 그대로)
        for ls in segs:
            holder.remove(ls)
        if segs:
            changes.append("표를 품은 문단의 줄 배치 캐시 지움")
    return changes, was_inline


def parse(argv):
    opts = {"tables": [], "long": False, "ratio": DEFAULT_RATIO, "dry": False, "list": False, "header_rows": 0}
    files, given = [], None
    it = iter(argv)
    for a in it:
        if a == "-o":
            if given is not None:
                sys.exit("-o 는 한 번만 씁니다.")
            given = next(it, None)
            if given is None:
                sys.exit("-o 뒤에 결과 파일 이름이 필요합니다.")
        elif a in ("--tables", "--min-ratio", "--header-rows"):
            v = next(it, None)
            if v is None:
                sys.exit(f"{a} 뒤에 값이 필요합니다.")
            if a == "--tables":
                opts["tables"] += [x.strip() for x in v.split(",") if x.strip()]
            elif a == "--min-ratio":
                opts["ratio"] = float(v)
            else:
                opts["header_rows"] = int(v)
        elif a == "--long":
            opts["long"] = True
        elif a == "--dry-run":
            opts["dry"] = True
        elif a == "--list":
            opts["list"] = True
        elif a.startswith("-"):
            sys.exit(f"알 수 없는 옵션: {a}\n\n{USAGE}")
        else:
            files.append(a)
    if given is not None:
        if len(files) != 1:
            sys.exit("-o 를 쓰면 원본 파일 하나만 함께 줍니다. 예: table_flow_hwpx.py 문서.hwpx --long -o 결과.hwpx")
        files.append(given)
    return files, opts


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(USAGE.strip())
        return 0
    files, o = parse(argv)
    if o["list"]:
        if len(files) != 1:
            sys.exit(USAGE)
        pkg = Package(files[0])
        rows = [describe(a, t, n, b) for a, t, n, _h, b, _s in section_tables(pkg)]
        pkg.close()
        print(json.dumps({"file": files[0], "tables": rows}, ensure_ascii=False, indent=2))
        return 0
    if len(files) not in ((1, 2) if o["dry"] else (2,)):
        sys.exit(USAGE)
    if not o["tables"] and not o["long"]:
        sys.exit("--tables S0.T6,… 또는 --long 가운데 하나는 주어야 합니다.")
    src = files[0]
    out = files[1] if len(files) > 1 else None
    if out and os.path.realpath(out) == os.path.realpath(src):
        sys.exit("원본은 덮어쓰지 않습니다. 다른 결과 파일 이름을 주세요.")

    pkg = Package(src)
    every = section_tables(pkg)
    by_addr = {a: (a, t, n, h, b, s) for a, t, n, h, b, s in every}
    unknown = [a for a in o["tables"] if a not in by_addr]
    if unknown:
        print(f"없는 표 주소: {', '.join(unknown)} (table_flow_hwpx.py 문서.hwpx --list 로 확인)", file=sys.stderr)
        return 2
    nested = [a for a in o["tables"] if by_addr[a][2]]
    if nested:
        print(f"다른 표의 칸 안에 든 표는 쪽에서 나뉘지 않아 바꾸지 않습니다: {', '.join(nested)}", file=sys.stderr)
        return 2
    chosen = list(o["tables"])
    skipped = []
    if o["long"]:
        for a, t, n, _h, b, _s in every:
            if a in chosen:
                continue
            if n or not b:
                continue
            ratio = table_height(t) / b
            if ratio >= o["ratio"]:
                chosen.append(a)
    order = {a: i for i, (a, *_rest) in enumerate(every)}
    chosen.sort(key=order.get)

    changed = []
    for a in chosen:
        _a, tbl, _n, holder, body, sec = by_addr[a]
        info = describe(a, tbl, False, body)
        changes, was_inline = to_flow(tbl, holder, o["header_rows"])
        if not changes:
            skipped.append({"address": a, "why": "이미 흐름 표"})
            continue
        pkg.touch(sec)
        entry = {"address": a, "height_mm": info["height_mm"], "ratio": info["ratio"], "was_inline": was_inline,
                 "changes": changes, "header_rows": header_rows(tbl)}
        if entry["header_rows"] == 0:
            entry["hint"] = "머리 행 표시(header=\"1\")가 없어 다음 쪽에 되풀이할 행이 없습니다(--header-rows 1)"
        changed.append(entry)
    body_mm = sorted({round(b / MM, 1) for *_x, b, _s in every if b})
    report = {"output": os.path.abspath(out) if out else None, "saved": False,
              "body_mm": body_mm[0] if len(body_mm) == 1 else body_mm, "changed": changed, "skipped": skipped}
    if changed and out and not o["dry"]:
        pkg.save(out, refresh_preview=False)
        report["saved"] = True
        report["note"] = ("흐름 표는 쪽 경계에서 나뉘어 쪽 수가 달라집니다. qa_hwpx.py 결과.hwpx --render out/ 로 "
                          "잘리는 표가 없는지·머리 행이 되풀이되는지 확인하세요.")
    elif not changed:
        report["note"] = "바꿀 표가 없어 저장하지 않았습니다."
    pkg.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
