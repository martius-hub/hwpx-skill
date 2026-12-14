#!/usr/bin/env python3
"""한글 문서(.hwpx)의 글꼴을 이름으로 바꾼 사본을 만든다 (표준 라이브러리만 사용).

  python3 replace_font.py 문서.hwpx 결과.hwpx --map "휴먼명조=함초롬바탕" [--map "HY헤드라인M=함초롬돋움" ...]
  python3 replace_font.py 문서.hwpx 결과.hwpx --hangul-only [--serif 함초롬바탕] [--sans 함초롬돋움]
  python3 replace_font.py 문서.hwpx --list                     # 쓰인 글꼴과 글 조각 수

- 글꼴 이름은 header.xml 의 글꼴 목록(hh:fontface → hh:font face)에만 있다. 본문은 글자 모양 번호로 그것을
  가리키므로 header.xml 하나만 고친다. 본문·표·서식 번호·문단 구성은 그대로다.
- 같은 언어 목록에 바꿀 이름이 이미 있으면 그 글꼴을 가리키도록 글자 모양(hh:charPr/hh:fontRef)의 번호만
  옮긴다(옛 글꼴 항목은 남는다). 없으면 그 자리 글꼴의 이름을 바꾸고, 옛 글꼴의 대체 글꼴(substFont)·
  글꼴 유형 정보(typeInfo)·문서에 넣은 글꼴(isEmbedded) 표시를 지운다.
- --hangul-only 는 layout_lint.py 의 hangul_only_font 힌트와 같은 기준(한컴 한글에만 딸린 글꼴)으로 고르고,
  이름에 명조·바탕·신명·세명이 들면 --serif(기본 함초롬바탕), 아니면 --sans(기본 함초롬돋움)로 바꾼다.
- --map 의 옛 이름이 문서에 없으면 저장하지 않고 exit 2. --hangul-only 로 바꿀 것이 없으면 저장하지 않고 0.
- 저장 뒤 integrity 검사로 header.xml 밖의 파일이 그대로인지 확인한다. 결과는 원본과 header.xml 이 다르므로
  check_hwpx.py 결과.hwpx 원본.hwpx(양식 채움 비교)에는 쓰지 않는다.
- 이음오피스(pblsketch/ieumoffice, Apache-2.0)의 replace_font 기능을 보고 새로 썼다(코드는 옮기지 않음).
"""
import json
import sys

from hwpx_common import utf8_stdio
from hwpx_edit import HH, Package, Q

HEADER = "Contents/header.xml"
SERIF_HINTS = ("명조", "바탕", "신명", "세명")


def font_table(header):
    """{(언어, id): (fontface 요소, font 요소)}"""
    out = {}
    for face in header.iter(Q("fontface", HH)):
        lang = face.get("lang", "").upper()
        for font in face.findall(Q("font", HH)):
            out[(lang, font.get("id"))] = (face, font)
    return out


def usage(pkg, header):
    """{글꼴 이름: 그 글꼴을 쓰는 글 조각 수}(한글·영문 자리 기준, 글이 든 조각만)."""
    table = font_table(header)
    char = {cp.get("id"): cp for cp in header.iter(Q("charPr", HH))}
    runs = {}
    for name in pkg.sections():
        root = pkg.tree(name)
        for run in root.iter(Q("run")):
            if "".join(t.text or "" for t in run.iter(Q("t"))).strip():
                ref = run.get("charPrIDRef")
                runs[ref] = runs.get(ref, 0) + 1
    used = {}
    for ref, count in runs.items():
        cp = char.get(ref)
        fr = cp.find(Q("fontRef", HH)) if cp is not None else None
        if fr is None:
            continue
        faces = set()
        for lang in ("HANGUL", "LATIN"):
            hit = table.get((lang, fr.get(lang.lower())))
            if hit:
                faces.add(hit[1].get("face", ""))
        for face in faces:
            used[face] = used.get(face, 0) + count
    return used


def all_faces(header):
    return sorted({font.get("face", "") for _f, font in font_table(header).values()})


def plan_hangul_only(header, serif, sans):
    from layout_lint import HANGUL_ONLY
    mapping = {}
    for face in all_faces(header):
        if face and HANGUL_ONLY.match(face):
            mapping[face] = serif if any(k in face for k in SERIF_HINTS) else sans
    return mapping


def replace(header, mapping):
    """header 를 고친다. [{lang, from, to, action, charPr}] 를 돌려준다."""
    done = []
    refs = list(header.iter(Q("fontRef", HH)))
    for face_el in header.iter(Q("fontface", HH)):
        lang = face_el.get("lang", "").upper()
        attr = lang.lower()
        fonts = face_el.findall(Q("font", HH))
        for font in fonts:
            old = font.get("face", "")
            new = mapping.get(old)
            if not new or new == old:
                continue
            same = next((f for f in fonts if f.get("face") == new), None)
            if same is not None:
                moved = 0
                for fr in refs:
                    if fr.get(attr) == font.get("id"):
                        fr.set(attr, same.get("id"))
                        moved += 1
                done.append({"lang": lang, "from": old, "to": new, "action": "merged", "charPr": moved})
                continue
            font.set("face", new)
            for child in list(font):
                font.remove(child)
            if font.get("isEmbedded") == "1":
                font.set("isEmbedded", "0")
            font.attrib.pop("binaryItemIDRef", None)
            done.append({"lang": lang, "from": old, "to": new, "action": "renamed",
                         "charPr": sum(1 for fr in refs if fr.get(attr) == font.get("id"))})
    return done


def grouped(done):
    """언어별 기록을 (옛 이름, 새 이름)별로 묶는다: [{from, to, langs, charPr}]."""
    out = {}
    for d in done:
        g = out.setdefault((d["from"], d["to"]), {"from": d["from"], "to": d["to"], "langs": [], "charPr": 0})
        g["langs"].append(d["lang"])
        g["charPr"] += d["charPr"]
    return list(out.values())


def parse(argv):
    opts = {"map": [], "hangul-only": False, "serif": "함초롬바탕", "sans": "함초롬돋움", "list": False}
    pos = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--hangul-only", "--list"):
            opts[a[2:]] = True
            i += 1
        elif a in ("--map", "--serif", "--sans"):
            if i + 1 >= len(argv) or not argv[i + 1].strip():
                sys.exit(f"{a} 뒤에 값을 주세요.")
            if a == "--map":
                old, sep, new = argv[i + 1].partition("=")
                if not sep or not old.strip() or not new.strip():
                    sys.exit('--map 은 "옛 글꼴=새 글꼴" 꼴이어야 합니다.')
                opts["map"].append((old.strip(), new.strip()))
            else:
                opts[a[2:]] = argv[i + 1].strip()
            i += 2
        elif a.startswith("--"):
            sys.exit(f"모르는 옵션: {a}")
        else:
            pos.append(a)
            i += 1
    if opts["list"]:
        if len(pos) != 1:
            sys.exit(__doc__)
    elif len(pos) != 2 or bool(opts["map"]) == opts["hangul-only"]:
        sys.exit(__doc__)
    return pos, opts


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    pos, opts = parse(argv)
    pkg = Package(pos[0])
    try:
        if HEADER not in pkg.names:
            sys.exit("header.xml(서식 정의)이 없는 문서입니다.")
        header = pkg.tree(HEADER)
        if opts["list"]:
            used = usage(pkg, header)
            print(json.dumps({"fonts": [{"face": f, "runs": used.get(f, 0)} for f in all_faces(header)]},
                             ensure_ascii=False, indent=2))
            return 0
        if opts["hangul-only"]:
            mapping = plan_hangul_only(header, opts["serif"], opts["sans"])
        else:
            mapping = dict(opts["map"])
            missing = [old for old in mapping if old not in all_faces(header)]
            if missing:
                print(json.dumps({"saved": False, "missing": missing, "fonts": all_faces(header)},
                                 ensure_ascii=False, indent=2))
                print(f"문서에 없는 글꼴: {', '.join(missing)}. 저장하지 않았습니다.", file=sys.stderr)
                return 2
        before = usage(pkg, header)
        done = replace(header, mapping)
        report = {"output": pos[1], "changes": grouped(done),
                  "runs": {old: before.get(old, 0) for old in sorted({d["from"] for d in done})}}
        if not done:
            report["saved"] = False
            print(json.dumps(report, ensure_ascii=False, indent=2))
            print("바꿀 글꼴이 없어 저장하지 않았습니다.", file=sys.stderr)
            return 0
        pkg.touch(HEADER)
        pkg.save(pos[1], refresh_preview=False)
        report["saved"] = True
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    finally:
        pkg.close()


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
