#!/usr/bin/env python3
"""같은 양식에서 나온 .hwpx 여러 개를 차례대로 이어 붙여 한 파일로 만든다 (표준 라이브러리만 사용).

  python3 hwpx_merge.py 합본.hwpx 첫째.hwpx 둘째.hwpx [...] [--force]

- batch_fill.py --merge 가 부르는 인쇄용 합본 도구다. 부(문서)마다 새 구역으로 붙여 새 쪽에서 시작하고,
  쪽 번호는 부마다 1부터 다시 센다.
- "같은 양식"만 합친다: 서식 정의(header.xml)에서 글자 모양·문단 모양·테두리/배경 말고 다른 것(글꼴·스타일·
  번호 매기기 등)이 첫 문서와 다르면 합치지 않고 exit 2. 채우기 도구가 더한 글자 모양처럼 내용이 다른
  글자·문단 모양·테두리는 합본 header 에 더하고 번호를 다시 매긴다(내용이 같으면 첫 문서의 번호를 쓴다).
- 표·그림 같은 개체의 id 와 누름틀 id 는 겹치지 않게 다시 매긴다. 그림 파일(BinData)은 이름과 내용이 같으면
  하나만 넣고, 다르면 새 이름으로 넣는다.
- 미리보기 글·그림·문서 정보는 첫 문서 것을 쓴다. 원본은 건드리지 않는다. 합본이 이미 있으면 --force 없이는
  만들지 않는다.

결과(JSON): {"ok", "output", "documents", "sections", "added_styles": {"charPr": n, ...}}
"""
import json
import os
import re
import sys

import zip_gate
from hwpx_common import section_names, utf8_stdio, write_package

GROUPS = (("borderFills", "borderFill", "borderFillIDRef"),       # 먼저: 문단·글자 모양이 테두리를 가리킨다
          ("paraProperties", "paraPr", "paraPrIDRef"),
          ("charProperties", "charPr", "charPrIDRef"))
OBJECTS = ("tbl", "pic", "rect", "ellipse", "line", "polygon", "arc", "curve", "container", "ole",
           "equation", "textart", "connectLine")
OBJ_TAG = re.compile(r"<hp:(?:%s)\b[^>]*>" % "|".join(OBJECTS))
ID_ATTR = re.compile(r'(\s(?:id|instid)=")(\d+)(")')


class MergeError(Exception):
    pass


def _group(header, group, item):
    """(그룹 전체 문자열, [(id, 항목 문자열)]). 그룹이 없으면 (None, [])."""
    m = re.search(rf"<hh:{group}\b[^>]*>.*?</hh:{group}>", header, re.S)
    if not m:
        return None, []
    body = m.group(0)
    items = re.findall(rf'(<hh:{item}\s[^>]*?\bid="(\d+)"[^>]*?(?:/>|>.*?</hh:{item}>))', body, re.S)
    return body, [(i, block) for block, i in items]


def _fp(block):
    """번호(id)를 뺀 항목 지문."""
    return re.sub(r'\sid="\d+"', "", block, count=1)


def _remap_attr(text, attr, mapping):
    if not mapping:
        return text
    return re.sub(rf'(\b{attr}=")(\d+)(")', lambda m: m.group(1) + mapping.get(m.group(2), m.group(2)) + m.group(3),
                  text)


def _rest(header):
    """세 그룹과 구역 수를 뺀 header: 이것이 같아야 같은 양식이다."""
    for group, _, _ in GROUPS:
        header = re.sub(rf"<hh:{group}\b[^>]*>.*?</hh:{group}>", f"<{group}/>", header, flags=re.S)
    return re.sub(r'\ssecCnt="\d+"', "", header)


def _read(path):
    try:
        z = zip_gate.open_zip(path)
    except Exception as e:      # noqa: BLE001 - zip 이 아니거나 위험한 압축
        raise MergeError(f"{path}: 열 수 없습니다 ({e})") from e
    with z:
        return {n: z.read(n) for n in z.namelist()}, [i.filename for i in z.infolist()]


def _binaries(hpf):
    """content.hpf 의 그림 등 바이너리 항목: [(id, href, 태그 문자열)]."""
    out = []
    for m in re.finditer(r'<opf:item\b[^>]*\bhref="BinData/[^"]+"[^>]*/>', hpf):
        tag = m.group(0)
        out.append((re.search(r'\bid="([^"]+)"', tag).group(1), re.search(r'\bhref="([^"]+)"', tag).group(1), tag))
    return out


def merge_same_form(paths, out):
    if len(paths) < 1:
        raise MergeError("합칠 문서가 없습니다")
    files, order = _read(paths[0])
    header = files["Contents/header.xml"].decode("utf-8")
    hpf = files["Contents/content.hpf"].decode("utf-8")
    base_rest = _rest(header)
    groups = {}                     # item -> {"fp": {지문: id}, "next": int, "new": [블록]}
    for group, item, _ in GROUPS:
        _, items = _group(header, group, item)
        groups[item] = {"fp": {_fp(b): i for i, b in items}, "next": max((int(i) for i, _ in items), default=-1) + 1,
                        "new": []}
    used_ids = [int(m.group(2)) for tag in OBJ_TAG.findall("".join(
        files[n].decode("utf-8") for n in section_names(order))) for m in ID_ATTR.finditer(tag)]
    next_obj = max(used_ids, default=0) + 1
    bins = {href: (bid, files.get(href)) for bid, href, _ in _binaries(hpf)}
    new_bins = []                   # (id, href, media-type 태그, 바이트)
    sections = [files[n].decode("utf-8") for n in section_names(order)]
    added = {item: 0 for _, item, _ in GROUPS}

    for doc in paths[1:]:
        f2, order2 = _read(doc)
        h2 = f2.get("Contents/header.xml", b"").decode("utf-8")
        if _rest(h2) != base_rest:
            raise MergeError(f"{doc}: 첫 문서와 양식이 다릅니다(글꼴·스타일 등 서식 정의가 다름). 같은 양식에서 "
                             "만든 문서만 합칩니다")
        maps = {}
        for group, item, _ in GROUPS:
            _, items = _group(h2, group, item)
            g, mapping = groups[item], {}
            for i, block in items:
                for _, it2, at2 in GROUPS:          # 이미 다시 매긴 그룹을 가리키는 번호부터 바꾼다
                    if it2 != item and it2 in maps:
                        block = _remap_attr(block, at2, maps[it2])
                fp = _fp(block)
                if fp not in g["fp"]:
                    new_id = str(g["next"])
                    g["next"] += 1
                    g["fp"][fp] = new_id
                    g["new"].append(re.sub(r'(\sid=")\d+(")', rf"\g<1>{new_id}\g<2>", block, count=1))
                    added[item] += 1
                mapping[i] = g["fp"][fp]
            maps[item] = {k: v for k, v in mapping.items() if k != v}
        hpf2 = f2.get("Contents/content.hpf", b"").decode("utf-8")
        bin_map = {}
        for bid, href, tag in _binaries(hpf2):
            data = f2.get(href)
            if href in bins and bins[href][1] == data:
                if bins[href][0] != bid:
                    bin_map[bid] = bins[href][0]
                continue
            n = len(bins) + 1
            ext = href.rsplit(".", 1)[-1]
            while f"BinData/image{n}.{ext}" in bins or f'id="image{n}"' in hpf:
                n += 1
            nid, nhref = f"image{n}", f"BinData/image{n}.{ext}"
            bins[nhref] = (nid, data)
            new_bins.append((nid, nhref, re.sub(r'\bid="[^"]+"', f'id="{nid}"',
                                                re.sub(r'\bhref="[^"]+"', f'href="{nhref}"', tag)), data))
            bin_map[bid] = nid
        obj_map, field_map = {}, {}
        for si, name in enumerate(section_names(order2)):
            sec = f2[name].decode("utf-8")
            for item_name, attr in (("borderFill", "borderFillIDRef"), ("paraPr", "paraPrIDRef"),
                                    ("charPr", "charPrIDRef")):
                sec = _remap_attr(sec, attr, maps[item_name])

            def obj(m):
                nonlocal next_obj

                def one(a):
                    nonlocal next_obj
                    key = a.group(1).strip() + a.group(2)
                    if key not in obj_map:
                        obj_map[key] = str(next_obj)
                        next_obj += 1
                    return a.group(1) + obj_map[key] + a.group(3)
                return ID_ATTR.sub(one, m.group(0))
            sec = OBJ_TAG.sub(obj, sec)

            def field(m):
                nonlocal next_obj
                field_map[m.group(2)] = field_map.get(m.group(2)) or str(next_obj)
                next_obj += 1
                return m.group(1) + field_map[m.group(2)] + m.group(3)
            sec = re.sub(r'(<hp:fieldBegin\b[^>]*?\sid=")(\d+)(")', field, sec)
            sec = re.sub(r'(<hp:fieldEnd\b[^>]*?\bbeginIDRef=")(\d+)(")',
                         lambda m: m.group(1) + field_map.get(m.group(2), m.group(2)) + m.group(3), sec)
            sec = re.sub(r'(\bbinaryItemIDRef=")([^"]+)(")',
                         lambda m: m.group(1) + bin_map.get(m.group(2), m.group(2)) + m.group(3), sec)
            if si == 0:                                  # 부마다 쪽 번호를 1부터
                sec = re.sub(r'(<hp:startNum\b[^>]*\bpage=")\d+(")', r"\g<1>1\g<2>", sec, count=1)
            sections.append(sec)

    # header: 더한 항목과 itemCnt, 구역 수
    for group, item, _ in GROUPS:
        new = groups[item]["new"]
        if not new:
            continue
        body, items = _group(header, group, item)
        if body is None:
            raise MergeError(f"첫 문서 header.xml 에 {group} 이 없습니다")
        grown = body.replace(f"</hh:{group}>", "".join(new) + f"</hh:{group}>")
        grown = re.sub(r'(\bitemCnt=")\d+(")', rf"\g<1>{len(items) + len(new)}\g<2>", grown, count=1)
        header = header.replace(body, grown)
    header = re.sub(r'(\bsecCnt=")\d+(")', rf"\g<1>{len(sections)}\g<2>", header, count=1)

    # content.hpf: 구역 항목·spine 다시 쓰기, 새 그림 항목
    hpf = re.sub(r'<opf:item\b[^>]*\bid="section\d+"[^>]*/>', "", hpf)
    hpf = re.sub(r'<opf:itemref\b[^>]*\bidref="section\d+"[^>]*/>', "", hpf)
    items_xml = "".join(f'<opf:item id="section{i}" href="Contents/section{i}.xml" media-type="application/xml"/>'
                        for i in range(len(sections))) + "".join(tag for _, _, tag, _ in new_bins)
    hpf = hpf.replace("</opf:manifest>", items_xml + "</opf:manifest>", 1)
    hpf = hpf.replace("</opf:spine>", "".join(f'<opf:itemref idref="section{i}" linear="yes"/>'
                                               for i in range(len(sections))) + "</opf:spine>", 1)

    old_secs = set(section_names(order))
    out_files = []
    for n in order:
        if n in old_secs:
            continue
        data = files[n]
        if n == "Contents/header.xml":
            data = header
        elif n == "Contents/content.hpf":
            data = hpf
        out_files.append((n, data))
        if n == "Contents/content.hpf":           # 구역은 원래 자리 근처(content.hpf 뒤)에
            out_files += [(f"Contents/section{i}.xml", x) for i, x in enumerate(sections)]
    out_files += [(href, data) for _, href, _, data in new_bins]
    write_package(out, out_files)
    return {"documents": len(paths), "sections": len(sections),
            "added_styles": {k: v for k, v in added.items() if v}}


def main():
    args = sys.argv[1:]
    if args in (["-h"], ["--help"]) or not args:
        print(__doc__.strip())
        return 0
    force = "--force" in args
    args = [a for a in args if a != "--force"]
    if len(args) < 3:
        sys.exit(__doc__)
    out, srcs = args[0], args[1:]
    if os.path.abspath(out) in {os.path.abspath(s) for s in srcs}:
        sys.exit("합본 이름이 합칠 문서와 같습니다")
    if os.path.exists(out) and not force:
        sys.exit(f"이미 있는 파일입니다: {out} (--force 로 덮어씀)")
    try:
        info = merge_same_form(srcs, out)
    except MergeError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"ok": True, "output": out, **info}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
