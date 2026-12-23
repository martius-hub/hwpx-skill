#!/usr/bin/env python3
"""한글 양식(.hwpx)의 누름틀(CLICK_HERE 필드)을 이름으로 채운다 (표준 라이브러리만 사용).

  python3 fill_fields_hwpx.py inspect 양식.hwpx
      누름틀마다 이름·안내문·현재 값을 JSON 으로 보여 준다(문서 차례).

  python3 fill_fields_hwpx.py fill 양식.hwpx 새파일.hwpx values.json [--allow-unmatched]
      values.json: {"제목": "2026년 ○○ 추진계획", "본문": "1. 관련: ...\\n2. ..."}
      - 키는 누름틀 이름 그대로(띄어쓰기는 무시). 같은 이름이 여러 곳이면 문자열은 모두에,
        배열은 차례대로 하나씩 넣는다.
      - 값의 줄바꿈(\\n)은 문단 안 줄 나눔(hp:lineBreak)으로 넣는다(rhwp·kordoc 과 같은 약속).
      - 빈 문자열은 비워 두어 한글이 안내문을 보여 준다.
      - 없는 이름이 하나라도 있으면 아무것도 저장하지 않고 exit 2(--allow-unmatched 로 저장).
      - 원본은 덮어쓰지 않는다. 누름틀 사이 값 자리만 바꾸고 나머지 XML 은 바이트 그대로 둔다.
        값을 넣은 누름틀에는 수정 표시(dirty="1")를 켠다. 켜지 않으면 값이 안내문과 같을 때
        한글이 흐리게만 보이고 인쇄하지 않는다.
      - 바꾼 문단의 줄 배치 캐시(hp:linesegarray)를 지우고 미리보기(PrvText·PrvImage)를 새로 만든다.

  --mask-values  inspect·fill 결과에 값 대신 글자 수만 보인다("[가림 3자]"). 개인정보를 채울 때 쓴다.

채우지 않은 누름틀은 unfilled 로 알린다. 표 칸·○○ 글자는 fill_cells_hwpx.py, fill_hwpx.py 를 쓴다.
누름틀 영역 찾기와 dirty 표시는 kordoc(MIT) src/form/click-here.ts 를 옮긴 것이다.
"""
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zip_gate

import integrity
from hwpx_common import blank_preview_image, mask_value, preview_text, section_names, utf8_stdio, write_package

FIELD_BEGIN = re.compile(r"<([A-Za-z0-9_]+:)?fieldBegin\b([^>]*?)(/?)>")
TEXT_ELEMENT = re.compile(r"<([A-Za-z0-9_]+:)?t\b[^>]*/>|<([A-Za-z0-9_]+:)?t\b[^>]*>.*?</(?:[A-Za-z0-9_]+:)?t>", re.S)
INLINE_CONTROL = re.compile(r"<(?:[A-Za-z0-9_]+:)?(?:lineBreak|tab|nbSpace|fwSpace)\b[^>]*/>")


def attr(attrs, name):
    m = re.search(r'(?:^|\s)' + name + r'="([^"]*)"', attrs)
    return html.unescape(m.group(1)) if m else None


def legacy_guide(begin_xml):
    """옛 꼴 누름틀(전자결재·경찰 서식)의 명령 "안내문;메모;" 에서 안내문. 토큰 안의 ";" 는 "\\;" 로 적혀 있다.
    kordoc(MIT) src/shared/field-command.ts의 규칙이다."""
    m = re.search(r'<(?:[A-Za-z0-9_]+:)?stringParam\b[^<>]*\bname="Command"[^<>]*>([^<]*)<', begin_xml)
    command = html.unescape(m.group(1)) if m else ""
    if re.match(r"Clickhere:", command, re.I):
        return None
    token = re.match(r"(?:\\.|[^;\\]|\\$)*", command, re.S).group(0)
    return re.sub(r"\\(.)", r"\1", token, flags=re.S) or None


def placeholder(begin_xml):
    d = re.search(r'<(?:[A-Za-z0-9_]+:)?stringParam\b[^>]*\bname="Direction"[^>]*>([^<]*)<', begin_xml)
    if d:
        return html.unescape(d.group(1)) or None
    m = re.search(r"Direction:wstring:(\d+):", begin_xml)
    if not m:
        return legacy_guide(begin_xml)
    if int(m.group(1)) > 1000:
        return None
    text = html.unescape(begin_xml[m.end():])
    return text[:int(m.group(1))]


def region_text(inner):
    s = re.sub(r"<(?:[A-Za-z0-9_]+:)?(?:lineBreak|br)\b[^>]*/>", "\n", inner)
    s = re.sub(r"<(?:[A-Za-z0-9_]+:)?tab\b[^>]*/>", "\t", s)
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def scan(xml):
    """CLICK_HERE 누름틀의 값 자리(fieldBegin ctrl 닫힘 뒤 ~ fieldEnd ctrl 열림 앞)를 문서 차례로."""
    regions, last_end = [], -1
    for m in FIELD_BEGIN.finditer(xml):
        prefix, attrs, closed = m.group(1) or "", m.group(2), m.group(3) == "/"
        if (attr(attrs, "type") or "").upper() != "CLICK_HERE" or attr(attrs, "name") is None:
            continue
        fid = attr(attrs, "id")
        if closed:
            begin_end = m.end()
        else:
            close = xml.find(f"</{prefix}fieldBegin>", m.end())
            if close < 0:
                continue
            begin_end = close + len(f"</{prefix}fieldBegin>")
        start, wrapped = begin_end, False
        if xml.startswith(f"</{prefix}ctrl>", begin_end):
            start, wrapped = begin_end + len(f"</{prefix}ctrl>"), True
        end = -1
        for fe in re.finditer(f"<{prefix}fieldEnd\\b[^>]*>", xml[start:]):
            ref = attr(fe.group(0), "beginIDRef")
            if fid is not None and ref is not None and ref != fid:
                continue
            end = start + fe.start()
            break
        if end < 0:
            continue
        opener = f"<{prefix}ctrl>"
        if wrapped and xml[end - len(opener):end] == opener:
            end -= len(opener)
        if start > end or start < last_end:
            continue
        last_end = end
        regions.append({"name": attr(attrs, "name"), "placeholder": placeholder(xml[m.start():begin_end]),
                        "start": start, "end": end, "prefix": prefix,
                        "tag": (m.start(), m.end())})
    return regions


def value_xml(value, prefix):
    if value == "":
        return ""
    lines = [html.escape(line, quote=False) for line in value.split("\n")]
    return f"<{prefix}t>" + f"<{prefix}lineBreak/>".join(lines) + f"</{prefix}t>"


def own_paragraph(xml, at, prefix):
    """at 을 품은 가장 안쪽 문단의 (시작, 끝). 못 찾으면 None."""
    depth = 0
    opens = list(re.finditer(f"<{prefix}p\\b|</{prefix}p>", xml[:at]))
    start = None
    for m in reversed(opens):
        if m.group(0).startswith("</"):
            depth += 1
        elif depth:
            depth -= 1
        else:
            start = m.start()
            break
    if start is None:
        return None
    depth = 0
    for m in re.finditer(f"<{prefix}p\\b|</{prefix}p>", xml[start:]):
        depth += -1 if m.group(0).startswith("</") else 1
        if depth == 0:
            return start, start + m.end()
    return None


def fill_section(xml, values, cursor, filled):
    edits, paragraphs = [], set()
    for r in scan(xml):
        key = norm(r["name"])
        if key not in values:
            continue
        v = values[key]
        if isinstance(v, list):
            i = cursor.get(key, 0)
            if i >= len(v):
                continue
            cursor[key] = i + 1
            v = v[i]
        value = "" if v is None else str(v)
        inner = xml[r["start"]:r["end"]]
        # 값 자리가 런·문단을 넘나들면 여닫는 태그 뼈대는 남기고 글만 지운다(XML 짝이 깨지지 않게)
        skeleton = INLINE_CONTROL.sub("", TEXT_ELEMENT.sub("", inner)) if "<" in inner else ""
        replacement = value_xml(value, r["prefix"]) + skeleton
        if replacement != inner:
            edits.append((r["start"], r["end"], replacement))
        if value:
            s, e = r["tag"]
            tag = xml[s:e]
            if attr(tag, "dirty") != "1":
                new = (re.sub(r'(\sdirty=")[^"]*"', r'\g<1>1"', tag) if re.search(r'\sdirty="', tag)
                       else re.sub(r"(/?>)$", r' dirty="1"\1', tag))
                edits.append((s, e, new))
        para = own_paragraph(xml, r["start"], r["prefix"])
        if para and not re.search(f"<{r['prefix']}p\\b", xml[para[0] + 1:para[1]]):
            for ls in re.finditer(f"<{r['prefix']}linesegarray\\b.*?</{r['prefix']}linesegarray>",
                                  xml[para[0]:para[1]], re.S):
                paragraphs.add((para[0] + ls.start(), para[0] + ls.end()))
        filled.append({"name": r["name"], "value": value})
    edits += [(s, e, "") for s, e in paragraphs]
    for s, e, rep in sorted(edits, key=lambda x: x[0], reverse=True):
        xml = xml[:s] + rep + xml[e:]
    return xml


def norm(name):
    return re.sub(r"\s+", "", name)


def main():
    argv = sys.argv[1:]
    allow = "--allow-unmatched" in argv
    masked = "--mask-values" in argv
    argv = [a for a in argv if a not in ("--allow-unmatched", "--mask-values")]
    shown = mask_value if masked else (lambda v: v)
    if argv[:1] in (["-h"], ["--help"]) or not argv or len(argv) != {"inspect": 2, "fill": 4}.get(argv[0]):
        print(__doc__.strip())
        return 0 if argv[:1] in (["-h"], ["--help"]) else 1
    cmd, src = argv[0], argv[1]
    with zip_gate.open_zip(src) as z:
        names = z.namelist()
        data = {n: z.read(n) for n in names}
    secs = section_names(names)
    if cmd == "inspect":
        fields = []
        for si, n in enumerate(secs):
            xml = data[n].decode("utf-8")
            for r in scan(xml):
                fields.append({"name": r["name"], "placeholder": r["placeholder"],
                               "value": shown(region_text(xml[r["start"]:r["end"]])), "section": si})
        print(json.dumps({"fields": fields}, ensure_ascii=False, indent=2))
        return 0

    out, values_path = argv[2], argv[3]
    if os.path.realpath(out) == os.path.realpath(src) or (os.path.exists(out) and os.path.samefile(out, src)):
        sys.exit("원본과 다른 파일 이름으로 저장해 주세요.")
    with open(values_path, encoding="utf-8-sig") as stream:
        raw = json.load(stream)
    if not isinstance(raw, dict) or not raw:
        sys.exit("values.json 은 {\"누름틀 이름\": \"값\"} 꼴이어야 합니다.")
    values = {norm(k): v for k, v in raw.items()}
    cursor, filled, new_sections = {}, [], {}
    for n in secs:
        xml = data[n].decode("utf-8")
        new = fill_section(xml, values, cursor, filled)
        try:
            ET.fromstring(new.encode("utf-8"))
        except ET.ParseError as exc:
            sys.exit(f"{n}: 채운 뒤 XML 이 깨졌습니다({exc}). 아무것도 저장하지 않았습니다.")
        new_sections[n] = new.encode("utf-8")
    present = {norm(r["name"]) for n in secs for r in scan(data[n].decode("utf-8"))}
    missed = [k for k in raw if norm(k) not in present]
    unfilled = sorted({r["name"] for n in secs for r in scan(new_sections[n].decode("utf-8"))
                       if not region_text(new_sections[n].decode("utf-8")[r["start"]:r["end"]]).strip()})
    if masked:
        filled = [dict(f, value=mask_value(f["value"])) for f in filled]
    report = {"output": out, "filled": filled, "missed": missed, "unfilled": unfilled}
    if missed and not allow:
        report["saved"] = False
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print(f"[채우기 실패] 문서에 없는 누름틀 이름: {', '.join(missed)}. 아무것도 저장하지 않았습니다"
              " (inspect 로 이름을 확인하거나 --allow-unmatched).", file=sys.stderr)
        return 2
    files = []
    sections = [new_sections[n] for n in secs]
    for n in names:
        d = new_sections.get(n, data[n])
        if n == "Preview/PrvText.txt":
            d = preview_text(sections)
        elif n.startswith("Preview/PrvImage"):
            d = blank_preview_image(d) or d
        files.append((n, d))
    write_package(out, files)
    integrity.guard(src, out, changed=set(new_sections))
    report["saved"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
