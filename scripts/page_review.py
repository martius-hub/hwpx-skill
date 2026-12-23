"""Read page facts from rhwp page SVGs: fill, bottom gap, tail lines.

Measurement only. A renderer is not Hancom: line height and glyph width differ
by a few millimetres, so findings here are advisory and leave a safety margin.

Known limit of rhwp 0.7.12 (bundled before 0.9.2): a generated paragraph of
five lines or more is followed by a page break, and it does not apply the Korean
line-break unit. With 0.7.12 a "page_underfull" finding right after a long
paragraph is therefore a renderer effect until Hancom confirms it. The bundled
0.9.2 keeps the following paragraphs on the same page.

A table treated as a character never splits, so rhwp draws its rows past the
body bottom; "table_overflow" reports the page and how far the lowest cell clip
box runs below the body (table_flow_hwpx.py makes such a table split).

The SVG text reader, the content-bottom rule and the tail-line rule are adapted
from yoorrard/hangeul-gosu (MIT): tools/svgtext.py, tools/pagetext.py and
tools/tails.py. See THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import html
import re
import zip_gate
from pathlib import Path

PX_PER_MM = 96 / 25.4
HWPUNIT_PER_MM = 7200 / 25.4
TEXT = re.compile(
    r'<text (?:x="([0-9.\-]+)" y="([0-9.\-]+)"'
    r'|transform="translate\(([0-9.\-]+),\s*([0-9.\-]+)\)[^"]*")'
    r'[^>]*?font-size="([0-9.]+)"[^>]*>([^<]*)</text>'
)
# Bottom slack kept because Hancom pages can run a few millimetres longer.
OVERFULL_SLACK_MM = 3.0
# A page that is not the last one and leaves this much empty is worth a look.
UNDERFULL_RATIO = 0.75
TAIL_MAX_CHARS = 3
# A page that ends this far above the body bottom before a table that starts the
# next page lost the room because the table moved whole (gongmun profile idea
# from BlackBuddle/hwpx-docs pagefit, written from scratch here).
PUSHED_TABLE_GAP_MM = 35.0
# A table cell whose clip box ends this far below the body bottom has rows that
# are cut off (a table treated as a character does not split at the page edge).
OVERFLOW_MIN_MM = 1.0
CELL_CLIP = re.compile(
    r'<clipPath id="cell-clip-[^"]*">\s*<rect[^>]* y="([0-9.\-]+)"[^>]* height="([0-9.]+)"'
)
# rhwp draws the text of a shape (box, circle, group) inside a group clipped to
# its text box, after all body text of the page.
GROUP = re.compile(r"<g\b[^>]*>|</g>")
HEADING = re.compile(
    r"^\s*(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\.|\d{1,2}\.(?!\d)|[가-하]\.|\(\d{1,2}\)|\([가-하]\)|[□■◆◇▶>]{1,2})\s*\S"
)


def body_area(hwpx: Path, section_index: int = 0) -> dict:
    """Body box of one section (the first by default) in millimetres (top, bottom, left, right)."""
    with zip_gate.open_zip(hwpx) as archive:
        section = archive.read(f"Contents/section{section_index}.xml").decode("utf-8")
    page = re.search(r'<hp:pagePr[^>]*width="(\d+)"[^>]*height="(\d+)"', section)
    margin = re.search(r"<hp:margin[^>]*/>", section)
    if not page or not margin:
        raise ValueError(f"section{section_index}.xml has no page definition")

    def value(name: str) -> int:
        found = re.search(name + r'="(\d+)"', margin.group(0))
        return int(found.group(1)) if found else 0

    width, height = int(page.group(1)), int(page.group(2))
    return {
        "top": (value("top") + value("header")) / HWPUNIT_PER_MM,
        "bottom": (height - value("bottom") - value("footer")) / HWPUNIT_PER_MM,
        "left": value("left") / HWPUNIT_PER_MM,
        "right": (width - value("right")) / HWPUNIT_PER_MM,
    }


def page_areas(hwpx: Path, sections: list | None, count: int) -> list[dict]:
    """Body box of every page: that of the section the page belongs to.

    Sections may carry their own margins (a press release followed by its agenda
    paper), so the first section's box must not be used for the whole document.
    A page whose section is unknown or has no page definition uses the first one.
    """
    first = body_area(hwpx)
    known: dict = {0: first}
    areas = []
    for index in range(count):
        section = sections[index] if sections and index < len(sections) else 0
        if section not in known:
            try:
                known[section] = body_area(hwpx, section)
            except (KeyError, ValueError):
                known[section] = first
        areas.append(known[section])
    return areas


def glyphs(svg: str) -> list[tuple[float, float, float, str]]:
    """(x, y, font size, character) for every drawn glyph, in drawing order."""
    return [glyph[:4] for glyph in _marked_glyphs(svg)]


def _marked_glyphs(svg: str) -> list[tuple[float, float, float, str, bool]]:
    """glyphs() plus True for a glyph that belongs to the text box of a shape."""
    body = svg[max(svg.find("</defs>"), 0):]
    tokens = [(match.start(), match) for match in GROUP.finditer(body)]
    tokens += [(match.start(), match) for match in TEXT.finditer(body)]
    found = []
    groups: list[bool] = []
    for _position, match in sorted(tokens, key=lambda token: token[0]):
        if match.re is GROUP:
            tag = match.group(0)
            if tag == "</g>":
                if groups:
                    groups.pop()
            elif not tag.endswith("/>"):
                groups.append("url(#textbox-clip" in tag)
            continue
        x = match.group(1) if match.group(1) is not None else match.group(3)
        y = match.group(2) if match.group(2) is not None else match.group(4)
        found.append(
            (float(x), float(y), float(match.group(5)), html.unescape(match.group(6)), any(groups))
        )
    return found


def lines(svg: str) -> list[dict]:
    """Group glyphs into visual lines: same baseline, x continues rightward.

    "shape" is True for a line inside the text box of a shape.
    """
    grouped: list[dict] = []
    for x, y, size, character, shape in _marked_glyphs(svg):
        last = grouped[-1] if grouped else None
        if (
            last
            and last["shape"] == shape
            and abs(last["y"] - y) < 0.6
            and x >= last["x1"] - 1
            and x - last["x1"] < 4.5 * size
        ):
            last["text"] += character
            last["x1"] = x
            last["size"] = max(last["size"], size)
        else:
            grouped.append({"x0": x, "x1": x, "y": y, "size": size, "text": character, "shape": shape})
    return grouped


def content_bottom(svg: str, top_px: float, bottom_px: float) -> float:
    """Lowest drawn thing inside the body box, in px from the page top.

    Table rules and fills count too: a cell with space under its text ends at
    its border, not at its last glyph.
    """
    body = svg[max(svg.find("</defs>"), 0):]
    lowest = 0.0
    for _x, y, _size, _character in glyphs(svg):
        if top_px - 1 <= y < bottom_px:
            lowest = max(lowest, y + 2)
    ends = []
    for match in re.finditer(
        r'<(?:rect|image)[^>]* y="([0-9.]+)"[^>]* height="([0-9.]+)"', body
    ):
        if top_px <= float(match.group(1)):
            ends.append(float(match.group(1)) + float(match.group(2)))
    for match in re.finditer(
        r'<line[^>]* x1="[0-9.]+" y1="([0-9.]+)" x2="[0-9.]+" y2="([0-9.]+)"', body
    ):
        y1, y2 = float(match.group(1)), float(match.group(2))
        if top_px <= min(y1, y2):
            ends.append(max(y1, y2))
    for end in ends:
        if end <= bottom_px + 1:
            lowest = max(lowest, end)
    return lowest


def table_overflow_mm(svg: str, bottom_px: float) -> float:
    """How far table cells run below the body bottom, in millimetres (0 when they do not)."""
    lowest = max((float(y) + float(h) for y, h in CELL_CLIP.findall(svg)), default=0.0)
    return max(lowest - bottom_px, 0.0) / PX_PER_MM


def tail_lines(svg: str, top_px: float, bottom_px: float) -> list[dict]:
    """Lines where only one to three characters wrapped onto a new line."""
    found = []
    grouped = [line for line in lines(svg) if top_px - 1 <= line["y"] <= bottom_px + 2]
    for previous, current in zip(grouped, grouped[1:]):
        tail = re.sub(r"\s", "", current["text"])
        lead = re.sub(r"\s", "", previous["text"])
        core = re.sub(r"[^0-9A-Za-z가-힣]", "", tail)
        if not (len(core) <= TAIL_MAX_CHARS and 1 <= len(tail) <= TAIL_MAX_CHARS + 2):
            continue
        if len(lead) < 7:
            continue
        gap = current["y"] - previous["y"]
        if not 0 < gap <= 2.1 * max(current["size"], previous["size"]):
            continue
        centered = (
            abs(
                (previous["x0"] + previous["x1"]) / 2
                - (current["x0"] + current["x1"]) / 2
            )
            < 6
        )
        if not (centered or -3 <= current["x0"] - previous["x0"] <= 24):
            continue
        if previous["x1"] - previous["x0"] < 12 * previous["size"] * 0.5:
            continue
        if abs(previous["size"] - current["size"]) > 0.6:
            continue  # a different size is a different paragraph
        found.append({"before": lead[-12:], "tail": tail})
    return found


def _body_lines(svg: str, top_px: float, bottom_px: float) -> list[dict]:
    """Lines inside the body box, top to bottom (drawing order puts shape text last)."""
    found = [line for line in lines(svg) if top_px - 1 <= line["y"] <= bottom_px + 2 and line["text"].strip()]
    return sorted(found, key=lambda line: line["y"])


def _last_line(page_lines: list[dict]) -> dict | None:
    """The body line that ends the page, or None when a shape with text stands below it."""
    body = [line for line in page_lines if not line["shape"]]
    if not body or any(line["shape"] and line["y"] > body[-1]["y"] + body[-1]["size"] for line in page_lines):
        return None
    return body[-1]


def _starts_with_table(svg: str, top_px: float, first_text_y) -> bool:
    """A horizontal rule near the body top, above the first glyph line: the page opens with a table."""
    body = svg[max(svg.find("</defs>"), 0):]
    limit = top_px + 4 * PX_PER_MM
    for match in re.finditer(r'<line[^>]* x1="([0-9.]+)" y1="([0-9.]+)" x2="([0-9.]+)" y2="([0-9.]+)"', body):
        x1, y1, x2, y2 = (float(match.group(i)) for i in range(1, 5))
        if abs(y1 - y2) < 0.5 and abs(x2 - x1) > 20 * PX_PER_MM and top_px - 2 <= y1 <= limit:
            if first_text_y is None or y1 < first_text_y:
                return True
    return False


def _looks_like_heading(line: dict, body_size: float, width_px: float) -> bool:
    text = line["text"].strip()
    short = (line["x1"] - line["x0"]) < width_px * 0.6 and len(text) <= 40
    return short and (line["size"] > body_size * 1.08 or bool(HEADING.match(text)))


def _has_page_number(hwpx: Path) -> bool:
    with zip_gate.open_zip(hwpx) as archive:
        names = [n for n in archive.namelist() if re.fullmatch(r"Contents/(section\d+|header|footer\d*)\.xml", n)]
        text = "".join(archive.read(n).decode("utf-8", "replace") for n in names)
    return "<hp:pageNum" in text or 'numType="PAGE"' in text


def review_pages(hwpx: Path, svgs: list[Path], sections: list | None = None) -> dict:
    """Per-page facts plus advisory findings. Never a visual approval.

    sections: section index of every page (rhwp page_details "section").
    """
    areas = page_areas(hwpx, sections, len(svgs))
    boxes = [(area["top"] * PX_PER_MM, area["bottom"] * PX_PER_MM) for area in areas]
    pages, findings = [], []
    for number, svg_path in enumerate(svgs, 1):
        area, (top_px, bottom_px) = areas[number - 1], boxes[number - 1]
        body_height = area["bottom"] - area["top"]
        svg = svg_path.read_text(encoding="utf-8")
        used = max(content_bottom(svg, top_px, bottom_px) - top_px, 0) / PX_PER_MM
        tails = tail_lines(svg, top_px, bottom_px)
        page = {
            "page": number,
            "fill": round(used / body_height, 3) if body_height else None,
            "bottom_gap_mm": round(body_height - used, 1),
            "tail_lines": tails,
        }
        pages.append(page)
        last = number == len(svgs)
        if not last and used and used < body_height * UNDERFULL_RATIO:
            findings.append(
                {
                    "page": number,
                    "code": "page_underfull",
                    "message": f"page {number} is {page['fill']:.0%} full before a "
                    "page break; move the break or the next block",
                }
            )
        if body_height - used < OVERFULL_SLACK_MM and not last:
            findings.append(
                {
                    "page": number,
                    "code": "page_tight",
                    "message": f"page {number} leaves {page['bottom_gap_mm']}mm; "
                    "Hancom may push the last line to the next page",
                }
            )
        overflow = table_overflow_mm(svg, bottom_px)
        if overflow >= OVERFLOW_MIN_MM:
            findings.append(
                {
                    "page": number,
                    "code": "table_overflow",
                    "overflow_mm": round(overflow, 1),
                    "message": f"page {number}: a table runs {overflow:.0f}mm below the body bottom "
                    "and its last rows are cut off; let it split between rows "
                    "(table_flow_hwpx.py --tables S0.Tn or --long)",
                }
            )
        for tail in tails:
            findings.append(
                {
                    "page": number,
                    "code": "tail_line",
                    "message": f"page {number}: only '{tail['tail']}' wrapped "
                    f"after '...{tail['before']}'",
                }
            )
    # gongmun profile checks: a heading alone at a page bottom, a table that moved
    # whole and left a gap, a document of several pages without page numbers.
    texts = [svg_path.read_text(encoding="utf-8") for svg_path in svgs]
    page_lines = [_body_lines(svg, *box) for svg, box in zip(texts, boxes)]
    for number, (here, following) in enumerate(zip(page_lines, page_lines[1:]), 1):
        final = _last_line(here)
        width_px = (areas[number - 1]["right"] - areas[number - 1]["left"]) * PX_PER_MM
        if len(here) >= 2 and following and final:
            # a page of diagrams has too few body lines to tell the body size: take the whole document's
            pool = here if not any(line["shape"] for line in here) else [line for p in page_lines for line in p if not line["shape"]]
            sizes = sorted(line["size"] for line in pool)
            body_size = sizes[len(sizes) // 2]
            opening = next((line["text"] for line in following if not line["shape"]), "")
            # a list "1. … / 2. …" that runs on to the next page is not a lone heading
            if _looks_like_heading(final, body_size, width_px) and not HEADING.match(opening):
                findings.append({
                    "page": number,
                    "code": "heading_at_page_bottom",
                    "message": f"page {number} ends with the heading '{final['text'].strip()[:20]}'; "
                    "keep it with the next paragraph (keep_with_next) or break before it",
                })
        gap = pages[number - 1]["bottom_gap_mm"]
        if gap >= PUSHED_TABLE_GAP_MM and _starts_with_table(
            texts[number], boxes[number][0], following[0]["y"] - following[0]["size"] if following else None
        ):
            findings.append({
                "page": number,
                "code": "table_pushed_whole",
                "message": f"page {number} leaves {gap}mm before the table that starts page "
                f"{number + 1}; let the table split between rows (not treated as a character, "
                "header row repeated) or move a paragraph",
            })
    if len(pages) >= 2 and not _has_page_number(hwpx):
        findings.append({
            "page": None,
            "code": "page_number_missing",
            "message": f"{len(pages)} pages without page numbers; official documents of two or more "
            "pages carry one at the bottom centre (make_hwpx_blocks \"page_number\")",
        })
    if len(pages) > 1 and pages[-1]["fill"] is not None and pages[-1]["fill"] < 0.08:
        findings.append(
            {
                "page": len(pages),
                "code": "last_page_nearly_empty",
                "message": f"last page holds {pages[-1]['fill']:.0%} of a page; "
                "shorten the content or tighten an earlier page",
            }
        )
    return {
        "engine": "rhwp",
        "body_height_mm": round(areas[0]["bottom"] - areas[0]["top"], 1) if areas else None,
        "pages": pages,
        "findings": findings,
    }
