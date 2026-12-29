#!/usr/bin/env python3
"""PDF 원본과 그것을 옮긴 .hwpx 의 글자를 견준다(PyMuPDF 선택 의존성).

사용: python3 pdf_compare.py 결과.hwpx 원본.pdf [--rendered 렌더폴더]
      보통은 python3 qa_hwpx.py 결과.hwpx --source-pdf 원본.pdf [--render 폴더] 로 부른다.

출력(JSON): {"ok", "pages": {"source", "result"}, "missing_chars", "missing_total", "missing": [{"page", "chars", "text"}],
             "extra_chars", "extra_total", "extra": [{"address"?, "chars", "text"}], "excluded": {...}, ...}
  missing  원본에 있고 결과에 없는 글자. extra 는 결과에만 있는 글자. 앞의 40곳만 싣고 전체는 *_total(곳)·*_chars(글자)
  excluded 누락으로 세지 않은 것: page_numbers(쪽 번호), leaders(목차 점선), repeated(되풀이되는 머리글·바닥글·표
           머리 행의 둘째부터. 어떤 글인지는 repeated_text), covered(그림에 가려진 글. in_result 가 true 면 결과에는 들어가 있다)
  by_page  --rendered 를 주고 쪽 나눔이 원본과 같을 때만 쪽별 차이. 아니면 "skipped" 와 이유
  unreadable  원본 글꼴에 글자 정보가 없어 읽지 못한 글자 수. pages_without_text 는 글자층이 없는 쪽

견주는 법: 공백을 빼고 글자마다 개수를 센다. 문서 전체로 견주므로 줄바꿈·쪽 나눔·칸 차례가 달라도 된다.
그래서 **글자 차례만 바뀐 것(12 → 21)은 잡지 못한다.** 물결(~ ∼ ～)과 가운뎃점(· ㆍ ・)은 같은 글자로 본다.
한글이 저절로 매기는 문단 번호·글머리표는 파일에 글자로 없어 원본에만 있는 것으로 나올 수 있다.
exit 0 같음, 1 다름, 3 견주지 못함("ok": null 과 "error").
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pdf_covered
from pua import map_pua

LIMIT = 40
EDGE = 0.15                  # 쪽 위아래 이만큼 안에서만 머리글·바닥글·쪽 번호를 찾는다
SAME = str.maketrans({**dict.fromkeys("∼～〜˜", "~"), **dict.fromkeys("ㆍᆞ・‧∙•", "·"), **dict.fromkeys("‐‑−", "-"),
                      "\u00ad": None, "\u200b": None, "\u200c": None, "\u200d": None, "\u2060": None, "\ufeff": None,
                      "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})
LEADER = re.compile(r"[.·․…‥]{4,}|[…‥]{2,}")
NUMBER_LINE = re.compile(r"[-–—<(\[]*#(?:/#)?[-–—>)\]]*(?:쪽|페이지)?")
WRAP = "-–—/()<>[]"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HEAD_LINES = 6               # 다음 쪽에 되풀이된 표 머리 행을 찾을 때 살피는 앞 줄 수


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", map_pua(text)).translate(SAME))


def unreadable(char):
    return char == "\ufffd" or unicodedata.category(char) in ("Co", "Cc")


class Text:
    """견줄 글 한 덩이: PDF 의 한 줄이나 HWPX 의 한 문단."""

    def __init__(self, raw, page=None, y=0.0):
        self.raw, self.page, self.y, self.key = re.sub(r"\s+", " ", map_pua(raw)).strip(), page, y, norm(raw)


def drop_leaders(items, excluded):
    for t in items:
        cut = LEADER.sub("", t.key)
        excluded["leaders"] += len(t.key) - len(cut)
        t.key = cut


def edge_spots(pages, heights):
    """쪽 위아래 끝의 줄을 (숫자를 # 로 바꾼 글, 같은 높이의 줄들)로 묶는다."""
    groups = defaultdict(list)
    for lines, height in zip(pages, heights):
        for t in lines:
            if t.key and (t.y < height * EDGE or t.y > height * (1 - EDGE)):
                groups[re.sub(r"\d+", "#", t.key)].append(t)
    for shape, found in groups.items():
        spots = []
        for t in sorted(found, key=lambda t: t.y):
            if spots and t.y - spots[-1][-1].y <= 3:
                spots[-1].append(t)
            else:
                spots.append([t])
        yield from ((shape, spot) for spot in spots)


def drop_page_numbers(pages, heights, excluded, result_text):
    """쪽마다 하나씩 느는 숫자만 쪽 번호로 본다. 한 번뿐이면 "- 3 -" 꼴이거나, 맨 끝에 홀로 있고 그 쪽 차례와 같을 때만.
    숫자째 결과에 있는 줄("붙임 1", "붙임 2")은 본문이다."""
    for shape, same in list(edge_spots(pages, heights)):
        by_step = defaultdict(list)
        for t in same:
            m = re.search(r"\d+", t.key)
            if m and (NUMBER_LINE.fullmatch(shape) or t.key not in result_text):
                by_step[int(m.group()) - t.page].append((t, m))
        numbered = [x for step in by_step.values() if len({t.page for t, _ in step}) > 1 for x in step]
        if not numbered and re.fullmatch(r"[-–—]+#[-–—]+", shape):
            numbered = [x for step in by_step.values() for x in step]
        elif not numbered and shape == "#":
            numbered = [(t, m) for t, m in by_step[0]
                        if not heights[t.page - 1] * .08 < t.y < heights[t.page - 1] * .92]
        for t, m in numbered:
            if NUMBER_LINE.fullmatch(shape):
                excluded["page_numbers"] += len(t.key)
                t.key = ""
            else:
                excluded["page_numbers"] += len(m.group())
                t.key = t.key[:m.start()] + t.key[m.end():]


def drop_repeated(pages, heights, dropped):
    """여러 쪽 같은 자리에 되풀이되는 머리글·바닥글은 한 번만 남긴다. dropped(Counter)에 뺀 글을 센다."""
    enough = 3 if len(pages) > 3 else 2
    for _shape, same in list(edge_spots(pages, heights)):
        repeats, kept = Counter(t.key for t in same), set()
        for t in sorted(same, key=lambda t: t.page):
            if t.key and repeats[t.key] >= enough:
                if t.key in kept:
                    dropped[t.key] += 1
                    t.key = ""
                else:
                    kept.add(t.key)


def forgive_repeated(source, items, dropped):
    """원본에서 되풀이로 보고 뺀 글이 결과에 실제로 여러 번 있으면(쪽마다 있는 '구분' 등) 결과에서도 그만큼 뺀다."""
    keep, left = Counter(t.key for t in source), Counter(dropped)
    for t in items:
        if keep[t.key] > 0:
            keep[t.key] -= 1
        elif left[t.key] > 0:
            left[t.key] -= 1
            t.key = ""


def drop_table_heads(pages, heads, dropped):
    """쪽이 넘어가며 되풀이된 표 머리 행. heads: 결과의 '제목 줄 반복' 표마다 머리 행 글."""
    seen = set()
    for lines in pages:
        shown = [t for t in lines if t.key]
        for head in heads:
            if head not in seen:
                continue
            for start in range(min(HEAD_LINES, len(shown))):
                end, joined = start, ""
                while end < len(shown) and len(joined) < len(head):
                    joined += shown[end].key
                    end += 1
                if joined == head:
                    for t in shown[start:end]:
                        dropped[t.key] += 1
                        t.key = ""
                    break
        page = "".join(t.key for t in shown)
        seen |= {head for head in heads if head in page}


def pdf_texts(scanned):
    pages, unread = [], 0
    for number, lines in enumerate(scanned["_pages"], 1):
        page = []
        for line in lines:
            t = Text("".join(c for c, hidden in line if not hidden), number, line.y)
            unread += sum(map(unreadable, t.key))
            t.key = "".join(c for c in t.key if not unreadable(c))
            if t.key:
                page.append(t)
        pages.append(page)
    return pages, unread


def hwpx_texts(path):
    """(문단 글 목록, 제목 줄 반복 표의 머리 행 글). 머리말·꼬리말·각주는 넣고 메모·숨은 설명은 뺀다.
    같은 머리말·꼬리말이 구역마다 있으면 한 번만 넣는다."""
    import xml.etree.ElementTree as ET
    import zip_gate
    from hwpx_common import kept_texts, section_names
    out, heads, frames = [], [], set()

    def own(p):
        return "".join(kept_texts(t for run in p.findall(HP + "run") for t in run.findall(HP + "t")))

    def walk(el, where):
        for child in el:
            if child.tag in (HP + "hiddenComment", HP + "fieldBegin"):
                continue
            inner = where
            if child.tag in (HP + "header", HP + "footer"):
                inner = []
            elif child.tag == HP + "tbl" and child.get("repeatHeader") == "1":
                rows = child.findall(HP + "tr")
                if rows and all(tc.get("header") == "1" for tc in rows[0].findall(HP + "tc")):
                    head = "".join(norm(own(p)) for p in rows[0].iter(HP + "p"))
                    if head:
                        heads.append(head)
            elif child.tag == HP + "p":
                t = Text(own(child))
                if any(n.get("numType") == "PAGE" for run in child.findall(HP + "run")
                       for c in run.findall(HP + "ctrl") for n in c.findall(HP + "autoNum")):
                    t.key = t.key.strip(WRAP)            # "- (쪽 번호) -" 의 줄표
                t.key = "".join(c for c in t.key if not unreadable(c))
                if t.key:
                    where.append(t)
            walk(child, inner)
            if inner is not where:
                name = "\n".join(t.key for t in inner)
                if name not in frames:
                    frames.add(name)
                    where.extend(inner)
    with zip_gate.open_zip(path) as z:
        for name in section_names(z.namelist()):
            walk(ET.fromstring(z.read(name)), out)
    return out, heads


def places(items, short, other):
    """모자란 글자(short: Counter)가 items 의 어디에 있는지 [(덩이, 글자)]. other 는 상대 글을 이은 것.

    상대에 그대로 있는 덩이는 건너뛴다. 먼저 앞뒤가 맞고 가운데만 빈 자리의 글자를, 그래도 남으면
    상대에 없는 덩이의 아무 자리, 마지막으로 모든 덩이에서 찾는다."""
    left, found = Counter(short), {}
    absent = [t for t in items if t.key and t.key not in other]

    def take(t, chars):
        for c in chars:
            if left[c] > 0:
                left[c] -= 1
                found.setdefault(id(t), (t, []))[1].append(c)
    for t in absent:
        a = b = 0
        while t.key[:a + 1] in other:
            a += 1
        while b < len(t.key) - a and t.key[len(t.key) - b - 1:] in other:
            b += 1
        take(t, t.key[a:len(t.key) - b])
    for group in (absent, items):
        for t in group:
            if not +left:
                break
            take(t, t.key)
    order = {id(t): n for n, t in enumerate(items)}
    return [(t, "".join(chars)) for key, (t, chars) in sorted(found.items(), key=lambda kv: order[kv[0]])]


def addresses(path):
    """[(블록 주소, 공백 없는 글)]. 읽지 못하면 빈 목록."""
    try:
        import doc_lines
        out = []
        for line, info in zip(*doc_lines.lines_with_addresses(path)):
            if info and "address" in info:
                out.append((info["address"], norm(line)))
            elif info:
                out += [(a, norm(t)) for a, t in zip(info["cells"], info["texts"]) if a]
        return out
    except Exception:
        return []


def rendered_pages(folder):
    """렌더 결과의 쪽마다 줄. (쪽 목록, 높이 목록) 또는 None."""
    svgs = sorted(Path(folder).glob("page-*.svg"))
    if svgs:
        import page_review
        pages, heights = [], []
        for number, svg in enumerate(svgs, 1):
            text = svg.read_text(encoding="utf-8")
            box = re.search(r'viewBox="[\d.\-]+[ ,]+[\d.\-]+[ ,]+[\d.]+[ ,]+([\d.]+)"', text[:2000]) \
                or re.search(r'<svg[^>]*\bheight="([\d.]+)', text[:2000])
            pages.append([Text(line["text"], number, line["y"]) for line in page_review.lines(text)])
            heights.append(float(box.group(1)) if box else 1e9)
        return pages, heights
    pdf = Path(folder) / "document.pdf"                   # 한컴 엔진
    if pdf.is_file():
        scanned = pdf_covered.scan(pdf, judge=False)
        if scanned["_pages"]:
            return pdf_texts(scanned)[0], scanned["_heights"]
    return None


def by_page(source, result):
    """쪽마다 글자를 견준다. 쪽 나눔이 다르면(내용이 앞뒤 쪽으로 옮겨 갔으면) 하지 않는다."""
    if len(source) != len(result):
        return {"status": "skipped", "reason": "쪽 수가 다름"}
    rows = []
    for number, (a, b) in enumerate(zip(source, result), 1):
        a, b = (Counter("".join(t.key for t in lines)) for lines in (a, b))
        missing, extra = a - b, b - a
        off, size = sum(missing.values()) + sum(extra.values()), sum(a.values()) + sum(b.values())
        if off > max(4, size * .1):
            return {"status": "skipped", "reason": f"쪽 나눔이 원본과 다름({number}쪽부터)"}
        if off:
            rows.append({"page": number, "missing": "".join(missing.elements())[:60], "extra": "".join(extra.elements())[:60]})
    return {"status": "compared", "pages": rows}


def compare(hwpx: Path, pdf: Path, rendered: Path | None = None) -> dict:
    report = {"ok": None, "source": str(pdf)}
    scanned = pdf_covered.scan(pdf)
    if scanned.get("unchecked"):
        reason = scanned["unchecked"]
        scanned = pdf_covered.scan(pdf, judge=False)     # 가려진 글만 판정하지 못한 것이면 글자는 견준다
        if scanned.get("unchecked"):
            return {**report, "error": f"PDF 원본과 견주지 못했습니다: {scanned['unchecked']}"}
        report["covered_unchecked"] = reason
    excluded = {"page_numbers": 0, "leaders": 0, "repeated": 0, "covered": []}
    pages, unread = pdf_texts(scanned)
    if not any(pages):
        return {**report, "error": "PDF 원본과 견주지 못했습니다: 읽을 수 있는 글자층이 없습니다(스캔 PDF 일 수 있음)"}
    blank = [n for n, lines in enumerate(pages, 1) if not lines and n in scanned["_images"]]
    items, heads = hwpx_texts(hwpx)
    drop_leaders([t for lines in pages for t in lines], excluded)
    drop_leaders(items, Counter())
    all_text = "".join(t.key for t in items)
    drop_page_numbers(pages, scanned["_heights"], excluded, all_text)
    whole = [[t.key for t in lines] for lines in pages]   # 쪽별 비교는 되풀이된 글도 그대로 둔다
    dropped = Counter()
    drop_repeated(pages, scanned["_heights"], dropped)
    drop_table_heads(pages, heads, dropped)
    excluded["repeated"] = sum(len(key) * n for key, n in dropped.items())
    if dropped:
        excluded["repeated_text"] = [key[:60] for key, _n in dropped.most_common(10)]
    source = [t for lines in pages for t in lines]
    forgive_repeated(source, items, dropped)
    source_text, result_text = "".join(t.key for t in source), "".join(t.key for t in items)
    missing, extra = Counter(source_text) - Counter(result_text), Counter(result_text) - Counter(source_text)
    for entry in scanned["covered_text"]:
        excluded["covered"] += [{"page": entry["page"], "text": x[:60], "in_result": norm(x) in result_text}
                                for x in entry["lines"]]
    if len(excluded["covered"]) > LIMIT:
        excluded["covered_total"] = len(excluded["covered"])
        del excluded["covered"][LIMIT:]
    lost, added = places(source, missing, result_text), places(items, extra, source_text)
    where = addresses(hwpx) if added else []

    def spot(t):
        found = next((a for a, key in where if key == t.key), None) or next((a for a, key in where if t.key in key), None)
        return {"address": found} if found else {}
    report.update(
        ok=not missing and not extra, pages={"source": len(pages), "result": None},
        missing_chars=sum(missing.values()), missing_total=len(lost),
        missing=[{"page": t.page, "chars": c[:60], "text": t.raw[:60]} for t, c in lost[:LIMIT]],
        extra_chars=sum(extra.values()), extra_total=len(added),
        extra=[{**spot(t), "chars": c[:60], "text": t.raw[:60]} for t, c in added[:LIMIT]],
        excluded=excluded)
    if unread:
        report["unreadable"] = unread
    if blank:
        report["pages_without_text"] = blank
    if rendered:
        drawn = rendered_pages(rendered)
        if drawn:
            shown, heights = drawn
            report["pages"]["result"] = len(shown)
            drop_leaders([t for lines in shown for t in lines], Counter())
            drop_page_numbers(shown, heights, Counter(), all_text)
            for lines, keys in zip(pages, whole):
                for t, key in zip(lines, keys):
                    t.key = key
            report["by_page"] = by_page(pages, shown)
            if len(shown) != len(pages):
                report["ok"] = False
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PDF 원본과 결과 .hwpx 의 글자 대조",
                                 usage="pdf_compare.py 결과.hwpx 원본.pdf [--rendered 렌더폴더]")
    ap.add_argument("hwpx")
    ap.add_argument("pdf")
    ap.add_argument("--rendered", help="render_hwpx.py 결과 폴더(쪽 수·쪽별 비교)")
    a = ap.parse_args(argv)
    for name in (a.hwpx, a.pdf):
        if not Path(name).is_file():
            print(json.dumps({"ok": None, "error": f"파일을 찾을 수 없습니다: {name}"}, ensure_ascii=False))
            return 3
    try:
        report = compare(Path(a.hwpx), Path(a.pdf), Path(a.rendered) if a.rendered else None)
    except Exception as e:      # 깨진 .hwpx 등: 견주지 못한 것을 통과로 보이지 않게
        report = {"ok": None, "source": a.pdf, "error": f"PDF 원본과 견주지 못했습니다: {type(e).__name__}: {e}"}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 3 if report["ok"] is None else 0 if report["ok"] else 1


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
