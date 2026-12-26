#!/usr/bin/env python3
"""image_form.py - 사진·스캔으로 받은 양식을 .hwpx 로 다시 만들 때 쓰는 잣대와 겹쳐 보기 (Pillow 필요).

사용:
  python3 image_form.py measure 양식.png [-o 측정.json] [--page-mm 210] [--json]
  python3 image_form.py overlay 양식.png 렌더.png 겹침.png(또는 -o 겹침.png) [--side 나란히.png] [--page-mm 210] [--json]

measure  그림 속 선과 글 띠를 mm 로 잰다. -o 를 주면 결과를 JSON 파일로 저장하고 저장한 곳만 알린다(--json 이면 화면에도).
  lines_h / lines_v  가로·세로 선분: 위치, 시작·끝, 굵기(mm). 글자 획을 선으로 보지 않게 --min-mm(기본 8)보다
                     짧은 선분은 버린다.
  grid_x / grid_y    선이 지나는 서로 다른 x·y 자리(0.8mm 안은 하나로). cols_mm / rows_mm 은 그 차이 =
                     표의 열 너비·행 높이. 표 전체 너비는 table_width_mm.
  ink                검은 픽셀 전체를 감싸는 상자 → 쪽 여백(margin_mm)
  text_bands         선을 뺀 글 줄 띠: 위치와 높이(mm), size_pt_guess(띠 높이로 어림한 글자 크기, 참고만).
                     글자 크기는 한 줄의 한글 N자 길이 L(mm)로 재는 편이 정확하다: pt = L / N / 0.3528
  spec_hint          make_hwpx_blocks.py 표에 바로 넣을 수 있는 widths·width_mm·heights_mm 와 margins_mm
overlay  원본 그림과 만든 문서의 렌더 그림(render_hwpx.py 의 page-1.png)을 같은 크기로 겹친다.
         검정 = 둘 다, 빨강 = 원본에만, 파랑 = 만든 것에만. 빨강·파랑이 짝지어 나란하면 그만큼 어긋난 것이다.
         두 그림의 grid 를 견준 offsets(mm)와 가장 큰 어긋남 max_offset_mm 도 알린다. 0.5mm 안이면 ok.
--page-mm  그림 가로가 나타내는 종이 너비(mm). A4 세로 210(기본), A4 가로 297.
그림은 200~300dpi 스캔이 좋다(96dpi 에서는 한 픽셀이 0.26mm 라 선 굵기를 가르기 어렵다).
착상은 BlackBuddle/hwpx-docs 의 hd measure·img overlay 에서 얻었다(코드는 새로 썼다).
"""
import argparse
import json
import os
import re
import sys

try:
    from PIL import Image
except ImportError:  # pragma: no cover - 안내만
    sys.exit("Pillow 가 필요합니다: pip install Pillow")

from hwpx_common import utf8_stdio

DARK = 140          # 이보다 어두우면 잉크
MERGE_MM = 0.8      # 이 안의 선 자리는 하나로 본다
OK_MM = 0.5


def load(path, page_mm):
    img = Image.open(path)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        bg.alpha_composite(img)
        img = bg
    gray = img.convert("L")
    return gray, gray.width / page_mm


def _bits(gray):
    """행마다 b'1'(잉크)/b'0' 바이트 줄."""
    table = bytes(49 if v < DARK else 48 for v in range(256))
    data = gray.tobytes().translate(table)
    w = gray.width
    return [data[i * w:(i + 1) * w] for i in range(gray.height)]


def _runs(rows, min_px):
    """행마다 min_px 이상 이어진 잉크 구간 [(행, 시작, 끝)]."""
    pattern = re.compile(b"1{%d,}" % max(min_px, 1))
    return [(y, m.start(), m.end()) for y, row in enumerate(rows) for m in pattern.finditer(row)]


def _group(runs):
    """이웃한 행에서 겹치는 구간을 한 선으로 묶는다: [(가운데 행, 시작, 끝, 굵기 px)]."""
    open_, done = [], []
    for y, a, b in sorted(runs):
        hit = None
        for g in open_:
            if g["last"] >= y - 1 and min(b, g["b"]) - max(a, g["a"]) > 0.5 * min(b - a, g["b"] - g["a"]):
                hit = g
                break
        if hit:
            hit.update(last=y, a=min(a, hit["a"]), b=max(b, hit["b"]), n=hit["n"] + 1, ys=hit["ys"] + y)
        else:
            open_.append({"first": y, "last": y, "a": a, "b": b, "n": 1, "ys": y})
        still = [g for g in open_ if g["last"] >= y - 1]
        done += [g for g in open_ if g["last"] < y - 1]
        open_ = still
    done += open_
    return [(g["ys"] / g["n"], g["a"], g["b"], g["last"] - g["first"] + 1) for g in done]


def _cluster(values, gap):
    out = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= gap:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(c) / len(c) for c in out]


def measure(path, page_mm=210.0, min_mm=8.0):
    gray, px = load(path, page_mm)
    mm = lambda v: round(v / px, 1)
    rows = _bits(gray)
    cols = _bits(gray.transpose(Image.Transpose.TRANSPOSE))     # 열을 행처럼
    min_px = int(min_mm * px)
    h = [(y, a, b, t) for y, a, b, t in _group(_runs(rows, min_px)) if t <= 2.5 * px]   # 두꺼운 덩어리는 칠한 칸
    v = [(x, a, b, t) for x, a, b, t in _group(_runs(cols, min_px)) if t <= 2.5 * px]
    # 글자 획이 이어져 생긴 짧은 선분을 버린다: 길거나(30mm 이상) 두 끝이 모두 직각 선에 닿는 것만 남긴다
    tol, long_px = 1.2 * px, 30 * px

    def meets(pos, a, b, others):
        """선분(pos 자리, a~b)의 두 끝이 모두 직각 선(others)에 닿는가."""
        return all(any(abs(o - end) <= tol and oa - tol <= pos <= ob + tol for o, oa, ob, _ in others)
                   for end in (a, b))

    h0, v0 = h, v
    h = [(y, a, b, t) for y, a, b, t in h0 if b - a >= long_px or meets(y, a, b, v0)]
    v = [(x, a, b, t) for x, a, b, t in v0 if b - a >= long_px or meets(x, a, b, h0)]
    report = {"file": path, "page_mm": page_mm, "px_per_mm": round(px, 2),
              "lines_h": [{"y": mm(y), "x0": mm(a), "x1": mm(b), "thick": round(t / px, 2)} for y, a, b, t in h],
              "lines_v": [{"x": mm(x), "y0": mm(a), "y1": mm(b), "thick": round(t / px, 2)} for x, a, b, t in v]}
    gx = _cluster([x for x, *_ in v], MERGE_MM * px)
    gy = _cluster([y for y, *_ in h], MERGE_MM * px)
    report["grid_x"] = [mm(x) for x in gx]
    report["grid_y"] = [mm(y) for y in gy]
    report["cols_mm"] = [round((b - a) / px, 1) for a, b in zip(gx, gx[1:])]
    report["rows_mm"] = [round((b - a) / px, 1) for a, b in zip(gy, gy[1:])]
    report["table_width_mm"] = round((gx[-1] - gx[0]) / px, 1) if len(gx) > 1 else None
    box = gray.point(lambda p: 255 if p < DARK else 0).getbbox()
    if box:
        x0, y0, x1, y1 = box
        report["ink"] = {"x0": mm(x0), "y0": mm(y0), "x1": mm(x1), "y1": mm(y1)}
        report["margin_mm"] = {"left": mm(x0), "top": mm(y0), "right": round(page_mm - x1 / px, 1),
                               "bottom": round(gray.height / px - y1 / px, 1)}
    # 글 띠: 행의 잉크 수에서 가로선·세로선 몫을 뺀다
    line_px = [0] * gray.height
    for y, a, b, t in h:
        for yy in range(max(0, int(y - t / 2 - 1)), min(gray.height, int(y + t / 2 + 2))):
            line_px[yy] += b - a
    for _x, a, b, t in v:
        for yy in range(a, min(b, gray.height)):
            line_px[yy] += int(t) + 2
    ink = [row.count(49) - line_px[y] > max(2, px * 0.3) for y, row in enumerate(rows)]
    bands, start = [], None
    for y, on in enumerate(ink + [False]):
        if on and start is None:
            start = y
        elif not on and start is not None:
            if y - start >= px * 1.2:          # 1.2mm 보다 낮은 띠는 티끌
                hmm = (y - start) / px
                bands.append({"y": mm(start), "height": round(hmm, 1),
                              "size_pt_guess": round(hmm / 0.3528 / 0.9 * 2) / 2})
            start = None
    report["text_bands"] = bands
    hint = {}
    if report["cols_mm"]:
        hint["table"] = {"widths": report["cols_mm"], "width_mm": report["table_width_mm"],
                         "heights_mm": report["rows_mm"]}
    if "margin_mm" in report:
        m = report["margin_mm"]
        hint["margins_mm"] = {"left": m["left"], "right": m["right"]}
    report["spec_hint"] = hint
    return report


def _pair(a, b, limit):
    """a 의 자리마다 b 에서 가장 가까운 자리(limit mm 안)와의 차이."""
    out = []
    for x in a:
        near = min(b, key=lambda y: abs(y - x), default=None)
        if near is not None and abs(near - x) <= limit:
            out.append(round(near - x, 1))
    return out


def overlay(target, render, out, side=None, page_mm=210.0):
    t, _ = load(target, page_mm)
    r, _ = load(render, page_mm)
    r = r.resize(t.size, Image.Resampling.LANCZOS)
    tm = t.point(lambda v: 0 if v < DARK else 255)        # 잉크면 0
    rm = r.point(lambda v: 0 if v < DARK else 255)
    from PIL import ImageChops
    Image.merge("RGB", (rm, ImageChops.darker(tm, rm), tm)).save(out)
    if side:
        both = Image.new("L", (t.width * 2 + 20, t.height), 255)
        both.paste(t, (0, 0))
        both.paste(r, (t.width + 20, 0))
        both.save(side)
    mt, mr = measure(target, page_mm), measure(render, page_mm)
    dx = _pair(mt["grid_x"], mr["grid_x"], 5)
    dy = _pair(mt["grid_y"], mr["grid_y"], 5)
    worst = max((abs(d) for d in dx + dy), default=None)
    return {"target": target, "render": render, "overlay": out, "side": side,
            "offsets": {"x": dx, "y": dy}, "max_offset_mm": worst,
            "grid_count": {"target": [len(mt["grid_x"]), len(mt["grid_y"])],
                           "render": [len(mr["grid_x"]), len(mr["grid_y"])]},
            "margin_mm": {"target": mt.get("margin_mm"), "render": mr.get("margin_mm")},
            "ok": worst is not None and worst <= OK_MM
            and len(mt["grid_x"]) == len(mr["grid_x"]) and len(mt["grid_y"]) == len(mr["grid_y"])}


def _print(report, as_json):
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    for k, v in report.items():
        if k in ("lines_h", "lines_v"):
            print(f"{k}: {len(v)}개")
            for item in v[:40]:
                print("  ", item)
        else:
            print(f"{k}: {json.dumps(v, ensure_ascii=False)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("image")
    m.add_argument("-o", dest="out")
    m.add_argument("--page-mm", type=float, default=210.0)
    m.add_argument("--min-mm", type=float, default=8.0)
    m.add_argument("--json", action="store_true")
    o = sub.add_parser("overlay")
    o.add_argument("target")
    o.add_argument("render")
    o.add_argument("output", nargs="?")
    o.add_argument("-o", dest="out")
    o.add_argument("--side")
    o.add_argument("--page-mm", type=float, default=210.0)
    o.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.cmd == "measure":
        if a.out and not a.out.lower().endswith(".json"):
            ap.error(f"measure 의 -o 는 측정값을 담을 .json 파일입니다: {a.out}")
        report = measure(a.image, a.page_mm, a.min_mm)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        if a.json or not a.out:
            _print(report, a.json)
        else:
            print(f"저장했습니다: {a.out}")
        return 0
    if (a.output is None) == (a.out is None):
        ap.error("overlay 의 결과 그림은 겹침.png 나 -o 겹침.png 가운데 하나로 줍니다.")
    out = a.output or a.out
    for name in (a.target, a.render, out):
        if name.lower().endswith((".hwpx", ".hwp", ".json")):
            ap.error(f"overlay 는 그림끼리 겹칩니다: {name}. 문서는 qa_hwpx.py 결과.hwpx --render out/ 으로 그린 "
                     "out/page-1.png 를 주세요(overlay 양식.png out/page-1.png 겹침.png).")
    if os.path.realpath(out) in (os.path.realpath(a.target), os.path.realpath(a.render)):
        ap.error("입력 그림은 덮어쓰지 않습니다. 다른 결과 파일 이름을 주세요.")
    report = overlay(a.target, a.render, out, a.side, a.page_mm)
    _print(report, a.json)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
