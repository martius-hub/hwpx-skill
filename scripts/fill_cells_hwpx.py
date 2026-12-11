#!/usr/bin/env python3
"""한글 양식(.hwpx)의 서식은 그대로 두고 글자만 바꾼다 (표준 라이브러리만 사용).

  python3 fill_cells_hwpx.py inspect 양식.hwpx
      문단과 표 칸마다 주소(S0.P3, S0.T1.R2.C1 …)와 글자를 보여 준다.

  python3 fill_cells_hwpx.py preview 양식.hwpx labels.json
      labels.json은 [{"label": "이름", "direction": "right"}] 형식.
      방향은 right(오른쪽) 또는 below(아래); 주소와 현재 글자만 제안하고 저장하지 않는다.

  python3 fill_cells_hwpx.py fill 양식.hwpx 새파일.hwpx map.json
      map.json:
      {
        "replace": {"○○○": "홍길동", "2026.  .  .": "2026. 12. 9."},   # 문서 전체에서 글자 바꾸기
        "cells":   {"S0.T1.R2.C1": "3학년 2반", "S0.P5": "문단 전체를 이 글로"}  # 주소로 칸·문단 채우기
      }
      원본은 건드리지 않고 새 파일로 저장한다. 바꾸지 못한 항목은 마지막에 알려 준다.
"""
import io
import os
import json
import unicodedata
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

from hwpx_common import XML_DECL, section_names, utf8_stdio, write_package

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
Q = lambda tag: f"{{{HP}}}{tag}"


def load(path):
    with open(path, "rb") as f:
        head = f.read(8)
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        sys.exit("이 파일은 옛 .hwp(바이너리) 형식입니다. 한컴 한글에서 '다른 이름으로 저장 → HWPX'로 "
                 "바꾼 파일을 주시면 채울 수 있습니다.")
    z = zipfile.ZipFile(path)
    return z, [i.filename for i in z.infolist()]


def parse(data):
    nsmap = {}
    for ev, (prefix, uri) in ET.iterparse(io.BytesIO(data), events=["start-ns"]):
        nsmap.setdefault(prefix, uri)
    for p, u in nsmap.items():
        ET.register_namespace(p, u)
    return ET.fromstring(data), nsmap


def serialize(root, nsmap):
    s = ET.tostring(root, encoding="unicode")
    m = re.match(r"<[^\s>]+", s)
    head_end = s.index(">")
    start = s[:head_end]
    extra = "".join(f' xmlns:{p}="{u}"' for p, u in nsmap.items()
                    if p and f"xmlns:{p}=" not in start)
    s = s[:m.end()] + extra + s[m.end():]
    return XML_DECL + s


def walk(container, prefix, out, geometry=None):
    """container 안의 문단과 표에 주소를 붙인다."""
    seen_tbl = set()
    pi = ti = 0
    for p in container.findall(Q("p")):
        addr = f"{prefix}.P{pi}"
        out.append((addr, p))
        pi += 1
        for tbl in p.iter(Q("tbl")):
            if tbl in seen_tbl:
                continue
            seen_tbl.add(tbl)
            ti_addr = f"{prefix}.T{ti}"
            ti += 1
            for tc in (c for tr in tbl.findall(Q("tr")) for c in tr.findall(Q("tc"))):  # 이 표의 칸만
                a = tc.find(Q("cellAddr"))
                cell = f'{ti_addr}.R{a.get("rowAddr")}.C{a.get("colAddr")}'
                sub = tc.find(Q("subList"))
                cell_ps = sub.findall(Q("p")) if sub is not None else []
                out.append((cell, cell_ps))
                if geometry is not None:
                    span = tc.find(Q("cellSpan"))
                    row, col = int(a.get("rowAddr")), int(a.get("colAddr"))
                    height = int(span.get("rowSpan", "1")) if span is not None else 1
                    width = int(span.get("colSpan", "1")) if span is not None else 1
                    geometry[cell] = (ti_addr, row, col, height, width)



def para_text(p):
    out = []
    for t in p.iter(Q("t")):
        out.append(t.text or "")
        for ch in t:
            out.append("\t" if ch.tag.endswith("tab") else ("\n" if ch.tag.endswith("lineBreak") else ""))
            out.append(ch.tail or "")
    return "".join(out)


def own_paras(p):
    """표 안 문단은 빼고 이 문단 자신의 hp:t만."""
    inner = set()
    for sub in p.iter(Q("subList")):
        inner.update(sub.iter(Q("t")))
    return [t for t in p.iter(Q("t")) if t not in inner]


def slots_of(ts):
    slots = []
    for t in ts:
        slots.append((t, "text"))
        for ch in t:
            slots.append((ch, "tail"))
    return slots


def replace_in(ts, old, new):
    slots = slots_of(ts)
    vals = [getattr(e, a) or "" for e, a in slots]
    full = "".join(vals)
    if old not in full:
        return 0
    n = full.count(old)
    # 겹치지 않게 뒤에서부터 바꾼다
    starts = [m.start() for m in re.finditer(re.escape(old), full)]
    for st in reversed(starts):
        en = st + len(old)
        pos = 0
        first = True
        for i, v in enumerate(vals):
            a, b = pos, pos + len(v)
            pos = b
            if b <= st or a >= en:
                continue
            ls, le = max(st, a) - a, min(en, b) - a
            if first:
                vals[i] = v[:ls] + new + v[le:]
                first = False
            else:
                vals[i] = v[:ls] + v[le:]
            # 이후 위치 계산을 위해 원래 길이 기준 pos 유지
        for (e, attr), v in zip(slots, vals):
            setattr(e, attr, v)
        vals = [getattr(e, a) or "" for e, a in slots]
    return n


def set_para(p, text):
    ts = own_paras(p)
    if ts:
        ts[0].text = text
        for ch in list(ts[0]):
            ts[0].remove(ch)
        for t in ts[1:]:
            t.text = ""
            for ch in list(t):
                t.remove(ch)
    else:
        run = p.find(Q("run"))
        if run is None:
            run = ET.SubElement(p, Q("run"), {"charPrIDRef": "0"})
            p.remove(run)
            p.insert(0, run)
        t = ET.SubElement(run, Q("t"))
        t.text = text
    drop_lineseg(p)


# 눈으로 구별이 안 되는 문자들(·/‧, 따옴표, 물결, 대시, 전각 공백)을 접어서 비교한다.
# jkf87/hwpx-skill map_preflight.py(MIT)의 접기 표를 가져왔다.
FOLD = {}
for _src, _dst in (("·‧・•∙⋅", "·"), ("‘’‛`´", "'"), ('“”„', '"'),
                   ("~∼〜～", "~"), ("-–—―‐‑", "-"), ("\u3000\u00a0\u2002\u2003\u2009", " ")):
    for _ch in _src:
        FOLD[_ch] = _dst


def fold(s):
    s = unicodedata.normalize("NFC", s)
    return "".join(FOLD.get(c, c) for c in s if not c.isspace() and not (0xE000 <= ord(c) <= 0xF8FF))


def suggest(old, index):
    """찾지 못한 키와 혼동 문자·공백만 다른 실제 문단을 찾아 준다."""
    fk = fold(old)
    if not fk:
        return None
    for addr, obj in index:
        for p in (obj if isinstance(obj, list) else [obj]):
            txt = "".join(t.text or "" for t in own_paras(p))
            if fk in fold(txt):
                return addr, txt
    return None


def drop_lineseg(p):
    for ls in p.findall(Q("linesegarray")):
        p.remove(ls)


def own_text(paragraph):
    return "".join(
        (t.text or "") + "".join(
            (" " if child.tag in {Q("tab"), Q("lineBreak"), Q("nbSpace"), Q("fwSpace")} else "")
            + (child.tail or "") for child in t
        ) for t in own_paras(paragraph)
    )


def preview_labels(requests, index, geometry):
    """Return only candidates. Never use these matches during `fill`."""
    def key(text):
        return " ".join(unicodedata.normalize("NFC", text).split())

    if not isinstance(requests, list) or not requests:
        raise ValueError("라벨 요청을 하나 이상 배열로 지정하세요.")
    texts = {addr: " / ".join(map(own_text, obj)) if isinstance(obj, list) else own_text(obj)
             for addr, obj in index}
    fillable = {addr for addr, obj in index if isinstance(obj, list) and obj}
    results = []
    for item in requests:
        if (not isinstance(item, dict) or not isinstance(item.get("label"), str)
                or not key(item["label"]) or item.get("direction") not in ("right", "below")):
            raise ValueError("각 요청에는 label과 direction(right 또는 below)이 필요합니다.")
        label, direction = item["label"], item["direction"]
        matches = [addr for addr in geometry if key(texts[addr]) == key(label)]
        candidates = []
        for match in matches:
            table, row, col, height, width = geometry[match]
            for addr, (t, r, c, h, w) in geometry.items():
                if t != table or addr not in fillable or addr == match:
                    continue
                right = c == col + width and r < row + height and row < r + h
                below = r == row + height and c < col + width and col < c + w
                if (right if direction == "right" else below):
                    candidates.append({"label_address": match, "address": addr, "current_text": texts[addr]})
        status = ("not_found" if not matches else "ambiguous" if len(matches) > 1 or len(candidates) > 1
                  else "no_target" if not candidates else "review")
        result = {"label": label, "direction": direction, "status": status,
                  "label_addresses": matches, "candidates": candidates}
        results.append(result)
    targets = [e["candidates"][0]["address"] for e in results if e["status"] == "review"]
    for entry in results:
        if entry["status"] == "review" and targets.count(entry["candidates"][0]["address"]) > 1:
            entry["status"] = "duplicate_target"
    return results


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    if len(sys.argv) < 2 or len(sys.argv) != {"inspect": 3, "preview": 4, "fill": 5}.get(sys.argv[1]):
        sys.exit(__doc__)
    cmd, src = sys.argv[1], sys.argv[2]
    z, names = load(src)
    secs = section_names(names)
    trees = {}
    index = []
    geometry = {} if cmd == "preview" else None
    for si, name in enumerate(secs):
        root, nsmap = parse(z.read(name))
        trees[name] = (root, nsmap)
        walk(root, f"S{si}", index, geometry)

    if cmd == "inspect":
        for addr, obj in index:
            if isinstance(obj, list):
                txt = " / ".join(para_text(p) for p in obj)
                print(f"{addr:<18} [칸] {txt}")
            else:
                txt = "".join(t.text or "" for t in own_paras(obj))
                if txt.strip() or obj.find(f".//{Q('tbl')}") is None:
                    print(f"{addr:<18} {txt}")
                else:
                    print(f"{addr:<18} (표)")
        return

    if cmd == "preview":
        try:
            with open(sys.argv[3], encoding="utf-8-sig") as stream:
                results = preview_labels(json.load(stream), index, geometry)
        except (OSError, ValueError) as exc:
            sys.exit(str(exc))
        ok = all(r["status"] == "review" for r in results)
        print(json.dumps({"ok": ok, "dry_run": True, "labels": results}, ensure_ascii=False, indent=2))
        return 0 if ok else 2

    out = sys.argv[3]
    if (os.path.realpath(out) == os.path.realpath(src)
            or os.path.exists(out) and os.path.samefile(out, src)):
        sys.exit("원본과 다른 파일 이름으로 저장해 주세요.")
    with open(sys.argv[4], encoding="utf-8-sig") as stream:
        mp = json.load(stream)
    if set(mp) - {"cells", "replace"}:
        sys.exit("fill에는 검토한 cells 주소와 replace만 사용할 수 있습니다.")
    missed = []
    for old, new in mp.get("replace", {}).items():
        cnt = 0
        for addr, obj in index:
            ps = obj if isinstance(obj, list) else [obj]
            for p in ps:
                ts = own_paras(p)
                c = replace_in(ts, old, new)
                if c:
                    drop_lineseg(p)
                cnt += c
        if not cnt:
            hint = suggest(old, index)
            if hint:
                missed.append(f"replace: '{old}' 를 찾지 못함 — {hint[0]} 의 실제 글자는 '{hint[1]}' "
                              "(·/‧, 따옴표, 물결, 공백 같은 눈에 안 띄는 차이). 이 글자를 키로 다시 쓰세요")
            else:
                missed.append(f"replace: '{old}' 를 찾지 못함")
    lookup = dict(index)
    for addr, text in mp.get("cells", {}).items():
        obj = lookup.get(addr)
        if obj is None:
            missed.append(f"cells: 주소 {addr} 없음")
            continue
        ps = obj if isinstance(obj, list) else [obj]
        lines = str(text).split("\n")
        for i, p in enumerate(ps):
            set_para(p, lines[i] if i < len(lines) else "")
        if len(lines) > len(ps):
            set_para(ps[-1], " ".join(lines[len(ps) - 1:]))

    files = []
    preview = []
    for name in names:
        if name in trees:
            root, nsmap = trees[name]
            files.append((name, serialize(root, nsmap)))
            preview += [para_text(p) for p in root.findall(Q("p"))]
        elif name == "Preview/PrvText.txt":
            files.append((name, "\r\n".join(preview)[:1024] if preview else z.read(name)))
        else:
            files.append((name, z.read(name)))
    # PrvText는 섹션 뒤에 처리되도록 다시 맞춘다
    files = [(n, ("\r\n".join(preview)[:1024] if n == "Preview/PrvText.txt" else d)) for n, d in files]
    write_package(out, files)
    print(f"저장했습니다: {out}")
    for m in missed:
        print("주의:", m)
    if missed:
        sys.exit(2)


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
