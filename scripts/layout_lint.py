#!/usr/bin/env python3
"""layout_lint.py - 사람과 AI 모두 읽기 어렵게 만드는 표·문단 구조를 찾는다 (표준 라이브러리만 사용).

이음오피스(ieumoffice)의 문서 규칙(표 병합·빈 줄·글꼴·제목줄 반복)에서 착상을 얻어 새로 썼다.
모두 참고용 힌트다. 서식(별표·법정 서식)이 일부러 그렇게 만든 경우가 많으니 사람이 판단한다.

  deep_merge         세로로 3행 이상 합친 칸이 있거나, 합친 칸이 표 칸의 1/3을 넘는 표
                     (읽는 순서·복사·화면낭독기·AI 추출이 어긋난다)
  blank_run          빈 문단이 5개 이상 이어진 곳(쪽 나누기나 문단 간격 대신 빈 줄로 띄운 자리)
  hangul_only_font   한컴 한글에만 딸린 글꼴(한양·휴먼·신명·HCI·#·- 로 시작하는 글꼴 등)을 쓴 글자.
                     한글이 없는 PC·뷰어·변환기에서 다른 글꼴로 바뀌어 줄과 쪽이 달라진다
  repeat_header      쪽을 넘길 만큼 긴 표에 '제목 줄 반복'이 꺼져 있음(다음 쪽에서 열 이름이 안 보인다)

사용:
  python3 layout_lint.py FILE.hwpx [--json]
찾은 것이 없으면 마지막 줄이 OK. 종료 코드는 늘 0(힌트일 뿐이다). 열 수 없는 파일은 2.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET

import zip_gate
from hwpx_common import section_names, utf8_stdio

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
MM = 7200 / 25.4
BLANK_RUN = 5
DEEP_ROWSPAN = 3
MERGE_RATIO = 1 / 3
MIN_CELLS_FOR_RATIO = 6
# 한컴 한글과 함께 설치되는 글꼴. HY·맑은 고딕·바탕·굴림·돋움은 Windows·MS Office에도 있어 뺀다.
HANGUL_ONLY = re.compile(r"^(?:#|-|한양|휴먼|신명|HCI |양재|한컴|태 |문화)")
OBJECTS = {"tbl", "pic", "rect", "ellipse", "line", "polygon", "curve", "arc", "container", "equation",
           "ole", "textart", "connectLine", "colPr", "secPr", "pageNum", "fieldBegin"}


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _blank(p):
    for e in p.iter():
        if e is p:
            continue
        name = _local(e.tag)
        if name in OBJECTS:
            return False
        if name == "t" and ("".join(e.itertext()).strip() or any(_local(c.tag) == "tab" for c in e)):
            return False
    return p.get("pageBreak") != "1"


def body_height(root):
    pp = root.find(f".//{HP}pagePr")
    if pp is None:
        return None
    m = pp.find(HP + "margin")
    height = int(pp.get("height", "84188"))
    if pp.get("landscape") == "NARROWLY":       # 가로 쪽은 너비·높이를 바꿔 적는다
        height = int(pp.get("width", "59528"))
    if m is None:
        return height
    return height - sum(int(m.get(k, "0")) for k in ("top", "bottom", "header", "footer"))


def check_tables(root, section, out):
    body = body_height(root)
    for number, tbl in enumerate(root.iter(HP + "tbl"), 1):
        where = {"section": section, "table": number}
        cells = [tc for tr in tbl.findall(HP + "tr") for tc in tr.findall(HP + "tc")]
        if not cells:
            continue
        spans = []
        for tc in cells:
            span = tc.find(HP + "cellSpan")
            rows = int(span.get("rowSpan", "1")) if span is not None else 1
            cols = int(span.get("colSpan", "1")) if span is not None else 1
            spans.append((rows, cols))
        merged = sum(1 for r, c in spans if r > 1 or c > 1)
        deepest = max(r for r, _ in spans)
        if deepest >= DEEP_ROWSPAN or (len(cells) >= MIN_CELLS_FOR_RATIO and merged / len(cells) > MERGE_RATIO):
            why = []
            if deepest >= DEEP_ROWSPAN:
                why.append(f"세로로 {deepest}행을 합친 칸")
            if merged / len(cells) > MERGE_RATIO and len(cells) >= MIN_CELLS_FOR_RATIO:
                why.append(f"합친 칸 {merged}/{len(cells)}")
            out.append(dict(where, type="deep_merge", merged=merged, cells=len(cells), max_row_span=deepest,
                            message=f"표 {number}: {', '.join(why)}. 칸을 나누거나 표를 둘로 나누면 읽는 순서가 "
                            "분명해진다(서식이 정한 모양이면 그대로 둔다)"))
        size = tbl.find(HP + "sz")
        height = int(size.get("height", "0")) if size is not None and size.get("height", "").isdigit() else 0
        rows = len(tbl.findall(HP + "tr"))
        if body and height > body and rows >= 3 and tbl.get("repeatHeader") != "1":
            pos = tbl.find(HP + "pos")
            inline = pos is not None and pos.get("treatAsChar") == "1"
            out.append(dict(where, type="repeat_header", height_mm=round(height / MM),
                            body_mm=round(body / MM),
                            message=f"표 {number}: 높이 약 {height / MM:.0f}mm로 본문 높이({body / MM:.0f}mm)를 넘는데 "
                            "제목 줄 반복이 꺼져 있다(표 속성 → 여러 쪽 지원 → 제목 줄 자동 반복)"
                            + ("; 글자처럼 취급한 표라 쪽에서 나뉘지도 않는다" if inline else "")))


def check_blank_runs(root, section, out):
    containers = [root] + [sub for sub in root.iter(HP + "subList")]
    for holder in containers:
        ps = holder.findall(HP + "p")
        run = start = 0
        for i, p in enumerate(ps + [None]):
            if p is not None and _blank(p):
                if not run:
                    start = i
                run += 1
                continue
            if run >= BLANK_RUN:
                place = "본문" if holder is root else "표 칸·글상자"
                out.append(dict(section=section, type="blank_run", where=place, start=start, count=run,
                                message=f"{place} 문단 {start}부터 빈 문단 {run}개가 이어진다. 쪽 나누기·"
                                "문단 위·아래 간격으로 바꾸면 다른 환경에서도 배치가 같다"))
            run = 0


def check_fonts(header, roots, out):
    faces = {}
    for fontface in header.iter(HH + "fontface"):
        lang = fontface.get("lang", "").upper()
        for font in fontface.findall(HH + "font"):
            faces[(lang, font.get("id"))] = font.get("face", "")
    char = {cp.get("id"): cp for cp in header.iter(HH + "charPr")}
    used = {}
    for root in roots:
        for run in root.iter(HP + "run"):
            if "".join(t.text or "" for t in run.iter(HP + "t")).strip():
                ref = run.get("charPrIDRef")
                used[ref] = used.get(ref, 0) + 1
    hits = {}
    for ref, count in used.items():
        cp = char.get(ref)
        fr = cp.find(HH + "fontRef") if cp is not None else None
        if fr is None:
            continue
        for lang in ("HANGUL", "LATIN"):
            face = faces.get((lang, fr.get(lang.lower())), "")
            if face and HANGUL_ONLY.match(face):
                hits[face] = hits.get(face, 0) + count
    for face, count in sorted(hits.items()):
        serif = any(k in face for k in ("명조", "바탕", "신명", "세명"))
        alt = "함초롬바탕·바탕" if serif else "맑은 고딕·함초롬돋움"
        out.append(dict(type="hangul_only_font", font=face, runs=count,
                        message=f"'{face}' 글꼴을 쓴 글 조각 {count}개: 한컴 한글에만 딸린 글꼴이라 다른 "
                        f"프로그램·뷰어에서는 다른 글꼴로 바뀐다. 밖으로 보낼 문서는 {alt} 같은 글꼴을 권한다"))


def lint(path):
    out = []
    with zip_gate.open_zip(path) as z:
        names = z.namelist()
        header = ET.fromstring(z.read("Contents/header.xml")) if "Contents/header.xml" in names else None
        roots = []
        for name in section_names(names):
            root = ET.fromstring(z.read(name))
            roots.append(root)
            check_tables(root, name, out)
            check_blank_runs(root, name, out)
        if header is not None:
            check_fonts(header, roots, out)
    return out


def main():
    argv = sys.argv[1:]
    if argv in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    as_json = "--json" in argv
    files = [a for a in argv if a != "--json"]
    if len(files) != 1 or any(a.startswith("--") for a in files):
        sys.exit(__doc__)
    try:
        found = lint(files[0])
    except (zip_gate.UnsafeArchive, KeyError, ET.ParseError, OSError) as e:
        if as_json:
            print(json.dumps({"file": files[0], "ok": False, "error": str(e)}, ensure_ascii=False))
        else:
            print(f"열 수 없습니다: {e}")
        return 2
    if as_json:
        print(json.dumps({"file": files[0], "findings": found}, ensure_ascii=False, indent=2))
        return 0
    for f in found:
        print(f"  [{f['type']}] {f['message']}")
    print("OK" if not found else f"힌트 {len(found)}개")
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
