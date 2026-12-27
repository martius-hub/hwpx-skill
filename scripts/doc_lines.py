"""검수 도구가 함께 쓰는 원고 읽기 (표준 라이브러리만).

.hwpx 는 본문 문단을 한 줄씩, 표는 Markdown 파이프 표(`| 칸 | 칸 |`)로 옮긴다.
첫 행 다음에 구분 줄(`|---|`)을 넣어 Markdown 원고와 같은 꼴로 검사한다.
칸 합치기는 칸 주소(cellAddr)대로 자리를 잡고, 합쳐져 가려진 자리는 빈 칸으로 둔다.
본문 문단의 단계(문단 모양의 왼쪽 여백)는 줄 앞 빈칸 두 칸씩으로 되살린다(Markdown 목록 들여쓰기처럼).
.md/.txt 는 그대로 읽는다. 머리말·꼬리말은 싣지 않는다.
한컴 PUA 기호(글머리표, 네모 안 인 등)는 표시값으로 편다(pua.py).

lines(path)  -> 줄 목록(str)
blocks(lines) -> [{"type": "text", "text", "line"} | {"type": "table", "rows", "line"}]
lines_with_addresses(path) -> (줄 목록, 줄마다 블록 주소). .hwpx 만 주소가 있다(.md/.txt 는 모두 None)
add_addresses(findings, addrs) -> 지적마다 "address"(S0.P3·S0.T1.R2.C1)와 "block"(para·cell·row)을 붙인다

블록 주소는 para_hwpx.py --list, fill_cells_hwpx.py inspect 와 같은 꼴이다. 본문 문단은 S<구역>.P<문단>,
표 칸은 S<구역>.T<표>.R<행>.C<열>(표 번호는 구역마다 문서 차례, 표 안의 표도 차례대로 번호를 받는다).
글상자 안 글은 그 글상자를 품은 본문 문단 주소를 받는다. 표 줄의 지적은 지적 글이 든 칸 주소를 받고,
칸을 하나로 정할 수 없으면 행 주소(S0.T1.R2, block "row")를 받는다.
"""
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zip_gate
from pua import map_pua

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
HC = "{http://www.hancom.co.kr/hwpml/2011/core}"
SPACE_CONTROLS = {HP + "lineBreak", HP + "nbSpace", HP + "fwSpace", HP + "tab"}
SEPARATOR = re.compile(r"^\s*\|\s*:?-+:?\s*(?:\||$)")
MAX_GRID = 64 * 500


def _para_text(p, keep_spaces=False):
    out = []
    for run in p.findall(HP + "run"):
        for el in run:
            if el.tag != HP + "t":
                continue
            out.append(el.text or "")
            for ch in el:
                if ch.tag in SPACE_CONTROLS:
                    out.append("\t" if keep_spaces and ch.tag == HP + "tab" else " ")
                out.append(ch.tail or "")
    text = map_pua("".join(out))     # 한컴 PUA 기호(글머리표·"(인)" 등)를 표시값으로
    if keep_spaces:
        return text.rstrip() if text.strip() else ""
    return re.sub(r"[ \t\u00a0\u3000]+", " ", text).strip()


def _cell(text):
    return text.replace("|", "\\|")


def _table_lines(tbl, keep_spaces=False, ctx=None):
    """표를 파이프 줄로. ctx(주소 모으기)를 주면 ctx["rows"] 에 줄마다 행 주소 정보를 함께 낸다."""
    cells = []
    for r, tr in enumerate(tbl.findall(HP + "tr")):
        for c, tc in enumerate(tr.findall(HP + "tc")):
            addr = tc.find(HP + "cellAddr")
            row = int(addr.get("rowAddr", r)) if addr is not None else r
            col = int(addr.get("colAddr", c)) if addr is not None else c
            parts = []
            for sl in tc.findall(HP + "subList"):
                sub = []
                _walk(sl, sub, keep_spaces, ctx=_inner(ctx))
                parts.extend(s.strip() for s in sub if s.strip())
            cells.append((row, col, " ".join(parts)))
    if not cells:
        return []
    rows = max(r for r, _, _ in cells) + 1
    cols = max(c for _, c, _ in cells) + 1
    if rows * cols > MAX_GRID:
        return []
    grid = [[""] * cols for _ in range(rows)]
    for r, c, t in cells:
        grid[r][c] = t
    out = ["| " + " | ".join(_cell(x) for x in grid[0]) + " |",
           "|" + "---|" * cols]
    out += ["| " + " | ".join(_cell(x) for x in row) + " |" for row in grid[1:]]
    if ctx is not None:
        name = ctx["tables"].get(id(tbl))
        info = []
        for r in range(rows):
            info.append({"table": name, "row": r, "texts": grid[r],
                         "cells": [f"{name}.R{r}.C{c}" if name and (r, c) in {(rr, cc) for rr, cc, _ in cells}
                                   else None for c in range(cols)]})
        ctx["last_rows"] = [info[0], None] + info[1:]
    return out


def _inner(ctx):
    """칸 안을 걸을 때의 ctx: 표 번호표는 같이 쓰고, 줄 주소는 모으지 않는다(칸 글은 행 줄에 합쳐진다)."""
    return None if ctx is None else {"tables": ctx["tables"], "addrs": None, "para": None}


def para_starts(header_xml):
    """paraPr id → (첫 줄이 놓이는 자리, 내어쓰기). 한글은 첫 줄을 left 에, 다음 줄부터 left+|intent| 에 놓는다."""
    starts = {}
    for pp in ET.fromstring(header_xml).iter(HH + "paraPr"):
        margin = next((m for d in pp.iter(HP + "default") for m in d.iter(HH + "margin")), None)
        if margin is None:
            margin = next(pp.iter(HH + "margin"), None)
        if margin is None:
            continue
        val = lambda name: int(float(margin.find(HC + name).get("value", "0")
                                      if margin.find(HC + name) is not None else "0"))
        starts[pp.get("id")] = (val("left"), min(val("intent"), 0))
    return starts


# 개조식 줄머리 기호의 단계. 부처 문서는 문단마다 내어쓰기를 눈으로 맞춰(-1980, -2194, -1956 …)
# 시작 자리로는 같은 급의 □·ㅇ 가 서로 다른 단계로 갈린다. 그런 문서만 기호로 단계를 정한다.
BULLET_LEVELS = (("□■", 0), ("ㅇ○◦❍", 1), ("①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮➊➋➌➍➎➏➐➑➒➓❶❷❸❹❺❻❼❽❾❿", 1),
                 ("-–", 2), ("·ㆍ•", 3))
BULLET_LEVEL = {ch: level for chars, level in BULLET_LEVELS for ch in chars}
NOTE_MARK = re.compile(r"^(?:\*+|※|†)\s?")
UNEVEN_STARTS = 4        # 같은 기호가 이만큼 서로 다른 자리에서 시작하면 자리를 믿지 않는다


class ParaLevels:
    """본문 문단의 단계(0부터). 평소에는 시작 자리 순서, 시작 자리가 들쭉날쭉한 개조식 문서면 줄머리 기호.

    roots: 구역 XML 뿌리 목록, starts: para_starts() 결과. 문서 차례대로 of(p) 를 부른다
    (각주 줄 `* …`·`※ …` 은 바로 앞 항목보다 한 단계 아래로 두므로)."""

    def __init__(self, roots, starts):
        used, by_mark = set(), {}
        for root in roots:
            for p in root.findall(HP + "p"):
                start = starts.get(p.get("paraPrIDRef"))
                if start is None:
                    continue
                used.add(start[0])
                mark = _para_text(p).strip()[:1]
                if mark in ("□", "ㅇ", "○", "-"):
                    by_mark.setdefault(mark, set()).add(start)
        rank = {v: i for i, v in enumerate(sorted(used))}
        self.by_start = {pid: rank[v[0]] for pid, v in starts.items() if v[0] in rank}
        self.by_bullet = any(len(v) >= UNEVEN_STARTS for v in by_mark.values())
        self.last = 0

    def of(self, p):
        if not self.by_bullet:
            return self.by_start.get(p.get("paraPrIDRef"), 0)
        text = _para_text(p).strip()
        if not text:
            return 0
        if NOTE_MARK.match(text):
            return self.last + 1
        self.last = BULLET_LEVEL.get(text[0], 0)
        return self.last


def _walk(el, out, keep_spaces=False, levels=None, ctx=None, prefix=None):
    """el 안 문단을 줄로. ctx["addrs"] 가 목록이면 out 에 넣는 줄마다 주소 정보를 하나씩 넣는다.
    prefix(S0)는 구역 뿌리를 걸을 때만: 본문 문단마다 S0.P<n> 주소를 매긴다."""
    addrs = ctx.get("addrs") if ctx else None

    def emit(line, where):
        out.append(line)
        if addrs is not None:
            addrs.append(where)
    for pi, p in enumerate(el.findall(HP + "p")):
        para = f"{prefix}.P{pi}" if prefix else (ctx or {}).get("para")
        text = _para_text(p, keep_spaces)
        if text:
            depth = levels.of(p) if levels else 0
            emit("  " * depth + text if depth and not text.startswith(" ") else text,
                 {"address": para, "block": "para"} if para else None)
        for run in p.findall(HP + "run"):
            for obj in run:
                if obj.tag == HP + "tbl":
                    emit("", None)
                    if ctx is not None:
                        ctx["last_rows"] = []
                    lines_ = _table_lines(obj, keep_spaces, ctx)
                    out.extend(lines_)
                    if addrs is not None:
                        rows = ctx.get("last_rows") or []
                        addrs.extend((rows + [None] * len(lines_))[:len(lines_)])
                    emit("", None)
                elif obj.tag != HP + "ctrl":
                    for dt in obj.iter(HP + "drawText"):
                        for sl in dt.findall(HP + "subList"):
                            sub_ctx = None if ctx is None else {"tables": ctx["tables"], "addrs": addrs, "para": para}
                            _walk(sl, out, keep_spaces, ctx=sub_ctx)


def _table_names(root, prefix):
    """fill_cells_hwpx.py walk 와 같은 차례로 표 번호(S0.T<n>)를 매긴다: 본문 문단 차례, 문단 안은 문서 차례."""
    names, seen = {}, set()
    for p in root.findall(HP + "p"):
        for tbl in p.iter(HP + "tbl"):
            if id(tbl) not in seen:
                seen.add(id(tbl))
                names[id(tbl)] = f"{prefix}.T{len(names)}"
    return names


def hwpx_lines(path, keep_spaces=False):
    """keep_spaces: 문단 공백을 접지 않는다('끝.'·붙임 2타 검사용)."""
    return hwpx_lines_with_addresses(path, keep_spaces)[0]


def hwpx_lines_with_addresses(path, keep_spaces=False):
    """(줄 목록, 줄마다 주소 정보). 주소 정보는 None(빈 줄·표 구분 줄), {"address", "block": "para"},
    표 행 줄이면 {"table", "row", "cells": [열마다 칸 주소], "texts": [열마다 칸 글]}."""
    out, addrs = [], []
    with zip_gate.open_zip(path) as z:
        names = [n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)]
        try:
            starts = para_starts(z.read("Contents/header.xml"))
        except (KeyError, ET.ParseError, ValueError):
            starts = {}
        roots = [ET.fromstring(z.read(n)) for n in sorted(names, key=lambda n: int(re.findall(r"\d+", n)[-1]))]
    levels = ParaLevels(roots, starts)
    for si, root in enumerate(roots):
        ctx = {"tables": _table_names(root, f"S{si}"), "addrs": addrs, "para": None}
        _walk(root, out, keep_spaces, levels, ctx=ctx, prefix=f"S{si}")
    return out, addrs


def lines_with_addresses(path, keep_spaces=False):
    path = Path(path)
    if path.suffix.lower() == ".hwpx":
        return hwpx_lines_with_addresses(path, keep_spaces)
    text = path.read_text(encoding="utf-8-sig").splitlines()
    return text, [None] * len(text)


def _squash(text):
    return re.sub(r"\s+", "", text or "")


def address_for(info, match=None):
    """줄 주소 정보와 지적 글(match)로 {"address", "block"}. 정할 수 없으면 None."""
    if not info:
        return None
    if "address" in info:
        return {"address": info["address"], "block": info["block"]}
    cells = [(a, t) for a, t in zip(info["cells"], info["texts"]) if a]
    if not cells or not info.get("table"):
        return None
    needle = _squash(str(match or "")).replace("\\|", "|")
    hits = [a for a, t in cells if needle and needle in _squash(t)]
    if len(hits) == 1 or (hits and len(set(hits)) == 1):
        return {"address": hits[0], "block": "cell"}
    if not needle:
        filled = [a for a, t in cells if t.strip()]
        if len(filled) == 1:
            return {"address": filled[0], "block": "cell"}
    return {"address": f"{info['table']}.R{info['row']}", "block": "row"}


def add_addresses(findings, addrs, line_key="line", match_key="match"):
    """findings(줄 번호가 1부터인 지적 목록)에 블록 주소를 붙인다. 주소가 없는 지적(문서 전체·.md)은 그대로."""
    for f in findings:
        no = f.get(line_key)
        if not isinstance(no, int) or not 1 <= no <= len(addrs):
            continue
        where = address_for(addrs[no - 1], f.get(match_key))
        if where:
            f.update(where)
    return findings


def address_suffix(f):
    """사람용 출력 줄 끝에 붙일 주소(없으면 빈 글)."""
    return f"  @{f['address']}" if f.get("address") else ""


def lines(path):
    path = Path(path)
    if path.suffix.lower() == ".hwpx":
        return hwpx_lines(path)
    return path.read_text(encoding="utf-8-sig").splitlines()


def split_row(line):
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", body)]


def blocks(text_lines):
    """줄 목록을 글 덩어리와 표 덩어리로. 빈 줄은 덩어리를 가르기만 한다."""
    out, table, fence = [], None, None
    for no, line in enumerate(text_lines, 1):
        f = re.match(r"^\s*(```+|~~~+)", line)
        if f:
            fence = f.group(1)[0] if fence is None else (None if f.group(1)[0] == fence else fence)
            continue
        if fence is not None:
            continue
        if line.lstrip().startswith("|"):
            if table is None:
                table = {"type": "table", "rows": [], "line": no}
                out.append(table)
            if not SEPARATOR.match(line):
                table["rows"].append(split_row(line))
            continue
        table = None
        if line.strip():
            out.append({"type": "text", "text": line.strip(), "line": no})
    return out


def fenced(text_lines):
    """(줄 번호, 줄, 코드 펜스 안인지)를 차례로 낸다."""
    fence = None
    for no, line in enumerate(text_lines, 1):
        f = re.match(r"^\s*(```+|~~~+)", line)
        if f:
            fence = f.group(1)[0] if fence is None else (None if f.group(1)[0] == fence else fence)
            yield no, line, True
            continue
        yield no, line, fence is not None


def summary(findings):
    sev = {}
    for f in findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    return {"total": len(findings), **sev, "ok": sev.get("error", 0) == 0}


def print_report(title, result, as_json):
    import json
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    s = result["summary"]
    print(f"{title}: 위반 {s.get('error', 0)}건, 경고 {s.get('warning', 0)}건, 참고 {s.get('info', 0)}건")
    for f in result["findings"]:
        print(f"  L{f['line']:<3} [{f['severity']}] {f['rule']}: \"{f['match']}\" — {f['message']}"
              + (f" → {f['suggest']}" if f.get("suggest") else "") + address_suffix(f))
