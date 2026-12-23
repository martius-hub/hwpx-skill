#!/usr/bin/env python3
"""한글 문서(.hwpx)의 "(인)" 같은 문구 위에 도장·서명 그림을 놓은 사본을 만든다 (표준 라이브러리만 사용).

  python3 seal_hwpx.py 양식.hwpx 날인본.hwpx 도장.png [--anchor "(인)"] [--occurrence N]
                       [--size-mm 15] [--mode auto|overlap|right] [--dx-mm 0] [--dy-mm 0]

- 그림은 글 앞에 떠 있는 개체(글자처럼 취급 안 함, 글과 함께 움직이지 않음, 겹침 허용)로 놓는다.
  그래서 표 칸이나 쪽이 그림 크기만큼 늘어나지 않는다(kordoc(MIT) src/form/seal.ts, 그 원본
  claw-hwp(MIT)에서 한컴으로 검증한 속성 조합).
- 가로 자리는 글자 폭으로 어림한다(한글·전각 1em, 영문·숫자·빈칸 0.5em). 가운데·오른쪽 정렬 문단,
  표 칸의 왼쪽 열 너비, 여러 줄 문단(글자 폭으로 줄 나눔 흉내)을 반영한다. overlap은 문구 위에
  겹치고, right는 문구 오른쪽 옆에 둔다. auto는 옆에 자리가 있으면 right.
- 어림이라 탭·줄 나눔·중첩 표·글상자에서는 어긋날 수 있다. 결과 JSON의 warnings를 보고
  --dx-mm/--dy-mm로 보정한 뒤 qa_hwpx.py --render 로 눈으로 확인한다.
- 그림은 BinData/imageN.확장자로 넣고 content.hpf에 올린다. 크기는 한 변(긴 쪽) --size-mm, 기본은
  글자 크기의 1.6배(7~18mm). 투명 배경 PNG를 권한다. 앵커를 찾지 못하면 저장하지 않고 exit 2.
- 문구가 문서에 여러 번 있는데 --occurrence(0부터)를 주지 않으면, 자리마다 앞뒤 글을 보여 주고
  저장하지 않는다(exit 2). 신청인·보증인처럼 "(인)"이 여럿인 양식에서 엉뚱한 자리에 찍지 않게 한다.
- 도장 그림은 사용자가 준 것만 쓴다. 남의 도장·서명을 만들거나 바꾸지 않는다.
"""
import json
import re
import sys

from hwpx_common import utf8_stdio
from hwpx_edit import (HH, Package, Q, body_paragraphs, fragment, image_kind, local, max_numeric_id,
                       parents_of, text_map)

HU_PER_MM = 7200 / 25.4


def mm(hu):
    return hu / HU_PER_MM


def glyph_em(ch):
    c = ord(ch)
    if c < 0x20:
        return 0
    if c <= 0x7E or 0xFF61 <= c <= 0xFFDC:
        return 0.5
    return 1.0


def width_mm(text, em):
    return sum(glyph_em(c) for c in text) * em


def wrap_starts(text, em, avail):
    """글자 폭으로 줄 나눔을 흉내 내 줄마다 시작 글자 위치."""
    starts, x, word, word_x = [0], 0.0, 0, 0.0
    for i, ch in enumerate(text):
        if ch == "\n":
            starts.append(i + 1)
            x, word, word_x = 0.0, i + 1, 0.0
            continue
        w = glyph_em(ch) * em
        if ch == " ":
            x += w
            word, word_x = i + 1, x
            continue
        if x + w > avail + 1e-6 and i > starts[-1]:
            if word > starts[-1]:
                starts.append(word)
                x -= word_x
            else:
                starts.append(i)
                x = 0.0
        x += w
    return starts


def styles(pkg):
    header = pkg.tree(pkg.find(r"(^|/)header\.xml$"))
    heights = {c.get("id"): int(c.get("height", "1000")) for c in header.iter(Q("charPr", HH))}
    align = {}
    for pp in header.iter(Q("paraPr", HH)):
        a = pp.find(Q("align", HH))
        align[pp.get("id")] = a.get("horizontal") if a is not None else "JUSTIFY"
    return heights, align


def body_column(root):
    page = next(root.iter(Q("pagePr")), None)
    if page is None:
        return 150.0, float("inf")
    w, h = int(page.get("width", "0")), int(page.get("height", "0"))
    if page.get("landscape") == "NARROWLY" and h > 0:      # 저장 폭이 더 커도 바꿔 읽는다(한컴과 같음)
        w = h
    m = page.find(Q("margin"))
    get = (lambda k: int(m.get(k, "0"))) if m is not None else (lambda k: 0)
    gutter = 0 if page.get("gutterType") == "TOP_BOTTOM" else get("gutter")
    inner = w - get("left") - gutter - get("right")
    return (mm(inner), mm(get("right"))) if inner > 0 else (150.0, float("inf"))


def cell_geometry(p, parents):
    """문단이 든 표 칸들(안쪽부터)의 (내용 폭 mm, 왼쪽 오프셋 mm). 표 밖이면 []."""
    out = []
    node = parents.get(p)
    while node is not None:
        if local(node.tag) == "tc":
            tbl = next(a for a in _ancestors(node, parents) if local(a.tag) == "tbl")
            sz, mg, addr = node.find(Q("cellSz")), node.find(Q("cellMargin")), node.find(Q("cellAddr"))
            width = int(sz.get("width", "0")) if sz is not None else 0
            if mg is not None:
                width -= int(mg.get("left", "0")) + int(mg.get("right", "0"))
            col = int(addr.get("colAddr", "0")) if addr is not None else 0
            cols = {}
            for tc in tbl.iter(Q("tc")):
                if _nearest_tbl(tc, parents) is not tbl:
                    continue
                a, sp, s = tc.find(Q("cellAddr")), tc.find(Q("cellSpan")), tc.find(Q("cellSz"))
                if a is None or s is None or (sp is not None and sp.get("colSpan", "1") != "1"):
                    continue
                cols.setdefault(int(a.get("colAddr", "0")), int(s.get("width", "0")))
            out.append((mm(width), mm(sum(cols.get(c, 0) for c in range(col)))))
        node = parents.get(node)
    return out


def _ancestors(el, parents):
    node = parents.get(el)
    while node is not None:
        yield node
        node = parents.get(node)


def _nearest_tbl(el, parents):
    return next((a for a in _ancestors(el, parents) if local(a.tag) == "tbl"), None)


def pic_xml(item, w, h, x, y, ids):
    return (
        f'<hp:pic id="{ids[0]}" zOrder="0" numberingType="PICTURE" textWrap="IN_FRONT_OF_TEXT" textFlow="BOTH_SIDES" '
        f'lock="0" dropcapstyle="None" href="" groupLevel="0" instid="{ids[1]}" reverse="0">'
        f'<hp:offset x="0" y="0"/><hp:orgSz width="{w}" height="{h}"/><hp:curSz width="{w}" height="{h}"/>'
        f'<hp:flip horizontal="0" vertical="0"/>'
        f'<hp:rotationInfo angle="0" centerX="{w // 2}" centerY="{h // 2}" rotateimage="1"/>'
        '<hp:renderingInfo><hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '<hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
        f'<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{w}" y="0"/><hc:pt2 x="{w}" y="{h}"/><hc:pt3 x="0" y="{h}"/>'
        f'</hp:imgRect><hp:imgClip left="0" right="{w}" top="0" bottom="{h}"/>'
        '<hp:inMargin left="0" right="0" top="0" bottom="0"/>'
        f'<hp:imgDim dimwidth="{w}" dimheight="{h}"/>'
        f'<hc:img binaryItemIDRef="{item}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/><hp:effects/>'
        f'<hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" heightRelTo="ABSOLUTE" protect="0"/>'
        '<hp:pos treatAsChar="0" affectLSpacing="0" flowWithText="0" allowOverlap="1" holdAnchorAndSO="0" '
        'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" '
        f'vertOffset="{y}" horzOffset="{x}"/>'
        '<hp:outMargin left="0" right="0" top="0" bottom="0"/><hp:shapeComment>도장</hp:shapeComment></hp:pic>')


def ambiguous_places(hits, anchor, width=15):
    """여러 자리에 맞은 문구: [{occurrence, section, context}] (앞뒤 글 width 자)."""
    out = []
    for k, hit in enumerate(hits):
        name, text, at = hit[0], hit[4], hit[6]
        before = text[max(0, at - width):at].lstrip()
        after = text[at + len(anchor):at + len(anchor) + width].rstrip()
        out.append({"occurrence": k, "section": name, "context": f"{before}[{anchor}]{after}"})
    return out


def parse_args(argv):
    opts = {"anchor": "(인)", "occurrence": None, "size-mm": None, "mode": "auto", "dx-mm": 0.0, "dy-mm": 0.0}
    pos = []
    i = 0
    while i < len(argv):
        if argv[i].startswith("--") and argv[i][2:] in opts:
            key = argv[i][2:]
            if i + 1 >= len(argv):
                sys.exit(f"{argv[i]} 뒤에 값을 주세요.")
            val = argv[i + 1]
            opts[key] = val if key in ("anchor", "mode") else (int(val) if key == "occurrence" else float(val))
            i += 2
        else:
            pos.append(argv[i])
            i += 1
    if len(pos) != 3 or opts["mode"] not in ("auto", "overlap", "right"):
        sys.exit(__doc__)
    if not opts["anchor"]:
        sys.exit("--anchor 는 빈 글자일 수 없습니다.")
    if opts["occurrence"] is not None and opts["occurrence"] < 0:
        sys.exit("--occurrence 는 0 이상이어야 합니다.")
    for key in ("size-mm", "dx-mm", "dy-mm"):
        v = opts[key]
        if v is not None and not (abs(v) <= 300 and (key != "size-mm" or v > 0)):
            sys.exit(f"--{key} 값이 범위를 벗어났습니다(크기 0~300mm, 보정 -300~300mm).")
    return pos, opts


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    (src, out, image_path), opts = parse_args(argv)
    with open(image_path, "rb") as f:
        image = f.read()
    ext, mime, px = image_kind(image)
    if ext is None:
        sys.exit("그림은 PNG·JPEG·GIF·BMP 파일이어야 합니다(파일 내용 기준).")
    pkg = Package(src)
    heights, align = styles(pkg)
    anchor, want = opts["anchor"], opts["occurrence"]
    hits = []
    for name in pkg.sections():
        root = pkg.tree(name)
        parents = parents_of(root)
        for p in body_paragraphs(root, parents):
            text, locs = text_map(p)
            at = text.find(anchor)
            while at >= 0:
                hits.append((name, root, parents, p, text, locs, at))
                at = text.find(anchor, at + len(anchor))
    if want is None and len(hits) > 1:
        print(json.dumps({"saved": False,
                          "error": f"'{anchor}' 문구가 문서에 {len(hits)}번 있어 어느 자리인지 정할 수 없음. "
                                   "--occurrence 로 고르세요",
                          "places": ambiguous_places(hits, anchor)}, ensure_ascii=False, indent=2))
        return 2
    hit = hits[want or 0] if len(hits) > (want or 0) else None
    if hit is None:
        print(json.dumps({"saved": False, "error": f"'{anchor}' {want or 0}번째를 찾지 못함(문서에 {len(hits)}번 있음)"},
                         ensure_ascii=False, indent=2))
        return 2
    want = want or 0
    name, root, parents, p, text, locs, at = hit
    t = locs[at][0] if locs[at] else next(loc[0] for loc in locs if loc)
    run = parents[t]
    char_pr = run.get("charPrIDRef", "0")
    em = heights.get(char_pr, 1000) / 100 * 25.4 / 72
    warnings = []
    cells = cell_geometry(p, parents)
    col_w, page_right = body_column(root)
    avail = cells[0][0] if cells and cells[0][0] > 0 else col_w
    size = opts["size-mm"] or max(7.0, min(18.0, em * 1.6))
    w_mm, h_mm = (size, size) if not px or not px[0] or not px[1] else \
        ((size, size * px[1] / px[0]) if px[0] >= px[1] else (size * px[0] / px[1], size))
    starts = wrap_starts(text, em, avail)
    end = at + len(anchor)
    li = 0
    while li + 1 < len(starts) and starts[li + 1] < end:
        li += 1
    line_start = min(starts[li], at)
    start_x = width_mm(text[line_start:at], em)
    if li:
        warnings.append(f"여러 줄 문단: 문구를 {li + 1}번째 줄로 어림했습니다(--dx-mm/--dy-mm로 보정)")
    shift = 0.0
    how = align.get(p.get("paraPrIDRef", "0"), "JUSTIFY")
    if how in ("CENTER", "RIGHT"):
        line_end = starts[li + 1] if li + 1 < len(starts) else len(text)
        line_w = width_mm(text[line_start:line_end].rstrip(), em)
        shift = max(0.0, (avail - line_w) / 2 if how == "CENTER" else avail - line_w)
    anchor_w = width_mm(anchor, em)
    mode = opts["mode"]
    if mode == "auto":
        mode = "right" if avail - (shift + start_x + anchor_w) >= w_mm + 2 else "overlap"
    x = (start_x + anchor_w + 2 if mode == "right" else start_x + anchor_w / 2 - w_mm / 2) + shift
    x += sum(left for _w, left in cells)
    if x + w_mm > col_w + page_right:
        x = max(0.0, col_w + page_right - w_mm)
        warnings.append("도장이 용지 오른쪽 끝을 넘어 안으로 당겼습니다(--dx-mm로 보정)")
    x += opts["dx-mm"]
    line_pitch = em * 1.6
    y = -(h_mm - em) / 2 + li * line_pitch + opts["dy-mm"]
    segment = "".join(text[line_start:at])
    if "\t" in segment:
        warnings.append("탭이 든 문단: 가로 자리가 어림값입니다(--dx-mm로 보정)")
    if len(cells) > 1:
        warnings.append("표 안 표의 칸: 바깥 칸 오프셋을 더했지만 어림값입니다(--dx-mm로 보정)")

    # 그림 파일과 목록
    used = {n for n in pkg.names}
    hpf_name = pkg.find(r"\.hpf$")
    hpf = pkg.read(hpf_name).decode("utf-8") if hpf_name else ""
    n = 1
    while any(re.match(rf"BinData/(?:image|img){n}\.", u, re.I) for u in used) or f'id="image{n}"' in hpf:
        n += 1
    entry, item = f"BinData/image{n}.{ext}", f"image{n}"
    pkg.put(entry, image)
    if hpf_name:
        if "</opf:manifest>" not in hpf:
            sys.exit("content.hpf에 manifest가 없어 그림을 올릴 수 없습니다.")
        pkg.put(hpf_name, hpf.replace("</opf:manifest>", f'<opf:item id="{item}" href="{entry}" media-type="{mime}" '
                                                          'isEmbeded="1"/></opf:manifest>', 1))
    base = max(max_numeric_id(pkg), 1_000_000)
    hu = lambda v: int(round(v * HU_PER_MM))
    pic = fragment(pic_xml(item, hu(w_mm), hu(h_mm), hu(x), hu(y), (base + 1, base + 2)))
    new_run = fragment(f'<hp:run charPrIDRef="{char_pr}"></hp:run>')
    new_run.append(pic)
    para = parents[run]
    para.insert(list(para).index(run) + 1, new_run)
    pkg.touch(name)
    pkg.save(out, refresh_preview=False)
    report = {"output": out, "saved": True, "anchor": anchor, "occurrence": want, "mode": mode,
              "x_mm": round(x, 2), "y_mm": round(y, 2), "width_mm": round(w_mm, 2), "height_mm": round(h_mm, 2),
              "entry": entry}
    if warnings:
        report["warnings"] = warnings
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
