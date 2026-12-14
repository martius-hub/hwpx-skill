"""렌더한 쪽 그림 위에 찾을 글을 형광펜으로 칠한다 (render_hwpx.py --highlight 가 쓴다).

채운 값·고친 문구가 어디에 어떻게 들어갔는지 눈으로 빨리 확인하려는 것이다. 문서 파일(.hwpx)은
건드리지 않고 render 폴더의 그림만 칠한다.

- rhwp 엔진: rhwp 가 쓴 쪽 SVG 는 글자마다 <text x y> 하나다. 글자를 SVG 차례대로 이어 찾을 글(빈칸은
  무시)과 맞추고, 맞은 글자 자리에 반투명 노란 사각형을 그 쪽의 맨 위에 그린다. 쪽 SVG 파일과
  pages.html(Chromium 이 PDF·PNG 로 찍는 것)에 같이 넣으므로 PNG 에도 나온다. 줄이 바뀌어도 이어 찾는다.
- 한컴 엔진(PDF): PyMuPDF(fitz)가 있으면 PDF 글자 위치로 칠한 사본(highlighted.pdf)을 쪽 그림으로
  만든다. 없으면 칠하지 못했다고 알린다. PDF 에서는 found 가 칠한 자리 수다(줄이 바뀌거나 띄어
  쓴 곳에서 한 번 찾은 글이 자리 여럿으로 나뉠 수 있다).
- 결과에는 찾을 글 대신 차례 번호·글자 수·찾은 수·쪽만 적는다(값이 개인정보일 수 있다).
"""
import html
import re
import unicodedata

TEXT = re.compile(r"<text\b([^>]*)>([^<]*)</text>")
ATTR = re.compile(r'([\w:-]+)="([^"]*)"')
ROOT_SVG = '<svg xmlns="http://www.w3.org/2000/svg"'
FILL = "#ffe600"
OPACITY = "0.45"
MARK = "hwpx-highlights"


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text or ""))


def glyphs(svg):
    """[{'c', 'x', 'y', 'fs', 'w', 'hidden'}] — SVG 에 나온 차례. 돌린 글자(transform·rotate)는 끊김(None)."""
    out = []
    for m in TEXT.finditer(svg):
        attrs = dict(ATTR.findall(m.group(1)))
        text = html.unescape(m.group(2))
        if "transform" in attrs or "rotate" in attrs or len(text) != 1:
            out.append(None)
            continue
        try:
            x, y = float(attrs["x"]), float(attrs["y"])
            fs = float(attrs.get("font-size", "16"))
        except (KeyError, ValueError):
            out.append(None)
            continue
        if not text.strip():
            continue
        w = attrs.get("textLength")
        out.append({"c": unicodedata.normalize("NFC", text), "x": x, "y": y, "fs": fs,
                    "w": float(w) if w else None, "hidden": attrs.get("fill-opacity") == "0"})
    return out


def _width(g, nxt):
    if g["w"]:
        return g["w"]
    wide = unicodedata.east_asian_width(g["c"]) in "WF"
    guess = g["fs"] * (0.95 if wide else 0.55)
    if nxt and abs(nxt["y"] - g["y"]) < 0.5 and 0 < nxt["x"] - g["x"] < guess * 1.2:
        return nxt["x"] - g["x"]
    return guess


def find(gs, needle):
    """찾을 글(빈칸 무시)이 맞는 글자 묶음들: [[글자 순번, ...], ...]. 안 보이는 글자(fill-opacity 0)는
    찾을 글에 없으면 건너뛴다(rhwp 가 가운뎃점 등을 따로 그릴 때 남기는 자리)."""
    key = norm(needle)
    hits, i, n = [], 0, len(gs)
    if not key:
        return hits
    while i < n:
        g = gs[i]
        if g is None or g["c"] != key[0]:
            i += 1
            continue
        k, j, used = 0, i, []
        while j < n and k < len(key):
            cur = gs[j]
            if cur is None:
                break
            if cur["c"] == key[k]:
                used.append(j)
                k += 1
            elif not cur["hidden"]:
                break
            j += 1
        if k == len(key):
            hits.append(used)
            i = j
        else:
            i += 1
    return hits


def rects(gs, used):
    """맞은 글자들을 줄마다 사각형 하나로: [(x, y, w, h)]."""
    out = []
    for idx in used:
        g = gs[idx]
        nxt = gs[idx + 1] if idx + 1 < len(gs) else None
        x0, x1 = g["x"], g["x"] + _width(g, nxt)
        top, bottom = g["y"] - g["fs"] * 0.88, g["y"] + g["fs"] * 0.22
        if out and abs(out[-1][4] - g["y"]) < 0.5 and x0 - out[-1][1] < g["fs"]:
            last = out[-1]
            out[-1] = [last[0], max(last[1], x1), min(last[2], top), max(last[3], bottom), last[4]]
        else:
            out.append([x0, x1, top, bottom, g["y"]])
    return [(a, t, b - a, d - t) for a, b, t, d, _y in out]


def overlay(boxes):
    if not boxes:
        return ""
    parts = "".join(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}"/>' for x, y, w, h in boxes)
    return f'<g id="{MARK}" fill="{FILL}" fill-opacity="{OPACITY}" pointer-events="none">{parts}</g>'


def _inject(svg, layer):
    end = svg.rstrip().rfind("</svg>")
    return svg if end < 0 or not layer else svg[:end] + layer + svg[end:]


def page_overlays(svgs, needles):
    """쪽 SVG 글들과 찾을 글들 → (쪽마다 덧그릴 층, 결과 목록)."""
    layers, results = [], [{"index": i, "chars": len(norm(t)), "found": 0, "pages": []}
                           for i, t in enumerate(needles)]
    for page, svg in enumerate(svgs, 1):
        gs = glyphs(svg)
        boxes = []
        for i, needle in enumerate(needles):
            hits = find(gs, needle)
            if hits:
                results[i]["found"] += len(hits)
                results[i]["pages"].append(page)
                for used in hits:
                    boxes += rects(gs, used)
        layers.append(overlay(boxes))
    return layers, results


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:     # 줄 끝은 rhwp 가 쓴 그대로 둔다(Windows)
        return f.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def highlight_rhwp(output, svg_names, html_name, needles):
    """rhwp 출력 폴더의 쪽 SVG 와 pages.html 에 형광펜 층을 넣는다. 결과 dict."""
    paths = [output / n for n in svg_names]
    svgs = [_read(p) for p in paths]
    layers, results = page_overlays(svgs, needles)
    for p, svg, layer in zip(paths, svgs, layers):
        if layer:
            _write(p, _inject(svg, layer))
    report = {"engine": "svg", "items": results,
              "missing": [r["index"] for r in results if not r["found"]]}
    if html_name and any(layers):
        page_html = output / html_name
        doc = _read(page_html)
        starts = [m.start() for m in re.finditer(re.escape(ROOT_SVG), doc)]
        if len(starts) != len(svgs):
            report["warning"] = "pages.html 의 쪽 수가 SVG 와 달라 PDF·PNG 에는 칠하지 못했다(SVG 에만 있음)."
        else:
            ends = [s - 1 for s in starts[1:]] + [len(doc.rstrip())]
            for end, layer in sorted(zip(ends, layers), reverse=True):
                cut = doc.rfind("</svg>", 0, end + 1)
                if layer and cut >= 0:
                    doc = doc[:cut] + layer + doc[cut:]
            _write(page_html, doc)
    return report


def highlight_pdf(pdf, out_pdf, needles):
    """PDF 글자 위치로 칠한 사본을 쓴다(PyMuPDF 필요). 결과 dict, 못 하면 {'unavailable': 이유}."""
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            fitz = None
    if fitz is None:
        return {"unavailable": "PyMuPDF(fitz)가 없어 한컴 PDF 에는 칠하지 못했다. pip install pymupdf 또는 --engine rhwp."}
    results = [{"index": i, "chars": len(norm(t)), "found": 0, "pages": []} for i, t in enumerate(needles)]
    doc = fitz.open(str(pdf))
    try:
        for number, page in enumerate(doc, 1):
            for i, needle in enumerate(needles):
                areas = page.search_for(needle.strip()) or page.search_for(norm(needle))
                if not areas:
                    continue
                results[i]["found"] += len(areas)
                results[i]["pages"].append(number)
                for area in areas:
                    page.draw_rect(area, color=None, fill=(1, 0.9, 0), fill_opacity=float(OPACITY), overlay=True)
        doc.save(str(out_pdf))
    finally:
        doc.close()
    return {"engine": "pdf", "items": results, "missing": [r["index"] for r in results if not r["found"]]}
