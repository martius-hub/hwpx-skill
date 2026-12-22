"""Mermaid 흐름도를 한글 도형(묶음 개체)으로 그린다. hwpx_diagrams.py 의 "mermaid" 블록이 쓴다.

배치(노드 자리·연결선 경로)는 Node.js 20+ 에서 mermaid_layout.mjs 가 Mermaid 13.0.0 으로 구하고,
여기서는 그 좌표를 mm 로 줄여 사각형·마름모·타원·다각형·선 도형으로 옮긴다. 그림(PNG)이 아니라 도형이라
받은 사람이 한글에서 글자·색·자리를 고칠 수 있다. 흐름도(flowchart·graph)만 그린다.

  layout(source)            -> 배치 JSON(dict). Node 가 없거나 문법이 틀리면 MermaidError
  swimlanes(data)           -> 맨 바깥 subgraph 를 담당 띠(스윔레인)로 다시 놓은 배치 JSON
  draw(book, data, ...)     -> 배치 JSON 을 한 문단 묶음 개체로 문서에 넣는다
  parse_ishikawa(source)    -> 어골도(ishikawa) 원문을 결과·원인 나무로(Node 없이, Mermaid 13 규칙)
  draw_ishikawa(book, tree) -> 어골도를 한 문단 묶음 개체로 넣는다
  render(book, block)       -> 블록({"source"|"layout", "lanes", "width_mm", "size", "alt"})의 첫 줄을 보고
                               흐름도·스윔레인·어골도 가운데 하나로 그린다(hwpx_diagrams·make_hwpx_blocks 공통)

book 은 gosu Book 이거나 같은 모양(D.p·D.pp·D.p_obj·D._next_oid, G=Shapes, C·F 색·글꼴, W 본문 폭 mm,
add(xml))을 갖춘 것이면 된다.
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_ENGINE = os.path.join(HERE, "gosu", "engine")          # shapes·art(도형 XML·색)
if _ENGINE not in sys.path:
    sys.path.insert(0, _ENGINE)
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


DRAW_PAD = 4.0             # px: 그림 둘레 여백(선 두께·화살촉이 잘리지 않게)


def _fit(data, avail, size=None):
    """본문 폭(avail, mm; None 이면 제한 없음)에 맞춘 비율(mm/px), 비율대로 줄인 글자 크기, 실제로 쓸 글자 크기(pt)."""
    s = PX_MM * 0.9                                      # 크게 키우지 않는다(원래 크기의 0.9배까지)
    if avail:
        s = min(avail / (data["width"] + 2 * DRAW_PAD), s)
    pt_auto = FONT_PX * s / 0.3528 * 0.92                # Mermaid 가 잰 글 폭보다 약간 작게(한컴 글꼴 폭 차이)
    return s, pt_auto, size or max(round(pt_auto, 1), MIN_PT)


def _label_box(lines, pt):
    """연결선 글 상자: (글자 크기 pt, 너비 mm, 높이 mm)."""
    lpt = max(round(pt * 0.9, 1), MIN_PT)
    return lpt, max(len(x) for x in lines) * lpt * 0.3528 + 2.0, len(lines) * lpt * 0.3528 * 1.25 + 0.8


def label_hits(data, avail=None, size=None, room=0.0):
    """연결선 글 상자가 노드와 겹치는(room px 보다 가까운) (연결선 id, 노드 id) 목록. draw() 와 같은 상자 크기로 잰다."""
    s, _, pt = _fit(data, avail, size)
    hits = []
    for e in data.get("edges", []):
        if not e.get("label") or not e.get("label_at"):
            continue
        _, tw, th = _label_box(_lines(e["label"]), pt)
        x, y = e["label_at"]
        hits += [(e.get("id"), n["id"]) for n in data["nodes"]
                 if abs(n["x"] - x) < (n["w"] + tw / s) / 2 + room and abs(n["y"] - y) < (n["h"] + th / s) / 2 + room]
    return hits


def draw(b, data, width_mm=None, size=None, alt=None):
    """배치 JSON 을 본문 폭(width_mm, 기본 본문 폭)에 맞춰 줄여 묶음 개체 한 문단으로 넣는다.
    글자 크기(size, pt)를 주지 않으면 줄인 비율에 맞춘다(작게 줄면 MIN_PT 까지, 그보다 작으면 경고).
    alt: 묶음 개체 설명(대체텍스트). 없으면 노드 글을 차례대로 잇는다."""
    import shapes as S
    from art import shade, tint

    d, G, C, F = b.D, b.G, b.C, b.F
    if not data.get("nodes"):
        raise MermaidError("흐름도에 노드가 없습니다")
    pad = DRAW_PAD
    W_px, H_px = data["width"] + 2 * pad, data["height"] + 2 * pad
    avail = min(width_mm or b.W, b.W)
    s, pt_auto, pt = _fit(data, avail, size)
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

    for k, ln in enumerate(data.get("lanes", [])):       # 스윔레인: 띠(번갈아 옅은 바탕) + 머리 칸(담당)
        x0, y0, w0, h0 = ln["box"]
        kids.append(G.el("rect", w0 * s, h0 * s, fill=tint(accent, 0.95) if k % 2 == 0 else "#FFFFFF",
                         line=("SOLID", 0.2, tint(accent, 0.45)), at=(X(x0), X(y0)), level=1))
        hx, hy, hw, hh = ln["head"]
        kids.append(G.el("rect", hw * s, hh * s, text=tp(_lines(ln["title"]), bold=True, color=shade(accent, 0.3)),
                         fill=tint(accent, 0.78), line=("SOLID", 0.2, tint(accent, 0.45)), margin=(0.5, 0.5, 0.3, 0.3),
                         at=(X(hx), X(hy)), level=1))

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
        lpt, tw, th = _label_box(lines, pt)
        cx, cy = X(e["label_at"][0]), X(e["label_at"][1])
        kids.append(G.el("rect", tw, th, text=tp(lines, color=shade(accent, 0.3), psize=lpt), fill="#FFFFFF", line=S.NOLINE,
                         margin=(0, 0, 0, 0), valign="CENTER", at=(cx - tw / 2, cy - th / 2), level=1))

    grp = G.group(W_px * s, H_px * s, kids)
    info = {"nodes": len(data["nodes"]), "edges": len(data.get("edges", [])), "font_pt": pt,
            "width_mm": round(W_px * s, 1), "height_mm": round(H_px * s, 1)}
    return _place(b, grp, alt or describe(data), info, warn)


# ---------------------------------------------------------------- 스윔레인
LANE_GAP = 44        # px: 이웃한 단계(열) 사이
STACK_GAP = 22       # px: 한 칸 안에 겹쳐 놓는 노드 사이
LANE_PAD = 14        # px: 띠 안쪽 여백
LABEL_GAP = 4        # px: 연결선 글 상자와 노드 사이


def _text_px(text, px=FONT_PX):
    return sum(px if ord(ch) > 0x2E7F else px * 0.55 for ch in text)


def swimlanes(data, avail=None, size=None):
    """담당 띠로 다시 놓은 배치. 연결선 글이 노드와 겹치거나 거의 닿으면(LABEL_GAP) 글 상자만큼 여백을 넓히고 빈자리로 옮겨 다시 놓는다.
    avail(그림이 들어갈 폭 mm)·size(글자 pt): 줄여 그릴 때의 글 상자 크기를 재는 데 쓴다."""
    out, best = _swimlanes(data), None
    for _ in range(8):                                       # 넓히면 더 줄여 그리므로 글 상자가 다시 커진다
        near = len(label_hits(out, avail, size, LABEL_GAP - 0.1))
        cost = (len(label_hits(out, avail, size)) if near else 0, near)
        if best is None or cost < best[0]:
            best = (cost, out)
        if not near:
            break
        s, _, pt = _fit(out, avail, size)
        s *= 0.98
        boxes = {}
        for e in data.get("edges", []):
            if e.get("label"):
                _, tw, th = _label_box(_lines(e["label"]), pt)
                boxes[e["id"]] = (tw / s, th / s)
        out = _swimlanes(data, boxes)
    return best[1]                                           # 폭이 모자라 끝내 겹치면 가장 덜 겹친 배치


def _spot(pts, box, nodes, heads, labels, size):
    """연결선 글 가운데 자리: 긴 도막부터, 도막 가운데에서 바깥으로 옮기며 노드와 겹치지 않는 첫 자리를 고른다.
    되도록 머리 칸·다른 글도 피하고 그림 안에 든다. nodes·heads·labels: (가운데 x, 가운데 y, 너비, 높이)."""
    (w, h), best = box, None

    def hits(others, x, y, room=0.0):
        return sum(abs(ox - x) < (ow + w) / 2 + room and abs(oy - y) < (oh + h) / 2 + room for ox, oy, ow, oh in others)
    segs = sorted(zip(pts, pts[1:]), key=lambda q: -abs(q[1][0] - q[0][0]) - abs(q[1][1] - q[0][1]))
    for (ax, ay), (bx, by) in segs:
        n = max(int((abs(bx - ax) + abs(by - ay)) / 4), 1)       # 가운데에서 2px 씩
        for i in range(n + 1):
            for t in {0.5 + i / n / 2, 0.5 - i / n / 2}:
                x, y = ax + (bx - ax) * t, ay + (by - ay) * t
                out = x < w / 2 or y < h / 2 or x > size[0] - w / 2 or y > size[1] - h / 2
                cost = (hits(nodes, x, y), hits(nodes, x, y, LABEL_GAP - 0.1) + hits(heads, x, y) + out, hits(labels, x, y))
                if best is None or cost < best[0]:
                    best = (cost, [round(x, 2), round(y, 2)])
                if not any(cost):
                    return best[1]
    return best[1]


def _swimlanes(data, boxes=None):
    """맨 바깥 subgraph 하나하나를 담당 띠로 보고, 연결 순서대로 단계(열)를 매겨 다시 놓는다.
    가로 흐름(LR·RL)이면 띠가 가로, 세로 흐름(TB·TD·BT)이면 띠가 세로다. 노드 크기는 Mermaid 가 잰 대로 쓴다.
    boxes({연결선 id: 글 상자 (너비, 높이) px})를 주면 그 글이 노드와 겹치지 않게 여백과 자리를 잡는다."""
    groups = data.get("groups") or []
    parent = {g["id"]: g.get("parent") for g in groups}
    top = [g for g in groups if not g.get("parent")]
    if not top:
        raise MermaidError("lanes 는 subgraph 로 담당(띠)을 나눠야 합니다. 예: subgraph 민원인 … end")

    def root(gid):
        seen = set()
        while gid and parent.get(gid) and gid not in seen:
            seen.add(gid)
            gid = parent[gid]
        return gid

    lanes = [{"id": g["id"], "title": g.get("title") or g["id"]} for g in top]
    lane_of = {}
    for n in data["nodes"]:
        lid = root(n.get("group"))
        if lid is None:
            if not any(ln["id"] is None for ln in lanes):
                lanes.append({"id": None, "title": ""})
        lane_of[n["id"]] = next(k for k, ln in enumerate(lanes) if ln["id"] == lid)
    lr = data.get("direction") in ("LR", "RL")
    rev = data.get("direction") in ("RL", "BT")
    nodes = {n["id"]: dict(n) for n in data["nodes"]}
    order = list(nodes)
    edges = [e for e in data.get("edges", []) if e.get("from") in nodes and e.get("to") in nodes]

    # 단계: 되돌아가는 연결선(순환)을 빼고 가장 긴 경로 길이
    out_e = {k: [] for k in order}
    for e in edges:
        if e["from"] != e["to"]:
            out_e[e["from"]].append(e["to"])
    state, back = {}, set()

    def dfs(u):
        state[u] = 1
        for v in out_e[u]:
            if state.get(v) == 1:
                back.add((u, v))
            elif v not in state:
                dfs(v)
        state[u] = 2
    for k in order:
        if k not in state:
            dfs(k)
    rank = {k: 0 for k in order}
    for _ in range(len(order)):
        changed = False
        for e in edges:
            u, v = e["from"], e["to"]
            if u != v and (u, v) not in back and rank[v] < rank[u] + 1:
                rank[v], changed = rank[u] + 1, True
        if not changed:
            break
    last = max(rank.values())
    rank0 = dict(rank)                                       # 뒤집기 전(앞으로 가는 선 판별)
    if rev:
        rank = {k: last - r for k, r in rank.items()}

    msz = (lambda n: n["w"]) if lr else (lambda n: n["h"])      # noqa: E731 - 흐름 방향 크기
    csz = (lambda n: n["h"]) if lr else (lambda n: n["w"])      # noqa: E731 - 띠 폭 방향 크기
    head = (max(64, min(132, max(_text_px(t) for ln in lanes for t in _lines(ln["title"])) + 20)) if lr
            else FONT_PX * 2.4)
    boxes = boxes or {}
    mbox = lambda e: boxes[e["id"]][0 if lr else 1] if e["id"] in boxes else 0      # noqa: E731 - 글 상자의 흐름 방향 크기
    cbox = lambda e: boxes[e["id"]][1 if lr else 0] if e["id"] in boxes else 0      # noqa: E731 - 띠 폭 방향 크기
    cells = {}
    for k in order:
        cells.setdefault((lane_of[k], rank[k]), []).append(k)
    rank_sz = [max([msz(nodes[k]) for k in order if rank[k] == r] or [40]) for r in range(last + 1)]
    gap = [LANE_GAP] * (last + 2)          # gap[r]: 단계 r 앞의 틈. 꺾이는 자리에 연결선 글이 오면 그만큼 넓힌다
    for e in edges:
        if e.get("label") and rank0[e["to"]] > rank0[e["from"]]:
            lw = max(_text_px(t, FONT_PX * 0.9) for t in _lines(e["label"])) + 12
            r = rank[e["to"]] if not rev else rank[e["to"]] + 1
            gap[r] = max(gap[r], LANE_GAP + lw, mbox(e) + 2 * LABEL_GAP)
    rank_at, pos = [], head
    for r in range(last + 1):
        pos += gap[r] if r else gap[r] / 2
        rank_at.append(pos)
        pos += rank_sz[r]
    main_total = pos + LANE_GAP / 2

    level = [e for e in edges if e["from"] != e["to"] and rank0[e["to"]] == rank0[e["from"]] and cbox(e)]     # 같은 단계끼리
    space = {}                                               # 칸마다 겹쳐 놓는 노드 사이(글이 앉으면 넓힌다)
    for e in level:
        if lane_of[e["from"]] == lane_of[e["to"]]:
            cell = (lane_of[e["from"]], rank[e["from"]])
            space[cell] = max(space.get(cell, STACK_GAP), cbox(e) + 2 * LABEL_GAP)

    def stack(ks):
        return sum(csz(nodes[k]) for k in ks) + space.get((lane_of[ks[0]], rank[ks[0]]), STACK_GAP) * (len(ks) - 1)
    backs = [e for e in edges if e["from"] != e["to"] and rank0[e["to"]] < rank0[e["from"]]]
    # 되돌아가는 선은 앞 노드의 띠 안에서 돈다: 뒤 노드가 아래 띠면 위로, 아니면 아래로(그 자리를 띠에 더한다)
    over = {e["id"]: lane_of[e["from"]] < lane_of[e["to"]] for e in backs}
    ex_top = [STACK_GAP + 6 if any(over[e["id"]] and lane_of[e["from"]] == i for e in backs) else 0
              for i in range(len(lanes))]
    ex_bot = [STACK_GAP + 6 if any(not over[e["id"]] and lane_of[e["from"]] == i for e in backs) else 0
              for i in range(len(lanes))]
    turn = {e["id"]: max(STACK_GAP / 2 + 3, cbox(e) / 2 + LABEL_GAP) for e in backs}      # 되돌아가는 선과 노드 사이
    for e in backs:
        ex = ex_top if over[e["id"]] else ex_bot
        ex[lane_of[e["from"]]] = max(ex[lane_of[e["from"]]], turn[e["id"]] + cbox(e) / 2)
    for e in level:                                          # 띠를 건너는 글은 앞 노드의 띠에서 뒤 노드 쪽 여백에 앉는다
        i, j = lane_of[e["from"]], lane_of[e["to"]]
        if i != j:
            ex = ex_bot if j > i else ex_top
            ex[i] = max(ex[i], cbox(e) + 2 * LABEL_GAP)
    lane_sz = [max([stack(ks) for (li, _), ks in cells.items() if li == i] or [40]) + 2 * LANE_PAD
               + ex_top[i] + ex_bot[i] for i in range(len(lanes))]
    lane_at, pos = [], 0.0
    for sz in lane_sz:
        lane_at.append(pos)
        pos += sz
    cross_total = pos

    for (li, r), ks in cells.items():
        c = lane_at[li] + ex_top[li] + (lane_sz[li] - ex_top[li] - ex_bot[li] - stack(ks)) / 2
        for k in ks:
            n = nodes[k]
            n["m"], n["c"] = rank_at[r] + rank_sz[r] / 2, c + csz(n) / 2
            c += csz(n) + space.get((li, r), STACK_GAP)

    def xy(m, c):
        return [round(m, 2), round(c, 2)] if lr else [round(c, 2), round(m, 2)]

    out_edges = []
    for e in edges:
        a, b = nodes[e["from"]], nodes[e["to"]]
        if a is b:
            continue
        am, ac, bm, bc = a["m"], a["c"], b["m"], b["c"]
        if rank0[b["id"]] == rank0[a["id"]]:                   # 같은 단계: 띠를 가로질러 곧게
            sgn = 1 if bc > ac else -1
            p = [(am, ac + sgn * csz(a) / 2), (bm, bc - sgn * csz(b) / 2)]
            if abs(am - bm) > 0.5:
                mid = (ac + bc) / 2
                p = [p[0], (am, mid), (bm, mid), p[1]]
        elif rank0[b["id"]] > rank0[a["id"]]:                # 앞으로: 앞 노드 끝 -> 꺾어서 -> 뒤 노드 앞
            s1 = 1 if bm > am else -1
            ex, en = am + s1 * msz(a) / 2, bm - s1 * msz(b) / 2
            if abs(ac - bc) < 0.5:
                p = [(ex, ac), (en, bc)]
            else:
                g = gap[rank[b["id"]]] if s1 > 0 else gap[rank[b["id"]] + 1]
                mid = en - s1 * g / 2
                p = [(ex, ac), (mid, ac), (mid, bc), (en, bc)]
        else:                                                 # 되돌아가는 선: 두 노드 바깥으로 돌아서
            li = lane_of[a["id"]]
            lo, hi = sorted((rank[a["id"]], rank[b["id"]]))
            half = mbox(e) / 2 + LABEL_GAP if mbox(e) else 0
            near = [n for n in nodes.values() if lane_of[n["id"]] == li
                    and (lo <= rank[n["id"]] <= hi or half and abs(n["m"] - (am + bm) / 2) < msz(n) / 2 + half)]
            sg = -1 if over[e["id"]] else 1
            if sg < 0:
                ch = min(n["c"] - csz(n) / 2 for n in near) - turn[e["id"]]
            else:
                ch = max(n["c"] + csz(n) / 2 for n in near) + turn[e["id"]]
            p = [(am, ac + sg * csz(a) / 2), (am, ch), (bm, ch), (bm, bc + sg * csz(b) / 2)]
        pts = [xy(m, c) for m, c in p]
        lab = None
        if e.get("label"):
            seg = max(range(len(pts) - 1), key=lambda i: abs(pts[i + 1][0] - pts[i][0]) + abs(pts[i + 1][1] - pts[i][1]))
            lab = [round((pts[seg][0] + pts[seg + 1][0]) / 2, 2), round((pts[seg][1] + pts[seg + 1][1]) / 2, 2)]
        out_edges.append({**e, "points": pts, "label_at": lab})

    out_nodes = []
    for k in order:
        n = nodes.pop(k)
        x, y = xy(n.pop("m"), n.pop("c"))
        out_nodes.append({**n, "x": x, "y": y})
    out_lanes = []
    for i, ln in enumerate(lanes):
        if lr:
            box, hd = [0, lane_at[i], main_total, lane_sz[i]], [0, lane_at[i], head, lane_sz[i]]
        else:
            box, hd = [lane_at[i], 0, lane_sz[i], main_total], [lane_at[i], 0, lane_sz[i], head]
        out_lanes.append({"title": ln["title"], "box": box, "head": hd})
    w, h = (main_total, cross_total) if lr else (cross_total, main_total)
    if boxes:
        at = [(n["x"], n["y"], n["w"], n["h"]) for n in out_nodes]
        heads = [(x + hw / 2, y + hh / 2, hw, hh) for x, y, hw, hh in (ln["head"] for ln in out_lanes)]
        placed = []
        for e in out_edges:
            if e["label_at"]:
                e["label_at"] = _spot(e["points"], boxes[e["id"]], at, heads, placed, (w, h))
                placed.append((*e["label_at"], *boxes[e["id"]]))
    return {**data, "width": round(w, 2), "height": round(h, 2), "nodes": out_nodes, "edges": out_edges,
            "groups": [], "lanes": out_lanes}


# ---------------------------------------------------------------- 어골도(ishikawa)
def parse_ishikawa(source):
    """Mermaid 13 의 ishikawa 원문 -> {"effect": 결과, "causes": [{"text", "causes": [...]}]}.
    첫 줄 ishikawa(또는 ishikawa-beta) 뒤의 글이나 그다음 첫 줄이 결과(머리), 그 아래 줄이 원인이다.
    들여쓰기가 깊으면 바로 위의 덜 들여쓴 원인 밑으로 들어간다(Mermaid 와 같은 규칙). %% 줄은 주석."""
    if isinstance(source, list):
        source = "\n".join(source)
    lines = (source or "").replace("\r\n", "\n").replace("\ufeff", "").split("\n")
    i = 0
    if lines and lines[0].strip() == "---":                  # 머리글(front matter)은 건너뛴다
        i = next((k + 1 for k in range(1, len(lines)) if lines[k].strip() == "---"), 0)
    effect, causes, stack, base = None, [], [], None
    header = False
    for raw in lines[i:]:
        t = raw.strip()
        if not t or t.startswith("%%"):
            continue
        if not header:
            m = re.match(r"^(ishikawa(?:-beta)?)\b\s*(.*)$", t)
            if not m:
                raise MermaidError(f"어골도는 첫 줄이 ishikawa 여야 합니다. 첫 줄: \"{t[:40]}\"")
            header = True
            effect = m.group(2).strip() or None
            continue
        if effect is None:
            effect = t
            continue
        indent = len(raw) - len(raw.lstrip(" \t"))
        base = indent if base is None else base
        level = max(1, indent - base + 1)
        node = {"text": t, "causes": []}
        while stack and stack[-1][0] >= level:
            stack.pop()
        (stack[-1][1]["causes"] if stack else causes).append(node)
        stack.append((level, node))
    if not effect:
        raise MermaidError("어골도에 결과(머리) 글이 없습니다. ishikawa 다음 줄에 결과를 적으세요")
    if not causes:
        raise MermaidError("어골도에 원인이 없습니다. 결과 아래 줄에 들여써서 원인을 적으세요")
    return {"effect": effect, "causes": causes}


def describe_ishikawa(tree, limit=10):
    def flat(c):
        subs = [x["text"] for x in c["causes"]]
        return c["text"] + (f"({', '.join(subs)})" if subs else "")
    cs = [flat(c) for c in tree["causes"]]
    more = f" 외 {len(cs) - limit}개" if len(cs) > limit else ""
    return f"어골도: 결과 {' '.join(_lines(tree['effect']))}, 원인 {', '.join(cs[:limit])}{more}"


def draw_ishikawa(b, tree, width_mm=None, size=None, alt=None):
    """어골도: 오른쪽 머리(결과), 가운데 등뼈, 위·아래로 번갈아 비스듬한 큰 뼈(원인 갈래)와
    큰 뼈에 붙는 가로 잔뼈(세부 원인). 세 단계 밑은 잔뼈 아래 줄로 들여 적는다."""
    import shapes as S
    from art import shade, tint

    d, G, C, F = b.D, b.G, b.C, b.F
    W = min(width_mm or b.W, b.W)
    pt = size or 9.0
    em = pt * 0.3528
    row = em * 1.55
    accent, ink = C["accent"], C["ink"]
    kids, warn = [], None

    def tw(text, p=pt):
        return sum((1.0 if ord(ch) > 0x2E7F else 0.56) for ch in text) * p * 0.3528

    def tp(lines, bold=False, color=None, psize=None, align="CENTER"):
        return "".join(d.p(x, pp=d.pp(align=align, line=115), size=psize or pt, bold=bold, color=color or ink,
                           font=F["table"]) for x in lines)

    cats = tree["causes"]
    n = len(cats)
    slots = (n + 1) // 2
    head_lines = _lines(tree["effect"])
    head_w = min(max(max(tw(x, pt + 1) for x in head_lines) + 6, 26), W * 0.26)
    head_h = max(len(head_lines) * (pt + 1) * 0.3528 * 1.6 + 4, 14)
    box_h = row + 1.6

    def rows_of(c):                                          # 잔뼈 줄: (글, 깊이)
        out = []
        for sub in c["causes"]:
            out.append((sub["text"], 0))
            stack = [(x, 1) for x in reversed(sub["causes"])]
            while stack:
                x, dep = stack.pop()
                out.append((x["text"], dep))
                stack.extend((y, dep + 1) for y in reversed(x["causes"]))
        return out
    rows = [rows_of(c) for c in cats]
    bone_h = max([max(24.0, box_h + 4 + (len(r) + 0.6) * row) for r in rows] or [24.0])
    slope = 0.42                                             # 큰 뼈 기울기(가로/세로)
    dx = bone_h * slope
    left = 2.0
    spine_end = W - head_w
    box_w = [min(max(tw(_lines(c["text"])[0], pt) + 6, 16), 40) for c in cats]
    usable = spine_end - 4 - left - dx - max(box_w + [16]) / 2
    slot_w = usable / slots if slots > 1 else usable * 0.6
    if slot_w < 22:
        warn = "원인 갈래가 많아 칸이 좁습니다(글이 겹칠 수 있음). 갈래를 6개 안팎으로 줄이세요"
    sub_w = slot_w - 3
    for r in rows:
        for text, dep in r:
            if tw(text) + dep * em * 1.2 > sub_w and not warn:
                warn = f"세부 원인 \"{text[:16]}\" 이(가) 칸보다 길어 넘칠 수 있습니다. 줄이거나 width_mm 를 넓히세요"
    H = 2 * bone_h + box_h * 2 + 4
    ym = H / 2
    line_c = shade(accent, 0.15)
    kids.append(G.el("line", spine_end - left, 0.2, line=("SOLID", 0.7, line_c), p1=(0, 0), p2=(spine_end - left, 0),
                     at=(left, ym), level=1, tail="ARROW", hsz="MEDIUM_MEDIUM"))
    kids.append(G.el("rect", head_w, head_h, text=tp(head_lines, bold=True, color="#FFFFFF", psize=pt + 1),
                     fill=accent, line=("SOLID", 0.3, shade(accent, 0.2)), round_=12, margin=(1, 1, 0.5, 0.5),
                     at=(spine_end, ym - head_h / 2), level=1))
    for k, c in enumerate(cats):
        j = k // 2
        up = k % 2 == 0
        sg = -1 if up else 1
        xa = spine_end - 6 - j * slot_w if slots > 1 else spine_end - 6 - slot_w * 0.3
        xt, yt = xa - dx, ym + sg * bone_h
        x0, y0 = min(xa, xt), min(ym, yt)
        kids.append(G.el("line", abs(xa - xt), bone_h, line=("SOLID", 0.45, line_c), p1=(xt - x0, yt - y0),
                         p2=(xa - x0, ym - y0), at=(x0, y0), level=1, tail="ARROW", hsz="SMALL_SMALL"))
        bw = box_w[k]
        kids.append(G.el("rect", bw, box_h, text=tp(_lines(c["text"])[:1], bold=True, color=shade(accent, 0.35)),
                         fill=tint(accent, 0.82), line=("SOLID", 0.3, accent), round_=20, margin=(0.5, 0.5, 0.2, 0.2),
                         at=(xt - bw / 2, yt - box_h if up else yt), level=1))
        for q, (text, dep) in enumerate(rows[k]):            # 잔뼈: 큰 뼈 끝 쪽부터 등뼈 쪽으로
            yy = yt - sg * (box_h * 0.2 + 3 + (q + 0.8) * row)
            xb = xa - dx * abs(yy - ym) / bone_h
            ind = dep * em * 1.2
            seg = max(min(sub_w - ind, tw(text) + 10), 8)        # 글 길이만큼(칸 폭까지)
            if dep == 0:
                kids.append(G.el("line", seg, 0.2, line=("SOLID", 0.25, line_c), p1=(0, 0), p2=(seg, 0),
                                 at=(xb - seg, yy), level=1, tail="ARROW", hsz="SMALL_SMALL"))
            lab = ("· " if dep else "") + " ".join(_lines(text))
            lp = pt if dep == 0 else max(pt - 0.5, MIN_PT)
            kids.append(G.el("rect", seg - 3, row, text=tp([lab], color=ink if dep == 0 else C.get("muted", ink),
                                                             psize=lp, align="RIGHT"),
                             fill=None, line=S.NOLINE, margin=(0, 0.6, 0, 0), valign="BOTTOM",
                             at=(xb - seg, yy - row), level=1))
    grp = G.group(W, H, kids)
    return _place(b, grp, alt or describe_ishikawa(tree),
                  {"kind": "ishikawa", "causes": n, "font_pt": pt, "width_mm": round(W, 1), "height_mm": round(H, 1)}, warn)


def _place(b, grp, alt, info, warn):
    from xml.sax.saxutils import escape
    d = b.D
    tail = "<hp:shapeComment>묶음 개체입니다.</hp:shapeComment></hp:container>"
    if grp.endswith(tail):
        grp = grp[: -len(tail)] + f"<hp:shapeComment>{escape(alt)}</hp:shapeComment></hp:container>"
    b.add(d.p_obj(grp, pp=d.pp(align="CENTER", line=100, prev=1.2, nxt=1.2)))
    if warn:
        info["warning"] = warn
    return info


# ---------------------------------------------------------------- 블록 하나 그리기
def kind_of(source):
    """원문의 첫 줄(머리글·주석 빼고)로 종류: "flowchart" | "ishikawa" | 그 밖은 MermaidError."""
    if isinstance(source, list):
        source = "\n".join(source)
    lines = (source or "").replace("\ufeff", "").split("\n")
    i = 0
    if lines and lines[0].strip() == "---":
        i = next((k + 1 for k in range(1, len(lines)) if lines[k].strip() == "---"), 0)
    head = next((x.strip() for x in lines[i:] if x.strip() and not x.strip().startswith("%%")), "")
    if re.match(r"^(flowchart|graph)\b", head):
        return "flowchart"
    if re.match(r"^ishikawa(-beta)?\b", head):
        return "ishikawa"
    if not head:
        raise MermaidError("mermaid 블록의 \"source\" 가 비었습니다")
    raise MermaidError(f"흐름도(flowchart·graph)와 어골도(ishikawa)만 그립니다. 첫 줄: \"{head[:40]}\"")


def render(b, block):
    """블록 하나: {"source": 원문 | "layout": 배치 JSON, "lanes": bool, "width_mm", "size", "alt"} -> 결과 정보."""
    opts = {k: block[k] for k in ("width_mm", "size", "alt") if block.get(k) is not None}
    lay = block.get("layout")
    if lay is None and kind_of(block.get("source")) == "ishikawa":
        if block.get("lanes"):
            raise MermaidError("lanes 는 흐름도(flowchart)에만 씁니다")
        return draw_ishikawa(b, parse_ishikawa(block["source"]), **opts)
    data = lay or layout(block.get("source"))
    if block.get("lanes"):
        data = swimlanes(data, min(block.get("width_mm") or b.W, b.W), block.get("size"))
    info = draw(b, data, **opts)
    info["kind"] = "swimlane" if block.get("lanes") else "flowchart"
    return info
