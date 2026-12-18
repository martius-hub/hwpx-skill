#!/usr/bin/env python3
"""form_review.py - 채운 한글 양식(.hwpx)에서 아직 비어 있는 칸을 필수·직접 기입·그 밖으로 나눠 알린다 (표준 라이브러리만 사용).

  python3 form_review.py 채운양식.hwpx [--origin 원본양식.hwpx] [--mask-values]

이름표 칸(오른쪽 칸의 왼쪽, 또는 머리 행) 옆의 빈칸을 찾아 셋으로 나눈다. 주소는 fill_cells_hwpx.py와 같다.
- required  필수 칸: 이름표에 "필수"가 있거나, 문서에 "* 표시는 필수"·"*는 반드시 기입" 같은 범례가 있을 때
            이름표에 *가 붙은 칸. 범례가 없는 문서의 *(각주 표시 등)는 필수로 보지 않는다.
- personal  직접 기입 칸: 서명·날인·결재·자필·"직접 기입"·(인) 칸. 본인이 손으로 쓰거나 도장을 찍을 자리라
            AI가 채우지 않는다. 부서명·문서명·도서명의 "서명"은 서명이 아니다.
- blank     그 밖에 이름표(성명·연락처·주소·일자 …) 옆에 비어 있는 칸.
빈칸은 글이 없거나 빈칸과 다름없는 칸(○○, 밑줄, "   년   월   일", (인)만 있는 칸)이다. 머리 칸·보호 칸,
체크 상자(□)가 든 칸, 표·그림이 든 칸은 보지 않는다.

--origin 을 주면 원본에서 비어 있던 직접 기입 칸에 글이 들어간 곳을 personal_filled 로 알린다(서명란 보호).
출력(JSON): {"file", "ok", "star_legend", "required": [...], "personal": [...], "blank": [...],
             "personal_filled": [...]}; 각 항목 {"address", "label", "text"}.
ok 는 required 와 personal_filled 가 비었을 때 true. 종료 코드: ok 면 0, 아니면 1, 읽지 못하면 2.
직접 기입 칸이 "(서명 또는 인)"만 든 성명 칸이면 그 앞에 이름을 쓴 것은 알리지 않는다(표시를 지우거나 덮은 것만 알림).
착상은 이음오피스(ieumoffice) v0.14.2 「양식 점검」(apps/hwp/studio-plugin/form-review.mjs)에서 얻었다(코드는 새로 썼다).
"""
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

from fill_cells_hwpx import Q, blank_like, own_text, parse, walk
from hwpx_common import mask_value, section_names, utf8_stdio

# "부서명·문서명·도서명"은 서명이 아니다. "보호자서명"처럼 붙여 쓴 서명 이름표는 서명이다
PERSONAL = re.compile(r"(?<![부문도])서\s?명|날\s?인|결\s?재|자\s?필|직접\s*(?:기입|작성|서명)|[(（]\s*인\s*[)）]|㊞")
REQUIRED = re.compile(r"필수(?!\s*(?:가\s*)?아(?:님|니|닙))")
STAR_LEGEND = re.compile(r"[＊*]\s*(?:표\s*시\s*)?(?:는|가|된|한)?\s*(?:항목\s*(?:은|는)?\s*)?"
                         r"(?:필수|반드시\s*(?:입력|기입|작성|적))")
CHOICE = re.compile(r"[☐☑☒□■✓✔√]|\[[^\S\n]*(?:[√✓✔vVxXoO][^\S\n]*)?\]")
NAMED = re.compile(r"성\s?명|이\s?름|전화|연락처|담당자|번호|주\s?소|소\s?속|기관|학년|생년월일|금액|일자|날짜|기간|장소|직위|부서|"
                   r"메일|신청인|신청자|신청일|작성자|직급|기한|일시|직장|상호|학번|학급|제목|사유|비고|서\s?명|날\s?인|확인")


def _cells(path):
    """주소 → (표, 행, 열, 행 수, 열 수, 글, 칸 문단들, hp:tc), 본문 글 전체."""
    tcs, body = {}, []
    with zipfile.ZipFile(path) as z:
        for si, name in enumerate(section_names(z.namelist())):
            root, _ns = parse(z.read(name))
            index, geometry, tables = [], {}, {}
            walk(root, f"S{si}", index, geometry, tables)
            body += ["".join(t.text or "" for t in p.iter(Q("t"))) for p in root.iter(Q("p"))]
            elements = {}
            for ti_addr, tbl in tables.items():
                for tc in (c for tr in tbl.findall(Q("tr")) for c in tr.findall(Q("tc"))):
                    a = tc.find(Q("cellAddr"))
                    elements[f'{ti_addr}.R{a.get("rowAddr")}.C{a.get("colAddr")}'] = tc
            for addr, ps in index:
                if addr in geometry:
                    text = " / ".join(own_text(p) for p in ps).strip()
                    tcs[addr] = (*geometry[addr], text, ps, elements.get(addr))
    return tcs, body


def _label(text):
    return "" if not text or CHOICE.search(text) or len(text) > 50 else text


def _skip(ps, tc):
    """머리 칸·보호 칸, 표·그림 같은 개체가 든 칸은 보지 않는다."""
    if tc is not None and (tc.get("header") == "1" or tc.get("protect") == "1"):
        return True
    objects = {Q(t) for t in ("tbl", "pic", "container", "ole", "equation", "rect", "ellipse")}
    return any(el.tag in objects for p in ps for el in p.iter())


def review(path, origin=None):
    tcs, body = _cells(path)
    star = any(STAR_LEGEND.search(t) for t in body)

    def is_required(text):
        return bool(REQUIRED.search(text) or (star and re.search(r"[＊*]", text)))

    def is_label(text):
        return bool(text) and (is_required(text) or bool(PERSONAL.search(text)) or bool(NAMED.search(text)))

    left, top = {}, {}
    for addr, (table, row, col, h, w, _text, _ps, _tc) in tcs.items():
        for k in range(h):
            left[(table, row + k, col + w)] = addr
        if row == 0:
            for k in range(w):
                top[(table, col + k)] = addr
    # 첫 행에 이름표가 둘째 열부터(또는 여러 열에 걸쳐) 있는 표만 머리 행이 있는 표로 본다
    header_tables = {t for _a, (t, r, c, _h, w, text, _p, _e) in tcs.items() if r == 0 and (c > 0 or w > 1)
                     and is_label(_label(text))}
    cols = {}
    for t, _r, c, _h, w, _x, _p, _e in tcs.values():
        cols[t] = max(cols.get(t, 0), c + w)
    out = {"required": [], "personal": [], "blank": []}
    for addr, (table, row, col, _h, _w, text, ps, tc) in tcs.items():
        if not blank_like(text) or CHOICE.search(text) or _skip(ps, tc):
            continue
        side_addr = left.get((table, row, col))
        side = _label(tcs[side_addr][5]) if side_addr else ""
        above = top.get((table, col)) if row > 0 else None
        head = _label(tcs[above][5]) if above and above != addr else ""
        heading = head if head and is_label(head) and (table in header_tables or cols.get(table) == 1) else ""
        context = f"{side} {heading} {text}"
        label = heading if PERSONAL.search(heading) else side if side and is_label(side) else heading or side
        if not label and not PERSONAL.search(text):
            continue
        item = {"address": addr, "label": label, "text": text}
        if PERSONAL.search(context):
            # 칸 안의 "(서명 또는 인)" 앞에 이름을 쓰는 것은 괜찮다. 이름표가 서명·날인이면 칸 전체가 직접 기입 자리다
            item["_mark"] = "" if PERSONAL.search(f"{side} {heading}") else text.strip()
            out["personal"].append(item)
        elif is_required(context):
            out["required"].append(item)
        elif is_label(label):
            out["blank"].append(item)
    filled = []
    if origin:
        before = review(origin)
        now = {a: v[5] for a, v in tcs.items()}
        for item in before["personal"]:
            text = now.get(item["address"])
            mark = item["_mark"]
            if text is not None and not blank_like(text) and text != item["text"] and not (mark and mark in text):
                filled.append({"address": item["address"], "label": item["label"], "text": text})
    out.update({"star_legend": star, "personal_filled": filled})
    return out


def public(result):
    """내부 표시(_mark)를 뺀 결과."""
    for item in result["personal"]:
        item.pop("_mark", None)
    return result


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    masked = "--mask-values" in argv
    argv = [a for a in argv if a != "--mask-values"]
    origin = None
    if "--origin" in argv:
        i = argv.index("--origin")
        if i + 1 >= len(argv):
            sys.exit("--origin 뒤에 원본 양식 파일을 주세요.")
        origin = argv[i + 1]
        del argv[i:i + 2]
    if len(argv) != 1:
        sys.exit(__doc__)
    try:
        result = public(review(argv[0], origin))
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError) as e:
        print(json.dumps({"file": argv[0], "ok": False, "error": f"읽지 못함: {e}"}, ensure_ascii=False, indent=2))
        return 2
    if masked:
        for key in ("required", "personal", "blank", "personal_filled"):
            for item in result[key]:
                item["text"] = mask_value(item["text"])
    ok = not result["required"] and not result["personal_filled"]
    print(json.dumps({"file": argv[0], "ok": ok, **result}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
