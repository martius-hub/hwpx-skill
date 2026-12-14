"""검수 도구가 함께 쓰는 원고 읽기 (표준 라이브러리만).

.hwpx 는 본문 문단을 한 줄씩, 표는 Markdown 파이프 표(`| 칸 | 칸 |`)로 옮긴다.
첫 행 다음에 구분 줄(`|---|`)을 넣어 Markdown 원고와 같은 꼴로 검사한다.
칸 합치기는 칸 주소(cellAddr)대로 자리를 잡고, 합쳐져 가려진 자리는 빈 칸으로 둔다.
본문 문단의 단계(문단 모양의 왼쪽 여백)는 줄 앞 빈칸 두 칸씩으로 되살린다(Markdown 목록 들여쓰기처럼).
.md/.txt 는 그대로 읽는다. 머리말·꼬리말은 싣지 않는다.
한컴 PUA 기호(글머리표, 네모 안 인 등)는 표시값으로 편다(pua.py).

lines(path)  -> 줄 목록(str)
blocks(lines) -> [{"type": "text", "text", "line"} | {"type": "table", "rows", "line"}]
"""
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile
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


def _table_lines(tbl, keep_spaces=False):
    cells = []
    for r, tr in enumerate(tbl.findall(HP + "tr")):
        for c, tc in enumerate(tr.findall(HP + "tc")):
            addr = tc.find(HP + "cellAddr")
            row = int(addr.get("rowAddr", r)) if addr is not None else r
            col = int(addr.get("colAddr", c)) if addr is not None else c
            parts = []
            for sl in tc.findall(HP + "subList"):
                sub = []
                _walk(sl, sub, keep_spaces)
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
    return out


def para_starts(header_xml):
    """paraPr id → 첫 줄이 놓이는 자리(왼쪽 여백 + 내어쓰기). 들여쓰기(양수)는 문단 단계가 아니라 뺀다."""
    starts = {}
    for pp in ET.fromstring(header_xml).iter(HH + "paraPr"):
        margin = next((m for d in pp.iter(HP + "default") for m in d.iter(HH + "margin")), None)
        if margin is None:
            margin = next(pp.iter(HH + "margin"), None)
        if margin is None:
            continue
        val = lambda name: int(float((margin.find(HC + name).get("value", "0")
                                      if margin.find(HC + name) is not None else "0")))
        starts[pp.get("id")] = val("left") + min(val("intent"), 0)
    return starts


def _walk(el, out, keep_spaces=False, levels=None):
    for p in el.findall(HP + "p"):
        text = _para_text(p, keep_spaces)
        if text:
            depth = (levels or {}).get(p.get("paraPrIDRef"), 0)
            out.append("  " * depth + text if depth and not text.startswith(" ") else text)
        for run in p.findall(HP + "run"):
            for obj in run:
                if obj.tag == HP + "tbl":
                    out.append("")
                    out.extend(_table_lines(obj, keep_spaces))
                    out.append("")
                elif obj.tag != HP + "ctrl":
                    for dt in obj.iter(HP + "drawText"):
                        for sl in dt.findall(HP + "subList"):
                            _walk(sl, out, keep_spaces)


def hwpx_lines(path, keep_spaces=False):
    """keep_spaces: 문단 공백을 접지 않는다('끝.'·붙임 2타 검사용)."""
    out = []
    with zip_gate.open_zip(path) as z:
        names = [n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)]
        try:
            starts = para_starts(z.read("Contents/header.xml"))
        except (KeyError, ET.ParseError, ValueError):
            starts = {}
        roots = [ET.fromstring(z.read(n)) for n in sorted(names, key=lambda n: int(re.findall(r"\d+", n)[-1]))]
    used = sorted({starts[p.get("paraPrIDRef")] for r in roots for p in r.findall(HP + "p")
                   if p.get("paraPrIDRef") in starts})
    rank = {v: i for i, v in enumerate(used)}
    levels = {pid: rank[v] for pid, v in starts.items() if v in rank}
    for root in roots:
        _walk(root, out, keep_spaces, levels)
    return out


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
              + (f" → {f['suggest']}" if f.get("suggest") else ""))
