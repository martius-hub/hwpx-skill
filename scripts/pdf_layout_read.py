"""PDF 한 쪽을 글자·선·채움·그림으로 읽는다(PyMuPDF·Pillow 선택 의존성). pdf_layout_hwpx.py 가 쓴다.

read_page(doc, n, plain) -> Page. 좌표는 모두 왼쪽 위에서부터 pt.
  glyphs  글자(글꼴·크기·색·굵기·장평·자간·밑줄·취소선·형광펜·그림자)
  segs    가로·세로 선. 얇은 채움도 선이다. 짧은 선이 이어지면 하나로 합쳐 점선·파선으로 본다
  fills   칸 배경이 될 네모 채움. 색 하나 또는 (처음 색, 끝 색)
  pics    그림. 곡선·빗금 같은 도형도 그 자리를 그려 그림으로 만든다(글은 빼고)
글자를 덮은 불투명한 것은 pdf_covered.py 와 같은 방법으로 판정하고, 가려진 글은 covered 에 따로 둔다.
"""

from __future__ import annotations

import io
import re
import statistics
import unicodedata

import pdf_covered
from pua import map_pua

# PDF 글꼴 이름(공백·줄표 뺀 소문자) → 한글 글꼴 이름. 표에 없으면 함초롬으로 바꾸고 알린다
FONTS = {
    "batang": "바탕", "dotum": "돋움", "gulim": "굴림", "gungsuh": "궁서", "malgungothic": "맑은 고딕",
    "haansoftbatang": "한컴바탕", "haansoftdotum": "한컴돋움", "hcrbatang": "함초롬바탕", "hcrdotum": "함초롬돋움",
    "h2hdrm": "HY헤드라인M", "h2gtre": "HY견고딕", "h2gtrm": "HY중고딕", "h2gprm": "HY그래픽M", "hygprm": "HY그래픽M",
    "h2mjre": "HY견명조", "h2mjsm": "HY신명조", "hywulm": "HY울릉도M", "hywulb": "HY울릉도B", "haanygodic23": "한컴 윤고딕 230",
    "haanygodic24": "한컴 윤고딕 240", "nanumgothic": "나눔고딕", "nanummyeongjo": "나눔명조", "arial": "Arial",
    "timesnewroman": "Times New Roman", "wingdings": "Wingdings",
}
HANGUL_EM = {"함초롬바탕": .97, "함초롬돋움": .97, "맑은 고딕": .92}      # 한글 한 글자 너비 / 글자 크기. 나머지는 1.0
STYLE = re.compile(r"(regular|medium|semibold|bold|italic|oblique|light|mt|psmt|ps)+$")
WIDTHS_MM = (.1, .12, .15, .2, .25, .3, .4, .5, .6, .7, 1.0, 1.5, 2.0)
THIN = 2.3                      # 이보다 얇은 채움은 선


class Box:
    __slots__ = ("x0", "y0", "x1", "y1")

    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1

    w = property(lambda s: s.x1 - s.x0)
    h = property(lambda s: s.y1 - s.y0)
    cx = property(lambda s: (s.x0 + s.x1) / 2)
    cy = property(lambda s: (s.y0 + s.y1) / 2)

    def __iter__(self):
        return iter((self.x0, self.y0, self.x1, self.y1))

    def grow(self, d):
        return Box(self.x0 - d, self.y0 - d, self.x1 + d, self.y1 + d)

    def join(self, b):
        return Box(min(self.x0, b.x0), min(self.y0, b.y0), max(self.x1, b.x1), max(self.y1, b.y1))

    def cut(self, b):
        return Box(max(self.x0, b.x0), max(self.y0, b.y0), min(self.x1, b.x1), min(self.y1, b.y1))

    def inside(self, b, tol=1.0):
        return self.x0 >= b.x0 - tol and self.x1 <= b.x1 + tol and self.y0 >= b.y0 - tol and self.y1 <= b.y1 + tol

    def meets(self, b, tol=0.0):
        return self.x0 <= b.x1 + tol and b.x0 <= self.x1 + tol and self.y0 <= b.y1 + tol and b.y0 <= self.y1 + tol


def union(boxes):
    out = None
    for b in boxes:
        out = b if out is None else out.join(b)
    return out


class Glyph:
    """글자 하나. x 는 시작, y 는 기준선, w 는 너비(자간 뺀 것)."""

    def __init__(self, u, x, y, w, size, font, color, bold=False, seq=-1):
        self.u, self.x, self.y, self.w, self.size, self.font, self.color = u, x, y, w, size, font, color
        self.bold, self.seq = bold, seq
        self.under = self.strike = self.mark = self.shadow = None
        self.ratio, self.gap = 100, 0           # 장평·자간(%)
        self.known = True                       # 원본 글꼴을 그대로 쓰는지
        self.solo = False                       # 한 글자씩 따로 쓴 PDF 인지

    x1 = property(lambda s: s.x + s.w)
    mid = property(lambda s: s.x + min(s.w, s.size) / 2)

    def like(self, u, x, w):
        g = Glyph(u, x, self.y, w, self.size, self.font, self.color, self.bold)
        g.known, g.solo, g.ratio, g.gap = self.known, self.solo, self.ratio, self.gap
        return g


class Seg:
    """선. way 'h' 는 y=at 에서 x a~b, 'v' 는 x=at 에서 y a~b."""

    def __init__(self, way, at, a, b, color, width, style="SOLID"):
        self.way, self.at, self.a, self.b, self.color, self.width, self.style = way, at, a, b, color, width, style

    box = property(lambda s: Box(s.a, s.at, s.b, s.at) if s.way == "h" else Box(s.at, s.a, s.at, s.b))


class Fill:
    def __init__(self, box, color, seq=0):
        self.box, self.color, self.seq = box, color, seq


class Pic:
    def __init__(self, box, data, ext):
        self.box, self.data, self.ext = box, data, ext


class Page:
    def __init__(self, number, w, h):
        self.number, self.w, self.h = number, w, h
        self.glyphs, self.segs, self.fills, self.pics = [], [], [], []
        self.covered, self.rotated, self.unread, self.replaced = [], [], 0, {}
        self.footer = None


def hex_color(c):
    if c is None:
        return "#000000"
    c = (c,) if isinstance(c, (int, float)) else tuple(c)
    if len(c) == 4:
        c = tuple((1 - v) * (1 - c[3]) for v in c[:3])
    c = c * 3 if len(c) == 1 else c
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(v * 255))) for v in c[:3])


def faded(c, opacity):
    """반투명 채움이 흰 바탕에서 보이는 색."""
    c = (c,) * 3 if isinstance(c, (int, float)) else tuple(c)
    return c if opacity is None or opacity >= 1 or len(c) == 4 else tuple(1 - (1 - v) * opacity for v in c)


def line_mm(width):
    return min(WIDTHS_MM, key=lambda v: abs(v * 72 / 25.4 - width))


def font_name(raw, flags):
    """(한글 글꼴 이름, 굵은 글꼴인지, 원래 글꼴을 그대로 쓰는지)."""
    name = raw.split("+")[-1]
    key = re.sub(r"[\s\-_,]", "", name).lower()
    bold = "bold" in key or bool(flags & 16)
    known = FONTS.get(key) or FONTS.get(STYLE.sub("", key))
    if known:
        return known, bold, True
    sans = re.search(r"sans|gothic|dotum|gulim|pretendard|noto(?!serif)|zenhei|고딕|돋움", key)
    serif = not sans and (flags & 4 or re.search(r"batang|myeong|myungjo|serif|roman|times|명조|바탕", key))
    return "함초롬바탕" if serif else "함초롬돋움", bold, False


def symbol(code, font):
    """글자 하나를 문서에 넣을 글자로. 읽을 수 없으면 None."""
    u = chr(code) if code > 0 else "\ufffd"
    if u == "ᆞ":
        return "·"
    if font == "Wingdings" and " " < u <= "ÿ":
        u = chr(0xF000 + ord(u))
    if u in "\t\u00a0\u2002\u2003\u2007\u2009\u3000":
        return " "
    if u == "\ufffd" or unicodedata.category(u) in ("Cc", "Cs", "Cn"):
        return None
    if unicodedata.category(u) == "Co":
        shown = map_pua(u)
        if shown == u:
            return None
        return shown if ord(u) < 0xF0000 else u           # 한컴 보조 PUA 는 한글이 그대로 보여 준다
    return "" if unicodedata.category(u) == "Cf" else unicodedata.normalize("NFC", u)


def second_reading(pg):
    """get_text 가 읽은 글자 {자리: 글자}. get_texttrace 가 코드를 못 푼 글자를 여기서 찾는다."""
    return {(round(c["origin"][0]), round(c["origin"][1])): ord(c["c"])
            for b in pg.get_text("rawdict")["blocks"] for ln in b.get("lines", ()) for s in ln["spans"] for c in s["chars"]}


def read_glyphs(pg, page, covers):
    out, covered, other = [], {}, None
    for t in pg.get_texttrace():
        if t["type"] == 3 or t["opacity"] <= .02:
            continue
        chars = t["chars"]
        if abs(t["dir"][0] - 1) > .01 or t["wmode"]:
            text = "".join(chr(c[0]) for c in chars if c[0] > 0).strip()
            if text:
                page.rotated.append((text, Box(*t["bbox"])))
            continue
        if t["type"] == 1:                                  # 방금 쓴 글자의 테두리를 한 번 더 그린 것 = 굵게
            twins = [g for g in out[-2 * len(chars):] if any(abs(g.x - c[2][0]) < .15 and abs(g.y - c[2][1]) < .15 for c in chars)]
            for g in twins:
                g.bold = True
            if twins:
                continue
        font, bold, known = font_name(t["font"], t["flags"])
        hidden = pdf_covered.hidden_test(covers, t)
        color = hex_color(t["color"])
        for n, (code, _gid, (x, y), box) in enumerate(chars):
            u = symbol(code, font)
            if u == "":
                continue
            if u is None:
                other = second_reading(pg) if other is None else other
                u = symbol(other.get((round(x), round(y)), 0), font)
            if u is None:
                u, page.unread = "○", page.unread + 1
            if hidden(box):
                covered.setdefault(round(y), []).append(u)
                continue
            w = box[2] - box[0]
            if u == " " and n + 1 < len(chars):             # 빈칸 상자는 실제로 벌어진 폭보다 좁을 때가 있다
                w = max(w, min(chars[n + 1][2][0] - x, 1.2 * t["size"]))
            g = Glyph(u, x, y, w, t["size"], "함초롬바탕" if font == "Wingdings" else font, color, bold, t["seqno"])
            g.known, g.solo = known, len(chars) == 1
            if not known and u.strip():
                name = t["font"].split("+")[-1]
                name = "이름 없는 글꼴" if not name or name.startswith("Type3") else name
                page.replaced[name] = font
            out.append(g)
    page.covered = [s for s in ("".join(v).strip() for v in covered.values()) if s]
    return drop_doubles(out)


def drop_doubles(glyphs):
    """겹쳐 쓴 글자를 하나로: 같은 자리·같은 색이면 굵게, 조금 어긋난 다른 색이면 먼저 쓴 것이 그림자."""
    out, seen = [], {}
    for g in glyphs:
        twin = next((p for p in seen.get(g.u, ()) if abs(p.x - g.x) < g.size * .15 and abs(p.y - g.y) < g.size * .15
                     and abs(p.size - g.size) < .1), None)
        if twin is None:
            seen.setdefault(g.u, []).append(g)
            out.append(g)
        elif twin.color == g.color:
            twin.bold = True
        else:
            g.shadow = twin.color
            seen[g.u].remove(twin)
            seen[g.u].append(g)
            out[next(k for k, p in enumerate(out) if p is twin)] = g
    return out


def straight(items):
    """도형 조각들이 모두 가로·세로 선이면 [(way, at, a, b)], 아니면 None."""
    out = []
    for it in items:
        if it[0] == "l":
            points = [(it[1], it[2])]
        elif it[0] == "re":
            r = it[1]
            points = [(r.tl, r.tr), (r.bl, r.br), (r.tl, r.bl), (r.tr, r.br)]
        elif it[0] == "qu":
            q = it[1]
            points = [(q.ul, q.ur), (q.ll, q.lr), (q.ul, q.ll), (q.ur, q.lr)]
        else:
            return None
        for a, b in points:
            if abs(a.y - b.y) < .35:
                out.append(("h", (a.y + b.y) / 2, min(a.x, b.x), max(a.x, b.x)))
            elif abs(a.x - b.x) < .35:
                out.append(("v", (a.x + b.x) / 2, min(a.y, b.y), max(a.y, b.y)))
            else:
                return None
    return out


def fill_boxes(items):
    """채운 도형이 네모들이면 그 상자들, 아니면 None."""
    if all(it[0] == "re" for it in items):
        return [Box(*it[1]) for it in items]
    if len(items) > 6 and all(it[0] == "l" for it in items):   # 네모 여럿을 한 번에 채운 것(점선 등)
        parts = []
        for it in items:
            if parts and it[1] == parts[-1][-1][2] and len(parts[-1]) < 4:
                parts[-1].append(it)
            else:
                parts.append([it])
        boxes = [fill_boxes(p) if len(p) >= 3 and straight(p) else None for p in parts]
        return None if None in boxes else [b[0] for b in boxes]
    lines = straight(items) if all(it[0] == "l" for it in items) and len(items) <= 5 else None
    if lines is None and all(it[0] == "l" for it in items) and len(items) <= 6:
        b = union(Box(min(i[1].x, i[2].x), min(i[1].y, i[2].y), max(i[1].x, i[2].x), max(i[1].y, i[2].y)) for i in items)
        return [b] if min(b.w, b.h) < THIN else None        # 모서리를 비스듬히 자른 테두리 선
    if lines is None:
        if len(items) == 1 and items[0][0] == "qu" and straight(items):
            return [Box(*items[0][1].rect)]
        return None
    b = union(Box(a, at, c, at) if way == "h" else Box(at, a, at, c) for way, at, a, c in lines)
    return [b]


def read_graphics(pg, page):
    """(선, 채움, 그림으로 그릴 자리)."""
    whole, segs, fills, art, clips = Box(0, 0, page.w, page.h), [], [], [], []
    for g in pg.get_drawings(extended=True):
        while clips and clips[-1][0] >= g["level"]:
            clips.pop()
        if g["type"] in ("clip", "group"):
            if g["type"] == "clip" and g.get("scissor") is not None:
                clips.append((g["level"], Box(*g["scissor"])))
            continue
        view = whole
        for _level, c in clips:
            view = view.cut(c)
        if view.w <= 0 or view.h <= 0 or not g["items"]:
            continue
        kind, width = g["type"], g.get("width") or .1
        if "f" in kind and (g.get("fill_opacity") is None or g["fill_opacity"] > .02):
            color = hex_color(faded(g["fill"], g.get("fill_opacity")))
            boxes = fill_boxes(g["items"])
            if boxes is None:
                b = Box(*g["rect"]).cut(view)
                if b.w > .3 and b.h > .3:
                    art.append((b, color if all(it[0] == "c" for it in g["items"]) else None))
                continue
            for b in boxes:
                b = b.cut(view)
                if b.w <= 0 or b.h <= 0 or b.w * b.h > .95 * page.w * page.h and color == "#FFFFFF":
                    continue
                fills.append(Fill(b, color, g["seqno"]))
        if "s" in kind and (g.get("stroke_opacity") is None or g["stroke_opacity"] > .02):
            lines, color = straight(g["items"]), hex_color(faded(g["color"], g.get("stroke_opacity")))
            if lines is None:
                b = Box(*g["rect"]).grow(width / 2).cut(view)
                if b.w > 0 and b.h > 0:
                    art.append((b, None))
                continue
            dashes = [float(v) for v in re.findall(r"[\d.]+", (g.get("dashes") or "").split("]")[0])]
            style = "SOLID" if not any(dashes) else "DOT" if dashes[0] <= max(1.3, 1.5 * width) else "DASH"
            for way, at, a, b in lines:
                lo, hi = (view.x0, view.x1) if way == "h" else (view.y0, view.y1)
                a, b = max(a, lo), min(b, hi)
                if b > a and (view.y0 - 1 <= at <= view.y1 + 1 if way == "h" else view.x0 - 1 <= at <= view.x1 + 1):
                    half = width / 2
                    if width > 6:                          # 한글 선은 2mm 까지라 굵은 선은 색 칸으로
                        fills.append(Fill(Box(a, at - half, b, at + half) if way == "h" else Box(at - half, a, at + half, b), color, g["seqno"]))
                    else:
                        segs.append(Seg(way, at, a, b, color, width, style))
    fills = gradients(fills)
    solid = []
    for f in fills:
        b = f.box
        if isinstance(f.color, str) and min(b.w, b.h) < THIN:
            segs.append(Seg("h", b.cy, b.x0, b.x1, f.color, b.h) if b.w >= b.h else Seg("v", b.cx, b.y0, b.y1, f.color, b.w))
        else:
            solid.append(f)
    white = [s for s in segs if s.color == "#FFFFFF"]
    return merge_lines([s for s in segs if s not in white] if white else segs), solid, art


def gradients(fills):
    """이어 붙은 가는 띠 스무 개 이상은 색이 번지는 채움 하나로."""
    out, k = [], 0
    while k < len(fills):
        n, a = k, fills[k].box
        while n + 1 < len(fills):
            p, q = fills[n].box, fills[n + 1].box
            side = abs(p.y0 - q.y0) < .3 and abs(p.y1 - q.y1) < .3 and abs(p.x1 - q.x0) < 1 and max(p.w, q.w) < 6 and a.h > 6
            down = abs(p.x0 - q.x0) < .3 and abs(p.x1 - q.x1) < .3 and abs(p.y1 - q.y0) < 1 and max(p.h, q.h) < 6 and a.w > 6
            if not (side or down):
                break
            n += 1
        if n - k >= 20:
            out.append(Fill(union(f.box for f in fills[k:n + 1]), (fills[k].color, fills[n].color), fills[k].seq))
        else:
            out += fills[k:n + 1]
        k = n + 1
    return out


def dots(page, art):
    """글자 사이의 작고 둥근 채움은 가운뎃점이다. 글자로 바꾸고 나머지 도형만 돌려준다."""
    rest = []
    for b, color in art:
        near = [g for g in page.glyphs if g.u.strip() and .08 * g.size < b.w < .3 * g.size and abs(b.cy - (g.y - .36 * g.size)) < .16 * g.size
                and min(abs(g.x - b.cx), abs(g.x1 - b.cx)) < 2 * g.size] if color and abs(b.w - b.h) < .3 else []
        if not near:
            rest.append(b)
            continue
        p = min(near, key=lambda g: abs(g.x1 - b.cx) if g.x < b.cx else g.size + abs(g.x - b.cx))
        g = p.like("·", b.cx - .16 * p.size, .32 * p.size)
        g.color = color
        page.glyphs.insert(next(k for k, q in enumerate(page.glyphs) if q is p) + (p.x < b.cx), g)
    return rest


def merge_lines(segs):
    """같은 줄에 놓인 선을 잇는다. 짧은 선이 많으면 점선·파선."""
    rows = {}
    for s in segs:
        rows.setdefault((s.way, s.color, round(s.width, 1)), []).append(s)
    out = []
    for group in rows.values():
        group.sort(key=lambda s: s.at)
        lanes = []
        for s in group:
            if lanes and s.at - lanes[-1][-1].at < .3:
                lanes[-1].append(s)
            else:
                lanes.append([s])
        for lane in lanes:
            lane.sort(key=lambda s: s.a)
            run = []
            for s in lane + [None]:
                if run and (s is None or s.a > max(r.b for r in run) + 2.6):
                    pieces = {round(r.a, 1): r for r in run}.values()
                    short = [r.b - r.a for r in pieces if r.b - r.a < 6.5]
                    style = run[0].style
                    if style == "SOLID" and len(short) >= 4 and len(short) > .6 * len(pieces):
                        style = "DOT" if max(short) < 1.3 else "DASH"
                    out.append(Seg(run[0].way, statistics.median(r.at for r in run), run[0].a, max(r.b for r in run),
                                   run[0].color, run[0].width, style))
                    run = []
                if s is not None:
                    run.append(s)
    out = sorted((s for s in out if s.b - s.a > 2.5), key=lambda s: (s.way, s.at))
    done, used = [], set()
    for i, s in enumerate(out):                            # 나란한 두 선 = 겹선
        if i in used:
            continue
        for j in range(i + 1, len(out)):
            t = out[j]
            if t.way != s.way or t.at - s.at > 3:
                break
            if j not in used and t.at - s.at > .8 and abs(t.a - s.a) < 1.5 and abs(t.b - s.b) < 1.5 and t.color == s.color \
                    and s.style == t.style == "SOLID" and max(s.width, t.width) < .9 and s.b - s.a > 30:
                used.add(j)
                s = Seg(s.way, (s.at + t.at) / 2, min(s.a, t.a), max(s.b, t.b), s.color, t.at - s.at + s.width, "DOUBLE_SLIM")
                break
        done.append(s)
    return done


def clusters(boxes, tol):
    out = []
    for b in boxes:
        while True:
            hit = next((q for q in out if b.meets(q, tol)), None)
            if hit is None:
                break
            out.remove(hit)
            b = b.join(hit)
        out.append(b)
    return out


def decorate(page):
    """글자 밑·가운데의 짧은 가로선은 밑줄·취소선으로, 글자 뒤의 띠는 형광펜으로 옮긴다."""
    walls = [s for s in page.segs if s.way == "v"]
    kept = []
    for s in page.segs:
        kind = None
        if s.way == "h" and s.style != "DOUBLE_SLIM" and s.width < 2:
            near = [g for g in page.glyphs if s.a - 1.2 <= g.mid <= s.b + 1.2 and -.45 * g.size <= s.at - g.y <= .33 * g.size]
            corner = any(min(abs(v.at - s.a), abs(v.at - s.b)) < 1.5 and v.a - 1.5 <= s.at <= v.b + 1.5 for v in walls)
            for name, lo, hi in (("under", -.05, .33), ("strike", -.45, -.15)):
                hit = [g for g in near if lo * g.size <= s.at - g.y <= hi * g.size]
                if hit and not corner and abs(min(g.x for g in hit) - s.a) < 3.5 and abs(max(g.x1 for g in hit) - s.b) < 6 \
                        and sum(max(g.w, .45 * g.size if g.u == " " else 0) for g in hit) > .72 * (s.b - s.a):
                    kind = name
                    for g in hit:
                        setattr(g, name, s.color)
                    break
        if kind is None:
            kept.append(s)
    page.segs = kept
    fills = []
    for f in page.fills:
        b = f.box
        hit = [g for g in page.glyphs if b.x0 - 1 < g.mid < b.x1 + 1 and b.y0 < g.y - .35 * g.size < b.y1] if isinstance(f.color, str) else []
        edge = any(s.way == "h" and min(abs(s.at - b.y0), abs(s.at - b.y1)) < 1 and s.a < b.x1 - 2 and s.b > b.x0 + 2 for s in page.segs)
        if hit and f.color != "#FFFFFF" and not edge and b.h < 1.45 * max(g.size for g in hit) \
                and abs(min(g.x for g in hit) - b.x0) < 4 and abs(max(g.x1 for g in hit) - b.x1) < 4 \
                and not any(o is not f and abs(o.box.y0 - b.y0) < 1 and abs(o.box.y1 - b.y1) < 1
                            and min(abs(o.box.x0 - b.x1), abs(o.box.x1 - b.x0)) < 1.5 and o.color != f.color for o in page.fills):
            for g in hit:
                g.mark = f.color
        else:
            fills.append(f)
    page.fills = fills


def png(pixmap):
    return pixmap.tobytes("png")


def read_pictures(pg, page, images, art, plain):
    """그림 파일을 그대로 꺼낼 수 있으면 꺼내고, 잘렸거나 돌렸거나 이어 붙인 것은 그 자리를 그려서 만든다."""
    info = pg.get_image_info(xrefs=True)
    whole = {}
    if len(info) == len(images):
        for m, box in zip(info, images):
            b, view = Box(*m["bbox"]), Box(*box)
            a, sb, sc, d = m["transform"][:4]
            if m["xref"] and a > 0 and d > 0 and abs(sb) < .01 and abs(sc) < .01 \
                    and all(abs(p - q) < 1 for p, q in zip(b, view)):
                whole[tuple(view)] = m["xref"]
    boxes = [Box(*b) for b in images if b[2] - b[0] > .5 and b[3] - b[1] > .5]
    paper = Box(0, 0, page.w, page.h)
    for group in clusters(boxes, .6) + clusters([b.grow(.6) for b in art], 1.0):
        view = group.cut(paper)
        if view.w < 1.5 and view.h < 1.5 or view.w <= 0 or view.h <= 0:
            continue
        xref = whole.get(tuple(group))
        data, ext = extract(pg.parent, xref) if xref else (None, None)
        if data is None:
            data, ext = plain.draw(page.number, view), "png"
        page.pics.append(Pic(view, data, ext))
    for _text, box in page.rotated:                        # 돌려 쓴 글은 문단으로 옮길 수 없어 글째 그린다
        view = box.grow(1).cut(paper)
        if view.w > 0 and view.h > 0:
            page.pics.append(Pic(view, png(pg.get_pixmap(clip=tuple(view), dpi=300, alpha=True)), "png"))


def extract(doc, xref):
    from PIL import Image
    im = doc.extract_image(xref)
    if not im:
        return None, None
    ext = {"jpeg": "jpg"}.get(im["ext"], im["ext"])
    if ext in ("jpg", "png") and not im.get("smask") and im.get("colorspace") in (1, 3):
        return im["image"], ext
    try:
        base = Image.open(io.BytesIO(im["image"])).convert("RGB")
        if im.get("smask"):
            mask = Image.open(io.BytesIO(doc.extract_image(im["smask"])["image"])).convert("L")
            if mask.size != base.size:
                mask = mask.resize(base.size)
            base.putalpha(mask)
    except Exception:                                      # Pillow 가 모르는 형식: 자리를 그려서 만든다
        return None, None
    buf = io.BytesIO()
    base.save(buf, "PNG")
    return buf.getvalue(), "png"


class Plain:
    """글을 지운 사본에서 그림 자리를 그린다. 쪽마다 필요할 때 한 번만 지운다."""

    def __init__(self, pymupdf, path):
        self.pymupdf, self.path, self.pages = pymupdf, path, {}

    def draw(self, number, box, dpi=300):
        if number not in self.pages:
            doc = self.pymupdf.open(str(self.path))
            pg = doc[number - 1]
            if pg.rotation:
                pg.remove_rotation()
            pg.add_redact_annot(pg.rect, fill=False)
            pg.apply_redactions(images=0, graphics=0, text=0)
            self.pages = {number: (doc, doc[number - 1])}
        return png(self.pages[number][1].get_pixmap(clip=tuple(box), dpi=dpi, alpha=True))


def read_page(doc, number, plain):
    pg = doc[number - 1]
    if pg.rotation:
        pg.remove_rotation()
    page = Page(number, pg.rect.width, pg.rect.height)
    device = pdf_covered._run_device(pg)
    page.glyphs = read_glyphs(pg, page, device.covers)
    page.segs, page.fills, art = read_graphics(pg, page)
    log, shades = pg.get_bboxlog(), []
    for seq, clips in device.shades.items():
        b = Box(*log[seq][1])
        for c in clips:
            b = b.cut(Box(*c))
        shades.append(b)
    art = dots(page, art)
    decorate(page)
    read_pictures(pg, page, device.images, art + [b for b in shades if b.w > 1 and b.h > 1], plain)
    return page
