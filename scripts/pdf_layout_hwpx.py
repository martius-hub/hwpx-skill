#!/usr/bin/env python3
"""PDF 의 배치를 유지한 채 편집할 수 있는 문단과 표로 .hwpx 를 만든다(실험 기능, PyMuPDF·Pillow 필요).

사용: python3 pdf_layout_hwpx.py 원본.pdf [-o 결과.hwpx] [--title 제목] [--summary 요지] [--keywords 키워드] [--force] [--json]

한글에서 저장한 PDF 처럼 글자·선·색이 살아 있는 PDF 용이다. 글자층이 없는 스캔 PDF 는 만들지 않는다(exit 3).
내용만 필요하면 source_to_hwpx.py 가 낫다: 이 도구의 결과는 쪽마다 나뉘어 있어 글을 많이 고치면 배치가 어긋난다.

옮기는 것: 글(글꼴·크기·색·굵게·밑줄·취소선·형광펜·장평·자간), 표(병합 칸·표 안의 표·칸 색·선 종류), 그림, 쪽 크기·방향, 쪽 번호
출력(--json): {"output", "pages", "sections", "tables", "pictures", "fonts_replaced"?, "covered_text"?, "unreadable"?,
              "rotated_text"?, "pages_without_text"?, "tight_cells"?, "unresolved"?}
  fonts_replaced  함초롬으로 바꾼 글꼴 {PDF 글꼴 이름: 바꾼 이름}. 줄바꿈이 달라질 수 있다
  covered_text    그림·채움에 가려 보이지 않아 뺀 글. unreadable 은 글꼴에 글자 정보가 없어 ○ 로 둔 글자 수
  rotated_text    돌려 쓴 글이라 그림으로 넣은 것. tight_cells 는 글이 칸보다 높아 행이 늘어날 수 있는 곳
  unresolved      합친 칸뿐이라 한글이 크기를 정하지 못할 수 있는 행·열
만든 뒤 확인: python3 qa_hwpx.py 결과.hwpx --source-pdf 원본.pdf --render 폴더
exit 0 만듦, 2 쓸 수 없음(이미 있음 등), 3 이 PDF 로는 만들 수 없음.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pdf_covered
from hwpx_common import blank_png, preview_text, set_doc_info, write_package
from pdf_layout_read import HANGUL_EM, Box, Fill, Plain, Seg, line_mm, read_page, union

SKELETON = Path(__file__).resolve().parent.parent / "assets" / "Skeleton.hwpx"
ASCENT = .859                   # 줄 위 끝에서 기준선까지 / 글자 크기
SPACE_EM = .5
BULLET = re.compile(r"^\s*([□■○●◦❍◇◆▪▸‣▶▷►※*•·∙\-–<《「→☞✓▣◎]|\(?[가-하][.)]|\(?\d+[.)]|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨ]|[①-⑳㉠-㉻]"
                    r"|제\s*\d+\s*[조장절]|붙임|[\U000F02B1-\U000F02C0])")
PAGE_NUMBER = re.compile(r"\s*([-–—]?\s*)(\d{1,4})(\s*[-–—]?)\s*")
LANGS = ("hangul", "latin", "hanja", "japanese", "other", "symbol", "user")
MAX_DEPTH = 6


def hu(v):
    return int(round(v * 100))


def half(size):
    r = round(size * 2) / 2
    return r if abs(r - size) < .08 else round(size, 1)


# ---------------------------------------------------------------- 서식 등록

class Table(list):
    """같은 값은 한 번만 넣고 번호를 돌려준다."""

    def __init__(self, base=0):
        super().__init__()
        self.base, self.ids = base, {}

    def id(self, key):
        if key not in self.ids:
            self.ids[key] = len(self) + self.base
            self.append(key)
        return self.ids[key]


class Doc:
    def __init__(self):
        self.fonts, self.borders, self.chars, self.paras, self.tabs = Table(), Table(1), Table(), Table(), Table()
        self.pictures, self.count, self.z = {}, 1000, 0
        self.tables, self.tight, self.unresolved = 0, [], []
        self.fonts.id("함초롬바탕")
        self.fonts.id("함초롬돋움")
        self.borders.id((None,) * 5)
        self.borders.id(("fill none",) * 5)
        self.base_char = self.char()
        self.base_para = self.para("JUSTIFY", spacing=160)

    def new_id(self):
        self.count += 1
        return self.count

    def char(self, font="함초롬바탕", size=10, color="#000000", bold=False, under=None, strike=None, mark=None, ratio=100, gap=0,
             shadow=None):
        return self.chars.id((self.fonts.id(font), hu(size), color, bold, under, strike, mark, ratio, gap, shadow))

    def glyph_char(self, g):
        return self.char(g.font, half(g.size), g.color, g.bold, g.under, g.strike, g.mark, g.ratio, g.gap, g.shadow)

    def para(self, align="LEFT", left=0, indent=0, right=0, before=0, spacing=100, squeeze=False, tab=0):
        return self.paras.id((align, hu(left), hu(indent), hu(right), max(0, hu(before)), max(1, round(spacing)), squeeze, tab))

    def picture(self, pic):
        key = hashlib.sha256(pic.data).hexdigest()
        if key not in self.pictures:
            self.pictures[key] = (f"image{len(self.pictures) + 1}", pic.ext, pic.data)
        return self.pictures[key][0]


# ---------------------------------------------------------------- 글자 → 줄

class Line:
    def __init__(self, glyphs):
        self.glyphs = glyphs
        seen = [g for g in glyphs if g.u.strip()] or glyphs
        big = max(seen, key=lambda g: g.size)
        self.size, self.y = big.size, big.y
        self.x0, self.x1 = min(g.x for g in seen), max(g.x1 for g in seen)
        self.top = self.y - ASCENT * self.size
        self.bottom = self.top + self.size
        self.text = "".join(g.u for g in glyphs)
        self.trail = glyphs[-1].u == " "

    box = property(lambda s: Box(s.x0, s.top, s.x1, s.bottom))

    def body(self):
        """앞 빈칸을 뺀 글자."""
        k = next((n for n, g in enumerate(self.glyphs) if g.u.strip()), 0)
        return self.glyphs[k:]

    def first_word(self):
        width = 0
        for g in self.body():
            if g.u == " ":
                break
            width += g.w
        return width


def chains(glyphs, walls):
    """기준선이 같고 이어진 글자끼리. 크게 벌어진 곳과 세로선이 지나는 곳에서 끊는다."""
    out, run = [], []
    for g in glyphs:
        if run:
            p = run[-1]
            size = max(g.size, p.size)
            gap = g.x - p.x1
            near = abs(g.y - p.y) < min(.6 * min(g.size, p.size), 4) and -.75 * size < gap < size
            if not near or any(p.x1 - .12 * size <= x <= g.x + .12 * size and x > p.x + .5 * p.w and a < g.y - .4 * g.size < b
                               for x, a, b in walls):
                out.append(run)
                run = []
        run.append(g)
    if run:
        out.append(run)
    done = []
    for run in out:
        if any(g.u.strip() for g in run):
            fit_width(run)
            done.append(run)
    return done


def tight(steps, wide):
    """글자 사이 간격에서 낱말 사이로 벌어진 것을 뺀다(빈칸 글자가 없는 PDF)."""
    steps = sorted(steps)
    if len(steps) < 4 and steps and steps[0] > wide:       # "구 분" 처럼 한 칸 띄운 짧은 낱말
        return []
    return [s for s in steps if s < steps[0] + .15] if len(steps) < 40 else steps


def fit_width(run):
    """장평과 자간. 같은 글꼴이면 PDF 값을, 바꾼 글꼴이면 한글 글자 너비가 원본과 같아지는 자간을 쓴다."""
    k = 0
    while k < len(run):
        n = k
        while n < len(run) and (run[n].seq == run[k].seq or run[n].solo and run[k].solo and
                                (run[n].font, run[n].size, run[n].color, run[n].bold) == (run[k].font, run[k].size, run[k].color, run[k].bold)):
            n += 1
        part, g = run[k:n], run[k]
        em = HANGUL_EM.get(g.font, 1.0)
        hangul = [p for p in part if "가" <= p.u <= "힣"]
        steps = [(q.x - p.x) / p.size for p, q in zip(part, run[k + 1:n + 1]) if "가" <= p.u <= "힣" and q.x > p.x]
        if g.known:
            wide = sorted(p.w / p.size for p in hangul)
            ratio = wide[len(wide) // 2] / em if wide else 1
            ratio = max(50, min(200, round(ratio * 100))) if ratio < .985 or ratio > 1.02 else 100
            gaps = tight([(q.x - p.x1) / p.size for p, q in zip(part, run[k + 1:n + 1])
                          if p.u.strip() and (p.u.isascii() and p.u.isalnum() or "가" <= p.u <= "힣")], .2)
            gap = gaps[len(gaps) // 2] * 100 if gaps else 0
        else:
            ratio = 100
            steps = tight(steps, em + .2)
            gap = (steps[len(steps) // 2] - em) * 100 if steps else 0
        gap = max(-50, min(50, round(gap)))
        for p in part:
            p.ratio, p.gap = ratio, 0 if abs(gap) <= 1 else gap
        k = n


def make_lines(runs):
    """기준선이 같은 조각을 한 줄로 잇고 벌어진 만큼 빈칸을 넣는다."""
    rows = []
    for run in sorted(runs, key=lambda r: max(r, key=lambda g: g.size).y):
        big = max(run, key=lambda g: g.size)
        for row in reversed(rows[-6:]):
            if abs(row[0].y - big.y) < min(.33 * min(row[0].size, big.size), 4):
                row[1].append(run)
                break
        else:
            rows.append((big, [run]))
    lines = []
    for _big, parts in rows:
        parts.sort(key=lambda r: r[0].x)
        out = []
        for run in parts:
            for g in run:
                if out and g.x - out[-1].x1 - max(0, out[-1].gap) * g.size / 100 > .2 * g.size and (run[0] is g or out[-1].u.strip() and g.u.strip()):
                    p, gap = out[-1], g.x - out[-1].x1 - max(0, out[-1].gap) * g.size / 100
                    n = max(1, min(150, round(gap / (SPACE_EM * p.size))))
                    if n == 1 and (p.u == " " or g.u == " "):
                        n = 0
                    for i in range(n):
                        s = p.like(" ", p.x1 + (i + .02) * gap / n, gap / n * .9)
                        if p.under and p.under == g.under:
                            s.under = p.under
                        if p.mark and p.mark == g.mark:
                            s.mark = p.mark
                        out.append(s)
                out.append(g)
        lines.append(Line(out))
    return sorted(lines, key=lambda ln: ln.top)


def trimmed(glyphs):
    glyphs = list(glyphs)
    while len(glyphs) > 1 and glyphs[-1].u == " " and not glyphs[-1].under and not glyphs[-1].mark:
        glyphs.pop()
    return glyphs


def group_paragraphs(lines, edge, spaced):
    """줄바꿈된 줄을 한 문단으로. 다음 줄 첫 낱말이 앞 줄 끝에 들어갈 자리가 없었을 때만 잇는다."""
    out = []
    for ln in lines:
        if out:
            q, p = out[-1][0], out[-1][-1]
            pitch = ln.top - p.top
            left = q.x0 if len(out[-1]) == 1 else out[-1][1].x0
            aligned = ln.x0 >= q.x0 - 1.5 and (len(out[-1]) == 1 and ln.x0 - q.x0 < 6 * q.size or abs(ln.x0 - left) < 1.5)
            even = len(out[-1]) == 1 or abs(pitch - (p.top - out[-1][-2].top)) < .15 * p.size
            wide = p.x1 - q.x0 > .6 * (edge - q.x0)
            room = p.x1 + .3 * p.size + min(ln.first_word(), 12 * p.size) <= edge
            if spaced and not p.trail and room is False:
                room = p.x1 + 1.05 * p.size <= edge            # 글자 단위로 끊긴 줄
            if .9 * p.size < pitch < 2.4 * p.size and abs(ln.size - p.size) < .6 and aligned and even and wide and not room \
                    and not BULLET.match(ln.text):
                out[-1].append(ln)
                continue
        out.append([ln])
    return out


def alignment(ln, x0, x1):
    a, b = ln.x0 - x0, x1 - ln.x1
    if abs(a - b) < max(2.5, .02 * (x1 - x0)):
        return "CENTER"
    return "RIGHT" if b < .4 * a and b < 9 and a > 12 else "LEFT"


# ---------------------------------------------------------------- 표 찾기

def touching(prims):
    """맞닿은 선·채움끼리 묶는다. prims: Seg·Fill 목록 → [(Box, [것])]."""
    parent = list(range(len(prims)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    edges = []
    for i, p in enumerate(prims):
        b = p.box
        if isinstance(p, Seg):
            edges.append((b, i))
        else:
            edges += [(e, i) for e in (Box(b.x0, b.y0, b.x1, b.y0), Box(b.x0, b.y1, b.x1, b.y1),
                                       Box(b.x0, b.y0, b.x0, b.y1), Box(b.x1, b.y0, b.x1, b.y1))]
    edges.sort(key=lambda e: e[0].y0)
    live = []
    for b, i in edges:
        live = [e for e in live if e[0].y1 + 1.2 >= b.y0]
        for c, j in live:
            if root(i) != root(j) and b.meets(c, 1.2):
                parent[root(i)] = root(j)
        live.append((b, i))
    groups = {}
    for i, p in enumerate(prims):
        groups.setdefault(root(i), []).append(p)
    return [(union(p.box for p in g), g) for g in groups.values()]


def closed(box, prims):
    """box 의 네 쪽이 모두 다른 선으로 막혀 있나(표 칸 안에 있나)."""
    segs = [p for p in prims if isinstance(p, Seg)]

    def wall(way, side):
        lo, hi = (box.x0, box.x1) if way == "h" else (box.y0, box.y1)
        return any(s.way == way and side(s.at) and s.a <= lo + 1 and s.b >= hi - 1 for s in segs)
    return (wall("h", lambda v: v <= box.y0) and wall("h", lambda v: v >= box.y1)
            and wall("v", lambda v: v <= box.x0) and wall("v", lambda v: v >= box.x1))


def split_nested(groups):
    """(바깥 묶음, 안 묶음). 다른 표의 칸 안에 통째로 든 것이 안 묶음이다."""
    outer, inner = [], []
    for box, prims in groups:
        host = next((p for b, p in groups if p is not prims and box.inside(b, -.8) and closed(box, p)), None)
        (inner if host else outer).append((box, prims))
    return outer, inner


def gutters(lines, runs):
    """선 없이 나란히 놓인 글 단(세 줄 넘게 같은 자리가 비어 있음): [(위, 아래, [가를 x])]."""
    def gaps(ln):
        inside = sorted((min(g.x for g in r), max(g.x1 for g in r if g.u.strip())) for r in runs
                        if abs(max(r, key=lambda g: g.size).y - ln.y) < min(.33 * ln.size, 4))
        return [(a[1], b[0]) for a, b in zip(inside, inside[1:]) if b[0] - a[1] > 1.4 * ln.size]
    out, k = [], 0
    while k < len(lines):
        common, n = gaps(lines[k]), k + 1
        while common and n < len(lines) and lines[n].top - lines[n - 1].bottom < 2 * lines[n].size:
            both = [(max(a, c), min(b, d)) for a, b in common for c, d in gaps(lines[n]) if min(b, d) - max(a, c) > .8 * lines[n].size]
            if not both:
                break
            common, n = both, n + 1
        if common and n - k >= 3:
            out.append((lines[k].top, lines[n - 1].bottom, [(a + b) / 2 for a, b in common]))
            k = n
        else:
            k += 1
    return out or staggered(runs)


def staggered(runs):
    """줄 높이가 서로 다른 두 단. 어느 줄도 지나가지 않는 세로 틈의 왼쪽·오른쪽에 세 줄 넘게 이어진 글이 있을 때."""
    boxes = sorted((Line(r).box for r in runs), key=lambda b: b.y0)
    best = None
    for x in {round(b.x0 - 3) for b in boxes}:
        sides = ([], [])                                   # 왼쪽·오른쪽의 이어진 줄 묶음
        for b in boxes:
            for side, here in zip(sides, (b.x0 < x, b.x1 > x)):
                if not here:
                    continue
                if b.x0 < x < b.x1:
                    side.append([])
                elif side and side[-1] and b.y0 - side[-1][-1].y1 < 1.5 * b.h:
                    side[-1].append(b)
                else:
                    side.append([b])
        for left in sides[0]:
            for right in sides[1]:
                if len(left) < 3 or len(right) < 3:
                    continue
                a, b = union(left), union(right)
                if overlap(a, b, "y") > 2 * left[0].h and b.x0 - a.x1 > left[0].h and min(a.w, b.w) > 10 * left[0].h \
                        and (best is None or a.h + b.h > best[1] - best[0]):
                    best = min(a.y0, b.y0), max(a.y1, b.y1), [(a.x1 + b.x0) / 2]
    return [best] if best else []


def snap(values, tol):
    groups = []
    for v in sorted(values):
        if groups and v - groups[-1][-1] <= tol and v - groups[-1][0] <= 1.6 * tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [g[len(g) // 2] for g in groups]


def nearest(v, lines):
    return min(range(len(lines)), key=lambda i: abs(lines[i] - v))


def slot(v, lines):
    return next((i for i in range(len(lines) - 1) if v <= lines[i + 1]), len(lines) - 2)


class Block:
    """칸에 들어갈 것: 글 조각, 그림, 안쪽 표."""

    def __init__(self, box, runs=(), pics=(), prims=()):
        self.box, self.runs, self.pics, self.prims = box, list(runs), list(pics), list(prims)

    def add(self, b):
        self.box = self.box.join(b.box)
        self.runs += b.runs
        self.pics += b.pics
        self.prims += b.prims


def overlap(a, b, way):
    return min(a.y1, b.y1) - max(a.y0, b.y0) if way == "y" else min(a.x1, b.x1) - max(a.x0, b.x0)


def join_blocks(blocks):
    out = []
    for b in sorted(blocks, key=lambda b: (b.box.y0, b.box.x0)):
        out.append(Block(b.box, b.runs, b.pics, b.prims))
    again = True
    while again:
        again, done = False, []
        for b in out:
            for q in done:
                dy, dx = overlap(b.box, q.box, "y"), overlap(b.box, q.box, "x")
                text = b.runs and q.runs and not b.pics and not q.pics
                if dy > .2 * min(b.box.h, q.box.h) and dx > -6 or text and 0 <= -dy < 14 and dx > 0:
                    q.add(b)
                    again = True
                    break
            else:
                done.append(b)
        out = done
    return out


def one_column(blocks):
    """한 칸에 위에서 아래로 담을 수 있나: 서로 겹치지 않거나, 모두 글이고 같은 줄에 있다."""
    text = all(not b.pics and not b.prims for b in blocks)
    for i, a in enumerate(blocks):
        for b in blocks[i + 1:]:
            if overlap(a.box, b.box, "y") > 1 and not (text and abs(a.box.y0 - b.box.y0) < 4.2 and abs(a.box.y1 - b.box.y1) < 4.2):
                return False
    return True


class Cell:
    def __init__(self, j0, j1, i0, i1, blocks=()):
        self.j0, self.j1, self.i0, self.i1, self.blocks = j0, j1, i0, i1, list(blocks)
        self.look = None            # 격자를 줄이기 전 자리(테두리·바탕을 찾을 때)

    def copy(self, **kw):
        c = Cell(self.j0, self.j1, self.i0, self.i1)
        c.look = self.look
        for k, v in kw.items():
            setattr(c, k, v)
        return c


class Grid:
    """선과 채움에서 칸을 만든다."""

    def __init__(self, area, blocks, prims, cuts=()):
        self.segs = [p for p in prims if isinstance(p, Seg)]
        self.fills = sorted((p for p in prims if isinstance(p, Fill)), key=lambda f: f.seq)
        self.cuts = list(cuts)
        xs = [v for s in self.segs for v in ((s.at,) if s.way == "v" else (s.a, s.b))] + [v for f in self.fills for v in (f.box.x0, f.box.x1)]
        ys = [v for s in self.segs for v in ((s.at,) if s.way == "h" else (s.a, s.b))] + [v for f in self.fills for v in (f.box.y0, f.box.y1)]
        inner = union(b.box for b in blocks) if blocks else None
        if inner:
            if not xs or inner.x0 < min(xs) - 2:
                xs.append(max(area.x0, inner.x0 - 2) if inner.x0 >= area.x0 else inner.x0)
            if not xs or inner.x1 > max(xs) + 2:
                xs.append(min(area.x1, inner.x1 + 4) if inner.x1 <= area.x1 else inner.x1)
            if not ys or inner.y0 < min(ys) - 2:
                ys.append(inner.y0 - 1.5)
            if not ys or inner.y1 > max(ys) + 2:
                ys.append(inner.y1 + 1.5)
        self.xs, self.ys = snap(xs + self.cuts, 1.6), snap(ys, 1.5)
        if len(self.xs) == 1:
            self.xs.append(self.xs[0] + 3)
        if len(self.ys) == 1:                              # 표가 아니라 가로줄 하나
            self.ys.append(self.ys[0] + 2)
        self.blocks = blocks
        self.lay()
        self.cut_open_areas()
        self.cells = []
        self.make_cells()
        self.split_half_ruled()
        self.drop_unused()
        self.give_sizes()
        self.cells.sort(key=lambda c: (c.j0, c.i0))

    def lay(self):
        xs, ys = self.xs, self.ys
        nx, ny = len(xs) - 1, len(ys) - 1
        self.paint = [[None] * nx for _ in range(ny)]
        for f in self.fills:
            a, b, c, d = nearest(f.box.x0, xs), nearest(f.box.x1, xs), nearest(f.box.y0, ys), nearest(f.box.y1, ys)
            mark = f.color if isinstance(f.color, str) else (f.color, a, b, c, d)
            for j in range(c, d):
                for i in range(a, b):
                    self.paint[j][i] = None if mark == "#FFFFFF" else mark
        self.v, self.h = {}, {}
        for s in self.segs:
            lines, walls, across = (xs, self.v, ys) if s.way == "v" else (ys, self.h, xs)
            at = nearest(s.at, lines)
            for k in range(len(across) - 1):
                if min(s.b, across[k + 1]) - max(s.a, across[k]) > .55 * (across[k + 1] - across[k]):
                    key = (k, at) if s.way == "v" else (at, k)
                    if key not in walls or s.width >= walls[key].width:
                        walls[key] = s
        virtual = {nearest(x, xs) for x in self.cuts}
        self.label, self.areas = [[-1] * nx for _ in range(ny)], []
        for j in range(ny):
            for i in range(nx):
                if self.label[j][i] >= 0:
                    continue
                n, todo, area = len(self.areas), [(j, i)], []
                self.label[j][i] = n
                while todo:
                    y, x = todo.pop()
                    area.append((y, x))
                    for yy, xx, wall in ((y, x + 1, (y, x + 1) in self.v or x + 1 in virtual), (y, x - 1, (y, x) in self.v or x in virtual),
                                         (y + 1, x, (y + 1, x) in self.h), (y - 1, x, (y, x) in self.h)):
                        if 0 <= yy < ny and 0 <= xx < nx and not wall and self.label[yy][xx] < 0 and self.paint[yy][xx] == self.paint[y][x]:
                            self.label[yy][xx] = n
                            todo.append((yy, xx))
                self.areas.append(area)
        self.inside = {}
        for b in self.blocks:
            self.inside.setdefault(self.label[slot(b.box.cy, ys)][slot(b.box.cx, xs)], []).append(b)

    @staticmethod
    def bounds(area):
        js, is_ = [c[0] for c in area], [c[1] for c in area]
        return min(js), max(js), min(is_), max(is_)

    def is_box(self, area):
        j0, j1, i0, i1 = self.bounds(area)
        return len(area) == (j1 - j0 + 1) * (i1 - i0 + 1)

    def cut_open_areas(self):
        """막힌 칸 하나에 나란한 내용이 있으면 그 사이에 보이지 않는 격자선을 더한다."""
        cx, cy = [], []
        for n, blocks in self.inside.items():
            groups = join_blocks(blocks)
            if self.is_box(self.areas[n]) and one_column(groups):
                continue
            for a in groups:
                for b in groups:
                    if a is b:
                        continue
                    if overlap(a.box, b.box, "y") > 0 and b.box.x0 >= a.box.x1 - 1:
                        cx.append((a.box.x1 + b.box.x0) / 2)
                    if overlap(a.box, b.box, "x") > 0 and -.5 <= b.box.y0 - a.box.y1 < 60:
                        cy.append((a.box.y1 + b.box.y0) / 2)
        for lines, extra in ((self.xs, cx), (self.ys, cy)):
            for v in sorted(extra):
                if all(abs(v - k) > 5 for k in lines):
                    lines.append(v)
                    lines.sort()
        if cx or cy:
            self.lay()

    def make_cells(self):
        for n, area in enumerate(self.areas):
            blocks = self.inside.get(n, [])
            groups = join_blocks(blocks)
            if self.is_box(area) and (len(groups) <= 1 or one_column(groups)):
                self.cells.append(Cell(*self.bounds(area), blocks))
                continue
            free, owner = set(area), {}
            made = []
            for b in groups:
                j0, j1 = slot(b.box.y0 + min(2, .3 * b.box.h), self.ys), slot(b.box.y1 - min(2, .3 * b.box.h), self.ys)
                i0, i1 = slot(b.box.x0 + min(3, .2 * b.box.w), self.xs), slot(b.box.x1 - min(3, .2 * b.box.w), self.xs)
                if not all((j, i) in set(area) for j in range(j0, j1 + 1) for i in range(i0, i1 + 1)):
                    j0 = j1 = slot(b.box.cy, self.ys)
                    i0 = i1 = slot(b.box.cx, self.xs)
                want = [(j, i) for j in range(j0, j1 + 1) for i in range(i0, i1 + 1)]
                taken = next((owner[c] for c in want if c in owner), None)
                if taken is not None:
                    taken.blocks.append(b)
                    continue
                cell = Cell(j0, j1, i0, i1, [b])
                made.append(cell)
                for c in want:
                    owner[c] = cell
                    free.discard(c)
            for c in made:
                self.stretch(c, free)
            self.cells += made
            while free:                                    # 남은 자리는 빈 칸으로
                j, i = min(free)
                c = Cell(j, j, i, i)
                free.discard((j, i))
                self.stretch(c, free)
                self.cells.append(c)

    def stretch(self, c, free):
        again = True
        while again:
            again = False
            for side in ("i1", "i0", "j1", "j0"):
                step = 1 if side.endswith("1") else -1
                at = getattr(c, side)
                if side[0] == "i":
                    new = [(j, at + step) for j in range(c.j0, c.j1 + 1)]
                    wall = any((j, max(at, at + step)) in self.v for j in range(c.j0, c.j1 + 1))
                else:
                    new = [(at + step, i) for i in range(c.i0, c.i1 + 1)]
                    wall = any((max(at, at + step), i) in self.h for i in range(c.i0, c.i1 + 1))
                if not wall and all(k in free for k in new):
                    setattr(c, side, at + step)
                    free.difference_update(new)
                    again = True

    def split_half_ruled(self):
        """한 변에 선이 일부만 있으면 선이 끝나는 곳에서 칸을 나눈다(한글은 한 변에 선 하나만 준다)."""
        todo, self.cells = self.cells, []
        while todo:
            c, cut = todo.pop(), None
            for way, lines, sides, lo, hi, walls in (("x", self.xs, (c.j0, c.j1 + 1), c.i0, c.i1, self.h),
                                                     ("y", self.ys, (c.i0, c.i1 + 1), c.j0, c.j1, self.v)):
                for side in sides:
                    ruled = [((side, k) if way == "x" else (k, side)) in walls for k in range(lo, hi + 1)]
                    for k in range(lo + 1, hi + 1):
                        if cut is None and ruled[k - lo] != ruled[k - lo - 1] and not any(
                                getattr(b.box, way + "0") + 1 < lines[k] < getattr(b.box, way + "1") - 1 for b in c.blocks):
                            cut = way, k, lines[k]
            if cut is None:
                self.cells.append(c)
                continue
            way, k, at = cut
            first = [b for b in c.blocks if (b.box.cx if way == "x" else b.box.cy) < at]
            rest = [b for b in c.blocks if b not in first]
            todo += ([Cell(c.j0, c.j1, c.i0, k - 1, first), Cell(c.j0, c.j1, k, c.i1, rest)] if way == "x" else
                     [Cell(c.j0, k - 1, c.i0, c.i1, first), Cell(k, c.j1, c.i0, c.i1, rest)])

    def drop_unused(self):
        """아무 칸도 쓰지 않는 격자선을 지운다. 남기면 크기를 정할 수 없는 행·열이 생긴다."""
        self.all_xs, self.all_ys = self.xs, self.ys
        ys = sorted({c.j0 for c in self.cells} | {c.j1 + 1 for c in self.cells})
        xs = sorted({c.i0 for c in self.cells} | {c.i1 + 1 for c in self.cells})
        for c in self.cells:
            c.look = (c.j0, c.j1, c.i0, c.i1)
            c.j0, c.j1, c.i0, c.i1 = ys.index(c.j0), ys.index(c.j1 + 1) - 1, xs.index(c.i0), xs.index(c.i1 + 1) - 1
        self.xs, self.ys = [self.all_xs[i] for i in xs], [self.all_ys[j] for j in ys]
        self.old_xs, self.old_ys = xs, ys

    def give_sizes(self):
        """행·열마다 합치지 않은 칸이 하나는 있어야 크기가 정해진다. 없으면 합친 칸 하나를 선 없이 나눈다."""
        self.lost = []
        for lo, hi, lines, way in (("j0", "j1", self.ys, "y"), ("i0", "i1", self.xs, "x")):
            for n in range(len(lines) - 1):
                if any(getattr(c, lo) == getattr(c, hi) == n for c in self.cells):
                    continue
                choice = []
                for c in self.cells:
                    if not getattr(c, lo) <= n <= getattr(c, hi):
                        continue
                    for a, b in ((getattr(c, lo), n - 1), (n, n), (n + 1, getattr(c, hi))):
                        if a <= b and all(getattr(k.box, way + "0") >= lines[a] - 1 and getattr(k.box, way + "1") <= lines[b + 1] + 1
                                          for k in c.blocks):
                            choice.append((len(c.blocks) > 0, getattr(c, hi) - getattr(c, lo), id(c), c, (a, b)))
                            break
                if not choice:
                    self.lost.append(("행" if way == "y" else "열", n + 1))
                    continue
                _t, _s, _i, c, home = min(choice, key=lambda k: k[:3])
                self.cells.remove(c)
                for a, b in ((getattr(c, lo), n - 1), (n, n), (n + 1, getattr(c, hi))):
                    if a <= b:
                        self.cells.append(c.copy(**{lo: a, hi: b, "blocks": c.blocks if (a, b) == home else []}))

    def border(self, c):
        """(왼, 오른, 위, 아래, 바탕)."""
        j0, j1 = self.old_ys[c.j0], self.old_ys[c.j1 + 1] - 1
        i0, i1 = self.old_xs[c.i0], self.old_xs[c.i1 + 1] - 1

        def side(keys, walls):
            found = [walls.get(k) for k in keys]
            if None in found:
                return None
            s = max(found, key=lambda s: s.width)
            return s.style, line_mm(s.width), s.color
        paint = self.paint[j0][i0]
        return (side([(j, i0) for j in range(j0, j1 + 1)], self.v), side([(j, i1 + 1) for j in range(j0, j1 + 1)], self.v),
                side([(j0, i) for i in range(i0, i1 + 1)], self.h), side([(j1 + 1, i) for i in range(i0, i1 + 1)], self.h),
                paint[0] if isinstance(paint, tuple) else paint)


# ---------------------------------------------------------------- HWPX 조각

class Writer:
    """한 쪽의 내용을 문단 목록으로 만든다."""

    def __init__(self, doc, page, spaced):
        self.doc, self.page, self.spaced = doc, page, spaced
        self.floats, self.scale, self.depth = [], 1, 0

    def p(self, inner, para):
        return (f'<hp:p id="{self.doc.new_id()}" paraPrIDRef="{para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f"{inner}</hp:p>")

    def empty(self, size=1.0):
        return self.p(f'<hp:run charPrIDRef="{self.doc.char(size=size)}"/>', self.doc.para())

    def runs(self, glyphs):
        out, last, text = [], None, ""
        for g in list(glyphs) + [None]:
            ref = self.doc.glyph_char(g) if g else None
            if ref != last and text:
                out.append(f'<hp:run charPrIDRef="{last}"><hp:t>{escape(text)}</hp:t></hp:run>')
                text = ""
            last = ref
            text += g.u if g else ""
        return "".join(out)

    def picture(self, pic, w, h, place=None):
        doc = self.doc
        doc.z += 1
        w, h, i = max(1, hu(w)), max(1, hu(h)), doc.new_id()
        if place is None:
            wrap, pos = "TOP_AND_BOTTOM", ('treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
                                           'vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"')
        else:
            wrap, pos = place, ('treatAsChar="0" affectLSpacing="0" flowWithText="0" allowOverlap="1" holdAnchorAndSO="0" vertRelTo="PAPER" '
                                f'horzRelTo="PAPER" vertAlign="TOP" horzAlign="LEFT" vertOffset="{hu(pic.box.y0)}" horzOffset="{hu(pic.box.x0)}"')
        one = 'e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"'
        rotated = next((t for t, b in self.page.rotated if abs(b.x0 - pic.box.x0) < 2 and abs(b.y0 - pic.box.y0) < 2), None)
        note = f"돌려 쓴 글: {rotated}" if rotated else f"PDF {self.page.number}쪽에서 옮긴 그림"
        return (f'<hp:pic id="{i}" zOrder="{doc.z}" numberingType="PICTURE" textWrap="{wrap}" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" '
                f'href="" groupLevel="0" instid="{i + 500000}" reverse="0"><hp:offset x="0" y="0"/><hp:orgSz width="{w}" height="{h}"/>'
                f'<hp:curSz width="{w}" height="{h}"/><hp:flip horizontal="0" vertical="0"/><hp:rotationInfo angle="0" centerX="{w // 2}" '
                f'centerY="{h // 2}" rotateimage="1"/><hp:renderingInfo><hc:transMatrix {one}/><hc:scaMatrix {one}/><hc:rotMatrix {one}/>'
                f'</hp:renderingInfo><hc:img binaryItemIDRef="{doc.picture(pic)}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/>'
                f'<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{w}" y="0"/><hc:pt2 x="{w}" y="{h}"/><hc:pt3 x="0" y="{h}"/></hp:imgRect>'
                f'<hp:imgClip left="0" right="{w}" top="0" bottom="{h}"/><hp:inMargin left="0" right="0" top="0" bottom="0"/>'
                f'<hp:imgDim dimwidth="{w}" dimheight="{h}"/><hp:effects/><hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" '
                f'heightRelTo="ABSOLUTE" protect="0"/><hp:pos {pos}/><hp:outMargin left="0" right="0" top="0" bottom="0"/>'
                f'<hp:shapeComment>{escape(note)}</hp:shapeComment></hp:pic>')

    def text(self, lines, area, before, spacing, align):
        doc, q = self.doc, lines[0]
        x0, x1 = area.x0, area.x1
        if len(lines) == 1:
            dots = re.search(r"[·.…‥]{8,}", q.text)
            if dots and q.text[dots.end():].strip():        # 목차: 점선 탭
                a, z = dots.span()
                pos = max(1, hu(q.x1 - x0))
                g = q.glyphs[a]
                tail = [k for k in q.glyphs[z:] if k.u != " "]
                return self.p(self.runs(trimmed(q.glyphs[:a])) + f'<hp:run charPrIDRef="{doc.char(g.font, half(g.size), g.color)}"><hp:t> '
                              f'<hp:tab width="{max(1, hu(q.x1 - g.x))}" leader="3" type="2"/> </hp:t></hp:run>' + self.runs(tail),
                              doc.para("LEFT", max(0, q.x0 - x0), 0, 0, before, spacing, False, 3 + doc.tabs.id(pos)))
            glyphs = trimmed(q.body())
            tight = q.x1 - q.x0 > x1 - x0 - (2.5 if align == "LEFT" else .9) * q.size or align == "LEFT" and q.x1 > x1 - 2.5 * q.size
            over = min(0, x1 - q.x1 - 1) if q.x1 > x1 - .6 else 0
            if align == "CENTER":
                side = min(0, (x1 - x0 - (q.x1 - q.x0) - 1) / 2) if tight else 0
                return self.p(self.runs(glyphs), doc.para("CENTER", side, 0, side, before, spacing, tight))
            if align == "RIGHT":
                return self.p(self.runs(glyphs), doc.para("RIGHT", 0, 0, x1 - q.x1, before, spacing, tight))
            return self.p(self.runs(glyphs), doc.para("LEFT", max(0, q.x0 - x0), 0, over, before, spacing, tight))
        glyphs = []
        for ln, after in zip(lines, lines[1:] + [None]):
            part = trimmed(ln.body())
            if after and (ln.trail or not self.spaced):
                last = part[-1]
                part.append(last.like(" ", last.x1, .3 * last.size))
                part[-1].ratio, part[-1].gap = last.ratio, last.gap
            glyphs += part
        edge = max(ln.x1 for ln in lines)
        right = x1 - edge - .35 * q.size
        full = sum(abs(ln.x1 - edge) < 1 for ln in lines[:-1]) >= max(1, len(lines) - 1) * .7
        hang = lines[1].x0 - q.x0
        return self.p(self.runs(glyphs), doc.para("JUSTIFY" if full else "LEFT", max(0, q.x0 - x0), -hang if abs(hang) > .8 else 0,
                                                  right if right < 0 or right > q.size else 0, before, spacing))

    # ------------------------------------------------------------ 배치

    def flow(self, area, runs, prims, pics, in_cell=False):
        """area 안의 것을 위에서 아래로. (문단 목록, 첫 문단 앞 빈 높이, 끝난 y)."""
        self.depth += 1
        groups, _inner = split_nested(touching(prims)) if prims else ([], [])
        bands = []                                         # [위, 아래, 가를 x]
        for box, _g in groups:
            bands.append([box.y0, box.y1, []])
        lines = make_lines(runs)
        if self.depth < MAX_DEPTH:
            open_lines = [ln for ln in lines if not any(b[0] - 1 < (ln.top + ln.bottom) / 2 < b[1] + 1 for b in bands)]
            for top, bottom, cuts in gutters(open_lines, runs):
                bands.append([top, bottom, cuts])
        alone, boxed = [], []                              # 홀로 놓인 그림, 표 안 그림
        for pic in pics:
            b = pic.box
            band = next((k for k in bands if min(k[1], b.y1) - max(k[0], b.y0) > .5 * b.h), None)
            beside = any(min(ln.bottom, b.y1) - max(ln.top, b.y0) > .45 * ln.size for ln in lines)
            other = any(q is not pic and overlap(q.box, b, "y") > 0 for q in pics)
            if band is None and not beside and not other and b.x0 >= area.x0 - 2 and b.x1 <= area.x1 + 2:
                alone.append(pic)
            elif band is not None and not self.has_text(b):
                boxed.append(pic)
            else:
                self.float(pic)
        bands.sort(key=lambda k: k[0])
        merged = []
        for k in bands:
            if merged and k[0] < merged[-1][1] - .8:
                merged[-1][1] = max(merged[-1][1], k[1])
                merged[-1][2] += k[2]
            else:
                merged.append(k)
        inside, body = {}, []
        for run in runs:
            ln = Line(run)
            mid = (ln.top + ln.bottom) / 2
            k = next((n for n, b in enumerate(merged) if b[0] - 1 < mid < b[1] + 1), None)
            (body if k is None else inside.setdefault(k, [])).append(run)
        lines = make_lines(body)
        edge = max([ln.x1 for ln in lines], default=area.x1)
        if in_cell:
            edge = max(edge, area.x1 - 7)
        paras = group_paragraphs(lines, edge, self.spaced)
        align = self.alignments(paras, area, in_cell)
        items = [(p[0].top, p[-1].bottom, "text", p) for p in paras] + [(q.box.y0, q.box.y1, "pic", q) for q in alone]
        items += [(b[0], b[1], "table", n) for n, b in enumerate(merged)]
        items.sort(key=lambda i: i[0])
        out, lead, y = [], 0, area.y0
        for n, (top, bottom, kind, what) in enumerate(items):
            before = max(0, top - y)
            if n == 0:
                lead, before = before, 0
            following = items[n + 1] if n + 1 < len(items) else None
            if kind == "text":
                size = half(what[-1].size)
                if len(what) > 1:
                    spacing = round((what[1].top - what[0].top) / size * 100)
                elif following is None:
                    spacing = 100
                else:
                    spacing = int((following[0] - top) / size * 100)
                    spacing = max(40, spacing if spacing <= 205 else 160)
                    if following[2] != "text":
                        spacing = min(spacing, 130)
                if self.scale < 1:
                    spacing = spacing if following is None and len(what) == 1 else int(spacing * self.scale)
                    before = 0
                out.append(self.text(what, area, before, spacing, align[id(what)]))
                y = max(y, top) + size * spacing / 100 * len(what)
            elif kind == "pic":
                w, h = what.box.w, what.box.h
                if in_cell and h > area.y1 - max(y, top):
                    small = max(3, area.y1 - max(y, top)) / h
                    w, h = w * small, h * small
                centered = abs(what.box.cx - area.cx) < 2
                out.append(self.p(f'<hp:run charPrIDRef="{self.doc.char(size=1)}">{self.picture(what, min(w, area.w), h)}<hp:t/></hp:run>',
                                  self.doc.para("CENTER" if centered else "LEFT", 0 if centered else max(0, what.box.x0 - area.x0), 0, 0, before)))
                y = max(y, top) + h
            else:
                own = [p for p in prims if p.box.y0 >= top - .6 and p.box.y1 <= bottom + .6]
                mine = [q for q in boxed if top - 1 <= q.box.cy <= bottom + 1]
                xml, height, left = self.table(area, inside.get(what, []), own, mine, merged[what][2])
                out.append(self.p(f'<hp:run charPrIDRef="{self.doc.char(size=1)}">{xml}<hp:t/></hp:run>',
                                  self.doc.para("LEFT", left, 0, 0, before)))
                y = max(y, top) + height
        self.depth -= 1
        return out, lead, y

    def float(self, pic):
        """글과 겹치거나 나란한 그림은 종이 자리에 그대로 띄운다."""
        self.floats.append((pic, "BEHIND_TEXT" if self.has_text(pic.box) else "IN_FRONT_OF_TEXT"))

    def has_text(self, box):
        return any(box.x0 < g.mid < box.x1 and box.y0 < g.y - .35 * g.size < box.y1 for g in self.page.glyphs if g.u.strip())

    @staticmethod
    def alignments(paras, area, in_cell):
        kinds = [alignment(p[0], area.x0, area.x1) if len(p) == 1 else "LEFT" for p in paras]
        marks = [bool(BULLET.match(p[0].text)) for p in paras]
        if in_cell:
            left = [p[0].x0 for p in paras]
            if len(paras) > 1 and max(left) - min(left) < 2.5 and not all(k == "CENTER" for k in kinds):
                kinds = ["LEFT"] * len(kinds)
            if marks and marks[0] and paras[0][0].x0 - area.x0 < 14:
                kinds[0] = "LEFT" if len(kinds) == 1 and paras[0][0].box.w > .7 * area.w or "LEFT" in kinds[1:] else kinds[0]
        else:
            for n, p in enumerate(paras):
                gap = p[0].x0 - area.x0
                if kinds[n] == "CENTER" and gap < 45 or kinds[n] == "RIGHT" and gap < .3 * area.w or marks[n] and kinds[n] != "CENTER":
                    kinds[n] = "LEFT"
        return {id(p): k for p, k in zip(paras, kinds)}

    def table(self, area, runs, prims, pics, cuts):
        doc = self.doc
        outer, inner = split_nested(touching(prims)) if prims else ([], [])
        blocks = []
        for run in runs:
            ln = Line(run)
            blocks.append(Block(Box(ln.x0 + .8, ln.top + .12 * ln.size, max(ln.x1 - .8, ln.x0 + 1), ln.bottom - .12 * ln.size), [run]))
        nested = []
        for box, group in sorted(inner, key=lambda k: -k[0].w * k[0].h):     # 안의 안에 든 것은 바깥 것에 붙인다
            host = next((k for k in nested if box.inside(k.box, .5)), None)
            if host:
                host.prims += group
            else:
                nested.append(Block(box, prims=group))
        blocks += [Block(q.box, pics=[q]) for q in pics]
        grid = Grid(area, blocks + nested, [p for _b, g in outer for p in g], cuts)
        for kind, n in grid.lost:
            doc.unresolved.append({"page": self.page.number, "table": doc.tables + 1, "line": f"{n}번째 {kind}"})
        xs, ys, rows = grid.xs, grid.ys, {}
        for c in grid.cells:
            room = Box(xs[c.i0], ys[c.j0], xs[c.i1 + 1], ys[c.j1 + 1])
            content, top, valign = self.cell(room, c.blocks)
            rows.setdefault(c.j0, []).append(
                f'<hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="{doc.borders.id(grid.border(c))}">'
                f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="{valign}" linkListIDRef="0" linkListNextIDRef="0" '
                f'textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">{content}</hp:subList><hp:cellAddr colAddr="{c.i0}" rowAddr="{c.j0}"/>'
                f'<hp:cellSpan colSpan="{c.i1 - c.i0 + 1}" rowSpan="{c.j1 - c.j0 + 1}"/><hp:cellSz width="{hu(room.x1) - hu(room.x0)}" '
                f'height="{hu(room.y1) - hu(room.y0)}"/><hp:cellMargin left="0" right="0" top="{hu(top)}" bottom="0"/></hp:tc>')
        doc.tables += 1
        doc.z += 1
        n_rows = len(ys) - 1
        xml = (f'<hp:tbl id="{doc.new_id()}" zOrder="{doc.z}" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" '
               f'dropcapstyle="None" pageBreak="CELL" repeatHeader="0" rowCnt="{n_rows}" colCnt="{len(xs) - 1}" cellSpacing="0" '
               f'borderFillIDRef="1" noAdjust="0"><hp:sz width="{hu(xs[-1]) - hu(xs[0])}" widthRelTo="ABSOLUTE" height="{hu(ys[-1]) - hu(ys[0])}" '
               'heightRelTo="ABSOLUTE" protect="0"/><hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
               'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
               '<hp:outMargin left="0" right="0" top="0" bottom="0"/><hp:inMargin left="0" right="0" top="0" bottom="0"/>'
               + "".join("<hp:tr>" + "".join(rows.get(j, [])) + "</hp:tr>" for j in range(n_rows)) + "</hp:tbl>")
        return xml, ys[-1] - ys[0], max(0, xs[0] - area.x0)

    def cell(self, room, blocks):
        """(칸 안 XML, 위 여백, 세로 맞춤)."""
        runs, prims = [r for b in blocks for r in b.runs], [p for b in blocks for p in b.prims]
        pics = []
        for pic in (q for b in blocks for q in b.pics):
            if pic.box.inside(room, 4):
                pics.append(pic)
            else:
                self.float(pic)
        if not runs and not prims and not pics:
            return self.empty(), 0, "CENTER"
        old, floats = self.scale, len(self.floats)
        out, lead, end = self.flow(room, runs, prims, pics, True)
        natural = end - room.y0 - lead
        for scale in (.985, .93, .85):                     # 글이 칸보다 높으면 줄 간격을 줄인다
            if end - room.y0 - lead <= room.h + .3 or prims or pics:
                break
            del self.floats[floats:]
            self.scale = scale * room.h / natural
            out, lead, end = self.flow(room, runs, prims, [], True)
        self.scale = old
        height = end - room.y0 - lead
        below = room.h - lead - height
        if height > room.h + .3:
            self.doc.tight.append({"page": self.page.number, "text": Line(runs[0]).text.strip()[:30] if runs else ""})
        if abs(lead - below) <= 2.8:
            return "".join(out), 0, "CENTER"
        return "".join(out), max(0, min(lead, room.h - height)), "TOP"


# ---------------------------------------------------------------- 쪽·구역

def take_page_numbers(pages):
    """쪽마다 같은 자리에서 1씩 느는 숫자를 떼어 page.footer 에 둔다: (번호, 앞, 뒤, 줄, 'footer'|'header')."""
    found = []
    for page in pages:
        for ln in make_lines(chains(page.glyphs, [])):
            m = PAGE_NUMBER.fullmatch(ln.text)
            where = "footer" if ln.y > .85 * page.h else "header" if ln.y < .12 * page.h else None
            if m and where:
                found.append((page, int(m.group(2)), m, ln, where))
    for item in found:
        page, n, m, ln, where = item
        dashed = m.group(1).strip() and m.group(3).strip()
        same = [o for o in found if o[0] is not page and o[1] - n == o[0].number - page.number and o[4] == where
                and abs((o[0].h - o[3].y) - (page.h - ln.y) if where == "footer" else o[3].y - ln.y) < 4]
        last = ln.y > .92 * page.h or ln.y < .06 * page.h
        if page.footer is None and (same or dashed or n == page.number and last and len(pages) == 1):
            ids = {id(g) for g in ln.glyphs}
            page.glyphs = [g for g in page.glyphs if id(g) not in ids]
            page.footer = (n, m.group(1), m.group(3), ln, where)


def bounds(page):
    paper = Box(0, 0, page.w, page.h)
    boxes = [Box(g.x, g.y - ASCENT * g.size, g.x1, g.y + .15 * g.size) for g in page.glyphs if g.u.strip()]
    boxes += [s.box for s in page.segs] + [f.box for f in page.fills]
    boxes += [p.box for p in page.pics if p.box.w * p.box.h < .9 * page.w * page.h]
    boxes = [b.cut(paper) for b in boxes if b.meets(paper)]
    return union(boxes)


def split_sections(pages):
    out = []
    for page in pages:
        last = out[-1][-1] if out else None
        same = last and abs(last.w - page.w) < 1 and abs(last.h - page.h) < 1 and bool(last.footer) == bool(page.footer)
        if same and page.footer:
            same = page.footer[0] == last.footer[0] + 1 and page.footer[4] == last.footer[4] \
                and abs(page.footer[3].box.cx - last.footer[3].box.cx) < 25
        if same:
            out[-1].append(page)
        else:
            out.append([page])
    return out


def section_xml(doc, pages, spaced):
    first = pages[0]
    w, h = first.w, first.h
    boxes = [b for b in map(bounds, pages) if b]
    area = union(boxes) or Box(50, 50, w - 50, h - 50)
    area = Box(max(0, area.x0), max(0, area.y0), min(w, area.x1 + 1.5), min(h, area.y1))
    foot, floor, ceiling = first.footer, h - 14, 0
    if foot:
        tops = [p.footer[3] for p in pages]
        if foot[4] == "footer":
            floor = min(ln.top for ln in tops) - 1
        else:
            ceiling = max(ln.bottom for ln in tops)
    # 글꼴이 달라 조금 길어져도 다음 쪽으로 넘치지 않게 아래에 두 줄쯤 남긴다
    area.y1 = max(area.y1 + .5, min(area.y1 + 28, floor))
    note = "".join(
        f'<hp:{t}><hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/><hp:noteLine length="-1" type="SOLID" '
        f'width="0.12 mm" color="#000000"/><hp:noteSpacing betweenNotes="283" belowLine="567" aboveLine="850"/><hp:numbering type="CONTINUOUS" '
        f'newNum="1"/><hp:placement place="{place}" beneathText="0"/></hp:{t}>'
        for t, place in (("footNotePr", "EACH_COLUMN"), ("endNotePr", "END_OF_DOCUMENT")))
    top, bottom, head_h, foot_h = area.y0, h - area.y1, 0, 0
    if foot and foot[4] == "footer":
        edge = min(h, max(p.footer[3].bottom for p in pages))
        bottom, foot_h = h - edge, max(1, edge - area.y1)
    elif foot:
        edge = min(p.footer[3].top for p in pages)
        top, head_h = max(0, edge), max(ceiling - edge, area.y0 - edge)
    wide = w > h
    paper = (h, w) if wide else (w, h)
    setup = (
        '<hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" tabStopVal="4000" tabStopUnit="HWPUNIT" '
        'outlineShapeIDRef="1" memoShapeIDRef="0" textVerticalWidthHead="0" masterPageCnt="0"><hp:grid lineGrid="0" charGrid="0" '
        f'wonggojiFormat="0"/><hp:startNum pageStartsOn="BOTH" page="{foot[0] if foot else 0}" pic="0" tbl="0" equation="0"/>'
        '<hp:visibility hideFirstHeader="0" hideFirstFooter="0" hideFirstMasterPage="0" border="SHOW_ALL" fill="SHOW_ALL" hideFirstPageNum="0" '
        'hideFirstEmptyLine="0" showLineNumber="0"/><hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/>'
        f'<hp:pagePr landscape="{"NARROWLY" if wide else "WIDELY"}" width="{round(paper[0] * 100)}" height="{round(paper[1] * 100)}" '
        f'gutterType="LEFT_ONLY"><hp:margin header="{hu(head_h)}" footer="{hu(foot_h)}" gutter="0" left="{hu(area.x0)}" '
        f'right="{hu(w - area.x1)}" top="{hu(top)}" bottom="{hu(bottom)}"/></hp:pagePr>{note}'
        + "".join(f'<hp:pageBorderFill type="{t}" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER">'
                  '<hp:offset left="1417" right="1417" top="1417" bottom="1417"/></hp:pageBorderFill>' for t in ("BOTH", "EVEN", "ODD"))
        + '</hp:secPr><hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/></hp:ctrl>')
    writer = Writer(doc, first, spaced)
    if foot:
        _n, before, after, ln, where = foot
        g = next(g for g in ln.glyphs if g.u.isdigit())
        ref = doc.glyph_char(g)
        gap = ln.box.cx - area.cx
        kind = "CENTER" if abs(gap) < 25 else "RIGHT" if gap > 0 else "LEFT"
        para = doc.para(kind, max(0, ln.x0 - area.x0) if kind == "LEFT" else 0, 0, max(0, area.x1 - ln.x1) if kind == "RIGHT" else 0)

        def bit(text):
            return f'<hp:run charPrIDRef="{ref}"><hp:t>{escape(text)}</hp:t></hp:run>' if text else ""
        number = (f'<hp:run charPrIDRef="{ref}"><hp:ctrl><hp:autoNum num="1" numType="PAGE"><hp:autoNumFormat type="DIGIT" userChar="" '
                  'prefixChar="" suffixChar="" supscript="0"/></hp:autoNum></hp:ctrl></hp:run>')
        setup += (f'<hp:ctrl><hp:{where} id="{doc.new_id()}" applyPageType="BOTH"><hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" '
                  f'vertAlign="{"BOTTOM" if where == "footer" else "TOP"}" linkListIDRef="0" linkListNextIDRef="0" textWidth="{hu(area.w)}" '
                  f'textHeight="{hu(foot_h or head_h)}" hasTextRef="0" hasNumRef="0">{writer.p(bit(before) + number + bit(after), para)}'
                  f"</hp:subList></hp:{where}></hp:ctrl>")
    body = []
    for n, page in enumerate(pages):
        body += page_xml(doc, page, area, spaced, setup if n == 0 else None)
    return "".join(body)


def page_xml(doc, page, area, spaced, setup):
    writer = Writer(doc, page, spaced)
    walls = [(s.at, s.a, s.b) for s in page.segs if s.way == "v"] + [(x, f.box.y0, f.box.y1) for f in page.fills for x in (f.box.x0, f.box.x1)]
    out, lead, _end = writer.flow(area, chains(page.glyphs, walls), page.segs + page.fills, page.pics)
    space = []
    while lead > 1:                                        # 쪽 첫머리 간격은 문단 간격으로 줄 수 없어 빈 줄로 띄운다
        size = round(min(lead, 40), 1)
        space.append(writer.empty(size))
        lead -= size
    out = space + out or [writer.empty()]
    extra = "".join(writer.picture(pic, pic.box.w, pic.box.h, place) for pic, place in writer.floats)
    if setup or extra:
        run = f'<hp:run charPrIDRef="{doc.char(size=1)}">{setup or ""}{extra}</hp:run>'
        out[0] = re.sub(r"^(<hp:p [^>]*>)", lambda m: m.group(1) + run, out[0], count=1)
    if not setup:
        out[0] = out[0].replace('pageBreak="0"', 'pageBreak="1"', 1)
    return out


# ---------------------------------------------------------------- header.xml·패키지

def header_xml(doc, text, sections):
    def swap(name, items):
        nonlocal text
        body = f'<hh:{name} itemCnt="{len(items)}">{"".join(items)}</hh:{name}>'
        text = re.sub(rf"<hh:{name}[ >].*?</hh:{name}>", lambda _m: body, text, count=1, flags=re.S)

    def same(value):
        return " ".join(f'{lang}="{value}"' for lang in LANGS)

    def both(make):
        """한글이 쓰는 두 벌: 새 단위(그대로)와 옛 단위(두 배)."""
        return (f'<hp:switch><hp:case hp:required-namespace="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar">{make(1)}</hp:case>'
                f"<hp:default>{make(2)}</hp:default></hp:switch>")
    faces = "".join(
        f'<hh:font id="{i}" face="{escape(f)}" type="TTF" isEmbedded="0"><hh:typeInfo familyType="FCAT_{"MYUNGJO" if re.search("바탕|명조|Roman", f) else "GOTHIC"}" '
        'weight="6" proportion="4" contrast="0" strokeVariation="1" armStyle="1" letterform="1" midline="1" xHeight="1"/></hh:font>'
        for i, f in enumerate(doc.fonts))
    swap("fontfaces", [f'<hh:fontface lang="{lang.upper()}" fontCnt="{len(doc.fonts)}">{faces}</hh:fontface>' for lang in LANGS])
    items = []
    for i, (left, right, top, bottom, paint) in enumerate(doc.borders, 1):
        def edge(name, line):
            if not isinstance(line, tuple):
                return f'<hh:{name} type="NONE" width="0.1 mm" color="#000000"/>'
            return f'<hh:{name} type="{line[0]}" width="{line[1]} mm" color="{line[2]}"/>'
        brush = ""
        if isinstance(paint, tuple):
            brush = ('<hc:fillBrush><hc:gradation type="LINEAR" angle="90" centerX="0" centerY="0" step="255" colorNum="2" stepCenter="50" '
                     f'alpha="0"><hc:color value="{paint[0]}"/><hc:color value="{paint[1]}"/></hc:gradation></hc:fillBrush>')
        elif paint and paint.startswith("#"):
            brush = f'<hc:fillBrush><hc:winBrush faceColor="{paint}" hatchColor="#999999" alpha="0"/></hc:fillBrush>'
        items.append(
            f'<hh:borderFill id="{i}" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0"><hh:slash type="NONE" Crooked="0" '
            'isCounter="0"/><hh:backSlash type="NONE" Crooked="0" isCounter="0"/>' + edge("leftBorder", left) + edge("rightBorder", right)
            + edge("topBorder", top) + edge("bottomBorder", bottom) + '<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>'
            + brush + "</hh:borderFill>")
    swap("borderFills", items)
    items = []
    for i, (font, size, color, bold, under, strike, mark, ratio, gap, shadow) in enumerate(doc.chars):
        items.append(
            f'<hh:charPr id="{i}" height="{size}" textColor="{color}" shadeColor="{mark or "none"}" useFontSpace="0" useKerning="0" symMark="NONE" '
            f'borderFillIDRef="2"><hh:fontRef {same(font)}/><hh:ratio {same(ratio)}/><hh:spacing {same(gap)}/><hh:relSz {same(100)}/>'
            f'<hh:offset {same(0)}/>{"<hh:bold/>" if bold else ""}<hh:underline type="{"BOTTOM" if under else "NONE"}" shape="SOLID" '
            f'color="{under or "#000000"}"/><hh:strikeout shape="{"SOLID" if strike else "NONE"}" color="{strike or "#000000"}"/>'
            f'<hh:outline type="NONE"/><hh:shadow type="{"DROP" if shadow else "NONE"}" color="{shadow or "#C0C0C0"}" '
            f'offsetX="{7 if shadow else 10}" offsetY="{7 if shadow else 10}"/></hh:charPr>')
    swap("charProperties", items)
    items = []
    for i, (align, left, indent, right, before, spacing, squeeze, tab) in enumerate(doc.paras):
        margin = both(lambda k, v=(indent, left, right, before), sp=spacing: "<hh:margin>" + "".join(
            f'<hc:{n} value="{x * k}" unit="HWPUNIT"/>' for n, x in zip(("intent", "left", "right", "prev", "next"), (*v, 0)))
            + f'</hh:margin><hh:lineSpacing type="PERCENT" value="{sp}" unit="HWPUNIT"/>')
        # breakNonLatinWord 는 이름과 반대로 BREAK_WORD 가 어절 단위 줄바꿈이다
        items.append(
            f'<hh:paraPr id="{i}" tabPrIDRef="{tab}" condense="0" fontLineHeight="0" snapToGrid="0" suppressLineNumbers="0" checked="0" '
            f'textDir="LTR"><hh:align horizontal="{align}" vertical="BASELINE"/><hh:heading type="NONE" idRef="0" level="0"/>'
            '<hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="BREAK_WORD" widowOrphan="0" keepWithNext="0" keepLines="0" '
            f'pageBreakBefore="0" lineWrap="{"SQUEEZE" if squeeze else "BREAK"}"/><hh:autoSpacing eAsianEng="0" eAsianNum="0"/>{margin}'
            '<hh:border borderFillIDRef="2" offsetLeft="0" offsetRight="0" offsetTop="0" offsetBottom="0" connect="0" ignoreMargin="0"/></hh:paraPr>')
    swap("paraProperties", items)
    tabs = "".join(
        f'<hh:tabPr id="{3 + i}" autoTabLeft="0" autoTabRight="0">'
        + both(lambda k, p=pos: f'<hh:tabItem pos="{p * k}" type="RIGHT" leader="DOT" unit="HWPUNIT"/>') + "</hh:tabPr>"
        for i, pos in enumerate(doc.tabs))
    text = re.sub(r'<hh:tabProperties itemCnt="3">(.*?)</hh:tabProperties>',
                  lambda m: f'<hh:tabProperties itemCnt="{3 + len(doc.tabs)}">{m.group(1)}{tabs}</hh:tabProperties>', text, flags=re.S)
    text = re.sub(r'(<hh:style [^>]*?)paraPrIDRef="\d+" charPrIDRef="\d+"', rf'\1paraPrIDRef="{doc.base_para}" charPrIDRef="{doc.base_char}"', text)
    return re.sub(r'secCnt="\d+"', f'secCnt="{sections}"', text)


def package(doc, sections, title, summary, keywords, thumb):
    with zipfile.ZipFile(SKELETON) as z:
        base = {n: z.read(n) for n in z.namelist()}
    frame = re.match(rb".*?<hs:sec [^>]*>", base["Contents/section0.xml"], re.S).group(0).decode()
    bodies = [frame + s + "</hs:sec>" for s in sections]
    hpf = base["Contents/content.hpf"].decode()
    hpf = hpf.replace("<opf:title/>", f"<opf:title>{escape(title)}</opf:title>").replace("synthetic-fixture-author", "")
    hpf = re.sub(r'(<opf:meta name="(?:CreatedDate|ModifiedDate|date)" content="text")>[^<]*</opf:meta>', r"\1/>", hpf)
    hpf = set_doc_info(hpf, summary, keywords)
    kinds = {"jpg": "image/jpg", "png": "image/png"}
    images = "".join(f'<opf:item id="{n}" href="BinData/{n}.{e}" media-type="{kinds[e]}" isEmbeded="1"/>' for n, e, _d in doc.pictures.values())
    item = '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
    ref = '<opf:itemref idref="section0" linear="yes"/>'
    names = [f"section{i}" for i in range(len(sections))]
    hpf = hpf.replace(item, images + "".join(item.replace("section0", n) for n in names))
    hpf = hpf.replace(ref, "".join(ref.replace("section0", n) for n in names))
    rdf = base["META-INF/container.rdf"].decode()
    part = re.search(r'<rdf:Description rdf:about=""><[^>]*hasPart[^>]*section0\.xml"/></rdf:Description>'
                     r'<rdf:Description rdf:about="Contents/section0\.xml">.*?</rdf:Description>', rdf, re.S)
    if part:
        rdf = rdf.replace(part.group(0), "".join(part.group(0).replace("section0", n) for n in names))
    files = [("version.xml", base["version.xml"]), ("Contents/header.xml", header_xml(doc, base["Contents/header.xml"].decode(), len(sections)))]
    files += [(f"Contents/{n}.xml", b) for n, b in zip(names, bodies)]
    files += [(f"BinData/{n}.{e}", d) for n, e, d in doc.pictures.values()]
    files += [("Preview/PrvText.txt", preview_text([b.encode() for b in bodies])), ("Preview/PrvImage.png", thumb or blank_png()),
              ("settings.xml", base["settings.xml"]), ("META-INF/container.rdf", rdf), ("Contents/content.hpf", hpf),
              ("META-INF/container.xml", base["META-INF/container.xml"]), ("META-INF/manifest.xml", base["META-INF/manifest.xml"])]
    return files


class Unusable(Exception):
    """이 PDF 로는 만들 수 없는 이유."""


def convert(pdf: Path, out: Path, title=None, summary=None, keywords=None) -> dict:
    pymupdf = pdf_covered.load_pymupdf()
    if pymupdf is None:
        raise Unusable(pdf_covered.NO_PYMUPDF)
    try:
        import PIL  # noqa: F401
    except ImportError:
        raise Unusable("Pillow 가 없습니다(pip install pillow)") from None
    try:
        source = pymupdf.open(str(pdf))
    except Exception as e:
        raise Unusable(f"PDF 를 열지 못했습니다: {e}") from None
    with source:
        if source.needs_pass:
            raise Unusable("암호가 걸린 PDF 입니다")
        plain = Plain(pymupdf, pdf)
        pages = [read_page(source, n, plain) for n in range(1, len(source) + 1)]
        if not any(g.u.strip() for p in pages for g in p.glyphs):
            raise Unusable("읽을 수 있는 글자층이 없습니다(스캔 PDF 일 수 있음). 이 도구는 글자·선·색이 살아 있는 PDF 용입니다")
        thumb = source[0].get_pixmap(dpi=60).tobytes("png")
        title = title if title is not None else (source.metadata or {}).get("title") or ""
        summary = summary if summary is not None else (source.metadata or {}).get("subject") or None
        keywords = keywords if keywords is not None else (source.metadata or {}).get("keywords") or None
    # 줄 끝 빈칸을 남기는 PDF(한글)면 빈칸이 없는 줄은 글자 단위로 끊긴 것이다
    all_lines = [ln for p in pages for ln in make_lines(chains(p.glyphs, []))]
    spaced = sum(ln.trail for ln in all_lines) > .1 * len(all_lines)
    take_page_numbers(pages)
    doc, parts = Doc(), split_sections(pages)
    write_package(out, package(doc, [section_xml(doc, part, spaced) for part in parts], title, summary, keywords, thumb))
    report = {"output": str(out), "pages": len(pages), "sections": len(parts), "tables": doc.tables, "pictures": len(doc.pictures)}
    extra = {
        "fonts_replaced": {k: v for p in pages for k, v in p.replaced.items()},
        "covered_text": [{"page": p.number, "lines": p.covered} for p in pages if p.covered],
        "unreadable": sum(p.unread for p in pages),
        "rotated_text": [{"page": p.number, "text": t} for p in pages for t, _b in p.rotated],
        "pages_without_text": [p.number for p in pages if not any(g.u.strip() for g in p.glyphs) and p.pics],
        "tight_cells": doc.tight, "unresolved": doc.unresolved,
    }
    report.update({k: v for k, v in extra.items() if v})
    return report


NOTES = {
    "fonts_replaced": "글꼴을 바꿈(줄바꿈이 달라질 수 있음)", "covered_text": "그림·채움에 가려 보이지 않는 글이라 뺌",
    "unreadable": "글꼴에 글자 정보가 없어 ○ 로 둔 글자 수", "rotated_text": "돌려 쓴 글이라 그림으로 넣음",
    "pages_without_text": "글자층이 없어 그림으로만 넣은 쪽", "tight_cells": "글이 칸보다 높아 행이 늘어날 수 있는 곳",
    "unresolved": "합친 칸뿐이라 크기를 정하지 못할 수 있는 행·열",
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PDF 의 배치를 유지한 .hwpx 만들기(실험 기능)",
                                 usage="pdf_layout_hwpx.py 원본.pdf [-o 결과.hwpx] [옵션]")
    ap.add_argument("pdf")
    ap.add_argument("-o", "--output", help="결과 .hwpx(기본: 원본과 같은 이름)")
    ap.add_argument("--title", help="문서 제목(기본: PDF 정보)")
    ap.add_argument("--summary", help="문서요지")
    ap.add_argument("--keywords", help="키워드(쉼표로)")
    ap.add_argument("--force", action="store_true", help="결과 파일이 있어도 덮어쓴다")
    ap.add_argument("--json", action="store_true", help="결과를 JSON 으로")
    a = ap.parse_args(argv)
    pdf = Path(a.pdf)
    out = Path(a.output) if a.output else pdf.with_suffix(".hwpx")

    def stop(code, why):
        if a.json:
            print(json.dumps({"error": why}, ensure_ascii=False))
        else:
            print(why, file=sys.stderr)
        return code
    if not pdf.is_file():
        return stop(2, f"파일을 찾을 수 없습니다: {pdf}")
    if out.suffix.lower() != ".hwpx":
        return stop(2, "결과 이름은 .hwpx 로 끝나야 합니다")
    if out.exists() and not a.force:
        return stop(2, f"결과 파일이 이미 있습니다(--force 로 덮어쓰기): {out}")
    try:
        report = convert(pdf, out, a.title, a.summary, a.keywords)
    except Unusable as e:
        return stop(3, f"만들지 않았습니다: {e}")
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 0
    print(f"만들었습니다: {out} ({report['pages']}쪽, 표 {report['tables']}개, 그림 {report['pictures']}개). 실험 기능이니 원본과 꼭 견주세요.")
    for key, label in NOTES.items():
        if key in report:
            print(f"- {label}: {json.dumps(report[key], ensure_ascii=False)[:600]}")
    print(f"확인: python3 scripts/qa_hwpx.py {out} --source-pdf {pdf} --render 새폴더")
    return 0


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
