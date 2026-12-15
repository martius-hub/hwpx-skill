#!/usr/bin/env python3
"""Content-driven typesetting pass for a built HWPX document.

The pass reads structure, never the generator that produced it, so the same
discipline reaches every document kind:

  * running text      -> justified, breaks between characters
  * list items        -> left aligned, breaks between words, hanging indent
                         as wide as the marker (the text itself is untouched)
  * data-table cells  -> aligned by what the column holds, breaks between words
  * data-table grid   -> column widths and row heights taken from the text
  * long data tables  -> leave the text line so they split at a page edge
                         and repeat their header row
  * words that belong together (number + unit, dates, a short last word)
                      -> joined with a non-breaking space in running text and
                         list items; in table cells the column is widened instead
  * blank paragraphs at the top of a forced new page -> removed
  * a short last line (under 30 % of the line, or two words or fewer under
    60 %) -> the smallest 자간 change of the whole paragraph: tighten 1 % steps
    down to -8 % until the paragraph is one line shorter, else loosen up to
    +4 % until the last line is long enough. Idea from BlackBuddle/hwpx-docs
    (rule RD14, AGPL-3.0); written from scratch here.

It never edits wording, fonts, sizes or colours (only 자간, for short last lines). After the pass the body text
(whitespace aside) and the image references must equal the input, otherwise the
candidate is discarded.

The glyph-width table, the column-width rule and the glue rules are adapted from
yoorrard/hangeul-gosu (MIT): engine/hwpx.py (_CW, est_mm, glue_tail, p) and
engine/gosu.py (_auto_cols). See THIRD_PARTY_NOTICES.md.

Usage:
    python typeset.py generated.hwpx -o new-output.hwpx --new-document

Adapted from jkf87/hwpx-skill (MIT); see THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
import zip_gate
from copy import deepcopy
from pathlib import Path

from lxml import etree

from package_inspection import NS

HP = "{%s}" % NS["hp"]
HH = "{%s}" % NS["hh"]
HC = "{%s}" % NS["hc"]
HWPUNIT_PER_MM = 7200 / 25.4
NBSP = " "

# ── glyph width, in em (shared with drift_check.py) ─────────────────────────
from glyph_width import _CHAR_EM, _WIDE_SYMBOLS, char_em, last_line, text_em, text_width, wrapped_lines  # noqa: E402,F401


def shortest_line(text: str, height: int, available: float) -> float:
    """Width of the shortest line when the text breaks between words (greedy)."""
    space = char_em(" ") * height
    shortest = float("inf")
    for segment in text.split("\n"):
        used = 0.0
        for word in re.split(r" +", segment.strip()):
            width = min(text_width(word, height), available)
            if used and used + space + width > available:
                shortest = min(shortest, used)
                used = 0.0
            used += (space if used else 0.0) + width
        shortest = min(shortest, used)
    return shortest


# ── glue: words that must stay on one line ─────────────────────────────────
# Words that count or measure the number in front of them. One list for every
# kind of document; it is grouped only so that it is easy to extend.
_UNIT_WORDS = (
    "원 달러 "  # money
    "명 인 가구 세대 팀 "  # people
    "개 건 곳 개소 종 대 점 매 장 부 권 편 쪽 면 "  # things and papers
    "호 회 차 차시 차례 단계 가지 "  # turns and steps
    "학급 학년 반 교 실 층 동 "  # rooms and groups
    "년 개년 개월 월 주 일 시간 분 초 박 세 살 "  # time and age
    "배"
).split()
_UNITS = "|".join(sorted(_UNIT_WORDS, key=len, reverse=True))
TAIL_WORD_CHARS = 4  # a last word this short is not left alone on a line
_HANGUL = re.compile("[가-힣]")
_CORE = re.compile(r"[^0-9A-Za-z가-힣○]")


def glue_text(text: str, *, tail: bool = False, shortest=None) -> str:
    """Replace selected spaces with U+00A0. Wording is never changed.

    tail=True also binds a last word of four characters or fewer to the word
    before it, so a one-word line cannot be left behind (word-break paragraphs).
    shortest: optional function text -> width of its shortest line, from a
    caller that knows the line width (a table cell). A tail join is then kept
    only when the shortest line does not get shorter, so the glue cannot trade
    a short last line for a shorter line in front of it.
    """
    # citation "(Author, 2026)": the year never starts a line on its own
    text = re.sub(
        r"(\([^()\n]{1,26}),\s(\d{4}[a-c]?\))",
        lambda m: m.group(1) + "," + NBSP + m.group(2),
        text,
    )
    # number and its unit: "100만 원", "25 명"
    text = re.sub(
        r"(\d[\d,.]*(?:만|천|억|백만|천만)?) (" + _UNITS + ")",
        lambda m: m.group(1) + NBSP + m.group(2),
        text,
    )
    # money unit written without a number, as in a table header: "(천 원)"
    text = re.sub(r"(?<=[천만억]) (?=원(?![가-힣]))", NBSP, text)
    # "월 2회", "약 30": the qualifier stays with its number
    text = re.sub(
        r"(?<![가-힣])(월|주|연|총|약|매월|매주) (\d)",
        lambda m: m.group(1) + NBSP + m.group(2),
        text,
    )
    # dates "2026. 12. 31.": no line ends on a bare "12."
    text = re.sub(
        r"(\d\.) (?=\d{1,2}\.(?:[\s(~)]|$|\d))", lambda m: m.group(1) + NBSP, text
    )
    if tail and "\n" not in text and text.count(" ") >= 2:
        for _ in range(2):
            index = text.rfind(" ")
            if index <= 0:
                break
            last = text[index:]
            piece = text[max(text.rfind(" ", 0, index), 0) :]
            # Only a Korean word: a Latin name or code keeps its plain spaces.
            # The joined piece stays short (twice the tail length), or a narrow
            # column would get a nearly empty line in front of it instead.
            if (
                1 <= len(_CORE.sub("", last)) <= TAIL_WORD_CHARS
                and _HANGUL.search(last)
                and len(_CORE.sub("", piece)) <= 2 * TAIL_WORD_CHARS
            ):
                joined = text[:index] + NBSP + text[index + 1 :]
                if shortest is not None and shortest(joined) < shortest(text):
                    break
                text = joined
            else:
                break
    return text


def cell_words(line: str) -> list[str]:
    """The pieces of one cell line that a column must not break.

    Pairs that glue_text joins count as one word. A short value of two words
    whose second word would be left alone on a line ("연수원 1실", "학교 수")
    also counts as one word. Used for measuring; the text is not edited here.
    """
    words = glue_text(line, tail=True).split(" ")
    if (
        len(words) == 2
        and 1 <= len(_CORE.sub("", words[1])) <= TAIL_WORD_CHARS
        and _HANGUL.search(words[1])
        and text_em(line) <= SHORT_CELL_EM
    ):
        return [NBSP.join(words)]
    return words


# ── column widths from content ─────────────────────────────────────────────
LONG_TABLE_RATIO = 0.5  # of the body height
MIN_COL_MM = 8.0
LONG_COL_MM = 30.0
MAX_NEED_MM = 70.0
SHORT_CELL_EM = 10.0
# Room above and below the text of a row, as a share of the letter height
# (both sides together). A row that wraps keeps the room a one-line row has.
ROW_PAD_EM = 0.6


def column_widths(
    prefs_mm: list[float], total_mm: float, mins_mm: list[float] | None = None
) -> list[float]:
    """Split a table width. The widths always sum to ``total_mm``.

    prefs_mm: width each column wants (its longest line on one line).
    mins_mm:  width each column cannot go below (its longest unbreakable word).

    Room to spare -> short columns keep what they need, long ones share the rest.
    Too little room -> every column keeps its minimum; what is left is shared in
    proportion to how much each column still wants.
    """
    count = len(prefs_mm)
    mins = [max(MIN_COL_MM, m) for m in (mins_mm or [MIN_COL_MM] * count)]
    pref = [
        max(mins[j], min(prefs_mm[j], max(MAX_NEED_MM, mins[j]))) for j in range(count)
    ]
    if sum(pref) <= total_mm:
        extra = total_mm - sum(pref)
        long_columns = [j for j in range(count) if pref[j] >= LONG_COL_MM]
        if long_columns:
            weight = sum(pref[j] for j in long_columns)
            for j in long_columns:
                pref[j] += extra * pref[j] / weight
        else:
            pref = [x + extra / count for x in pref]
        return pref
    if sum(mins) >= total_mm:
        scale = total_mm / sum(mins)
        return [m * scale for m in mins]
    room, wanted = total_mm - sum(mins), sum(pref) - sum(mins)
    return [mins[j] + (pref[j] - mins[j]) * room / wanted for j in range(count)]


_NUMERIC = re.compile(
    r"^[-+−△▲▽▼]?\s?\d[\d,]*(?:\.\d+)?\s?(?:%p?|(?:천|만|백만|천만|억)\s?원|"
    + _UNITS
    + r"|kg|g|t|km|m|cm|mm|㎡|㎥|L|㎖|℃)?$"
)
# A header this short is kept on one line when the table has room for it.
HEADER_KEEP_EM = 12.0


def column_alignment(cells: list[str]) -> str:
    """RIGHT for amounts, CENTER for short values and row numbers, LEFT for
    sentences."""
    filled = [c.strip() for c in cells if c.strip() and c.strip() != "-"]
    if not filled:
        return "CENTER"
    if len(filled) >= 2 and all(c.isdigit() for c in filled):
        if [int(c) for c in filled] == list(range(1, len(filled) + 1)):
            return "CENTER"  # 1, 2, 3, ...: a row number is a label, not an amount
    numeric = sum(bool(_NUMERIC.match(c)) for c in filled)
    if numeric / len(filled) >= 0.6:
        return "RIGHT"
    if max(text_em(c) for c in filled) <= SHORT_CELL_EM:
        return "CENTER"
    return "LEFT"


# ── list markers ───────────────────────────────────────────────────────────
_KOREAN_ORDER = "가나다라마바사아자차카타파하"
MARKER = re.compile(
    r"^(\s*)("
    r"[-–·•*※□■○●ㅇ◦▪▸▶⇒→☞]"
    r"|\d{1,2}[.)]"
    r"|[" + _KOREAN_ORDER + r"][.)]"
    r"|\(\d{1,2}\)"
    r"|\([" + _KOREAN_ORDER + r"]\)"
    r"|[①-⑳]|[㉮-㉻]"
    r")([ \t]+)(?=\S)"
)


# ── HWPX access helpers ────────────────────────────────────────────────────
def _segments(t):
    """(owner, attribute) pairs for every text slot of one hp:t element."""
    slots = [(t, "text")]
    slots += [(child, "tail") for child in t]
    return slots


def t_text(t) -> str:
    """Text of one hp:t including text after inline controls."""
    out = t.text or ""
    for child in t:
        name = etree.QName(child).localname
        out += {"lineBreak": "\n", "nbSpace": NBSP, "fwSpace": " ", "tab": " "}.get(
            name, ""
        )
        out += child.tail or ""
    return out


def _own_runs(paragraph):
    return paragraph.findall(HP + "run")


def paragraph_text(paragraph) -> str:
    return "".join(t_text(t) for run in _own_runs(paragraph) for t in run.findall(HP + "t"))


def _body_text(root) -> str:
    return re.sub(r"\s+", "", "".join(t_text(t) for t in root.iter(HP + "t")))


def _apply_nbsp(t) -> int:
    """Turn U+00A0 characters inside an hp:t into <hp:nbSpace/> controls."""
    changed = 0
    for owner, attribute in _segments(t):
        value = getattr(owner, attribute) or ""
        if NBSP not in value:
            continue
        parts = value.split(NBSP)
        setattr(owner, attribute, parts[0])
        anchor = owner
        for part in parts[1:]:
            control = etree.Element(HP + "nbSpace")
            control.tail = part
            if anchor is t:
                t.insert(0, control)
            else:
                anchor.addnext(control)
            anchor = control
            changed += 1
    return changed


def _glue_paragraph(paragraph, *, tail: bool, shortest=None) -> int:
    """Glue inside one paragraph. Tail glue needs the paragraph as one string,
    so it is only attempted when the paragraph is a single plain text run."""
    texts = [t for run in _own_runs(paragraph) for t in run.findall(HP + "t")]
    plain = [t for t in texts if (t.text or "").strip() or len(t)]
    changed = 0
    for t in texts:
        for owner, attribute in _segments(t):
            value = getattr(owner, attribute)
            if not value or " " not in value:
                continue
            last_slot = tail and len(plain) == 1 and t is plain[0] and (
                (owner is t and len(t) == 0) or (len(t) and owner is t[-1])
            )
            glued = glue_text(value, tail=last_slot, shortest=shortest)
            if glued != value:
                setattr(owner, attribute, glued)
        changed += _apply_nbsp(t)
    return changed


class _ParaStyles:
    """Derive paragraph shapes from existing ones; identical requests share an id."""

    def __init__(self, header):
        self.properties = header.find(".//" + HH + "paraProperties")
        self.items = {p.get("id"): p for p in self.properties.findall(HH + "paraPr")}
        self.next_id = max((int(i) for i in self.items), default=0) + 1
        self.cache: dict[tuple, str] = {}
    def facts(self, style_id: str) -> dict:
        item = self.items.get(style_id)
        if item is None:
            return {}
        align = item.find(HH + "align")
        setting = item.find(HH + "breakSetting")
        spacing = item.find(".//" + HH + "lineSpacing")
        left = item.find(".//" + HC + "left")
        return {
            "align": align.get("horizontal") if align is not None else "JUSTIFY",
            # Hancom: BREAK_WORD breaks between words, KEEP_WORD between characters
            "word_unit": setting is not None
            and setting.get("breakNonLatinWord") == "BREAK_WORD",
            "line_percent": int(spacing.get("value", "160"))
            if spacing is not None and spacing.get("type", "PERCENT") == "PERCENT"
            else 160,
            "left": int(left.get("value", "0")) if left is not None else 0,
        }

    def derive(self, style_id: str, *, align=None, word_unit=None, hang=None) -> str:
        key = (style_id, align, word_unit, hang)
        if key in self.cache:
            return self.cache[key]
        base = self.items.get(style_id)
        if base is None:
            return style_id
        item = deepcopy(base)
        if align is not None:
            item.find(HH + "align").set("horizontal", align)
        if word_unit is not None:
            item.find(HH + "breakSetting").set(
                "breakNonLatinWord", "BREAK_WORD" if word_unit else "KEEP_WORD"
            )
        if hang is not None:
            # first line stays at <left>; later lines start <hang> further right
            for margin in item.iter(HH + "margin"):
                factor = 2 if etree.QName(margin.getparent()).localname == "default" else 1
                intent = margin.find(HC + "intent")
                if intent is not None:
                    intent.set("value", str(-hang * factor))
        if etree.tostring(item) == etree.tostring(base):
            self.cache[key] = style_id
            return style_id
        new_id = str(self.next_id)
        self.next_id += 1
        item.set("id", new_id)
        self.properties.append(item)
        self.properties.set("itemCnt", str(len(self.properties)))
        self.items[new_id] = item
        self.cache[key] = new_id
        return new_id


# ── short last line: 자간 of the whole paragraph (idea: hwpx-docs RD14) ─────
TAIL_SHORT = 0.30        # a last line under this share of the line is short
TAIL_FEW_WORDS = 0.60    # ... and one of two words or fewer under this share
TIGHTEN_MAX = 8          # 자간 steps in %, never more than this
LOOSEN_MAX = 4
TAIL_SAFETY = 200        # test line 2 pt narrower than the real one (HWPUNIT)


class _CharStyles:
    """Derive character shapes with another 자간; identical requests share an id."""

    def __init__(self, header):
        self.properties = header.find(".//" + HH + "charProperties")
        self.items = {c.get("id"): c for c in self.properties.findall(HH + "charPr")}
        self.next_id = max((int(i) for i in self.items), default=0) + 1
        self.cache: dict[tuple, str] = {}

    def facts(self, style_id: str):
        """(height, 자간 %, 장평 %) of a character shape, from its Hangul values."""
        item = self.items.get(style_id)
        if item is None:
            return None
        spacing, ratio = item.find(HH + "spacing"), item.find(HH + "ratio")
        return (
            int(item.get("height", "1000")),
            int(spacing.get("hangul", "0")) if spacing is not None else 0,
            int(ratio.get("hangul", "100")) if ratio is not None else 100,
        )

    def with_spacing(self, style_id: str, delta: int) -> str:
        key = (style_id, delta)
        if key in self.cache:
            return self.cache[key]
        item = deepcopy(self.items[style_id])
        spacing = item.find(HH + "spacing")
        if spacing is None:
            spacing = etree.SubElement(item, HH + "spacing")
            for lang in ("hangul", "latin", "hanja", "japanese", "other", "symbol", "user"):
                spacing.set(lang, "0")
        for lang, value in spacing.attrib.items():
            spacing.set(lang, str(max(-50, min(50, int(value) + delta))))
        new_id = str(self.next_id)
        self.next_id += 1
        item.set("id", new_id)
        self.properties.append(item)
        self.properties.set("itemCnt", str(len(self.properties)))
        self.items[new_id] = item
        self.cache[key] = new_id
        return new_id


def _body_width(section) -> int:
    page = section.find(".//" + HP + "pagePr")
    if page is None:
        return 0
    margin = page.find(HP + "margin")
    width, height = int(page.get("width", "0")), int(page.get("height", "0"))
    if page.get("landscape") == "NARROWLY":
        width = height
    return width - sum(int(margin.get(k, "0")) for k in ("left", "right", "gutter"))


def _tail_state(text, height, available, words):
    lines, last, last_text = last_line(text, height, available, words)
    if lines < 2:
        return lines, False
    share = last / available
    few = len(last_text.replace(NBSP, " ").split()) <= 2
    return lines, share < TAIL_SHORT or (few and share < TAIL_FEW_WORDS)


def _fix_tail(paragraph, styles, chars, body_width, report) -> None:
    """Remove or lengthen a short last line with the smallest 자간 change."""
    runs = [r for r in _own_runs(paragraph) if any((t.text or "") or len(t) for t in r.findall(HP + "t"))]
    if not runs or not body_width:
        return
    facts = {chars.facts(r.get("charPrIDRef")) for r in runs}
    if len(facts) != 1 or None in facts:      # mixed sizes or spacing: leave it
        return
    height, spacing, ratio = facts.pop()
    item = styles.items.get(paragraph.get("paraPrIDRef"))
    para = styles.facts(paragraph.get("paraPrIDRef"))
    if item is None or para.get("align") not in ("JUSTIFY", "LEFT"):
        return
    right = item.find(".//" + HC + "right")
    available = body_width - para.get("left", 0) - (int(right.get("value", "0")) if right is not None else 0)
    available -= TAIL_SAFETY
    if available <= 0:
        return
    text = paragraph_text(paragraph)
    words = bool(para.get("word_unit"))

    def state(delta):
        factor = ratio / 100 * (1 + (spacing + delta) / 100)
        return _tail_state(text, height, available / factor, words)

    lines, short = state(0)
    if not short:
        return
    choice = next((-d for d in range(1, TIGHTEN_MAX + 1) if state(-d)[0] == lines - 1), None)
    if choice is None:
        choice = next((d for d in range(1, LOOSEN_MAX + 1) if state(d) == (lines, False)), None)
    if choice is None:
        report["tail_advice"] += 1
        return
    for run in runs:
        run.set("charPrIDRef", chars.with_spacing(run.get("charPrIDRef"), choice))
    report["tail_spacing"] += 1


def _char_heights(header) -> dict[str, int]:
    return {
        c.get("id"): int(c.get("height", "1000")) for c in header.iter(HH + "charPr")
    }


def _body_height(section) -> int:
    page = section.find(".//" + HP + "pagePr")
    if page is None:
        return 0
    margin = page.find(HP + "margin")
    used = sum(int(margin.get(k, "0")) for k in ("top", "bottom", "header", "footer"))
    return int(page.get("height", "0")) - used


def _is_data_table(table) -> bool:
    """A grid with a marked header row and no merged cells."""
    rows = table.findall(HP + "tr")
    if len(rows) < 2:
        return False
    if any(a.tag == HP + "tc" for a in table.iterancestors()):
        return False
    first = rows[0].findall(HP + "tc")
    if not first or any(tc.get("header") != "1" for tc in first):
        return False
    width = len(first)
    for row in rows:
        cells = row.findall(HP + "tc")
        if len(cells) != width:
            return False
        for tc in cells:
            span = tc.find(HP + "cellSpan")
            if span is None or span.get("colSpan") != "1" or span.get("rowSpan") != "1":
                return False
            if tc.find(".//" + HP + "tbl") is not None:
                return False
    return True


def _cell_paragraphs(tc):
    sub = tc.find(HP + "subList")
    return sub.findall(HP + "p") if sub is not None else []


def _cell_text(tc) -> str:
    return "\n".join(paragraph_text(p) for p in _cell_paragraphs(tc))


def _cell_height(tc, heights) -> int:
    sizes = [
        heights.get(run.get("charPrIDRef"), 1000)
        for p in _cell_paragraphs(tc)
        for run in _own_runs(p)
    ]
    return max(sizes) if sizes else 1000


def _typeset_table(table, styles, heights, body_height, report) -> None:
    rows = [row.findall(HP + "tc") for row in table.findall(HP + "tr")]
    count = len(rows[0])
    size = table.find(HP + "sz")
    total = int(size.get("width"))
    margins = []
    for tc in rows[0]:
        margin = tc.find(HP + "cellMargin")
        margins.append(
            (int(margin.get("left", "0")) + int(margin.get("right", "0")))
            if margin is not None
            else 0
        )
    # 1) widths: what each column wants, and what it cannot go below.
    #    Pairs that belong together (number + unit, a date, "(천 원)", a short
    #    last word) are measured as one unbreakable piece, so the column is
    #    made wide enough for them. Step 3 writes the same pieces into the cell.
    slack = 1.5 * HWPUNIT_PER_MM
    prefs, mins, mins_tight = [], [], []
    for j in range(count):
        longest = narrowest = narrowest_tight = 0.0
        for r, row in enumerate(rows):
            height = _cell_height(row[j], heights)
            bold = 1.02 if r == 0 else 1.0
            for line in _cell_text(row[j]).split("\n"):
                width = text_width(line, height) * bold
                longest = max(longest, width)
                word = max(text_width(w, height) for w in cell_words(line)) * bold
                narrowest_tight = max(narrowest_tight, word)
                keep_whole = r == 0 and text_em(line) <= HEADER_KEEP_EM
                narrowest = max(narrowest, width if keep_whole else word)
        prefs.append((longest + margins[j] + slack) / HWPUNIT_PER_MM)
        mins.append((narrowest + margins[j] + slack) / HWPUNIT_PER_MM)
        mins_tight.append((narrowest_tight + margins[j] + slack) / HWPUNIT_PER_MM)
    total_mm = total / HWPUNIT_PER_MM
    # A short header stays on one line while the table has room. When the
    # columns want more than the table has, headers may wrap between words so
    # the room goes to the columns that hold sentences.
    capped = sum(min(p, MAX_NEED_MM) for p in prefs)
    widths = [
        round(w * HWPUNIT_PER_MM)
        for w in column_widths(prefs, total_mm, mins if capped <= total_mm else mins_tight)
    ]
    widths[-1] += total - sum(widths)
    # alignment from what each column holds
    aligns = [
        column_alignment([_cell_text(row[j]) for row in rows[1:]]) for j in range(count)
    ]
    # 3) row heights never below the text they hold
    base = min(int(tc.find(HP + "cellSz").get("height")) for row in rows for tc in row)
    table_height = 0
    for r, row in enumerate(rows):
        needed = base
        for j, tc in enumerate(row):
            margin = tc.find(HP + "cellMargin")
            vertical = (
                int(margin.get("top", "0")) + int(margin.get("bottom", "0"))
                if margin is not None
                else 0
            )
            available = max(widths[j] - margins[j], 1)
            cell_need = vertical
            tallest = 0
            for p in _cell_paragraphs(tc):
                align = "CENTER" if r == 0 else aligns[j]
                p.set(
                    "paraPrIDRef",
                    styles.derive(p.get("paraPrIDRef"), align=align, word_unit=True),
                )
                height = max(
                    (heights.get(run.get("charPrIDRef"), 1000) for run in _own_runs(p)),
                    default=1000,
                )
                # What was measured as one piece is written as one piece:
                # measuring alone does not bind a renderer, which breaks at any
                # plain space once the line is full. A tail join that would
                # leave a shorter line in front of it is not made (glue_text).
                if report["glue_cells"]:
                    report["glued"] += _glue_paragraph(
                        p,
                        tail=True,
                        shortest=lambda value, h=height, w=available: shortest_line(value, h, w),
                    )
                text = paragraph_text(p)
                percent = styles.facts(p.get("paraPrIDRef")).get("line_percent", 160)
                lines = wrapped_lines(text, height, available)
                cell_need += round(lines * height * percent / 100)
                tallest = max(tallest, height)
            needed = max(needed, cell_need + round(tallest * ROW_PAD_EM))
        for j, tc in enumerate(row):
            cell_size = tc.find(HP + "cellSz")
            cell_size.set("width", str(widths[j]))
            cell_size.set("height", str(needed))
        table_height += needed
    size.set("height", str(table_height))
    report["tables"] += 1
    # 4) a table that can cross a page edge is taken out of the text line.
    #    Hancom moves a table that is "treated as a character" to the next page
    #    as one block and never repeats its header row (measured in Hancom 2022
    #    by hangeul-gosu, refs/hwpx-features.md). Only a table that is not
    #    treated as a character splits between rows and repeats the header, so
    #    the two attributes are always set together. Not confirmed in Hancom
    #    from this repository.
    if body_height and table_height > body_height * LONG_TABLE_RATIO:
        report["long_tables"] += 1
        position = table.find(HP + "pos")
        if report["split_long_tables"] and position is not None:
            position.set("treatAsChar", "0")
            table.set("repeatHeader", "1")
            report["split_tables"] += 1


def _typeset_list(paragraph, styles, heights, report) -> bool:
    runs = [r for r in _own_runs(paragraph) if r.find(HP + "t") is not None]
    first = next(
        (t for r in runs for t in r.findall(HP + "t") if (t.text or "").strip()), None
    )
    if first is None or len(first):
        return False
    match = MARKER.match(first.text)
    if not match:
        return False
    facts = styles.facts(paragraph.get("paraPrIDRef"))
    if facts.get("align") not in ("LEFT", "JUSTIFY"):
        return False
    height = heights.get(first.getparent().get("charPrIDRef"), 1000)
    hang = round(text_width(match.group(0), height))
    paragraph.set(
        "paraPrIDRef",
        styles.derive(
            paragraph.get("paraPrIDRef"), align="LEFT", word_unit=True, hang=hang
        ),
    )
    report["lists"] += 1
    return True


def _is_blank(paragraph) -> bool:
    """A paragraph that draws nothing: runs hold only empty text."""
    for run in _own_runs(paragraph):
        for child in run:
            if child.tag != HP + "t" or (child.text or "").strip() or len(child):
                return False
    return True


def _drop_page_top_blanks(section, report) -> None:
    """A page must start with content. A blank paragraph that forces a page
    break, and blank paragraphs right after it, hand the break to the next
    paragraph with content and are removed."""
    paragraphs = section.findall(HP + "p")
    index = 1  # the first paragraph carries the section definition
    while index < len(paragraphs):
        paragraph = paragraphs[index]
        if paragraph.get("pageBreak") == "1" and _is_blank(paragraph):
            blanks = [paragraph]
            cursor = index + 1
            while cursor < len(paragraphs) and _is_blank(paragraphs[cursor]):
                blanks.append(paragraphs[cursor])
                cursor += 1
            if cursor < len(paragraphs):
                paragraphs[cursor].set("pageBreak", "1")
                for blank in blanks:
                    section.remove(blank)
                report["page_top_blanks"] += len(blanks)
            index = cursor
        elif paragraph.get("pageBreak") == "1":
            cursor = index + 1
            index = cursor
        else:
            index += 1


def typeset_section(section, styles, heights, report, chars=None) -> None:
    body_height = _body_height(section)
    body_width = _body_width(section)
    _drop_page_top_blanks(section, report)
    for paragraph in section.findall(HP + "p"):
        tables = [
            t for run in _own_runs(paragraph) for t in run.findall(HP + "tbl")
        ]
        if tables:
            for table in tables:
                if _is_data_table(table):
                    _typeset_table(table, styles, heights, body_height, report)
                else:
                    report["skipped_tables"] += 1
            continue
        if any(len(run.findall(HP + "pic")) for run in _own_runs(paragraph)):
            continue
        if not paragraph_text(paragraph).strip():
            continue
        if _typeset_list(paragraph, styles, heights, report):
            report["glued"] += _glue_paragraph(paragraph, tail=True)
        else:
            facts = styles.facts(paragraph.get("paraPrIDRef"))
            if facts.get("align") == "JUSTIFY" and facts.get("word_unit"):
                paragraph.set(
                    "paraPrIDRef", styles.derive(paragraph.get("paraPrIDRef"), word_unit=False)
                )
                report["paragraphs"] += 1
            report["glued"] += _glue_paragraph(paragraph, tail=False)
        if chars is not None:
            _fix_tail(paragraph, styles, chars, body_width, report)


def apply_typesetting(
    path: Path,
    output: Path,
    *,
    split_long_tables: bool = True,
    glue_cells: bool = True,
    tail_spacing: bool = True,
) -> dict:
    """Run the pass on one HWPX. Content must survive, else nothing is written.

    split_long_tables: turn "treat as character" off and header repeat on for
    data tables taller than half the body, so Hancom can split them at a page
    edge. False leaves such tables as the generator made them.
    glue_cells: write the non-breaking spaces inside table cells too, so the
    cell breaks where the column width was measured. False keeps the cell text
    free of inline controls; the columns are then only measured that way.
    tail_spacing: tighten (or loosen) the 자간 of a paragraph whose last line is
    short (RD14). False leaves character shapes alone.
    """
    path = Path(path)
    output = Path(output)
    if path.suffix.lower() != ".hwpx" or output.suffix.lower() != ".hwpx":
        raise ValueError("input and output must have a .hwpx extension")
    if output.resolve() == path.resolve() or output.exists() or output.is_symlink():
        raise ValueError("output must be a new path distinct from the input")
    source_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    report = {
        "applied": False,
        "paragraphs": 0,
        "lists": 0,
        "tables": 0,
        "long_tables": 0,
        "split_long_tables": bool(split_long_tables),
        "split_tables": 0,
        "glue_cells": bool(glue_cells),
        "skipped_tables": 0,
        "glued": 0,
        "page_top_blanks": 0,
        "tail_spacing": 0,
        "tail_advice": 0,
    }
    with zip_gate.open_zip(path) as archive:
        entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    data = {info.filename: raw for info, raw in entries}
    header = etree.fromstring(data["Contents/header.xml"], parser)
    styles = _ParaStyles(header)
    heights = _char_heights(header)
    chars = _CharStyles(header) if tail_spacing else None
    replacements = {}
    for name in sorted(data):
        if not re.fullmatch(r"Contents/section\d+\.xml", name):
            continue
        section = etree.fromstring(data[name], parser)
        before = _body_text(section)
        images = [i.get("binaryItemIDRef") for i in section.iter(HC + "img")]
        typeset_section(section, styles, heights, report, chars)
        if before != _body_text(section) or images != [
            i.get("binaryItemIDRef") for i in section.iter(HC + "img")
        ]:
            raise ValueError("typesetting changed content; candidate rejected")
        replacements[name] = etree.tostring(
            section, encoding="UTF-8", xml_declaration=True
        )
    if not replacements:
        raise ValueError("missing HWPX sections")
    replacements["Contents/header.xml"] = etree.tostring(
        header, encoding="UTF-8", xml_declaration=True
    )
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with zipfile.ZipFile(temporary, "w") as archive:
            for info, raw in entries:
                archive.writestr(info, replacements.get(info.filename, raw))
        with zipfile.ZipFile(temporary) as candidate:
            if candidate.testzip() is not None:
                raise ValueError("invalid output ZIP; candidate rejected")
        if hashlib.sha256(path.read_bytes()).hexdigest() != source_hash:
            raise ValueError("input changed during typesetting; candidate rejected")
        # The candidate and destination share a directory. An exclusive hard
        # link publishes atomically without replacing an existing destination.
        os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    report["source_sha256"] = source_hash
    report["applied"] = True
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", "-o", required=True, type=Path)
    parser.add_argument("--new-document", action="store_true", required=True,
                        help="confirm this is a newly generated document, not an existing form")
    parser.add_argument(
        "--keep-long-tables-inline",
        action="store_true",
        help='leave long data tables "treated as a character" (no page split, '
        "no header repeat in Hancom)",
    )
    parser.add_argument(
        "--plain-cells",
        action="store_true",
        help="do not insert non-breaking spaces inside table cells",
    )
    parser.add_argument(
        "--no-tail-spacing",
        action="store_true",
        help="do not change 자간 to remove or lengthen short last lines",
    )
    args = parser.parse_args()
    if not args.input.is_file():
        print(json.dumps({"applied": False, "error": "input not found"}))
        return 2
    try:
        report = apply_typesetting(
            args.input,
            args.output,
            split_long_tables=not args.keep_long_tables_inline,
            glue_cells=not args.plain_cells,
            tail_spacing=not args.no_tail_spacing,
        )
    except Exception as exc:  # noqa: BLE001 - CLI reports instead of crashing
        print(json.dumps({"applied": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    sys.exit(main())
