"""Glyph widths and line-count estimates for HWPX text (standard library only).

Shared by typeset.py (lxml) and drift_check.py (standard library), so both read
one width table. Widths are in em and slightly wider than measured on purpose:
an estimate that errs wide keeps text inside its cell when Hancom draws a glyph
wider than a renderer.

The glyph-width table is adapted from yoorrard/hangeul-gosu (MIT):
engine/hwpx.py (_CW, est_mm). See THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import math
import re

NBSP = "\u00a0"

_CHAR_EM = {
    " ": 0.5, NBSP: 0.5, ".": 0.27, ",": 0.27, ":": 0.27, ";": 0.27, "'": 0.27,
    "(": 0.33, ")": 0.33, "[": 0.33, "]": 0.33, "·": 0.3, "~": 0.7, "-": 0.42,
    "/": 0.42, "%": 0.85, "+": 0.62, "=": 0.62, "<": 0.62, ">": 0.62, "&": 0.72,
    "*": 0.5, '"': 0.36, "「": 0.6, "」": 0.6, "『": 0.6, "』": 0.6,
    "‘": 0.3, "’": 0.3, "“": 0.4, "”": 0.4,
}  # fmt: skip
_WIDE_SYMBOLS = "→←↔↑↓○●■□▶◆※"


def char_em(character: str) -> float:
    if character in _CHAR_EM:
        return _CHAR_EM[character]
    code = ord(character)
    if code > 0x2E7F or 0x2460 <= code <= 0x24FF or character in _WIDE_SYMBOLS:
        return 0.97
    if character.isdigit():
        return 0.56
    if character.isupper():
        return 0.66
    return 0.54


def text_em(text: str) -> float:
    return sum(char_em(c) for c in text)


def text_width(text: str, height: int) -> float:
    """Estimated width in HWPUNIT. ``height`` is the charPr height (1/100 pt)."""
    return text_em(text) * height


def wrapped_lines(text: str, height: int, available: float) -> int:
    """Lines needed when the text breaks between words (greedy, Hancom 어절 단위)."""
    total = 0
    for segment in text.split("\n"):
        lines, used = 1, 0.0
        space = char_em(" ") * height
        for word in re.split(r" +", segment.strip()):
            width = text_width(word, height)
            if used and used + space + width > available:
                lines += 1
                used = 0.0
            if width > available > 0:  # a word wider than the cell breaks inside
                lines += int(width // available)
                width = width % available
            used += (space if used else 0.0) + width
        total += lines
    return max(total, 1)


def char_lines(text: str, height: int, available: float) -> int:
    """Lines needed when the text breaks between characters (Hancom 글자 단위, the default)."""
    if available <= 0:
        return max(len(text.split("\n")), 1)
    return max(sum(max(1, math.ceil(text_width(s.strip(), height) / available))
                   for s in text.split("\n")), 1)
