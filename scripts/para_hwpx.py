#!/usr/bin/env python3
"""있는 한글 문서(.hwpx)에 문단을 더하거나 지운다. 더하는 문단은 같은 항목 기호를 단 문단을 본떠 만든다
(표준 라이브러리만 사용).

  python3 para_hwpx.py 문서.hwpx 결과.hwpx ops.json
  python3 para_hwpx.py 문서.hwpx --list            # 본문 문단 주소·기호·글 (S0.P5 꼴, fill_cells_hwpx.py와 같다)

ops.json (위에서부터 차례로, 주소는 모두 원본 기준):
  [{"after": "S0.P12", "text": "○ 새 항목"},                     # S0.P12 뒤에 한 문단
   {"after": {"find": "추진 일정"}, "text": ["- 1차: 3월", "- 2차: 5월"]},   # 그 글이 든 문단 뒤에 여러 문단
   {"before": "S0.P3", "text": "□ 추진 배경"},
   {"delete": "S0.P20"},
   {"delete": {"find": "해당 없음"}}]

- 새 문단의 서식은 같은 기호 부류(□, ○·ㅇ·◦·❍, -·–, ㆍ·•, ※, 1., 가., 1), ①, 붙임 …)의 본문 문단 가운데
  넣을 자리에서 가장 가까운 것을 그대로 복제한다. 문단 모양·글자 모양·run 구성이 같아 옆 줄과 같은
  들여쓰기·글꼴·굵기로 나온다. 같은 부류가 없으면 기준 문단(after·before가 가리키는 문단)을 본뜬다.
  기호 run(굵은 □ 등)과 글 run이 나뉜 견본이면 기호와 글을 각자 자리에 넣는다.
- 표·그림·글상자·구역 정의·컨트롤이 든 문단은 견본으로 쓰지 않는다. 지우라고 하면 통째로 지우지 않고
  글만 비운다(결과의 cleared). 쪽·단 나눔으로 시작하는 문단도 글만 비운다.
- 복제한 문단은 줄 배치 캐시를 지우고 쪽·단 나눔을 끈다. 미리보기는 새로 만든다.
- 주소를 못 찾거나 find가 여러 문단에 맞으면 아무것도 저장하지 않고 exit 2.
- kordoc(MIT) src/roundtrip/structure-edit.ts의 문단 추가·삭제 규칙을 옮겼다.
"""
import copy
import json
import re
import sys

from hwpx_common import utf8_stdio
from hwpx_edit import Package, Q, drop_lineseg, local, max_numeric_id, own_ts, text_map

OBJECTS = {"secPr", "ctrl", "tbl", "pic", "container", "rect", "ellipse", "arc", "polygon", "curve", "line",
           "connectLine", "textart", "ole", "equation", "chart", "video", "drawText", "switch"}
SYMBOL_FAMILY = {
    "○": "○", "ㅇ": "○", "◦": "○", "❍": "○", "o": "○", "●": "●",
    "-": "-", "–": "-", "―": "-", "—": "-", "－": "-",
    "·": "ㆍ", "ㆍ": "ㆍ", "∙": "ㆍ", "•": "ㆍ",
    "□": "□", "■": "■", "◇": "◇", "◆": "◆", "▣": "▣", "※": "※", "*": "*",
    "▶": "▶", "▷": "▷", "►": "▶", "▸": "▸", "▪": "▪", "✓": "✓", "⇒": "⇒", "↳": "↳",
}
NUMBERED = re.compile(r"^(\(?)(\d{1,2}|[가나다라마바사아자차카타파하])([.)])(?=\s|$)")


def marker_class(plain):
    """문단 글의 항목 기호 부류: "○", "N.", "K)", "①" … 없으면 ""."""
    t = plain.lstrip()
    if not t:
        return ""
    sym = SYMBOL_FAMILY.get(t[0])
    if sym and (len(t) == 1 or t[1].isspace()):
        return sym
    if re.match(r"붙\s*임(?:\s|$)", t):
        return "붙임"
    for lo, hi, cls in (("❶", "❿", "❶"), ("①", "⑳", "①"), ("㉮", "㉻", "㉮")):
        if lo <= t[0] <= hi:
            return cls
    if re.match(r"[Ⅰ-Ⅻ][.\s]", t):
        return "Ⅰ."
    m = NUMBERED.match(t)
    if m:
        return f"{m.group(1)}{'N' if m.group(2).isdigit() else 'K'}{m.group(3)}"
    return ""


def marker_prefix(plain):
    """글 앞의 기호와 그 뒤 빈칸(없으면 "")."""
    cls = marker_class(plain)
    if not cls:
        return ""
    m = re.match(r"\s*(?:붙\s*임|\(?[^\s]{1,3}?[.)]|\S)\s*", plain)
    return m.group(0) if m else ""


def has_object(p):
    return any(local(e.tag) in OBJECTS for e in p.iter() if e is not p)


def starts_break(p):
    return p.get("pageBreak") == "1" or p.get("columnBreak") == "1"


def plain(p):
    return text_map(p, display=False)[0]


def resolve(where, sections, label):
    """주소("S0.P5") 또는 {"find": 글} → (구역 순번, 문단 순번)."""
    if isinstance(where, str):
        m = re.fullmatch(r"S(\d+)\.P(\d+)", where.strip())
        if not m or int(m.group(1)) >= len(sections) or int(m.group(2)) >= len(sections[int(m.group(1))]):
            raise LookupError(f"{label}: 본문 문단 주소 {where!r}가 없습니다(--list로 확인).")
        return int(m.group(1)), int(m.group(2))
    if isinstance(where, dict) and isinstance(where.get("find"), str) and where["find"].strip():
        key = re.sub(r"\s+", "", where["find"])
        hits = [(si, pi) for si, ps in enumerate(sections) for pi, p in enumerate(ps)
                if key in re.sub(r"\s+", "", plain(p))]
        if len(hits) != 1:
            where_s = ", ".join(f"S{si}.P{pi}" for si, pi in hits[:8])
            raise LookupError(f"{label}: {where['find']!r}가 든 본문 문단이 {len(hits)}개입니다"
                              + (f"({where_s}). 주소로 적어 주세요." if hits else "."))
        return hits[0]
    raise LookupError(f"{label}: 자리는 \"S0.P5\" 꼴 주소나 {{\"find\": \"글\"}}로 적습니다.")


def pick_donor(ps, cls, near, fallback):
    best = None
    for i, p in enumerate(ps):
        if has_object(p) or marker_class(plain(p)) != cls:
            continue
        if best is None or abs(i - near) < abs(best - near):
            best = i
    if best is not None:
        return ps[best]
    return None if fallback is None or has_object(fallback) else fallback


def set_text(p, text):
    """견본 문단 p의 글을 text로 바꾼다. 기호 run이 따로 있으면 기호와 글을 나눠 넣는다."""
    ts = [t for t in p.iter(Q("t"))]
    if not ts:
        run = p.find(Q("run"))
        if run is None:
            run = p.makeelement(Q("run"), {"charPrIDRef": "0"})
            p.insert(0, run)
        ts = [run.makeelement(Q("t"), {})]
        run.append(ts[0])
    texts = ["".join([t.text or ""] + [c.tail or "" for c in t]) for t in ts]
    donor_prefix = marker_prefix("".join(texts))
    new_prefix = marker_prefix(text)
    pieces = [text]
    if donor_prefix and new_prefix and len(ts) > 1 and texts[0].strip() == donor_prefix.strip():
        pieces = [new_prefix, text[len(new_prefix):]]       # 기호 run 따로, 글 run 따로
    for i, t in enumerate(ts):
        for c in list(t):
            t.remove(c)
        t.text = pieces[i] if i < len(pieces) else ""
    parents = {c: par for par in p.iter() for c in par}
    for t in ts[len(pieces):]:                               # 남는 hp:t와 빈 run은 지운다
        parents[t].remove(t)
    for run in list(p.findall(Q("run"))):
        if len(run) == 0 and len(p.findall(Q("run"))) > 1:
            p.remove(run)


def clone(donor, text, new_id):
    p = copy.deepcopy(donor)
    for ls in p.findall(Q("linesegarray")):
        p.remove(ls)
    for attr in ("pageBreak", "columnBreak"):
        if p.get(attr) is not None:
            p.set(attr, "0")
    if new_id is not None and p.get("id") not in (None, "0"):
        p.set("id", str(new_id))
    set_text(p, text)
    return p


def clear(p):
    """개체(표·그림·글상자)를 품은 문단의 바깥 글만 비운다. 표 칸·글상자 안의 글은 그대로 둔다."""
    for t in own_ts(p):
        for c in list(t):
            t.remove(c)
        t.text = ""
    drop_lineseg(p)


def list_paragraphs(pkg):
    out = []
    for si, name in enumerate(pkg.sections()):
        for pi, p in enumerate(pkg.tree(name).findall(Q("p"))):
            text = plain(p)
            out.append({"address": f"S{si}.P{pi}", "marker": marker_class(text), "objects": has_object(p),
                        "text": text[:80]})
    return out


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if len(argv) == 2 and argv[1] == "--list":
        pkg = Package(argv[0])
        print(json.dumps(list_paragraphs(pkg), ensure_ascii=False, indent=2))
        return 0
    if len(argv) != 3:
        sys.exit(__doc__)
    src, out, ops_path = argv
    with open(ops_path, encoding="utf-8-sig") as f:
        ops = json.load(f)
    if not isinstance(ops, list) or not ops:
        sys.exit("ops.json 은 [{\"after\": \"S0.P3\", \"text\": \"○ …\"}, {\"delete\": \"S0.P5\"}] 꼴 목록이어야 합니다.")
    pkg = Package(src)
    names = pkg.sections()
    roots = [pkg.tree(n) for n in names]
    sections = [r.findall(Q("p")) for r in roots]
    next_id = max_numeric_id(pkg, attrs=("id",)) + 1
    plan, errors = [], []
    for i, op in enumerate(ops):
        label = f"{i + 1}번째"
        try:
            if not isinstance(op, dict):
                raise LookupError(f"{label}: 항목은 객체여야 합니다.")
            if "delete" in op:
                plan.append(("delete", resolve(op["delete"], sections, label), None))
                continue
            side = "after" if "after" in op else "before" if "before" in op else None
            lines = op.get("text")
            lines = [lines] if isinstance(lines, str) else lines
            if side is None or not lines or not all(isinstance(x, str) and x.strip() for x in lines):
                raise LookupError(f"{label}: after 또는 before와 text(글 또는 글 목록)가 필요합니다.")
            plan.append((side, resolve(op[side], sections, label), lines))
        except LookupError as e:
            errors.append(str(e))
    if errors:
        print(json.dumps({"saved": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 2

    report = {"input": src, "inserted": [], "deleted": [], "cleared": []}
    for kind, (si, pi), lines in plan:
        root, ps = roots[si], sections[si]
        anchor = ps[pi]
        if kind == "delete":
            if anchor not in list(root):
                continue
            if has_object(anchor) or starts_break(anchor):
                clear(anchor)
                report["cleared"].append(f"S{si}.P{pi}")
            else:
                root.remove(anchor)
                report["deleted"].append(f"S{si}.P{pi}")
            pkg.touch(names[si])
            continue
        pos = list(root).index(anchor) if anchor in list(root) else None
        if pos is None:
            errors.append(f"S{si}.P{pi}: 앞에서 지운 문단 옆에는 더할 수 없습니다.")
            continue
        at = pos + 1 if kind == "after" else pos
        for line in lines:
            donor = pick_donor(ps, marker_class(line), pi + (0.5 if kind == "after" else -0.5), anchor)
            if donor is None:
                errors.append(f"{line[:20]!r}: 본뜰 문단이 없습니다(기준 문단에 표·그림이 있습니다). "
                              "글만 있는 문단 옆을 기준으로 적어 주세요.")
                break
            p = clone(donor, line, next_id)
            next_id += 1
            root.insert(at, p)
            at += 1
            report["inserted"].append({"at": f"S{si}.P{pi} {'뒤' if kind == 'after' else '앞'}", "text": line,
                                       "style_from": f"S{si}.P{ps.index(donor)}"})
        pkg.touch(names[si])
    if errors:
        print(json.dumps({"saved": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 2
    pkg.save(out)
    report.update({"output": out, "saved": True})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
