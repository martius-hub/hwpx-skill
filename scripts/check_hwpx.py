#!/usr/bin/env python3
"""만든 .hwpx가 깨지지 않았는지 확인하고, 비워 둔 ○○ 자리를 알려 준다.
템플릿의 {{…}} 자리가 남아 있으면 채우다 만 문서이므로 오류로 본다(○○는 일부러 비운 자리라 목록만).
한 글자 ○는 날짜·요일·기간·시각·단위 자리(2027. ○. ○., (○), ○박 ○일, ○시, ○명)일 때만 빈자리로 본다.
대체텍스트(개체 설명)가 비었거나 "그림입니다." 같은 기본값인 그림·도형도 알려 준다(오류는 아님).

사용: python3 check_hwpx.py 파일.hwpx [원본.hwpx] [--json]
  원본을 함께 주면 글자 말고 바뀐 것(서식·표 구조)이 없는지도 비교한다.
  fill_cells_hwpx.py 가 안내문 자리(색·기울임 글자)를 채우며 더한 검정·바로 선 글자 모양만은 허용한다.
끝에 '확인 통과' 가 나오면 정상. 문제가 있으면 '오류:' 줄과 함께 종료 코드 1.
  --json  사람용 글 대신 JSON 하나를 낸다(종료 코드는 같다):
          {"file", "ok", "errors": [...], "placeholders": [○○ 문단 앞 60자 ...],
           "alt_text": [{"kind", "why", "text"}], "notes": [참고 줄 ...], "paragraphs", "chars"}
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zip_gate

from hwpx_common import MIMETYPE, alt_text_issues, has_placeholder, section_names, t_preview_text, utf8_stdio

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
errors = []
notes = []
report = {"placeholders": [], "alt_text": [], "paragraphs": 0, "chars": 0}
JSON = False
TEMPLATE_SLOT = re.compile(r"\{\{[^{}]{1,40}\}\}")


def err(msg):
    errors.append(msg)
    if not JSON:
        print("오류:", msg)


def note(msg):
    notes.append(msg)
    if not JSON:
        print(msg)


def finish(path):
    """결과를 내고 끝낸다. 오류가 있으면 종료 코드 1."""
    if JSON:
        out = {"file": path, "ok": not errors, "errors": errors, **report, "notes": notes}
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif not errors:
        print("확인 통과")
    sys.exit(1 if errors else 0)


def text_of(root):
    lines = []
    for p in root.iter(HP + "p"):
        s = "".join(t_preview_text(t) for t in p.findall(f"{HP}run/{HP}t"))  # 묶음 빈칸 뒤 글까지
        lines.append(s)
    return lines


def structure(root):
    """글자를 뺀 구조 지문: 태그와 속성(텍스트 제외, lineseg 제외)."""
    skip = set()
    for t in root.iter(HP + "t"):
        skip.update(t.iter())
    out = []
    for e in root.iter():
        if e in skip or e.tag.endswith("linesegarray") or e.tag.endswith("lineseg"):
            continue
        attrs = e.attrib.items()
        if e.tag.endswith("fieldBegin"):      # 누름틀의 수정 표시(dirty)는 서식이 아니다
            attrs = [(k, v) for k, v in attrs if k != "dirty"]
        elif e.tag.endswith(("}imgDim", "}imgClip")):   # 그림을 바꾸면 원본 그림 크기·자르기가 따라 바뀐다
            attrs = []
        out.append(e.tag + str(sorted(attrs)))
    return out


def _style_key(cp):
    """안내문 서식 정규화가 바꾸는 것(번호·글자색·기울임)을 뺀 글자 모양 지문."""
    import copy
    c = copy.deepcopy(cp)
    for k in ("id", "textColor"):
        c.attrib.pop(k, None)
    for it in c.findall(HH + "italic"):
        c.remove(it)
    return ET.tostring(c)


def plain_twins(old_header, new_header):
    """fill_cells_hwpx 의 안내문 서식 정규화가 header 에 더한 글자 모양만 다르면 {새 id: 지문}, 아니면 None.
    새 글자 모양은 원본 것과 글자색(검정)·기울임(없음)만 달라야 한다."""
    a, b = ET.fromstring(old_header), ET.fromstring(new_header)
    old = {cp.get("id"): cp for cp in a.iter(HH + "charPr")}
    keys = {_style_key(cp) for cp in old.values()}
    holder = b.find(f".//{HH}charProperties")
    if holder is None:
        return None
    twins = {}
    for cp in list(holder.findall(HH + "charPr")):
        if cp.get("id") in old:
            continue
        italic = cp.find(HH + "italic") is not None
        if italic or (cp.get("textColor") or "").upper() != "#000000" or _style_key(cp) not in keys:
            return None
        twins[cp.get("id")] = _style_key(cp)
        holder.remove(cp)
    if not twins:
        return None
    old_holder = a.find(f".//{HH}charProperties")
    holder.set("itemCnt", old_holder.get("itemCnt", ""))
    return twins if ET.tostring(a) == ET.tostring(b) else None


def same_structure(a_root, b_root, twins, old_keys):
    """구조 지문을 비교하되, 글자 모양 번호가 원본 것의 검정·바로 선 짝(twins)으로 바뀐 run 은 같다고 본다."""
    a, b = structure(a_root), structure(b_root)
    if a == b:
        return True
    if not twins or len(a) != len(b):
        return False
    pat = re.compile(r"\('charPrIDRef', '([^']*)'\)")
    for x, y in zip(a, b):
        if x == y:
            continue
        ref_b = pat.search(y)
        ref_a = pat.search(x)
        if not (ref_a and ref_b and ref_b.group(1) in twins
                and old_keys.get(ref_a.group(1)) == twins[ref_b.group(1)]
                and pat.sub("", x) == pat.sub("", y)):
            return False
    return True


def main():
    global JSON
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    args = [a for a in sys.argv[1:] if a != "--json"]
    JSON = len(args) != len(sys.argv) - 1
    unknown = [a for a in args if a.startswith("--")]
    if unknown:
        sys.exit(f"알 수 없는 옵션: {unknown[0]}\n\n" + __doc__)
    if len(args) not in (1, 2):
        sys.exit(__doc__)
    path = args[0]
    origin = args[1] if len(args) == 2 else None
    try:
        z = zip_gate.open_zip(path)
    except zip_gate.UnsafeArchive as e:
        for problem in e.problems:
            err(problem)
        finish(path)
    except zipfile.BadZipFile:
        err("zip 파일이 아닙니다")
        finish(path)
    infos = z.infolist()
    if not infos:
        err("zip 안에 파일이 없습니다")
        finish(path)
    if infos[0].filename != "mimetype":
        err("mimetype 이 맨 앞에 없습니다")
    elif infos[0].compress_type != zipfile.ZIP_STORED:
        err("mimetype 이 압축되어 있습니다(무압축이어야 함)")
    elif z.read("mimetype").decode("utf-8", "replace") != MIMETYPE:
        err("mimetype 내용이 다릅니다")
    names = [i.filename for i in infos]
    for need in ("version.xml", "META-INF/container.xml", "Contents/content.hpf", "Contents/header.xml"):
        if need not in names:
            err(f"필수 파일 없음: {need}")
    roots = {}
    for n in names:
        if n.endswith((".xml", ".hpf")):
            try:
                roots[n] = ET.fromstring(z.read(n))
            except ET.ParseError as e:
                err(f"{n} XML 오류: {e}")
    hpf = roots.get("Contents/content.hpf")
    if hpf is not None:
        for it in hpf.iter("{http://www.idpf.org/2007/opf/}item"):
            if it.get("href") not in names:
                err(f"content.hpf 가 가리키는 파일 없음: {it.get('href')}")
    head = roots.get("Contents/header.xml")
    ids = {}
    if head is not None:
        for grp, item in (("charProperties", "charPr"), ("paraProperties", "paraPr"),
                          ("borderFills", "borderFill"), ("styles", "style"), ("fontfaces", "fontface")):
            g = head.find(f".//{HH}{grp}")
            if g is None:
                err(f"header.xml 에 {grp} 없음")
                continue
            items = g.findall(HH + item)
            if g.get("itemCnt") and int(g.get("itemCnt")) != len(items):
                err(f"{grp} itemCnt={g.get('itemCnt')} 인데 실제 {len(items)}개")
            ids[item] = {i.get("id") for i in items}
            order = [i.get("id") for i in items]
            if item != "fontface" and order and order[0] in ("0", "1") \
                    and order != [str(int(order[0]) + k) for k in range(len(order))]:
                # 한컴독스는 번호가 아니라 목록에서 몇 번째인지로 모양을 찾는다(DoHyun468/claw-hwp 의 실측)
                note(f"{grp}: {item} 차례가 id 번호와 다릅니다. 한컴독스에서 다른 모양으로 보일 수 있습니다")
    secs = section_names(names)
    if not secs:
        err("본문(section) 없음")
    all_text = []
    alt_issues = []
    for si, s in enumerate(secs):
        root = roots.get(s)
        if root is None:
            continue
        first = root.find(HP + "p")
        if si == 0 and (first is None or first.find(f".//{HP}secPr") is None):
            err("첫 문단에 구역 정보(secPr)가 없습니다")
        for e in root.iter():
            for attr, kind in (("charPrIDRef", "charPr"), ("paraPrIDRef", "paraPr"),
                               ("borderFillIDRef", "borderFill"), ("styleIDRef", "style")):
                v = e.get(attr)
                if v is not None and kind in ids and v not in ids[kind] and v != "4294967295":
                    err(f"{s}: {attr}={v} 가 header.xml 에 없음")
        for tbl in root.iter(HP + "tbl"):
            trs = tbl.findall(HP + "tr")
            if tbl.get("rowCnt") is None or tbl.get("colCnt") is None:
                # 일부 템플릿(templates/minutes 등)은 rowCnt/colCnt 없이 표를 둔다. 행·칸에서 계산한다.
                rc = len(trs)
                cc = max((sum(int((tc.find(HP + "cellSpan").get("colSpan") if tc.find(HP + "cellSpan") is not None else 1) or 1)
                              for tc in tr.findall(HP + "tc")) for tr in trs), default=0)
            else:
                rc, cc = int(tbl.get("rowCnt")), int(tbl.get("colCnt"))
            if len(trs) != rc:
                err(f"표 rowCnt={rc} 인데 행 {len(trs)}개")
            cover = set()
            for tc in (c for tr in trs for c in tr.findall(HP + "tc")):  # 이 표의 칸만(표 안의 표 제외)
                a, sp = tc.find(HP + "cellAddr"), tc.find(HP + "cellSpan")
                try:
                    r0, c0 = int(a.get("rowAddr")), int(a.get("colAddr"))
                    rs = int(sp.get("rowSpan", 1)) if sp is not None else 1
                    cs = int(sp.get("colSpan", 1)) if sp is not None else 1
                except (AttributeError, TypeError, ValueError):
                    err(f"{s}: 표 칸에 cellAddr(rowAddr·colAddr)가 없거나 잘못됨")
                    continue
                for dr in range(rs):
                    for dc in range(cs):
                        if (r0 + dr, c0 + dc) in cover:
                            err(f"표 칸 겹침: 행{r0 + dr} 열{c0 + dc}")
                        cover.add((r0 + dr, c0 + dc))
            if len(cover) != rc * cc:
                err(f"표 칸 수가 맞지 않음: {len(cover)} / {rc}x{cc}")
        all_text += text_of(root)
        alt_issues += alt_text_issues(root)

    if origin:
        zo = zip_gate.open_zip(origin)
        from integrity import changed_entries
        diff, added, removed = changed_entries(origin, path)
        stem = lambda n: n.rsplit(".", 1)[0]               # 그림 바꾸기는 확장자만 바꿔 다시 넣는다
        renamed = {stem(n) for n in added} & {stem(n) for n in removed}
        removed = [n for n in removed if stem(n) not in renamed]
        if removed:
            err(f"원본에 있던 파일이 없어졌습니다: {', '.join(removed)}")
        others = [n for n in diff + added if n not in secs and n != "Contents/header.xml"]
        if others:
            note("원본과 달라진 파일(본문·서식 밖): " + ", ".join(others))
        twins, old_keys = None, {}
        if "Contents/header.xml" in zo.namelist() and zo.read("Contents/header.xml") != z.read("Contents/header.xml"):
            twins = plain_twins(zo.read("Contents/header.xml"), z.read("Contents/header.xml"))
            if twins is None:
                err("header.xml(서식 정의)이 원본과 다릅니다")
            else:
                old_keys = {cp.get("id"): _style_key(cp)
                            for cp in ET.fromstring(zo.read("Contents/header.xml")).iter(HH + "charPr")}
                note(f"안내문 자리를 검정·바로 선 글자로 바꾼 글자 모양 {len(twins)}개가 더해졌습니다(서식 정규화)")
        for s in secs:
            if s in zo.namelist():
                if not same_structure(ET.fromstring(zo.read(s)), ET.fromstring(z.read(s)), twins, old_keys):
                    err(f"{s}: 글자 말고 구조·서식이 원본과 달라졌습니다")
        zo.close()
    z.close()                    # 다 읽었다. Windows에서 파일 잠금을 바로 푼다

    stubs = [m for l in all_text for m in TEMPLATE_SLOT.findall(l)]
    if stubs:
        shown = ", ".join(dict.fromkeys(stubs))
        err(f"채우지 않은 템플릿 자리 {len(stubs)}군데: {shown[:200]} (fill_hwpx.py로 모두 바꾸고, 모르는 값은 ○○)")
    holes = [l.strip()[:60] for l in all_text if has_placeholder(l)]
    report.update(paragraphs=len(all_text), chars=sum(len(l) for l in all_text), placeholders=holes,
                  alt_text=[{"kind": k, "why": why, "text": (t.splitlines()[0][:40] if t else "")}
                            for k, t, why in alt_issues])
    if not JSON:
        print(f"문단 {len(all_text)}개, 글자 {report['chars']}자")
        if holes:
            print(f"채울 곳(○○) {len(holes)}군데:")
            for l in holes:
                print(f"  - {l}")
        if alt_issues:
            print(f"대체텍스트를 확인할 그림·도형 {len(alt_issues)}개(화면낭독기가 읽는 설명. 한글에서 개체 속성의 개체 설명문):")
            for a in report["alt_text"]:
                print(f"  * {a['kind']}: {a['why']}" + (f" ('{a['text']}')" if a["text"] else ""))
    finish(path)


if __name__ == "__main__":
    utf8_stdio()
    main()
