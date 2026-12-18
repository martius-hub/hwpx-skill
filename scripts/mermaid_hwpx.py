"""Mermaid 흐름도를 한글 도형(묶음 개체)으로 그린다. hwpx_diagrams.py 의 "mermaid" 블록이 쓴다.

배치(노드 자리·연결선 경로)는 Node.js 20+ 에서 mermaid_layout.mjs 가 Mermaid 13.0.0 으로 구하고,
여기서는 그 좌표를 mm 로 줄여 사각형·마름모·타원·다각형·선 도형으로 옮긴다. 그림(PNG)이 아니라 도형이라
받은 사람이 한글에서 글자·색·자리를 고칠 수 있다. 흐름도(flowchart·graph)만 그린다.

  layout(source)            -> 배치 JSON(dict). Node 가 없거나 문법이 틀리면 MermaidError
  draw(book, data, ...)     -> 배치 JSON 을 한 문단 묶음 개체로 문서에 넣는다
"""
import json
import os
import re
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "mermaid_layout.mjs")
PX_MM = 25.4 / 96          # Mermaid 의 px(96dpi) 한 칸
FONT_PX = 16               # Mermaid 가 글 폭을 잰 글자 크기(px)
MIN_PT = 7.5               # 이보다 작아지면 읽기 어려우니 알린다


class MermaidError(Exception):
    pass


def _node():
    exe = shutil.which("node")
    if not exe:
        raise MermaidError("mermaid 블록은 Node.js 20 이상이 필요합니다(설치되어 있지 않음). "
                           "Node 없이 그리려면 \"flow\"·\"chevrons\" 블록을 쓰세요")
    try:
        ver = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
        major = int(ver.lstrip("v").split(".")[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        major = 0
    if major < 20:
        raise MermaidError(f"mermaid 블록은 Node.js 20 이상이 필요합니다(지금 {ver or '알 수 없음'})")
    return exe


def layout(source):
    """Mermaid 흐름도 원문 -> 배치 JSON."""
    if isinstance(source, list):
        source = "\n".join(source)
    if not isinstance(source, str) or not source.strip():
        raise MermaidError("mermaid 블록의 \"source\" 가 비었습니다")
    r = subprocess.run([_node(), SCRIPT, "-"], input=source, capture_output=True, encoding="utf-8", timeout=120)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        raise MermaidError(f"mermaid_layout.mjs 가 결과를 내지 못했습니다: {(r.stderr or r.stdout).strip()[:300]}") from None
    if not data.get("ok"):
        raise MermaidError(data.get("error", "알 수 없는 오류"))
    return data


# ---------------------------------------------------------------- 그리기
def _lines(label):
    """노드 글: <br> 은 줄 나눔, 나머지 HTML 꼬리표는 뺀다."""
    t = re.sub(r"<br\s*/?>", "\n", label or "", flags=re.I)
    t = re.sub(r"</?[a-zA-Z][^>]*>", "", t)
    t = t.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return [s.strip() for s in t.split("\n")] or [""]


def _shape_pts(shape, x0, y0, w, h):
    """다각형으로 그리는 모양의 꼭짓점(mm). 사각형·둥근 사각형·타원은 None."""
    x1, y1, cy = x0 + w, y0 + h, y0 + h / 2
    if shape == "diamond":
        return [(x0 + w / 2, y0), (x1, cy), (x0 + w / 2, y1), (x0, cy)]
    if shape == "hexagon":
        k = min(h / 2, w / 4)
        return [(x0 + k, y0), (x1 - k, y0), (x1, cy), (x1 - k, y1), (x0 + k, y1), (x0, cy)]
    k = min(h * 0.45, w / 4)
    if shape == "lean_right":
        return [(x0 + k, y0), (x1, y0), (x1 - k, y1), (x0, y1)]
    if shape == "lean_left":
        return [(x0, y0), (x1 - k, y0), (x1, y1), (x0 + k, y1)]
    if shape == "trapezoid":
        return [(x0 + k, y0), (x1 - k, y0), (x1, y1), (x0, y1)]
    if shape == "inv_trapezoid":
        return [(x0, y0), (x1, y0), (x1 - k, y1), (x0 + k, y1)]
    if shape == "odd":                       # 깃발(왼쪽이 오목)
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0 + k * 0.7, cy)]
    return None


TIPS = {"arrow": "ARROW", "circle": "FILLED_CIRCLE", "cross": "FILLED_DIAMOND"}


def _touch(points, nodes, src, dst):
    """마름모에 닿는 끝점: Mermaid 는 마름모 아래·위 꼭짓점 옆으로 선을 내므로 끝 도막을 마름모 변까지 늘인다(px)."""
    pts = [list(p) for p in points]
    for idx, nb, nid in ((0, 1, src), (-1, -2, dst)):
        n = nodes.get(nid)
        if not n or n.get("shape") != "diamond" or len(pts) < 2:
            continue
        (x, y), (qx, qy) = pts[idx], pts[nb]
        cx, cy, hw, hh = n["x"], n["y"], n["w"] / 2, n["h"] / 2
        if abs(x - qx) < 0.01 and abs(x - cx) < hw:            # 세로 도막: 그 x 에서 마름모 변의 y
            dy = hh * (1 - abs(x - cx) / hw)
            pts[idx][1] = cy + dy if y > cy else cy - dy
        elif abs(y - qy) < 0.01 and abs(y - cy) < hh:          # 가로 도막
            dx = hw * (1 - abs(y - cy) / hh)
            pts[idx][0] = cx + dx if x > cx else cx - dx
    return pts


def describe(data, limit=12):
    """대체텍스트: 흐름도의 노드 글을 차례대로(화면낭독기가 읽는다)."""
    names = [" ".join(_lines(n.get("label"))) for n in data.get("nodes", [])]
    more = f" 외 {len(names) - limit}개" if len(names) > limit else ""
    return f"흐름도: {' → '.join(names[:limit])}{more}"


def draw(b, data, width_mm=None, size=None, alt=None):
    """배치 JSON 을 본문 폭(width_mm, 기본 본문 폭)에 맞춰 줄여 묶음 개체 한 문단으로 넣는다.
    글자 크기(size, pt)를 주지 않으면 줄인 비율에 맞춘다(작게 줄면 MIN_PT 까지, 그보다 작으면 경고).
    alt: 묶음 개체 설명(대체텍스트). 없으면 노드 글을 차례대로 잇는다."""
    import shapes as S
    from art import shade, tint

    d, G, C, F = b.D, b.G, b.C, b.F
    if not data.get("nodes"):
        raise MermaidError("흐름도에 노드가 없습니다")
    pad = 4.0                                            # px: 선 두께·화살촉이 잘리지 않게
    W_px, H_px = data["width"] + 2 * pad, data["height"] + 2 * pad
    avail = min(width_mm or b.W, b.W)
    s = min(avail / W_px, PX_MM * 0.9)                   # 크게 키우지 않는다(원래 크기의 0.9배까지)
    pt_auto = FONT_PX * s / 0.3528 * 0.92                # Mermaid 가 잰 글 폭보다 약간 작게(한컴 글꼴 폭 차이)
    pt = size or max(round(pt_auto, 1), MIN_PT)
    warn = (f"흐름도가 넓어 글자가 {pt_auto:.1f}pt 로 작아질 자리라 {MIN_PT}pt 로 두었습니다(글이 도형을 넘칠 수 있음). "
            "방향을 TD 로 바꾸거나 노드를 줄이세요") if not size and pt_auto < MIN_PT else None
    X = lambda v: (v + pad) * s                          # noqa: E731 - px -> mm
    accent, accent2 = C["accent"], C.get("accent2", C["accent"])
    ink = C["ink"]
    lw = 0.3
    kids = []
    by_id = {n["id"]: n for n in data["nodes"]}

    def tp(lines, bold=False, color=None, psize=None):
        out = ""
        for ln_ in lines:
            out += d.p(ln_, pp=d.pp(align="CENTER", line=115), size=psize or pt, bold=bold, color=color or ink,
                       font=F["table"])
        return out

    for g in data.get("groups", []):                     # 묶음(subgraph): 옅은 바탕 + 점선 테, 제목은 위쪽
        x0, y0 = X(g["x"] - g["w"] / 2), X(g["y"] - g["h"] / 2)
        kids.append(G.el("rect", g["w"] * s, g["h"] * s, fill=tint(accent, 0.94), line=("DASH", 0.25, tint(accent, 0.35)),
                         round_=6, at=(x0, y0), level=1))
        if g.get("title"):
            tx, ty = g["title_at"] or (g["x"], g["y"] - g["h"] / 2 + 12)
            tw = g["w"] * s - 2
            kids.append(G.el("rect", tw, pt * 0.3528 * 1.6, text=tp(_lines(g["title"]), bold=True, color=shade(accent, 0.25)),
                             fill=None, line=S.NOLINE, margin=(0, 0, 0, 0), valign="CENTER",
                             at=(X(tx) - tw / 2, X(ty) - pt * 0.3528 * 0.8), level=1))

    for e in data.get("edges", []):                      # 연결선: 꺾인 경로를 선 도막으로, 끝 도막에 화살촉
        pts = [(X(x), X(y)) for x, y in _touch(e["points"], by_id, e.get("from"), e.get("to"))]
        pts = [p for i, p in enumerate(pts) if i == 0 or abs(p[0] - pts[i - 1][0]) + abs(p[1] - pts[i - 1][1]) > 0.05]
        if len(pts) < 2:
            continue
        style = ("DOT" if e.get("pattern") == "dotted" else "SOLID", 0.6 if e.get("thick") else lw, shade(accent, 0.2))
        for i in range(len(pts) - 1):
            (ax, ay), (bx, by) = pts[i], pts[i + 1]
            x0, y0 = min(ax, bx), min(ay, by)
            head = TIPS.get(e.get("start")) if i == 0 and e.get("start") else "NORMAL"
            tail = TIPS.get(e.get("end")) if i == len(pts) - 2 and e.get("end") else "NORMAL"
            kids.append(G.el("line", max(abs(bx - ax), 0.2), max(abs(by - ay), 0.2), line=style,
                             p1=(ax - x0, ay - y0), p2=(bx - x0, by - y0), at=(x0, y0), level=1,
                             head=head or "NORMAL", tail=tail or "NORMAL", hsz="SMALL_SMALL"))

    for n in data["nodes"]:                              # 노드: 모양별 도형, 글은 도형 안 가운데
        w, h = n["w"] * s, n["h"] * s
        x0, y0 = X(n["x"]) - w / 2, X(n["y"]) - h / 2
        shape = n.get("shape") or "square"
        decision = shape in ("diamond", "hexagon")
        fill = tint(accent2, 0.85) if decision else tint(accent, 0.88)
        line = ("SOLID", lw + 0.1, shade(accent2, 0.1) if decision else accent)
        text = tp(_lines(n.get("label")))
        m = (0.6, 0.6, 0.2, 0.2)
        pts = _shape_pts(shape, x0, y0, w, h)
        if pts:
            kids.append(G.poly(pts, text=text, fill=fill, line=line, margin=m, at=(0, 0), level=1))
        elif shape in ("circle", "doublecircle", "ellipse"):
            kids.append(G.el("ellipse", w, h, text=text, fill=fill, line=line, margin=m, at=(x0, y0), level=1))
            if shape == "doublecircle":
                kids.append(G.el("ellipse", w - 1.2, h - 1.2, fill=None, line=line, at=(x0 + 0.6, y0 + 0.6), level=1))
        else:
            r = {"round": 20, "stadium": 50, "cylinder": 30}.get(shape, 0)
            kids.append(G.el("rect", w, h, text=text, fill=fill, line=line, round_=r, margin=m, at=(x0, y0), level=1))
            if shape == "subroutine":                    # 양옆 세로줄(하위 절차)
                k = min(1.6, w / 8)
                for xx in (x0 + k, x0 + w - k):
                    kids.append(G.el("line", 0.2, h, line=line, p1=(0, 0), p2=(0, h), at=(xx, y0), level=1))

    for e in data.get("edges", []):                      # 연결선 글: 흰 바탕 상자(선 위에 얹는다)
        if not e.get("label") or not e.get("label_at"):
            continue
        lines = _lines(e["label"])
        lpt = max(round(pt * 0.9, 1), MIN_PT)
        tw = max(len(x) for x in lines) * lpt * 0.3528 + 2.0
        th = len(lines) * lpt * 0.3528 * 1.25 + 0.8
        cx, cy = X(e["label_at"][0]), X(e["label_at"][1])
        kids.append(G.el("rect", tw, th, text=tp(lines, color=shade(accent, 0.3), psize=lpt), fill="#FFFFFF", line=S.NOLINE,
                         margin=(0, 0, 0, 0), valign="CENTER", at=(cx - tw / 2, cy - th / 2), level=1))

    grp = G.group(W_px * s, H_px * s, kids)
    from xml.sax.saxutils import escape
    tail = "<hp:shapeComment>묶음 개체입니다.</hp:shapeComment>"
    if grp.endswith(tail + "</hp:container>"):
        grp = grp[: -len(tail + "</hp:container>")] + f"<hp:shapeComment>{escape(alt or describe(data))}</hp:shapeComment></hp:container>"
    b.add(d.p_obj(grp, pp=d.pp(align="CENTER", line=100, prev=1.2, nxt=1.2)))
    info = {"nodes": len(data["nodes"]), "edges": len(data.get("edges", [])), "font_pt": pt,
            "width_mm": round(W_px * s, 1), "height_mm": round(H_px * s, 1)}
    if warn:
        info["warning"] = warn
    return info
