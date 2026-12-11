#!/usr/bin/env python3
"""한글 문서(.hwpx)에 든 그림을 보거나 다른 그림으로 바꾼다 (표준 라이브러리만 사용).

  python3 image_hwpx.py list 문서.hwpx
      그림마다 id(image1 …), 파일, 형식, 픽셀 크기, 문서 안 표시 크기(mm), 설명을 보여 준다.

  python3 image_hwpx.py replace 문서.hwpx 새문서.hwpx map.json
      map.json: {"image1": "우리기관_로고.png", "image2": "사진.jpg"}

- 그림 틀(문서 안 크기·자리·글 감싸기)은 그대로 두고 그림 바이트만 바꾼다. 형식이 바뀌면
  BinData 파일 이름의 확장자와 content.hpf 항목(href·media-type)을 함께 고친다.
- 그림을 쓰는 개체마다 원본 그림 크기(imgDim)와 자르기(imgClip)를 새 그림 전체로 맞춘다.
  옛 자르기 값을 남기면 새 그림의 일부만 보인다.
- 틀과 새 그림의 가로세로 비율이 2% 넘게 다르면 warnings로 알린다(그림이 늘어나 보인다).
  한글에서 그림을 골라 "원래 그림 비율로"를 누르거나 비율이 같은 그림을 쓴다.
- 없는 id, 그림이 아닌 파일은 저장하지 않고 exit 2. 견본 문서의 상징·로고를 바꿀 때 쓴다.
- 동작은 kordoc(MIT) src/roundtrip/image-swap-hwpx.ts를 옮겼다.
"""
import json
import os
import re
import sys

from hwpx_common import utf8_stdio
from hwpx_edit import HC, Package, Q, image_kind

PX_HU = 75          # 96dpi 픽셀 하나 = 75 HWPUNIT (한글 저장본의 imgDim 단위)


def manifest(pkg):
    name = pkg.find(r"\.hpf$")
    if name is None:
        sys.exit("content.hpf가 없습니다.")
    text = pkg.read(name).decode("utf-8")
    items = {}
    for m in re.finditer(r"<opf:item\b[^>]*>", text):
        tag = m.group(0)
        attrs = dict(re.findall(r'([\w:-]+)="([^"]*)"', tag))
        href = attrs.get("href", "")
        if href.startswith("BinData/") or attrs.get("isEmbeded") == "1":
            items[attrs.get("id")] = {"href": href, "media": attrs.get("media-type", ""), "tag": tag}
    return name, text, items


def pics_using(pkg):
    """그림 id → [(구역 이름, hp:pic)]"""
    uses = {}
    for name in pkg.sections():
        for pic in pkg.tree(name).iter(Q("pic")):
            img = pic.find(Q("img", HC))
            if img is not None:
                uses.setdefault(img.get("binaryItemIDRef"), []).append((name, pic))
    return uses


def cmd_list(src):
    pkg = Package(src)
    _name, _text, items = manifest(pkg)
    uses = pics_using(pkg)
    out = []
    for iid, item in items.items():
        data = pkg.read(item["href"]) if item["href"] in pkg.names else b""
        ext, _mime, px = image_kind(data)
        shown = []
        for _sec, pic in uses.get(iid, []):
            sz = pic.find(Q("sz"))
            comment = pic.find(Q("shapeComment"))
            if sz is not None:
                shown.append({"width_mm": round(int(sz.get("width", "0")) * 25.4 / 7200, 1),
                              "height_mm": round(int(sz.get("height", "0")) * 25.4 / 7200, 1),
                              "comment": (comment.text or "").strip() if comment is not None else ""})
        out.append({"id": iid, "file": item["href"], "format": ext, "pixels": list(px) if px else None,
                    "bytes": len(data), "used": shown})
    print(json.dumps({"images": out}, ensure_ascii=False, indent=2))
    return 0


def cmd_replace(src, out, map_path):
    with open(map_path, encoding="utf-8-sig") as f:
        mapping = json.load(f)
    if not isinstance(mapping, dict) or not mapping:
        sys.exit('map.json은 {"image1": "새그림.png"} 꼴이어야 합니다.')
    pkg = Package(src)
    hpf_name, hpf, items = manifest(pkg)
    uses = pics_using(pkg)
    errors, warnings, done = [], [], []
    base = os.path.dirname(os.path.abspath(map_path))
    for iid, path in mapping.items():
        if iid not in items:
            errors.append(f"{iid}: 문서에 없는 그림 id (list로 확인)")
            continue
        full = path if os.path.isabs(path) else os.path.join(base, path)
        if not os.path.exists(full) and os.path.exists(path):
            full = path
        try:
            with open(full, "rb") as f:
                data = f.read()
        except OSError as exc:
            errors.append(f"{iid}: {exc}")
            continue
        ext, mime, px = image_kind(data)
        if ext is None:
            errors.append(f"{iid}: {path}는 PNG·JPEG·GIF·BMP 그림이 아닙니다(파일 내용 기준)")
            continue
        item = items[iid]
        old_href = item["href"]
        stem = old_href.rsplit(".", 1)[0]
        old_ext = old_href.rsplit(".", 1)[-1] if "." in old_href else ""
        same_kind = old_ext.lower() in (ext, "jpeg" if ext == "jpg" else ext)
        new_href = old_href if same_kind else f"{stem}.{ext}"
        if new_href != old_href:
            pkg.remove(old_href)
            tag = item["tag"].replace(f'href="{old_href}"', f'href="{new_href}"')
            tag = re.sub(r'media-type="[^"]*"', f'media-type="{mime}"', tag)
            hpf = hpf.replace(item["tag"], tag, 1)
        pkg.put(new_href, data)
        for sec, pic in uses.get(iid, []):
            if px:
                w, h = px[0] * PX_HU, px[1] * PX_HU
                dim = pic.find(Q("imgDim"))
                if dim is not None:
                    dim.set("dimwidth", str(w))
                    dim.set("dimheight", str(h))
                clip = pic.find(Q("imgClip"))
                if clip is not None:
                    clip.attrib.update({"left": "0", "top": "0", "right": str(w), "bottom": str(h)})
                sz = pic.find(Q("sz"))
                if sz is not None and int(sz.get("height", "0")) and px[1]:
                    frame = int(sz.get("width", "0")) / int(sz.get("height"))
                    pic_ratio = px[0] / px[1]
                    note = f"{iid}: 틀 비율 {frame:.2f}과 그림 비율 {pic_ratio:.2f}이 달라 그림이 늘어나 보입니다"
                    if abs(frame / pic_ratio - 1) > 0.02 and note not in warnings:
                        warnings.append(note)
            comment = pic.find(Q("shapeComment"))
            if comment is not None and (comment.text or "").startswith("그림입니다."):
                size = f"\n원본 그림의 크기: 가로 {px[0]}pixel, 세로 {px[1]}pixel" if px else ""
                comment.text = f"그림입니다.\n원본 그림의 이름: {os.path.basename(path)}{size}"
            pkg.touch(sec)
        done.append({"id": iid, "file": new_href, "format": ext, "pixels": list(px) if px else None,
                     "objects": len(uses.get(iid, []))})
    if errors:
        print(json.dumps({"saved": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 2
    pkg.put(hpf_name, hpf)
    pkg.save(out, refresh_preview=False)
    report = {"output": out, "saved": True, "replaced": done}
    if warnings:
        report["warnings"] = warnings
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if argv[0] == "list" and len(argv) == 2:
        return cmd_list(argv[1])
    if argv[0] == "replace" and len(argv) == 4:
        return cmd_replace(*argv[1:])
    sys.exit(__doc__)


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
