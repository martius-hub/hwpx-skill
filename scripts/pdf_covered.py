#!/usr/bin/env python3
"""PDF 에서 불투명한 그림이나 채움에 가려 화면에 보이지 않는 글을 찾는다(PyMuPDF 선택 의존성).

사용: python3 pdf_covered.py 원본.pdf        # {"covered_text": [{"page": 1, "lines": [...]}]}

그린 순서로 판정한다: 글자보다 나중에 그린 불투명 그림·채움이 글자 가운데를 덮으면 가려진 글이다.
  - 그림은 전체 크기가 아니라 잘라내기 경로(clip) 안의 실제로 보이는 모양으로 본다. 둥근 채움도 모양대로 본다
  - 투명 정보가 있는 그림, 투명도가 1보다 작은 채움, 섞기 방식이 있는 묶음은 덮은 것으로 보지 않는다
  - 취소선처럼 글자 가운데만 지나는 가는 채움은 덮은 것으로 보지 않는다
  - 렌더하지 않는 글자(스캔 PDF 의 OCR 글자층)는 가려진 글로 세지 않는다
  - 한 쪽의 글이 모두 가려졌으면 "whole_page": true (스캔 그림 뒤에 깔린 글자층일 수 있다)

돌려주는 값에 "unchecked" 가 있으면 그 이유로 확인하지 못한 것이다(가려진 글이 없다는 뜻이 아니다).
PyMuPDF 의 그리기 장치(device)를 쓴다. 공개 함수 get_bboxlog()·get_drawings() 로는 그림에 걸린
잘라내기 경로를 알 수 없기 때문이다. 순번은 page.get_texttrace() 의 seqno 와 같은 방식으로 센다.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

NO_PYMUPDF = "PyMuPDF 가 없습니다(pip install pymupdf)"
BLEND_NORMAL = 0            # FZ_BLEND_NORMAL


def load_pymupdf():
    """pymupdf 모듈 또는 None. MuPDF 가 stdout 에 찍는 경고는 끈다(--json 출력이 깨진다)."""
    try:
        import pymupdf
    except ImportError:
        return None
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    return pymupdf


class _Shape:
    """채운 모양 하나: 꺾은선 여러 개와 채움 규칙."""

    def __init__(self, polygons, even_odd=False):
        self.polygons, self.even_odd = [p for p in polygons if len(p) > 2], even_odd
        xs = [x for p in self.polygons for x, _ in p]
        ys = [y for p in self.polygons for _, y in p]
        self.box = (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)

    def has(self, x, y):
        x0, y0, x1, y1 = self.box
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            return False
        turns = 0
        for poly in self.polygons:
            for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
                if (ay <= y) != (by <= y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                    turns += 1 if by > ay else -1
        return bool(turns % 2 if self.even_odd else turns)


@lru_cache(maxsize=1)
def _device_class():
    """덮는 모양을 모으는 장치. 클래스는 한 번만 만든다(MuPDF 바인딩에서 만드는 값이 비싸다)."""
    from pymupdf import mupdf

    class Walker(mupdf.FzPathWalker2):
        def __init__(self, ctm):
            super().__init__()
            self.use_virtual_moveto()
            self.use_virtual_lineto()
            self.use_virtual_curveto()
            self.use_virtual_closepath()
            self.m, self.polygons = ctm, []

        def point(self, x, y):
            m = self.m
            return x * m.a + y * m.c + m.e, x * m.b + y * m.d + m.f

        def moveto(self, ctx, x, y):
            self.polygons.append([self.point(x, y)])

        def lineto(self, ctx, x, y):
            self.polygons[-1].append(self.point(x, y))

        def curveto(self, ctx, x1, y1, x2, y2, x3, y3):
            p0, p1, p2, p3 = self.polygons[-1][-1], self.point(x1, y1), self.point(x2, y2), self.point(x3, y3)
            for k in range(1, 9):
                t = k / 8
                w = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
                self.polygons[-1].append(tuple(sum(a * p[i] for a, p in zip(w, (p0, p1, p2, p3))) for i in (0, 1)))

        def closepath(self, ctx):
            self.polygons.append([self.polygons[-1][0]])          # 닫은 뒤 이어 그리면 시작점부터

    class Cover(mupdf.FzDevice2):
        def __init__(self):
            super().__init__()
            for name in ("fill_path", "stroke_path", "fill_text", "stroke_text", "ignore_text", "fill_shade",
                         "fill_image", "fill_image_mask", "clip_path", "clip_stroke_path", "clip_text",
                         "clip_stroke_text", "clip_image_mask", "pop_clip", "begin_mask", "begin_group",
                         "end_group", "begin_tile", "end_tile"):
                getattr(self, "use_virtual_" + name)()
            self.seqno = 0
            self.stack = []             # 잘라내기·묶음. 모양을 알 수 없거나 투명하면 None
            self.covers = []            # (순번, [모두 들어가야 덮이는 모양])
            self.images = []            # 그림마다 잘리고 남은 상자(pdf_layout_read.py 가 쓴다)
            self.shades = {}            # 번지는 색의 순번 → 잘라낸 모양의 상자들

        def shape(self, path, even_odd, ctm):
            walker = Walker(ctm)
            mupdf.fz_walk_path(mupdf.FzPath(mupdf.ll_fz_keep_path(path)), walker, walker.m_internal)
            return _Shape(walker.polygons, bool(even_odd))

        def cover(self, shape):
            x0, y0, x1, y1 = shape.box
            if x1 - x0 > 2 and y1 - y0 > 2:
                self.covers.append((self.seqno, [shape, *(s for s in self.stack if s is not True)]))

        def count(self, *_):
            self.seqno += 1
        stroke_path = fill_text = stroke_text = ignore_text = fill_image_mask = count

        def fill_shade(self, *_):
            self.shades[self.seqno] = [s.box for s in self.stack if isinstance(s, _Shape)]
            self.seqno += 1

        def fill_path(self, ctx, path, even_odd, ctm, colorspace, color, alpha, color_params):
            if alpha >= 1 and None not in self.stack:
                self.cover(self.shape(path, even_odd, ctm))
            self.seqno += 1

        def fill_image(self, ctx, image, ctm, alpha, color_params):
            m = ctm
            quad = _Shape([[(m.e, m.f), (m.a + m.e, m.b + m.f), (m.a + m.c + m.e, m.b + m.d + m.f), (m.c + m.e, m.d + m.f)]])
            boxes = [quad.box, *(s.box for s in self.stack if isinstance(s, _Shape))]
            self.images.append(tuple(max(b[i] for b in boxes) for i in (0, 1)) + tuple(min(b[i] for b in boxes) for i in (2, 3)))
            if alpha >= 1 and None not in self.stack and not image.mask and not image.use_colorkey:
                self.cover(quad)
            self.seqno += 1

        def clip_path(self, ctx, path, even_odd, ctm, scissor):
            self.stack.append(self.shape(path, even_odd, ctm))

        def barrier(self, *_):
            self.stack.append(None)
        clip_stroke_path = clip_text = clip_stroke_text = clip_image_mask = begin_mask = barrier

        def pop(self, *_):
            if self.stack:
                self.stack.pop()
        pop_clip = end_group = end_tile = pop

        def begin_group(self, ctx, bbox, cs, isolated, knockout, blendmode, alpha):
            self.stack.append(True if alpha >= 1 and blendmode == BLEND_NORMAL else None)

        def begin_tile(self, *_):
            self.stack.append(None)
            return 0

    return Cover


def _run_device(page):
    from pymupdf import mupdf
    device = _device_class()()
    mupdf.fz_run_page(mupdf.FzPage(page.this) if isinstance(page.this, mupdf.PdfPage) else page.this,
                      device, mupdf.FzMatrix(), mupdf.FzCookie())
    mupdf.fz_close_device(device)
    log = page.get_bboxlog()
    if len(log) != device.seqno:
        raise RuntimeError("그린 순서를 맞추지 못했습니다")
    return device


def hidden_test(covers, trace):
    """글 묶음(trace)의 글자 상자를 받아 나중에 그린 불투명한 것에 가려졌는지 답하는 함수."""
    x0, y0, x1, y1 = trace["bbox"]
    over = [shapes for seq, shapes in covers if seq > trace["seqno"]
            and all(s.box[0] <= x1 and s.box[2] >= x0 and s.box[1] <= y1 and s.box[3] >= y0 for s in shapes)]

    def hidden(box):
        x, y, h = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, abs(box[3] - box[1])
        return bool(over) and all(any(all(s.has(x, yy) for s in shapes) for shapes in over) for yy in (y - h / 5, y, y + h / 5))
    return hidden


class Line(list):
    """[(글자, 가려졌나)]. y 는 첫 글자의 기준선(위에서부터 pt)."""
    y = 0.0


def _page_lines(page, judge=True):
    """그린 차례대로 묶은 줄. 겹쳐 그린 글자(굵게·그림자)는 한 번만 넣는다. judge=False 면 가려졌는지 보지 않는다."""
    page.set_rotation(0)
    trace = [t for t in page.get_texttrace() if t["type"] != 3]
    if not trace:
        return []
    covers = _run_device(page).covers if judge else []
    lines, last, seen = [], None, {}
    for t in trace:
        size = t["size"] or 1
        is_hidden = hidden_test(covers, t)
        for code, _, (ox, oy), (cx0, cy0, cx1, cy1) in t["chars"]:
            char = chr(code) if code > 0 else "\ufffd"
            hidden = is_hidden((cx0, cy0, cx1, cy1))
            if char.strip():
                twins = seen.setdefault((char, hidden), [])
                if any(abs(ox - a) < size * .15 and abs(oy - b) < size * .15 for a, b in twins):
                    continue
                twins.append((ox, oy))
            gap = ox - last[0] if last else 0
            if last is None or abs(oy - last[1]) > size * .5 or gap < -size or gap > size * 3:
                lines.append(Line())
                lines[-1].y = oy
            elif gap > size * .2 and char.strip() and lines[-1] and lines[-1][-1][0].strip():
                lines[-1].append((" ", hidden and lines[-1][-1][1]))
            lines[-1].append((char, hidden))
            last = (cx1, oy)
    return [line for line in lines if any(c.strip() for c, _ in line)]


def scan(pdf: Path, judge: bool = True) -> dict:
    """{"covered_text": [{"page", "lines"[, "whole_page"]}], ["unchecked": 이유]}.
    "_pages"(쪽마다 줄)는 drop() 과 pdf_compare.py 가, "_heights"·"_images"(그림이 있는 쪽)는 pdf_compare.py 가 쓴다."""
    result = {"covered_text": [], "_pages": [], "_heights": [], "_images": []}
    pymupdf = load_pymupdf()
    if pymupdf is None:
        return {**result, "unchecked": NO_PYMUPDF}
    try:
        with pymupdf.open(str(pdf)) as doc:
            if doc.needs_pass:
                return {**result, "unchecked": "암호가 걸린 PDF 입니다"}
            for number, page in enumerate(doc, 1):
                lines = _page_lines(page, judge)
                result["_pages"].append(lines)
                result["_heights"].append(page.rect.height)
                if page.get_image_info():
                    result["_images"].append(number)
                hidden = ["".join(c for c, h in line if h).strip() for line in lines]
                if any(hidden):
                    entry = {"page": number, "lines": [t for t in hidden if t]}
                    if all(h for line in lines for c, h in line if c.strip()):
                        entry["whole_page"] = True
                    result["covered_text"].append(entry)
    except Exception as e:      # 깨진 PDF, PyMuPDF 판이 달라 장치를 못 쓰는 경우: 변환은 그대로 한다
        return {"covered_text": [], "_pages": [], "_heights": [], "_images": [], "unchecked": f"PDF 를 확인하지 못했습니다: {type(e).__name__}: {e}"}
    return result


_BULLET = re.compile(r"^(?:[#>+*•·▪‣◦\-]+)")


def _key(text):
    """견줄 때 쓰는 꼴: 공백과 앞 기호를 빼고 전각·호환 글자를 하나로."""
    return _BULLET.sub("", re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)))


def _md_keys(lines):
    """원고에서 통째로 뺄 수 있는 줄(문단·제목·목록)의 {꼴: [줄 번호]}. 표·코드 펜스 안은 넣지 않는다."""
    from make_hwpx_blocks import MD_FENCE, md_inline, md_plain, md_unmark
    keys, fence, table = {}, None, 0
    for k, line in enumerate(lines):
        f = MD_FENCE.match(line)
        if f and fence in (None, f.group(1)[0]):
            fence = None if fence else f.group(1)[0]
            continue
        opened = len(re.findall(r"<table\b", line, re.I))
        inside = fence or table or opened
        table = max(0, table + opened - len(re.findall(r"</table\s*>", line, re.I)))
        if inside or line.lstrip().startswith("|"):
            continue
        text = re.sub(r"^(?:#{1,6}|[-*+>])\s+", "", line.strip())
        key = _key(md_plain(md_inline(md_unmark(text))))
        if key:
            keys.setdefault(key, []).append(k)
    return keys


def drop(markdown: str, scanned: dict) -> tuple[str, list[dict]]:
    """가려진 글을 원고에서 뺀다. (고친 원고, [{"page", "text", "reason"}] 남긴 글)

    원고의 한 줄이 가려진 줄(또는 이어진 몇 줄)과 통째로 같고, 같은 문구가 보이는 글에 없을 때만 뺀다."""
    lines = markdown.split("\n")
    keys = _md_keys(lines)
    longest = max(map(len, keys), default=0)
    seen = "\n".join(_key("".join(c for line in page for c, h in line if not h)) for page in scanned["_pages"])
    whole = {e["page"] for e in scanned["covered_text"] if e.get("whole_page")}
    found, kept = {}, []

    def keep(page, text, reason):
        kept.append({"page": page, "text": text, "reason": reason})
    for number, page in enumerate(scanned["_pages"], 1):
        rows = []                                   # (글, 통째로 가려졌나) — 가려진 글이 있는 줄만, 끊긴 곳은 None
        for line in page:
            text = "".join(c for c, h in line if h).strip()
            rows.append((text, all(h for c, h in line if c.strip())) if text else None)
        i = 0
        while i < len(rows):
            if rows[i] is None:
                i += 1
                continue
            text, full = rows[i]
            if number in whole or not full:
                keep(number, text, "쪽의 글이 모두 가려져 스캔 글자층일 수 있음" if number in whole else "줄의 일부만 가려짐")
                i += 1
                continue
            best, joined = None, ""
            for j in range(i, len(rows)):
                if rows[j] is None or not rows[j][1]:
                    break
                joined += rows[j][0]
                key = _key(joined)
                if len(key) > longest:
                    break
                if key in keys:
                    best = (j + 1, key)
            if best:
                found.setdefault(best[1], []).append((number, " ".join(t for t, _ in rows[i:best[0]])))
                i = best[0]
            else:
                keep(number, text, "원고에서 같은 줄을 찾지 못함(다른 글과 이어졌거나 표 안)")
                i += 1
    gone = set()
    for key, places in found.items():
        reason = ("보이는 글에도 같은 문구가 있음" if key in seen else
                  "원고에 같은 줄이 여럿임" if len(keys[key]) > len(places) else None)
        if reason:
            for number, text in places:
                keep(number, text, reason)
        else:
            gone.update(keys[key])
    if not gone:
        return markdown, kept
    out = []
    for k, line in enumerate(lines):
        if k in gone:
            continue
        if not line.strip() and k - 1 in gone and (not out or not out[-1].strip()):
            continue                                # 뺀 줄 앞뒤의 빈 줄이 겹쳐 빈 문단이 생기지 않게
        out.append(line)
    return "\n".join(out), sorted(kept, key=lambda k: k["page"])


def public(scanned: dict) -> dict:
    """결과 JSON 에 넣을 것만: covered_text 는 있을 때만, 확인하지 못했으면 covered_text_unchecked."""
    out = {}
    if scanned["covered_text"]:
        out["covered_text"] = scanned["covered_text"]
    if scanned.get("unchecked"):
        out["covered_text_unchecked"] = scanned["unchecked"]
    return out


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if args and args[0] in ("-h", "--help") else 2
    if not Path(args[0]).is_file():
        print(f"오류: 파일을 찾을 수 없습니다: {args[0]}", file=sys.stderr)
        return 1
    scanned = scan(Path(args[0]))
    print(json.dumps({"covered_text": [], **public(scanned)}, ensure_ascii=False, indent=1))
    return 3 if scanned.get("unchecked") else 0


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
