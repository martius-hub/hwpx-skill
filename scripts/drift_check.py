#!/usr/bin/env python3
"""drift_check.py - 양식을 채운 뒤 글이 길어져 칸·쪽이 밀리는지(쪽 밀림) 미리 알린다 (표준 라이브러리만 사용).

  python3 drift_check.py 채운양식.hwpx --origin 원본양식.hwpx [--mask-values]

check_hwpx.py --origin 은 XML 구조가 그대로인지 보지만, 글이 길어져 줄이 늘면 구조는 같아도
표 행이 커지고 뒤의 내용이 다음 쪽으로 밀린다. 이 도구는 글이 바뀐 문단마다 줄 수를 견준다.

- 채우기 전 줄 수: 원본에 한글이 저장한 줄 배치 캐시(hp:linesegarray)의 줄 수. 캐시가 없으면 어림값.
- 채운 뒤 줄 수: 글자 폭 표(glyph_width.py, typeset.py와 같은 표)로 어림한 값. 글자 크기·장평·자간,
  문단의 줄 나눔 단위(글자/어절)와 왼쪽·오른쪽 여백, 원본 캐시의 줄 폭(없으면 칸·본문 폭)을 쓴다.
  어림은 일부러 조금 넓게 잡으므로, 어림값이 원본 줄 수와 원본 어림값 둘 다보다 클 때만 늘었다고 본다.
- 표 칸: 칸 안 글 높이가 원본 칸 높이(cellSz)를 넘을 때만 행이 커진다(grows_row). 넘지 않으면 fits.
- add_rows 로 늘린 표 행도 높이를 더한다.
- 원본 마지막 쪽에 남은 빈 높이(그 쪽 문단 모두에 캐시가 있을 때)보다 늘어난 높이 합이 크거나,
  늘어난 높이 합이 본문 한 쪽 높이 이상이면 쪽이 하나 더 생긴다고 본다(page_spill).

출력(JSON): {"file", "origin", "ok", "grown": [{"address", "kind", "before", "after", "added_mm", "row_grows",
             "measured", "text"}], "rows_added": [{"table", "rows", "added_mm"}], "total_added_mm",
             "last_page_slack_mm", "page_spill", "skipped": [...]}
  address 는 fill_cells_hwpx.py 와 같은 주소(S0.P3 본문 문단, S0.T0.R1.C2 표 칸). measured 는 원본 줄 수를
  캐시에서 읽었는지. ok 는 page_spill 이 아닐 때 true. 종료 코드: ok 면 0, 아니면 1, 읽지 못하면 2.
어림이라 몇 mm 차이는 날 수 있다. 의심되면 render_hwpx.py 로 그려서 눈으로 확인한다.
착상은 BlackBuddle/hwpx-docs 의 hd guard BUDGET 점검에서 얻었다(코드는 새로 썼다).
"""
import json
import sys
import xml.etree.ElementTree as ET

from fill_cells_hwpx import Q, load, own_text, parse, walk
from glyph_width import char_lines, wrapped_lines
from hwpx_common import mask_value, section_names, utf8_stdio

HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
HC = "{http://www.hancom.co.kr/hwpml/2011/core}"
HWPUNIT_PER_MM = 7200 / 25.4
PREVIEW = 40


def _int(element, attr, default=0):
    try:
        return int(element.get(attr, default)) if element is not None else default
    except ValueError:
        return default


class Styles:
    """header.xml 에서 줄 수 어림에 쓰는 글자 모양·문단 모양만 읽는다."""

    def __init__(self, header):
        self.chars, self.paras = {}, {}
        for c in header.iter(HH + "charPr"):
            ratio, spacing = c.find(HH + "ratio"), c.find(HH + "spacing")
            factor = _int(ratio, "hangul", 100) / 100 * (1 + _int(spacing, "hangul", 0) / 100)
            self.chars[c.get("id")] = (_int(c, "height", 1000), max(factor, 0.1))
        for p in header.iter(HH + "paraPr"):
            brk = p.find(HH + "breakSetting")
            margin = next(p.iter(HH + "margin"), None)   # hp:case 쪽(첫 번째)을 쓴다
            side = sum(_int(margin.find(HC + k) if margin is not None else None, "value") for k in ("left", "right"))
            line = next(p.iter(HH + "lineSpacing"), None)
            percent = _int(line, "value", 160) if line is not None and line.get("type", "PERCENT") == "PERCENT" else 160
            self.paras[p.get("id")] = {
                "words": brk is not None and brk.get("breakNonLatinWord") == "BREAK_WORD",
                "side": max(side, 0), "percent": percent,
            }

    def para(self, p):
        return self.paras.get(p.get("paraPrIDRef"), {"words": False, "side": 0, "percent": 160})

    def char(self, p):
        """문단 글의 (글자 크기, 폭 배율): run 가운데 가장 큰 글자."""
        best = (1000, 1.0)
        for run in p.findall(Q("run")):
            if run.find(Q("t")) is not None:
                h, f = self.chars.get(run.get("charPrIDRef"), (1000, 1.0))
                if h * f > best[0] * best[1] or best == (1000, 1.0):
                    best = (h, f)
        return best


def _segs(p):
    arr = p.find(Q("linesegarray"))
    return arr.findall(Q("lineseg")) if arr is not None else []


def _has_inner(p):
    return any(q is not p for q in p.iter(Q("p")))


def _estimate(p, text, styles, width):
    """(줄 수, 줄 높이 HWPUNIT, 쓸 수 있는 폭)."""
    para = styles.para(p)
    height, factor = styles.char(p)
    segs = _segs(p)
    available = max((_int(s, "horzsize") for s in segs), default=0) or (width - para["side"])
    available /= factor
    count = (wrapped_lines if para["words"] else char_lines)(text, height, available)
    line_h = height * para["percent"] / 100
    return count, line_h, available


def _cell_box(tc):
    """칸 글이 쓸 수 있는 (폭, 높이) HWPUNIT: cellSz 에서 칸 여백을 뺀다."""
    size = tc.find(Q("cellSz"))
    margin = tc.find(Q("cellMargin"))
    w, h = _int(size, "width"), _int(size, "height")
    if margin is not None:
        w -= _int(margin, "left") + _int(margin, "right")
        h -= _int(margin, "top") + _int(margin, "bottom")
    return w, h


def _body_width(section):
    page = section.find(".//" + Q("pagePr"))
    if page is None:
        return 0, 0
    m = page.find(Q("margin"))
    w, h = _int(page, "width"), _int(page, "height")
    if page.get("landscape") == "NARROWLY":     # 가로 쪽
        w, h = h, w
    width = w - _int(m, "left") - _int(m, "right") - _int(m, "gutter")
    height = h - sum(_int(m, k) for k in ("top", "bottom", "header", "footer"))
    return width, height


def _cells(section, prefix):
    """주소 → (칸 문단 목록, tc). walk 는 칸 문단만 주므로 tc 를 따로 찾는다."""
    out, tables = [], {}
    walk(section, prefix, out, tables=tables)
    by_addr = {}
    for t_addr, tbl in tables.items():
        for tr in tbl.findall(Q("tr")):
            for tc in tr.findall(Q("tc")):
                a = tc.find(Q("cellAddr"))
                by_addr[f'{t_addr}.R{a.get("rowAddr")}.C{a.get("colAddr")}'] = tc
    return out, tables, by_addr


def _last_used(section):
    """원본 마지막 쪽에서 쓴 높이(HWPUNIT): 맨 바깥 문단 캐시의 마지막 줄 아래끝.
    마지막 쪽의 문단 가운데 캐시가 없는 것이 있으면(도구가 고친 문단) 믿을 수 없어 None."""
    bottom, complete = None, True
    for p in section.findall(Q("p")):
        segs = _segs(p)
        if p.get("pageBreak") == "1":
            bottom, complete = None, True
        if not segs:
            complete = False
            continue
        top = _int(segs[0], "vertpos")
        if bottom is not None and top < bottom - 1000:      # 쪽이 바뀌면 vertpos 가 다시 위에서 시작한다
            bottom, complete = None, True
        for seg in segs:
            bottom = max(bottom or 0, _int(seg, "vertpos") + _int(seg, "vertsize") + _int(seg, "spacing"))
    return bottom if complete else None


def compare(origin_path, filled_path, mask=False):
    zo, no = load(origin_path)
    zf, nf = load(filled_path)
    with zo, zf:
        styles_o = Styles(parse(zo.read("Contents/header.xml"))[0])
        styles_f = Styles(parse(zf.read("Contents/header.xml"))[0])
        secs_o, secs_f = section_names(no), section_names(nf)
        report = {"file": filled_path, "origin": origin_path, "grown": [], "rows_added": [], "skipped": []}
        total = 0.0
        slack, last_body_h = None, 0
        for si, (so_name, sf_name) in enumerate(zip(secs_o, secs_f)):
            so, sf = parse(zo.read(so_name))[0], parse(zf.read(sf_name))[0]
            body_w, body_h = _body_width(so)
            items_o, tables_o, tcs_o = _cells(so, f"S{si}")
            items_f, tables_f, tcs_f = _cells(sf, f"S{si}")
            map_o = dict(items_o)
            for addr, value in items_f:
                address = addr
                old = map_o.get(addr)
                if old is None:
                    continue
                in_cell = isinstance(value, list)
                ps_f = value if in_cell else [value]
                ps_o = old if in_cell else [old]
                if len(ps_f) != len(ps_o):
                    report["skipped"].append({"address": address, "reason": "문단 수가 달라 견주지 않았다"})
                    continue
                if in_cell:
                    box_w, box_h = _cell_box(tcs_o[addr]) if addr in tcs_o else (body_w, 0)
                else:
                    box_w, box_h = body_w, 0
                changed, cell_before, cell_after = [], 0.0, 0.0
                for po, pf in zip(ps_o, ps_f):
                    if _has_inner(po) or _has_inner(pf):
                        continue
                    to, tf = own_text(po), own_text(pf)
                    eb, lh, _ = _estimate(po, to, styles_o, box_w)
                    segs = _segs(po)
                    measured = len(segs) if segs else None
                    if segs:
                        lh = _int(segs[0], "vertsize") + _int(segs[0], "spacing") or lh
                    before = measured or eb
                    if to == tf:
                        cell_before += before * lh
                        cell_after += before * lh
                        continue
                    ea, _, _ = _estimate(pf, tf, styles_f, box_w)
                    after = ea if ea > max(before, eb) else before
                    cell_before += before * lh
                    cell_after += after * lh
                    if after > before:
                        changed.append({"before": before, "after": after, "measured": measured is not None,
                                        "lh": lh, "text": mask_value(tf) if mask else tf[:PREVIEW]})
                if not changed:
                    continue
                if in_cell:
                    # 원본 칸에 남는 높이가 있으면 행은 그대로다
                    room = max(box_h, cell_before)
                    grow = max(0.0, cell_after - room)
                else:
                    grow = sum((c["after"] - c["before"]) * c["lh"] for c in changed)
                total += grow
                for c in changed:
                    report["grown"].append({
                        "address": address, "kind": "cell" if in_cell else "body",
                        "before": c["before"], "after": c["after"],
                        "added_mm": round((c["after"] - c["before"]) * c["lh"] / HWPUNIT_PER_MM, 1),
                        "row_grows": (grow > 0) if in_cell else None,
                        "measured": c["measured"], "text": c["text"],
                    })
            for t_addr, tbl_f in tables_f.items():
                tbl_o = tables_o.get(t_addr)
                if tbl_o is None:
                    continue
                rows_o, rows_f = tbl_o.findall(Q("tr")), tbl_f.findall(Q("tr"))
                if len(rows_f) > len(rows_o):
                    added = 0
                    for tr in rows_f[len(rows_o):]:
                        tc = tr.find(Q("tc"))
                        added += _int(tc.find(Q("cellSz")) if tc is not None else None, "height")
                    total += added
                    report["rows_added"].append({"table": t_addr, "rows": len(rows_f) - len(rows_o),
                                                 "added_mm": round(added / HWPUNIT_PER_MM, 1)})
            last_body_h = body_h
            if si == len(secs_f) - 1 and body_h:
                used = _last_used(so)
                if used is not None:
                    slack = max(0, body_h - used)
        report["total_added_mm"] = round(total / HWPUNIT_PER_MM, 1)
        report["last_page_slack_mm"] = round(slack / HWPUNIT_PER_MM, 1) if slack is not None else None
        # 남은 빈 높이를 모르더라도 늘어난 높이가 본문 한 쪽 높이 이상이면 쪽은 반드시 는다
        report["page_spill"] = bool((slack is not None and total > slack) or (last_body_h and total >= last_body_h))
        report["ok"] = not report["page_spill"]
        if not report["skipped"]:
            del report["skipped"]
        return report


def main(argv):
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    args = [a for a in argv if a != "--mask-values"]
    mask = len(args) != len(argv)
    if "--origin" not in args or len(args) != 3:
        print(__doc__.strip())
        return 2
    i = args.index("--origin")
    origin = args[i + 1]
    filled = [a for j, a in enumerate(args) if j not in (i, i + 1)][0]
    try:
        report = compare(origin, filled, mask)
    except (OSError, KeyError, ET.ParseError, ValueError) as e:
        print(json.dumps({"file": filled, "ok": False, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
