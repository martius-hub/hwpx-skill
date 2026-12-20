"""고친 HWPX가 원본에서 약속한 것만 바뀌었는지 바이트·구조로 확인한다 (표준 라이브러리만 사용).

kordoc(MIT) src/roundtrip/integrity.ts를 옮겼다. 고친 결과를 같은 도구로 다시 읽어 보는 것만으로는
건드리지 말아야 할 파일이 바뀐 일이나, 글만 고친다던 도구가 태그를 바꾼 일을 놓친다.
  1. 원본의 파일 목록과 순서가 그대로다(일부러 더하거나 뺀 것만 다르다).
  2. 바꾸지 않은 파일은 압축을 푼 바이트까지 원본 그대로다(미리보기는 새로 만드니 뺀다).
  3. 바꾼 XML은 엄격하게 읽힌다(원본부터 깨져 있던 파일은 뺀다).
  4. 본문 구역의 표·그림·도형·수식·OLE·누름틀(필드)·메모·각주·미주·머리말·꼬리말 수가 줄지 않았다
     (편집 도중 개체를 통째로 잃는 일을 막는다. 일부러 지우는 도구는 may_drop 으로 종류를 밝힌다).
  5. 글만 고친 구역(text_only)은 줄 배치 캐시(linesegarray)를 뺀 태그 순서가 원본 그대로다.
     attrs=True면 속성까지 본다.

fill_hwpx.py·fill_cells_hwpx.py·fill_fields_hwpx.py와 hwpx_edit.Package.save(redact·memo·seal·image)가
저장한 직후 부르고, 문제가 있으면 결과 파일을 지우고 exit 2 한다.
    python3 integrity.py 원본.hwpx 결과.hwpx      # 따로 확인할 때(바뀐 파일 목록도 보여 준다)
"""
import json
import os
import sys
import xml.etree.ElementTree as ET
import zip_gate

PREVIEW = ("Preview/",)
# 잃으면 안 되는 개체(지역 이름 → 보고 이름). 필드는 fieldBegin 의 type(CLICK_HERE·MEMO·HYPERLINK …)별로 센다.
KEPT = {"tbl": "표", "pic": "그림", "container": "묶음 개체", "rect": "사각형", "ellipse": "타원", "arc": "호",
        "polygon": "다각형", "curve": "곡선", "line": "선", "connectLine": "연결선", "textart": "글맵시",
        "equation": "수식", "ole": "OLE 개체", "chart": "차트", "video": "동영상", "footNote": "각주",
        "endNote": "미주", "header": "머리말", "footer": "꼬리말"}
FIELD_NAMES = {"CLICK_HERE": "누름틀", "MEMO": "메모", "HYPERLINK": "하이퍼링크", "BOOKMARK": "책갈피"}
LINESEG = ("linesegarray", "lineseg")


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _tags(data, attrs):
    """줄 배치 캐시와 hp:t 안의 인라인 컨트롤(글의 일부)을 뺀 태그 순서."""
    root = ET.fromstring(data)
    inner = set()
    for t in root.iter():
        if _local(t.tag) == "t":
            inner.update(x for x in t.iter() if x is not t)
    out = []
    for e in root.iter():
        if e in inner or _local(e.tag) in LINESEG:
            continue
        out.append((e.tag, tuple(sorted(e.attrib.items()))) if attrs else e.tag)
    return out


def census(datas):
    """구역 XML(bytes)들에 든 개체 수 {보고 이름: 수}."""
    out = {}
    for data in datas:
        try:
            root = ET.fromstring(data)
        except ET.ParseError:
            continue
        for e in root.iter():
            name = _local(e.tag)
            if name == "fieldBegin":
                kind = e.get("type", "")
                label = FIELD_NAMES.get(kind, f"필드({kind or '?'})")
            else:
                label = KEPT.get(name)
            if label:
                out[label] = out.get(label, 0) + 1
    return out


def lost_objects(before, after, may_drop=()):
    """줄어든 개체 [(이름, 원본 수, 결과 수)]. may_drop 에 든 이름(KEPT 의 지역 이름 또는 보고 이름)은 뺀다."""
    allow = {KEPT.get(k, FIELD_NAMES.get(k, k)) for k in may_drop}
    return [(k, n, after.get(k, 0)) for k, n in sorted(before.items())
            if after.get(k, 0) < n and k not in allow]


def _parses(data):
    try:
        ET.fromstring(data)
        return True
    except ET.ParseError:
        return False


def compare(src, out, changed=None, text_only=(), attrs=True, added=(), removed=(), may_drop=()):
    """문제 목록(없으면 빈 목록). changed: 바꾼 파일 이름들(None이면 내용으로 판단해 2를 건너뛴다).
    added·removed: 일부러 더하거나 뺀 파일. may_drop: 일부러 지울 수 있는 개체 종류."""
    issues = []
    with zip_gate.open_zip(src) as za, zip_gate.open_zip(out) as zb:
        a = [i.filename for i in za.infolist() if not i.filename.endswith("/")]   # 폴더 항목은 비교하지 않는다
        b = [i.filename for i in zb.infolist() if not i.filename.endswith("/")]
        expect = [n for n in a if n not in set(removed)]
        got = [n for n in b if n not in set(added)]
        if expect != got:
            lost = [n for n in expect if n not in b]
            extra = [n for n in got if n not in a]
            if lost:
                issues.append(f"원본에 있던 파일이 없어짐: {', '.join(lost)}")
            if extra:
                issues.append(f"모르는 파일이 생김: {', '.join(extra)}")
            if not lost and not extra:
                issues.append("파일 순서가 원본과 다름")
        common = [n for n in a if n in set(b)]
        for name in common:
            if name.startswith(PREVIEW):
                continue
            before, after = za.read(name), zb.read(name)
            if changed is not None and name not in changed:
                if before != after:
                    issues.append(f"바꾸지 않은 파일의 바이트가 바뀜: {name}")
                continue
            if before == after:
                continue
            if name.endswith((".xml", ".hpf")) and not _parses(after) and _parses(before):
                issues.append(f"바꾼 XML이 올바르지 않음: {name}")
                continue
            if name in text_only and _parses(after) and _parses(before) \
                    and _tags(before, attrs) != _tags(after, attrs):
                issues.append(f"글만 고친 구역의 태그{'·속성' if attrs else ''}이 바뀜: {name}")
        from hwpx_common import section_names
        lost = lost_objects(census(za.read(n) for n in section_names(a)),
                            census(zb.read(n) for n in section_names(b)), may_drop)
        for label, n, m in lost:
            last = ord(label[-1]) - 0xAC00
            josa = "이" if 0 <= last < 11172 and last % 28 else "가"
            issues.append(f"{label}{josa} 없어짐: 원본 {n}개 → 결과 {m}개")
    return issues


def changed_entries(src, out):
    """바뀐·더해진·없어진 파일 이름(미리보기 제외)."""
    with zip_gate.open_zip(src) as za, zip_gate.open_zip(out) as zb:
        # 이름이 '/'로 끝나는 항목은 폴더 표시일 뿐 파일이 아니다(한컴·kordoc 저장본마다 있기도 없기도 하다)
        a = {n for n in za.namelist() if not n.endswith("/")}
        b = {n for n in zb.namelist() if not n.endswith("/")}
        diff = sorted(n for n in a & b if not n.startswith(PREVIEW) and za.read(n) != zb.read(n))
        return diff, sorted(b - a), sorted(a - b)


def guard(src, out, **kw):
    """저장 직후 확인. 문제가 있으면 결과를 지우고 알린 뒤 exit 2."""
    issues = compare(src, out, **kw)
    if issues:
        try:
            os.remove(out)
        except OSError:
            pass
        for msg in issues:
            print("[무결성 검사 실패]", msg, file=sys.stderr)
        print("결과 파일을 지웠습니다. 도구의 버그일 수 있으니 이 메시지와 함께 알려 주세요.", file=sys.stderr)
        sys.exit(2)


def main():
    if len(sys.argv) != 3 or sys.argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if len(sys.argv) == 2 else 1
    src, out = sys.argv[1:]
    issues = compare(src, out)
    diff, added, removed = changed_entries(src, out)
    print(json.dumps({"ok": not issues, "issues": issues, "changed": diff, "added": added, "removed": removed},
                     ensure_ascii=False, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
