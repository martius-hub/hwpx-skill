#!/usr/bin/env python3
r"""부처 보도자료·안건 문서의 자주 쓰는 모양을 블록 하나로 (표준 라이브러리만).

make_hwpx_blocks.py 명세의 blocks 에 {"part": 이름, ...} 를 쓰면, 만들기 전에 보통 문단·표 블록으로 펼친다.
펼친 결과를 보려면: python3 scripts/make_hwpx_blocks.py 명세.json --print-spec
사용법(부품마다 받는 키): python3 scripts/gov_parts.py

글에는 **굵게** 를 쓸 수 있다. 예시: examples/forms/press-release.json(보도자료 + 붙임),
press-agenda.json(붙임 안건: 표지·목차·본문), compare.json(현행·개정 대비표).
모양은 국토교통부 보도자료(2026. 12. 23.)의 짜임에서 얻었고 글·로고·그림은 옮기지 않았다.
"""
import difflib
import re

NAVY, BLUE, PALE, GRAY = "#003366", "#0000FF", "#DFE6F7", "#F2F2F2"
CREAM, RED = "#FFFFE5", "#FF0000"
MARK = re.compile(r"^\s*(\*{1,3}|[□■ㅇ○◦※☞◈\-–·ㆍ]|[①-⑳]|[➊-➓❶-❿])\s+")
LEVEL = {"□": 0, "■": 0, "ㅇ": 1, "○": 1, "◦": 1, "-": 2, "–": 2, "·": 3, "ㆍ": 3}


class PartError(ValueError):
    pass


def runs(text, **base):
    """'**굵게**' 와 '__밑줄__' 을 글자 조각 목록으로. 짝이 안 맞는 표시는 글자 그대로."""
    out, pos = [], 0
    for m in re.finditer(r"\*\*(.+?)\*\*|__(.+?)__", text, re.S):
        if m.start() > pos:
            out.append({**base, "text": text[pos:m.start()]})
        out.append({**base, "text": m.group(1) or m.group(2),
                    **({"bold": True} if m.group(1) else {"bold": True, "underline": True})})
        pos = m.end()
    if pos < len(text) or not out:
        out.append({**base, "text": text[pos:]})
    return out


def _side(color, mm=0.12, kind="SOLID"):
    return {"color": color, "mm": mm, "type": kind}


def _box(color, mm=0.12, kind="SOLID"):
    return {s: _side(color, mm, kind) for s in ("left", "right", "top", "bottom")}


def _need(p, key, kind=(str, list)):
    v = p.get(key)
    if not v or not isinstance(v, kind):
        raise PartError(f"\"{key}\" 가 필요합니다")
    return v


def _objects(p, key):
    items = _need(p, key, list)
    if not all(isinstance(x, dict) for x in items):
        raise PartError(f"\"{key}\" 는 객체 목록이어야 합니다")
    return items


def _lines(value):
    return [value] if isinstance(value, str) else [str(v) for v in value]


# ---------- 보도자료 ----------
def press_head(p):
    center = {"align": "center", "valign": "center"}
    row = [{**center, "text": p.get("agency", "○○부"), "bold": True, "size": 13, "font": 1,
            "border": {**_box("#000000"), "right": False}},
           {**center, "text": p.get("label", "보도자료"), "size": 18, "bold": True, "font": 1,
            "border": {**_box("#000000"), "left": False, "right": False}},
           {**center, "text": p.get("slogan", ""), "size": 11, "font": 1,
            "border": {**_box("#000000"), "left": False}}]
    when = [{"text": "보도시점: ", "bold": True}, {"text": p.get("release", "○○○○. ○. ○.(○) ○○:○○ 이후"),
                                               "bold": True, "color": BLUE, "underline": True},
            {"text": f" / 배포: {p.get('distribute', '○○○○. ○. ○.(○)')}", "bold": True}]
    return [{"table": {"widths": [30, 40, 30], "heights_mm": [14], "rows": [row]}},
            {"text": when, "align": "right", "size": 11, "font": 1, "space_before": 3, "space_after": 4,
             "keep_with_next": False}]


def press_title(p):
    titles = _lines(_need(p, "title"))
    border = _box("#000000")
    rows = [[{"text": "\n".join(titles), "align": "center", "bold": True, "size": p.get("size", 20), "font": 1,
              "border": {**border, "bottom": False} if p.get("subtitles") else border, "line_spacing": 150}]]
    if p.get("subtitles"):
        text = "\n".join("- " + re.sub(r"^\s*[-–]\s*", "", s) for s in _lines(p["subtitles"]))
        rows.append([{"text": runs(text), "size": 14, "hang": 1, "line_spacing": 150,
                      "border": {**border, "top": False}}])
    heights = [len(titles) * rows[0][0]["size"] * 0.53 + 6]        # 줄 높이(pt→mm, 150%)와 위아래 여유
    if len(rows) > 1:
        heights.append(len(_lines(p["subtitles"])) * 14 * 0.53 + 5)
    return [{"table": {"rows": rows, "heights_mm": heights, "space_after": 6}}]


def body(p):
    """줄머리 기호로 단계를 정한 개조식 본문. '1. ' 은 소제목, '* '·'※ ' 는 작은 글자 참고."""
    size, out, last = float(p.get("size", 14)), [], 0
    for item in _need(p, "items", list):
        if not isinstance(item, str):
            out.append(item)                      # 표 같은 보통 블록을 그대로 끼운다
            continue
        text = item.strip()
        m = MARK.match(text)
        # '**굵게** …' 로 시작하는 줄은 각주가 아니다
        mark = m.group(1) if m else ""
        if re.match(r"^(\d{1,2}|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ])\.\s", text) and not mark:
            out.append({"text": runs(text, bold=True), "size": size, "font": 1, "hang": False,
                        "space_before": 14, "keep_with_next": True})
            last = 0
        elif mark and (set(mark) == {"*"} or mark == "※"):
            out.append({"text": runs(text), "size": size - 2, "font": 1, "level": last + 1,
                        "hang": 0.5 * len(mark) + 0.5 if mark != "※" else 1.5, "space_before": 3, "line_spacing": 140,
                        "keep_with_next": False})
        else:
            level = LEVEL.get(mark, 1) if mark else 0
            if mark:
                last = level
            pieces = runs(text)
            lead = re.match(r"^(\S+\s+)(\([^()]{1,20}\))", text) if mark and p.get("lead_color") else None
            if lead and "**" not in lead.group(0):
                pieces = [{"text": lead.group(1)}, {"text": lead.group(2), "color": p["lead_color"], "font": 1},
                          *runs(text[lead.end():])]
            out.append({"text": pieces, "size": size, "level": level, "hang": 1.5 if mark else False,
                        "space_before": 9 if level == 0 else 6, "keep_with_next": False})
    return out


def contacts(p):
    """담당부서 표: 과가 여럿이고 과마다 책임자 한 명과 담당자 여러 명. 같은 칸은 합친다."""
    depts, rows, c = _objects(p, "departments"), [], {"align": "center"}
    total = 0
    for d in depts:
        if not isinstance(d.get("head"), dict) or not isinstance(d.get("staff"), list) \
                or not all(isinstance(s, dict) for s in d["staff"]):
            raise PartError('departments 마다 "name", "head": {"title","name","phone"}, "staff": [{…}] 가 필요합니다')
        total += 1 + len(d["staff"])

    def person(x):
        phone = str(x.get("phone") or "○○○○").strip("()")
        return [{**c, "text": x.get("title", "")}, {**c, "text": x.get("name") or "○○○"}, {**c, "text": f"({phone})"}]
    for d in depts:
        first = [{**c, "text": d.get("name", "○○과"), "rowspan": 1 + len(d["staff"])}, {**c, "text": "책임자"},
                 *person(d["head"])]
        if not rows:
            first.insert(0, {**c, "text": p.get("label", "담당 부서"), "rowspan": total, "bold": True, "fill": GRAY})
        rows.append(first)
        for i, s in enumerate(d["staff"]):
            rows.append(([{**c, "text": "담당자", "rowspan": len(d["staff"])}] if i == 0 else []) + person(s))
    return [{"table": {"widths": [14, 27, 12, 16, 12, 22], "size": 11, "rows": rows, "space_before": 14}}]


# ---------- 붙임·안건 ----------
def title_band(p):
    """'붙임 1 | 제목', '참고 | 제목' 띠."""
    color = p.get("color", NAVY)
    return [{"table": {"widths": [16, 2, 82], "heights_mm": [10], "space_after": 6, "rows": [[
        {"text": p.get("label", "붙임"), "align": "center", "bold": True, "size": 14, "font": 1, "color": "#FFFFFF",
         "fill": color, "border": _box(color)},
        {"text": "", "border": False},
        {"text": _need(p, "text", str), "bold": True, "size": 15, "font": 1, "border": _box("#000000")}]]}}]


def cover(p):
    band = p.get("color", "#0070C0")
    rows = [[{"text": "\n".join(_lines(_need(p, "title"))), "align": "center", "bold": True, "size": p.get("size", 26),
              "font": 1, "line_spacing": 150,
              "border": {"left": False, "right": False, "top": _side(band, 3), "bottom": _side(band, 3)}}]]
    out = []
    if p.get("label"):
        out.append({"table": {"width_mm": 32, "rows": [[{"text": p["label"], "align": "center", "bold": True,
                                                       "size": 14, "font": 1}]]}})
    return out + [{"blank": 5}, {"table": {"rows": rows, "heights_mm": [42]}}, {"blank": 4},
                  {"text": p.get("date", "○○○○. ○. ○."), "align": "center", "size": 18, "bold": True, "font": 1,
                   "hang": False},
                  {"blank": 7},
                  {"text": p.get("org", "관계부처 합동"), "align": "center", "size": 22, "bold": True, "font": 1}]


def toc(p):
    """items: ["제목", 쪽] 목록. 쪽을 모르면 null 로 두면 ○○ 로 남는다(렌더 결과를 보고 채운다)."""
    rows = []
    line = {"left": False, "right": False, "top": False, "bottom": _side("#808080", 0.12, "DOT")}
    for it in _need(p, "items", list):
        title, page = (it, None) if isinstance(it, str) else (list(it) + [None])[:2]
        rows.append([{"text": title, "bold": True, "size": 15, "font": 1, "border": line},
                     {"text": "○○" if page is None else str(page), "align": "right", "size": 15, "font": 1,
                      "border": line}])
    return [{"text": p.get("title", "목   차"), "align": "center", "size": 20, "bold": True, "font": 1,
             "space_after": 16},
            {"table": {"widths": [88, 12], "heights_mm": [18] * len(rows), "rows": rows}}]


def chapter(p):
    return [{"table": {"rows": [[{"text": _need(p, "text", str), "bold": True, "size": 16, "font": 1, "fill": "#EAF1FB",
                                  "border": {"left": False, "right": False, "top": _side("#5B7FDB", 0.6),
                                             "bottom": _side("#5B7FDB", 0.6)}}]],
                       "heights_mm": [10], "space_after": 5}}]


def section_head(p):
    return [{"table": {"widths": [7, 93], "heights_mm": [10], "space_before": 8, "space_after": 3, "rows": [[
        {"text": str(p.get("no", "1")), "align": "center", "bold": True, "size": 15, "font": 1, "color": "#FFFFFF",
         "fill": NAVY, "border": _box(NAVY)},
        {"text": " " + _need(p, "text", str), "bold": True, "size": 15, "font": 1,
         "border": {"left": False, "right": False, "top": False, "bottom": _side(NAVY, 0.4)}}]]}}]


def callout(p):
    kind = p.get("kind", "summary")
    if kind not in ("summary", "conclusion"):
        raise PartError('"kind" 는 "summary"(◈ 요지) 또는 "conclusion"(☞ 결론) 입니다')
    mark = {"summary": "◈", "conclusion": "☞"}[kind]
    text = "\n".join(f"{mark} {t}" for t in _lines(_need(p, "text")))
    return [{"table": {"space_before": 4, "space_after": 4, "rows": [[
        {"text": runs(text), "size": p.get("size", 14), "font": 1, "fill": CREAM, "hang": 1.5, "line_spacing": 145,
         "border": _box("#A6A6A6", 0.12, "DASH")}]]}}]


def link(p):
    """'왼쪽 + 오른쪽' 결합 표. 예: 지역 연계 기반 + 이전 기관."""
    color = p.get("color", NAVY)
    left, right = (("\n".join("· " + t for t in _lines(_need(p, k)))) for k in ("left", "right"))
    base = {"size": 12, "font": 1, "hang": 1}
    rows = [[{**base, "text": left, "border": _box("#A6A6A6")},
             {"text": "+", "align": "center", "bold": True, "size": 18, "font": 1, "border": False},
             {**base, "text": runs(right, bold=True), "color": color, "fill": PALE, "border": _box(color)}]]
    if p.get("left_title") or p.get("right_title"):
        rows.insert(0, [{"text": p.get("left_title", ""), "align": "center", "bold": True, "size": 12, "font": 1,
                         "fill": GRAY, "border": _box("#A6A6A6")}, {"text": "", "border": False},
                        {"text": p.get("right_title", ""), "align": "center", "bold": True, "size": 12, "font": 1,
                         "color": "#FFFFFF", "fill": color, "border": _box(color)}])
    return [{"table": {"widths": [37, 6, 57], "rows": rows, "space_before": 4, "space_after": 4}}]


def steps(p):
    """절차 흐름: 상자마다 단계 이름, 아래 칸에 맡은 기관. 마지막 상자는 강조색."""
    items = _need(p, "items", list)
    if not 2 <= len(items) <= 6:
        raise PartError("items 는 2~6개입니다(더 길면 두 줄로 나누거나 표로)")
    items = [{"text": it} if isinstance(it, str) else it for it in items]
    if not all(isinstance(it, dict) and it.get("text") for it in items):
        raise PartError('items 는 문자열이나 {"text": 단계, "by": 기관} 목록입니다')
    top, low, widths = [], [], []
    has_by = any(it.get("by") for it in items)
    for i, it in enumerate(items):
        end = i == len(items) - 1
        span = {} if it.get("by") or not has_by else {"rowspan": 2}
        if i:
            top.append({"text": "▶", "align": "center", "size": 9, "border": False,
                        **({"rowspan": 2} if has_by else {})})
            widths.append(4)
        widths.append(16)
        top.append({"text": it["text"], "align": "center", "bold": True, "size": 11, "font": 1, **span,
                    "fill": "#F8DCDC" if end else "#FFFFFF", "border": _box(NAVY)})
        if it.get("by"):
            low.append({"text": it["by"], "align": "center", "size": 11, "font": 1, "fill": PALE, "border": _box(NAVY)})
    return [{"table": {"widths": widths, "rows": [top, low] if has_by else [top], "space_before": 6, "space_after": 4}}]


def compare(p):
    """현행·개정 대비표. 바뀐 글은 굵게·밑줄, (삭제)는 빨강, (좌동)은 보통 글자.
    개정 칸에 '__바뀐 말__' 표시가 있으면 그 말만, 없으면 칸 전체에 밑줄을 긋는다."""
    heads = p.get("heads", ["현   행", "개   정"])
    if not isinstance(heads, list) or len(heads) != 2:
        raise PartError('"heads" 는 [왼쪽, 오른쪽] 두 개입니다')
    out = [[{"text": h, "bold": True, "align": "center", "fill": GRAY} for h in heads]]
    for r in _objects(p, "rows"):
        if "both" in r:                       # 조문 첫머리처럼 바뀌지 않아 두 칸에 걸친 글
            out.append([{"text": runs(r["both"]), "colspan": 2}])
            continue
        after = str(r.get("after", ""))
        squeezed = re.sub(r"[\s()（）<>]", "", after)
        if re.fullmatch(r"삭제|대상제외|(?:제?\d+호)?(?:로|와)?통합", squeezed):
            cell = {"text": after, "align": "center", "bold": True, "color": RED}
        elif squeezed in ("좌동", "현행과같음"):
            cell = {"text": after, "align": "center"}
        elif "__" in after:
            cell = {"text": runs(after)}
        else:
            cell = {"text": [{"text": after, "bold": True, "underline": True}]}
        before = str(r.get("before", ""))
        out.append([{"text": runs(before), **({"align": "center"} if re.sub(r"[\s()<>]", "", before) == "신설" else {})},
                    cell])
    return [{"table": {"widths": [50, 50], "size": p.get("size", 12), "header_row": True, "rows": out,
                       "space_before": 2, "space_after": 6}}]


PARTS = {
    "press_head": (press_head, {"agency", "label", "slogan", "release", "distribute"}),
    "press_title": (press_title, {"title", "subtitles", "size"}),
    "body": (body, {"items", "size", "lead_color"}),
    "contacts": (contacts, {"departments", "label"}),
    "title_band": (title_band, {"label", "text", "color"}),
    "cover": (cover, {"label", "title", "date", "org", "size", "color"}),
    "toc": (toc, {"title", "items"}),
    "chapter": (chapter, {"text"}),
    "section_head": (section_head, {"no", "text"}),
    "callout": (callout, {"kind", "text", "size"}),
    "link": (link, {"left_title", "right_title", "left", "right", "color"}),
    "steps": (steps, {"items"}),
    "compare": (compare, {"heads", "rows", "size"}),
}


def expand(spec):
    """blocks 안의 part 를 보통 블록으로 펼친 (새 명세, 문제 목록). part 가 없으면 받은 명세 그대로."""
    blocks = spec.get("blocks") if isinstance(spec, dict) else None
    if not isinstance(blocks, list) or not any(isinstance(b, dict) and "part" in b for b in blocks):
        return spec, []
    out, problems = [], []
    for i, b in enumerate(blocks):
        if not isinstance(b, dict) or "part" not in b:
            out.append(b)
            continue
        name, where = b["part"], f"blocks[{i}]"
        if name not in PARTS:
            near = difflib.get_close_matches(str(name), PARTS, n=1)
            problems.append(f"{where}: 모르는 부품 \"{name}\"" + (f" (혹시 \"{near[0]}\"?)" if near else "")
                            + f". 쓸 수 있는 것: {', '.join(PARTS)}")
            continue
        make, keys = PARTS[name]
        unknown = [k for k in b if k != "part" and k not in keys and not str(k).startswith(("_", "$"))]
        for k in unknown:
            near = difflib.get_close_matches(str(k), sorted(keys), n=1)
            problems.append(f"{where}({name}): 모르는 키 \"{k}\"" + (f" (혹시 \"{near[0]}\"?)" if near else ""))
        if unknown:
            continue
        try:
            out += make(b)
        except (PartError, TypeError, AttributeError) as e:
            problems.append(f"{where}({name}): {e}")
    return {**spec, "blocks": out}, problems


def main():
    print(__doc__.strip() + "\n")
    for name, (make, keys) in PARTS.items():
        print(f"{name:13} {', '.join(sorted(keys))}" + (f"\n{'':14}{make.__doc__.strip().splitlines()[0]}" if make.__doc__ else ""))


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    main()
