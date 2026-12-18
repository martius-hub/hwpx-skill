#!/usr/bin/env python3
"""한글 양식(.hwpx)의 서식은 그대로 두고 글자만 바꾼다 (표준 라이브러리만 사용).

  python3 fill_cells_hwpx.py inspect 양식.hwpx
      문단과 표 칸마다 주소(S0.P3, S0.T1.R2.C1 …)와 글자를 보여 준다.
      표 안의 표도 문서 차례대로 번호(S0.T2 …)를 받는다. 어느 칸 안에 있는지 "(표: S0.T1.R2.C1 칸 안의 표)"로,
      바깥 칸 글 끝에 "[표 S0.T2]"로 알려 준다(바깥 칸 글에는 안쪽 표 글을 섞지 않는다).

  python3 fill_cells_hwpx.py preview 양식.hwpx labels.json
      labels.json은 [{"label": "이름", "direction": "right"}] 형식.
      방향은 right(오른쪽) 또는 below(아래); 주소와 현재 글자만 제안하고 저장하지 않는다.

  python3 fill_cells_hwpx.py fill 양식.hwpx 새파일.hwpx map.json
      map.json:
      {
        "replace": {"○○○": "홍길동", "2026.  .  .": "2026. 12. 9."},   # 문서 전체에서 글자 바꾸기
        "cells":   {"S0.T1.R2.C1": "3학년 2반", "S0.P5": "문단 전체를 이 글로"},  # 주소로 칸·문단 채우기
        "rows":    {"S0.T1": {"after": 2, "values": [["2", "김철수", "3-2"], ["3", "이영희", "3-1"]]}}
      }
      rows는 표 S0.T1의 R2 행을 본떠 그 아래에 행을 더한다(명단·목록이 양식 행보다 많을 때).
      values의 한 줄이 새 행 하나이고, 칸은 왼쪽부터 차례로 채운다(모자라면 빈칸). 새 행은 본뜬
      행의 칸 너비·테두리·글자 모양을 그대로 쓰고, 표의 행 수·아래 행 주소·높이를 고친다.
      세로로 합친 칸이 그 행에 걸치거나 그 행 칸에 표·그림·누름틀이 있으면 더하지 않는다.
      replace·cells를 먼저 원래 주소로 채운 뒤 행을 더한다(더한 행 아래 주소는 그만큼 밀린다).
      원본은 건드리지 않고 새 파일로 저장한다.

      덮어쓰기 가드: cells 의 표 칸에 이미 글자가 있으면(라벨·예시 값·작년 값) 바꾸지 않고 실패로 알린다.
      빈칸과 다름없는 칸(○○, 밑줄, "   년   월   일", 단위·(인)만 있는 칸)과 "예)"로 시작하거나
      색·기울임으로 쓴 안내문은 그대로 채운다. 일부러 바꾸려면 "overwrite": ["S0.T1.R2.C1"] 처럼
      주소를 적거나 "overwrite": true(모든 칸). 문단 주소(S0.P5)는 통째로 바꾸는 것이 목적이라 막지 않는다.
      안내문 서식: 색 있는 글·기울임으로 쓴 안내문 자리에 값을 쓰면 글꼴·크기·굵기는 그대로 두고 검정·
      바로 선 글자로 바꾼다(header.xml 에 글자 모양을 하나 더한다). 그대로 두려면 "keep_guide_style": true.
      체크박스: "checkboxes": {"S0.T2.R1.C1": "동의함", "S0.T2.R2.C1": ["예", "기타"], "S0.P9": true}
      칸·문단 안의 □(☐) 글자 하나를 제자리에서 ☑로, 법령 서식의 [ ]를 [√]로 바꾼다(옆에 덧붙이지 않아
      칸 너비가 그대로다). 글을 주면 그 글 바로 앞의 상자(없으면 바로 뒤의 상자, "예 □ 아니요 □" 꼴)를,
      true면 하나뿐인 상자를 고른다. 문단 글머리표로 그린 상자는 글자가 아니라 바꾸지 못한다.
      바꾸지 못한 항목(없는 주소, 찾지 못한 replace 키)이 하나라도 있으면 아무것도 저장하지 않고
      exit 2로 끝낸다. 그래도 저장하려면 맨 뒤에 --allow-unmatched 를 붙인다.
      글자의 줄바꿈(\n)은 칸 문단에 한 줄씩 넣고, 문단보다 줄이 많으면 남는 줄을 마지막 문단 안에
      줄 나눔(hp:lineBreak)으로 넣는다(문단을 새로 만들지 않아 표 구조가 그대로다).
      미리보기는 채운 글로 다시 만든다: Preview/PrvText.txt는 새 글, Preview/PrvImage.*는
      같은 크기의 흰 쪽(원본 양식의 썸네일이 남지 않게). 한컴에서 다시 저장하면 그림이 새로 그려진다.
      바꾼 문단만 줄 배치 캐시(hp:linesegarray)를 지우고, 표·글상자를 품은 문단의 캐시는 둔다.
      --mask-values 를 붙이면 알림에 replace 키·문서 글자 대신 글자 수만 보인다("[가림 3자]").
      개인정보를 채울 때 AI 대화 기록에 값이 남지 않게 한다.
"""
import io
import os
import json
import unicodedata
import re
import sys
import xml.etree.ElementTree as ET
import zip_gate

import integrity
from hwpx_common import (XML_DECL, blank_preview_image, fold, mask_value, preview_text, section_names,
                         utf8_stdio, write_package)

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
Q = lambda tag: f"{{{HP}}}{tag}"


def load(path):
    with open(path, "rb") as f:
        head = f.read(8)
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        sys.exit("이 파일은 옛 .hwp(바이너리) 형식입니다. 한컴 한글에서 '다른 이름으로 저장 → HWPX'로 "
                 "바꾼 파일을 주시면 채울 수 있습니다.")
    z = zip_gate.open_zip(path)
    return z, [i.filename for i in z.infolist()]


def parse(data):
    nsmap = {}
    for _ev, (prefix, uri) in ET.iterparse(io.BytesIO(data), events=["start-ns"]):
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


def walk(container, prefix, out, geometry=None, tables=None):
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
            if tables is not None:
                tables[ti_addr] = tbl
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
    """inspect에 보일 칸 문단 글. 묶음 빈칸·고정폭 빈칸은 빈칸 하나로(본문 문단의 own_text와 같게).
    칸 안에 든 표의 글은 뺀다(그 표는 따로 주소를 받는다)."""
    out = []
    for t in own_paras(p):
        out.append(t.text or "")
        for ch in t:
            if ch.tag == Q("tab"):
                out.append("\t")
            elif ch.tag == Q("lineBreak"):
                out.append("\n")
            elif ch.tag in (Q("nbSpace"), Q("fwSpace")):
                out.append(" ")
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


def scripted_ts(ps, styles):
    """칸·문단 ps 안에서 위·아래첨자 글자 모양 run 의 hp:t (각주 표시 "1)", 체크 상자 뒤 "주" 같은 첨자 주석)."""
    if styles is None:
        return set()
    return {t for p in ps for run in p.iter(Q("run")) if styles.is_script(run.get("charPrIDRef"))
            for t in run.findall(Q("t"))}


def plain_text(ps, styles):
    """첨자 run 을 뺀 글(이름표 "신청인<sup>1)</sup>:" → "신청인:")."""
    skip = scripted_ts(ps, styles)
    return " / ".join("".join((t.text or "") + "".join(
        (" " if c.tag in {Q("tab"), Q("lineBreak"), Q("nbSpace"), Q("fwSpace")} else "") + (c.tail or "") for c in t)
        for t in own_paras(p) if t not in skip) for p in ps)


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
    """문단 p의 글자를 text로 바꾼다. text 안의 \n은 줄 나눔(hp:lineBreak)으로 넣는다."""
    lines = text.split("\n")
    ts = own_paras(p)
    if ts:
        t = ts[0]
        for ch in list(t):
            t.remove(ch)
        for other in ts[1:]:
            other.text = ""
            for ch in list(other):
                other.remove(ch)
    else:
        run = p.find(Q("run"))
        if run is None:
            run = ET.SubElement(p, Q("run"), {"charPrIDRef": "0"})
            p.remove(run)
            p.insert(0, run)
        t = ET.SubElement(run, Q("t"))
    t.text = lines[0]
    for line in lines[1:]:
        ET.SubElement(t, Q("lineBreak")).tail = line
    drop_lineseg(p)


def fill_cell(ps, text):
    """칸 문단 ps를 줄마다 하나씩 채운다. 줄이 문단보다 많으면 남는 줄은 마지막 문단 안에
    줄 나눔(hp:lineBreak)으로 넣는다. 문단을 새로 만들지 않으므로 표 구조는 그대로다
    (예전에는 공백으로 이어 붙여 줄바꿈이 사라졌다)."""
    lines = str(text).split("\n")
    n = len(ps)
    for i, p in enumerate(ps):
        set_para(p, "\n".join(lines[i:]) if i == n - 1 else (lines[i] if i < len(lines) else ""))


# 혼동 문자 접기(fold)는 hwpx_common 에 있다(fill_hwpx·map_preflight 와 같은 표).


def suggest(old, index):
    """찾지 못한 키와 혼동 문자·공백만 다른 실제 문단을 찾아 준다."""
    fk = fold(old)
    if not fk:
        return None
    for addr, obj in index:
        for p in (obj if isinstance(obj, list) else [obj]):
            txt = own_text(p)
            if fk in fold(txt):
                return addr, txt
    return None


def add_rows(tbl, holder, spec):
    """tbl의 행 하나(after)를 본떠 그 아래에 행을 더한다. 문제가 있으면 이유(str)를 돌려준다.
    kordoc(MIT) src/roundtrip/table-rows.ts의 보수적 규칙을 따른다."""
    import copy
    try:
        after = int(spec["after"])
        values = spec["values"]
        assert isinstance(values, list) and all(isinstance(v, list) for v in values)
    except (KeyError, TypeError, ValueError, AssertionError):
        return 'rows 항목은 {"after": 행 번호, "values": [[칸, 칸], ...]} 꼴이어야 합니다'
    if not values:
        return None
    rows = tbl.findall(Q("tr"))
    cells = [(tr, tc) for tr in rows for tc in tr.findall(Q("tc"))]
    template = None
    for tr, tc in cells:
        a, span = tc.find(Q("cellAddr")), tc.find(Q("cellSpan"))
        row, height = int(a.get("rowAddr")), int(span.get("rowSpan", "1")) if span is not None else 1
        if row == after:
            template = tr
        if height > 1 and row <= after < row + height:
            return f"R{after} 행에 세로로 합친 칸이 걸쳐 있어 행을 더할 수 없습니다"
    if template is None:
        return f"R{after} 행이 없습니다"
    tcs = template.findall(Q("tc"))
    for tc in tcs:
        if any(local_name(e.tag) in ("tbl", "pic", "container", "ctrl", "rect", "ellipse", "line",
                                     "equation", "fieldBegin") for e in tc.iter()):
            return f"R{after} 행 칸에 표·그림·누름틀 같은 개체가 있어 행을 더할 수 없습니다"
    width = len(tcs)
    if any(len(v) > width for v in values):
        return f"R{after} 행은 칸이 {width}개인데 그보다 많은 값이 있습니다"
    n = len(values)
    for _tr, tc in cells:
        a = tc.find(Q("cellAddr"))
        if int(a.get("rowAddr")) > after:
            a.set("rowAddr", str(int(a.get("rowAddr")) + n))
    row_h = max((int(tc.find(Q("cellSz")).get("height", "0")) for tc in tcs if tc.find(Q("cellSz")) is not None),
                default=0)
    pos = list(tbl).index(template)
    for k, vals in enumerate(values):
        tr = copy.deepcopy(template)
        for c, tc in enumerate(tr.findall(Q("tc"))):
            tc.find(Q("cellAddr")).set("rowAddr", str(after + 1 + k))
            sub = tc.find(Q("subList"))
            ps = sub.findall(Q("p")) if sub is not None else []
            if ps:
                fill_cell(ps, str(vals[c]) if c < len(vals) else "")
        tbl.insert(pos + 1 + k, tr)
    tbl.set("rowCnt", str(int(tbl.get("rowCnt", len(rows))) + n))
    sz = tbl.find(Q("sz"))
    if sz is not None and sz.get("height", "").isdigit():
        sz.set("height", str(int(sz.get("height")) + n * row_h))
    if holder is not None:
        for ls in holder.findall(Q("linesegarray")):    # 표 높이가 바뀌어 바깥 문단 캐시도 버린다
            holder.remove(ls)
    return None


def local_name(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def drop_lineseg(p):
    """바꾼 문단 p 자신의 줄 배치 캐시만 지운다. 표·글상자를 품은 문단(안에 문단이 있는)은
    캐시가 개체 높이도 담고 있으므로 그대로 둔다(fill_hwpx.py와 같은 규칙)."""
    if any(q is not p for q in p.iter(Q("p"))):
        return 0
    segs = p.findall(Q("linesegarray"))
    for ls in segs:
        p.remove(ls)
    return len(segs)


def own_text(paragraph):
    return "".join(
        (t.text or "") + "".join(
            (" " if child.tag in {Q("tab"), Q("lineBreak"), Q("nbSpace"), Q("fwSpace")} else "")
            + (child.tail or "") for child in t
        ) for t in own_paras(paragraph)
    )


# ---- 체크박스 제자리 표시 -------------------------------------------------------------
# 이음오피스(ieumoffice)의 check_boxes 착상과 kordoc(MIT) src/form/match.ts의 [ ] 고르기 칸 규칙을 따랐다.
# □ 옆에 ☑를 덧붙이지 않고 제자리에서 바꿔 칸 너비·줄바꿈이 그대로다.
EMPTY_BOXES = "□☐"
CHECKED_BOX = "☑"
ALL_BOXES = EMPTY_BOXES + CHECKED_BOX + "■☒"
BOX_RE = re.compile(r"[□☐☑■☒]|\[[^\S\n]*(?:[√✓✔vVxXoO][^\S\n]*)?\]")
BOX_END_RE = re.compile(r"(?:[□☐☑■☒]|\[[^\S\n]*(?:[√✓✔vVxXoO][^\S\n]*)?\])$")
CHOICE_SEP_RE = re.compile(r"[\s./ㆍ・･\-]+")


def _box_hits(ps, styles=None):
    """칸·문단 ps 안의 상자 위치: [(문단 글 조각 목록, 시작 위치, 끝 위치, 문단 글, 상자 글자)].
    문단 글에서 첨자 run 의 글자는 \x00 으로 바꿔 둔다("□<sup>주</sup>신규"의 주석은 낱말이 아니다)."""
    hits = []
    skip = scripted_ts(ps, styles)
    for p in ps:
        ts = own_paras(p)
        slots = slots_of(ts)
        owners = [t for t in ts for _ in range(1 + len(t))]          # 조각마다 그 조각이 든 hp:t
        vals = [getattr(e, a) or "" for e, a in slots]
        full = "".join("\x00" * len(v) if t in skip else v for t, v in zip(owners, vals))
        for m in BOX_RE.finditer(full):
            hits.append((slots, m.start(), m.end(), full, m.group(0)))
    return hits


def _replace_span(slots, start, end, new):
    """slots 를 이어 붙인 글에서 [start:end] 구간을 new 로 제자리 치환한다."""
    pos = 0
    first = True
    for elem, attr in slots:
        v = getattr(elem, attr) or ""
        a, b = pos, pos + len(v)
        pos = b
        if b <= start or a >= end:
            continue
        ls, le = max(start, a) - a, min(end, b) - a
        if first:
            setattr(elem, attr, v[:ls] + new + v[le:])
            first = False
        else:
            setattr(elem, attr, v[:ls] + v[le:])


def check_boxes(ps, want, styles=None):
    """ps 안의 상자 하나를 ☑([ ]는 [√])로 바꾼다. want가 True면 상자가 하나뿐이어야 하고, 글이면 그 글 바로 앞(또는
    바로 뒤)의 상자를 고른다. 상자와 낱말 사이의 첨자 주석("□<sup>주</sup>신규")은 건너뛴다.
    문제가 있으면 이유(str), 바꿨으면 None."""
    hits = _box_hits(ps, styles)
    if not hits:
        return "상자(□) 글자가 없습니다(문단 글머리표로 그린 상자는 바꿀 수 없습니다)"
    if want is True:
        if len(hits) != 1:
            return f"상자가 {len(hits)}개라 어느 것인지 모릅니다. 상자 옆 글(예: \"동의함\")로 고르세요"
        chosen = hits
    else:
        key = fold(str(want)).replace(" ", "")
        if not key:
            return "고를 상자 옆 글이 비어 있습니다"
        def after(h):
            rest = h[3][h[2]:]
            m = BOX_RE.search(rest)
            seg = (rest[:m.start()] if m else rest).replace("\x00", "")
            seg = re.sub(r"^" + CHOICE_SEP_RE.pattern, "", seg)
            return fold(seg).replace(" ", "").startswith(key)
        def before(h):
            head = h[3][:h[1]]
            ms = list(BOX_RE.finditer(head))
            seg = (head[ms[-1].end():] if ms else head).replace("\x00", "")
            seg = re.sub(CHOICE_SEP_RE.pattern + r"$", "", seg)
            return fold(seg).replace(" ", "").endswith(key)
        def layout(h):        # 상자로 시작하면 "□ 예"·"[ ] 예" 꼴, 상자로 끝나면 "예 □"·"예 [ ]" 꼴
            text = h[3].strip()
            return "after" if BOX_RE.match(text) else "before" if BOX_END_RE.search(text) else "either"
        chosen = [h for h in hits if layout(h) != "before" and after(h)]
        if not chosen:
            chosen = [h for h in hits if layout(h) != "after" and before(h)]
        if not chosen:
            return f"'{want}' 옆의 상자를 찾지 못했습니다"
        if len(chosen) > 1:
            return f"'{want}' 옆의 상자가 {len(chosen)}개입니다. 더 긴 글로 고르세요"
    slots, start, end, _full, token = chosen[0]
    if token in EMPTY_BOXES:
        _replace_span(slots, start, end, CHECKED_BOX)
    elif token.startswith("[") and not token[1:-1].strip():
        _replace_span(slots, start, end, "[√]")
    return None


# ---- 덮어쓰기 가드·안내문 서식 ------------------------------------------------------------
HH = "http://www.hancom.co.kr/hwpml/2011/head"
GUIDE_PREFIX = re.compile(r"^\s*[(（]?\s*(?:예\s*[):：)]|예시|작성\s*예|기재\s*예)")
BLANK_CHARS = re.compile(r"[\s○●◯◎□☐■_.\-‐–—~∼～·ㆍ:：/()（）\[\]〔〕<>「」『』,년월일시분]")


DATE_TAIL = re.compile(r"(?<=[년월일)）\s])(?:부터|까지|일간|동안|간)\s*$")
SLOT_RE = re.compile(r"\s{2,}|_{2,}|[(（]\s*[)）]")


def blank_like(text):
    """빈칸과 다름없는 칸 글자인가: ○○·밑줄·'   년   월   일'·'년 월 일부터'·'( )일간'·단위·(인)만 있는 칸,
    '예)' 같은 안내문."""
    if not text.strip() or GUIDE_PREFIX.match(text):
        return True
    t = SEAL_TAIL.sub("", GENDER_TAIL.sub("", text.strip()))
    t = UNIT_TAIL.sub("", t)
    t = DATE_TAIL.sub("", t)
    t = re.sub(r"[Oo]{2,}", "", t)
    return not BLANK_CHARS.sub("", t)


def keeps_label(current, new):
    """자리(두 칸 넘는 빈칸·밑줄·빈 괄호)가 있는 칸에, 자리 밖 글자를 차례대로 그대로 둔 값을 쓰는가.
    "증 제      호" → "증 제 2026-01 호", "성명: ____" → "성명: 홍길동" 처럼 이름표 칸 안 자리를 채울 때."""
    if not SLOT_RE.search(current):
        return False
    pieces = [" ".join(x.split()) for x in SLOT_RE.split(current) if x.strip()]
    rest = " ".join(str(new).split())
    for piece in pieces:
        at = rest.find(piece)
        if at < 0:
            return False
        rest = rest[at + len(piece):]
    return bool(pieces)


class CharStyles:
    """header.xml 의 글자 모양. 안내문(색 있는 글·기울임)인지 보고, 검정·바로 선 짝을 만든다."""

    def __init__(self, root):
        self.root = root
        self.props = {cp.get("id"): cp for cp in root.iter(f"{{{HH}}}charPr")}
        self.plain = {}
        self.dirty = False

    def is_guide(self, ref):
        cp = self.props.get(ref)
        if cp is None:
            return False
        color = (cp.get("textColor") or "#000000").upper()
        return cp.find(f"{{{HH}}}italic") is not None or color not in ("#000000", "NONE", "")

    def is_script(self, ref):
        cp = self.props.get(ref)
        return cp is not None and (cp.find(f"{{{HH}}}supscript") is not None
                                   or cp.find(f"{{{HH}}}subscript") is not None)

    def unscripted_id(self, ref):
        """같은 글자 모양에서 위·아래첨자만 끈 짝(없으면 header 에 더한다)."""
        key = ("noscript", ref)
        if key in self.plain:
            return self.plain[key]
        import copy
        clone = copy.deepcopy(self.props[ref])
        for tag in ("supscript", "subscript"):
            for el in clone.findall(f"{{{HH}}}{tag}"):
                clone.remove(el)
        new = str(max(int(i) for i in self.props if str(i).isdigit()) + 1)
        clone.set("id", new)
        holder = self.root.find(f".//{{{HH}}}charProperties")
        holder.append(clone)
        holder.set("itemCnt", str(len(holder.findall(f"{{{HH}}}charPr"))))
        self.props[new] = clone
        self.plain[key] = new
        self.dirty = True
        return new

    def plain_id(self, ref):
        if ref in self.plain:
            return self.plain[ref]
        import copy
        clone = copy.deepcopy(self.props[ref])
        clone.set("textColor", "#000000")
        for it in clone.findall(f"{{{HH}}}italic"):
            clone.remove(it)
        new = str(max(int(i) for i in self.props if str(i).isdigit()) + 1)
        clone.set("id", new)
        holder = self.root.find(f".//{{{HH}}}charProperties")
        holder.append(clone)
        holder.set("itemCnt", str(len(holder.findall(f"{{{HH}}}charPr"))))
        self.props[new] = clone
        self.plain[ref] = new
        self.dirty = True
        return new


def text_runs(ps):
    """글이 든 run(표 안 문단은 빼고)."""
    out = []
    for p in ps:
        for run in p.findall(Q("run")):
            if "".join(t.text or "" for t in run.findall(Q("t"))).strip() or any(
                    (c.tail or "").strip() for t in run.findall(Q("t")) for c in t):
                out.append(run)
    return out


def guide_styled(ps, styles):
    runs = text_runs(ps)
    return bool(runs) and styles is not None and all(styles.is_guide(r.get("charPrIDRef")) for r in runs)


def unscript_values(ps, styles):
    """채운 값이 첨자 run(각주 표시 "1)" 자리 등)에 들어갔으면 첨자만 끈 글자 모양으로 바꾼다. 바꾼 run 수."""
    n = 0
    for p in ps:
        for run in p.findall(Q("run")):
            if styles.is_script(run.get("charPrIDRef")) and "".join(
                    (t.text or "") + "".join(c.tail or "" for c in t) for t in run.findall(Q("t"))).strip():
                run.set("charPrIDRef", styles.unscripted_id(run.get("charPrIDRef")))
                n += 1
    return n


def normalize_guide(ps, styles):
    """채운 문단의 안내문 글자 모양을 같은 글꼴·크기·굵기의 검정·바로 선 글자로 바꾼다. 바꾼 run 수."""
    n = 0
    for p in ps:
        for run in p.findall(Q("run")):
            ref = run.get("charPrIDRef")
            if styles.is_guide(ref):
                run.set("charPrIDRef", styles.plain_id(ref))
                n += 1
    return n


# 라벨 판별 패턴: kordoc(MIT) src/form/match.ts 에서 옮겼다.
SEAL_TAIL = re.compile(r"[(（]\s*(?:인|서\s*명|날\s*인|서명\s*또는\s*인|인\s*또는\s*서명|서명\s*또는\s*날인)\s*[)）]\s*$")
GENDER_TAIL = re.compile(r"[(（]\s*남\s*[ㆍ·・･,/]\s*여\s*[)）]\s*$")
UNIT_TAIL = re.compile(r"(?:^|[\s_])(mm|cm|km|m|㎜|㎝|㎞|㎡|㎥|m²|m³|㎏|kg|g|t|톤|원|천원|만원|백만원|억원|%|％|명|개|대|건|"
                       r"회|매|부|평|ha|cc|㏄|ℓ|kW|kWh|㎾|개월|년|일|시간|세|층)\s*$")


def label_key(text):
    """라벨 비교 키: 띄어 쓴 라벨(성   명)·쌍점·괄호·가운뎃점·첨자 태그와 끝의 (인)·(남·여) 표시를 걷는다."""
    t = unicodedata.normalize("NFC", text).strip()
    t = SEAL_TAIL.sub("", GENDER_TAIL.sub("", t))
    return re.sub(r"</?su[bp]>|[:：\s()（）·ㆍ]", "", t)


def label_base(text):
    """끝의 괄호 설명을 뗀 라벨 비교 키(「성명(법인명 또는 사업자명)」 → 「성명」). 괄호 설명이 없거나 떼면 비면 빈 글자."""
    t = re.sub(r"</?su[bp]>", "", unicodedata.normalize("NFC", text)).strip()
    t = re.sub(r"[:：]\s*$", "", t)
    m = re.match(r"^(.+?)\s*[(（][^()（）]*[)）]$", t)
    if not m:
        return ""
    base = label_key(m.group(1))
    return base if base and base != label_key(t) else ""


def cell_notes(text):
    """채울 칸에 이미 있는 글자 가운데 지우면 안 되는 것. fill 은 칸 글자를 통째로 바꾸므로 값에 함께 적는다."""
    notes = []
    if SEAL_TAIL.search(text):
        notes.append("서명·날인 표시가 있음: 칸을 통째로 바꾸므로 값에 함께 적음(예: 홍길동 (인))")
    if GENDER_TAIL.search(text):
        notes.append("(남·여) 고르기 칸: 글자를 지우지 말고 고른 쪽에 표시하는 칸일 수 있음")
    unit = UNIT_TAIL.search(text)
    if unit and text.strip() != unit.group(1):
        notes.append(f"단위 글자({unit.group(1)})가 있음: 칸을 통째로 바꾸므로 값에 단위까지 적음")
    elif unit:
        notes.append(f"칸 글자가 단위({unit.group(1)})뿐: 칸을 통째로 바꾸므로 값에 단위까지 적음(예: 1,000{unit.group(1)})")
    return notes


IN_LABEL_SLOT = re.compile(r"제\s{2,}호|[(（]\s{2,}[)）]")


def preview_labels(requests, index, geometry, styles=None):
    """Return only candidates. Never use these matches during `fill`."""
    def key(text):
        return " ".join(unicodedata.normalize("NFC", text).split())

    if not isinstance(requests, list) or not requests:
        raise ValueError("라벨 요청을 하나 이상 배열로 지정하세요.")
    texts = {addr: " / ".join(map(own_text, obj)) if isinstance(obj, list) else own_text(obj)
             for addr, obj in index}
    # 첨자 주석을 뺀 글: 이름표 "신청인<sup>1)</sup>:"·"면적(m<sup>2</sup>)" 도 "신청인"·"면적(m)" 으로 찾는다
    plain = {addr: plain_text(obj if isinstance(obj, list) else [obj], styles) for addr, obj in index}
    fillable = {addr for addr, obj in index if isinstance(obj, list) and obj}
    results = []
    for item in requests:
        if (not isinstance(item, dict) or not isinstance(item.get("label"), str)
                or not key(item["label"]) or item.get("direction") not in ("right", "below")):
            raise ValueError("각 요청에는 label과 direction(right 또는 below)이 필요합니다.")
        label, direction = item["label"], item["direction"]
        matches = [addr for addr in geometry if key(texts[addr]) == key(label)]
        how = "exact"
        lk = label_key(label)
        if not matches and lk:
            # 띄어 쓴 라벨('성   명')·'주 소 :'·'성별(남·여)' 같은 꼴은 정규화한 키로 한 번 더 찾는다
            matches = [addr for addr in geometry if label_key(texts[addr]) == lk
                       or plain[addr] != texts[addr] and label_key(plain[addr]) == lk]
            how = "normalized"
        if not matches and lk:
            # 끝 괄호 설명을 뗀 이름으로 한 번 더 찾는다('성명(법인명 또는 사업자명)' ← '성명')
            matches = [addr for addr in geometry if label_base(texts[addr]) == lk
                       or plain[addr] != texts[addr] and label_base(plain[addr]) == lk]
            how = "normalized"
        candidates = []
        for match in matches:
            table, row, col, height, width = geometry[match]
            for addr, (t, r, c, h, w) in geometry.items():
                if t != table or addr not in fillable or addr == match:
                    continue
                right = c == col + width and r < row + height and row < r + h
                below = r == row + height and c < col + width and col < c + w
                if (right if direction == "right" else below):
                    cand = {"label_address": match, "address": addr, "current_text": texts[addr]}
                    notes = cell_notes(texts[addr])
                    if notes:
                        cand["notes"] = notes
                    candidates.append(cand)
        notes = []
        if len(matches) == 1 and IN_LABEL_SLOT.search(texts[matches[0]]):
            # 이름표 칸 안의 번호 자리(「증 제      호」): 옆 칸(사진 자리 위 빈 칸 등)이 아니라 이 칸에 쓴다
            candidates = [{"label_address": matches[0], "address": matches[0], "current_text": texts[matches[0]],
                           "notes": ["이름표 칸 안에 번호 자리가 있음: 이름표 글자를 그대로 두고 자리만 채운 글을 이 칸에 "
                                     "쓴다(예: \"증 제 2026-01 호\")"]}]
        elif len(matches) == 1 and len(candidates) > 1:
            _t, row, _c, height, _w = geometry[matches[0]]
            rows = [geometry[c["address"]][1] for c in candidates]
            if height > 1 and direction == "right" and len(set(rows)) == len(rows):
                # 여러 행에 걸친 이름표(「유효기간」 옆 「년 월 일부터」/「년 월 일까지」): 칸이 행마다 하나씩 있다
                candidates.sort(key=lambda c: geometry[c["address"]][1])
                notes.append(f"이름표가 {height}행에 걸쳐 칸이 {len(candidates)}개: 값이 하나면 첫 칸에, "
                             "여럿(시작일·종료일 등)이면 차례로 각 칸에 넣는다")
        status = ("not_found" if not matches else "ambiguous" if len(matches) > 1 or (len(candidates) > 1 and not notes)
                  else "no_target" if not candidates else "review")
        result = {"label": label, "direction": direction, "status": status,
                  "label_addresses": matches, "candidates": candidates}
        if notes:
            result["slots"] = "rows"
            result["notes"] = notes
        if matches and how == "normalized":
            result["label_match"] = "normalized"
            result["label_text"] = texts[matches[0]]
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
    argv = sys.argv[1:]
    is_fill = argv[:1] == ["fill"]
    allow_unmatched = is_fill and "--allow-unmatched" in argv
    masked = is_fill and "--mask-values" in argv
    if is_fill:
        argv = [a for a in argv if a not in ("--allow-unmatched", "--mask-values")]
    shown = mask_value if masked else (lambda v: v)
    if not argv or len(argv) + 1 != {"inspect": 3, "preview": 4, "fill": 5}.get(argv[0]):
        sys.exit(__doc__)
    sys.argv[1:] = argv
    cmd, src = sys.argv[1], sys.argv[2]
    z, names = load(src)
    secs = section_names(names)
    trees = {}
    index = []
    tables = {}
    geometry = {} if cmd == "preview" else None
    for si, name in enumerate(secs):
        root, nsmap = parse(z.read(name))
        trees[name] = (root, nsmap)
        walk(root, f"S{si}", index, geometry, tables)

    if cmd == "inspect":
        # 표 안의 표: 어느 칸 안에 있는지(가장 안쪽 칸). 칸은 바깥 표부터 차례로 나오므로 나중 것이 안쪽이다.
        addr_of = {id(t): a for a, t in tables.items()}
        parent, holds = {}, {}
        for addr, obj in index:
            if isinstance(obj, list):
                for p in obj:
                    for t in p.iter(Q("tbl")):
                        if id(t) in addr_of:
                            parent[addr_of[id(t)]] = addr
        for t_addr, cell in parent.items():
            holds.setdefault(cell, []).append(t_addr)
        seen_tbl = set()
        for addr, obj in index:
            t_addr = addr.rsplit(".R", 1)[0] if isinstance(obj, list) else None
            if t_addr in parent and t_addr not in seen_tbl:
                seen_tbl.add(t_addr)
                print(f"{t_addr:<18} (표: {parent[t_addr]} 칸 안의 표)")
            if isinstance(obj, list):
                txt = " / ".join(para_text(p) for p in obj)
                if holds.get(addr):
                    txt += "".join(f" [표 {a}]" for a in holds[addr])
                print(f"{addr:<18} [칸] {txt}")
            else:
                txt = own_text(obj)
                if txt.strip() or obj.find(f".//{Q('tbl')}") is None:
                    print(f"{addr:<18} {txt}")
                else:
                    print(f"{addr:<18} (표)")
        return

    header_name = next((n for n in names if n.lower() == "contents/header.xml"), None)
    styles = header_nsmap = None
    if header_name:
        header_root, header_nsmap = parse(z.read(header_name))
        styles = CharStyles(header_root)

    if cmd == "preview":
        try:
            with open(sys.argv[3], encoding="utf-8-sig") as stream:
                results = preview_labels(json.load(stream), index, geometry, styles)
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
    if set(mp) - {"cells", "replace", "rows", "checkboxes", "overwrite", "keep_guide_style"}:
        sys.exit("fill에는 검토한 cells 주소, replace, rows, checkboxes, overwrite, keep_guide_style만 "
                 "사용할 수 있습니다.")
    overwrite = mp.get("overwrite", False)
    if not (isinstance(overwrite, bool) or isinstance(overwrite, list)
            and all(isinstance(a, str) for a in overwrite)):
        sys.exit('overwrite는 true/false 또는 주소 목록(["S0.T1.R2.C1", ...])이어야 합니다.')
    keep_style = bool(mp.get("keep_guide_style"))
    missed = []
    normalized = []
    unscripted = []
    for old, new in mp.get("replace", {}).items():
        cnt = 0
        for _addr, obj in index:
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
                missed.append(f"replace: '{shown(old)}' 를 찾지 못함 — {hint[0]} 의 실제 글자는 '{shown(hint[1])}' "
                              "(·/‧, 따옴표, 물결, 공백 같은 눈에 안 띄는 차이). 이 글자를 키로 다시 쓰세요")
            else:
                missed.append(f"replace: '{shown(old)}' 를 찾지 못함")
    lookup = dict(index)
    for addr, text in mp.get("cells", {}).items():
        obj = lookup.get(addr)
        if obj is None:
            missed.append(f"cells: 주소 {addr} 없음")
            continue
        ps = obj if isinstance(obj, list) else [obj]
        guide = guide_styled(ps, styles)
        if isinstance(obj, list):
            current = " / ".join(own_text(p) for p in obj)
            allowed = overwrite is True or (isinstance(overwrite, list) and addr in overwrite)
            if not (allowed or guide or blank_like(current) or current.strip() == str(text).strip()
                    or keeps_label(current, text)):
                missed.append(f"cells: {addr} 에 이미 글자가 있음('{shown(current.strip())}'). 라벨·예시 값을 "
                              f'덮어쓰지 않게 막았습니다. 바꾸려면 "overwrite": ["{addr}"] 또는 true')
                continue
            fill_cell(obj, text)
        else:
            set_para(obj, str(text))
        if styles is not None and unscript_values(ps, styles):
            unscripted.append(addr)
        if guide and not keep_style and normalize_guide(ps, styles):
            normalized.append(addr)

    for addr, want in (mp.get("checkboxes") or {}).items():
        obj = lookup.get(addr)
        if obj is None:
            missed.append(f"checkboxes: 주소 {addr} 없음")
            continue
        for item in (want if isinstance(want, list) else [want]):
            if not (item is True or isinstance(item, str)):
                missed.append(f"checkboxes: {addr} 의 값은 true, 상자 옆 글, 또는 그 목록이어야 합니다")
                break
            err = check_boxes(obj if isinstance(obj, list) else [obj], item, styles)
            if err:
                missed.append(f"checkboxes: {addr} — {err}")
            else:
                for p in (obj if isinstance(obj, list) else [obj]):
                    drop_lineseg(p)

    for addr, spec in (mp.get("rows") or {}).items():
        tbl = tables.get(addr)
        if tbl is None:
            missed.append(f"rows: 표 {addr} 없음")
            continue
        root = next(r for r, _ in trees.values() if any(e is tbl for e in r.iter(Q("tbl"))))
        parents = {c: par for par in root.iter() for c in par}
        holder = parents.get(tbl)
        while holder is not None and holder.tag != Q("p"):
            holder = parents.get(holder)
        err = add_rows(tbl, holder, spec)
        if err:
            missed.append(f"rows: {addr} — {err}")

    if missed and not allow_unmatched:
        for m in missed:
            print("[채우기 실패]", m, file=sys.stderr)
        print("아무것도 저장하지 않았습니다. 주소·키를 고친 뒤 다시 실행하세요"
              " (그래도 저장하려면 --allow-unmatched).", file=sys.stderr)
        return 2

    files = []
    for name in names:
        if name in trees:
            root, nsmap = trees[name]
            files.append((name, serialize(root, nsmap)))
        elif name == header_name and styles is not None and styles.dirty:
            files.append((name, serialize(styles.root, header_nsmap)))
        else:
            files.append((name, z.read(name)))
    z.close()                    # 원본을 다 읽었다. Windows에서 원본 잠금을 바로 푼다
    sections = [data.encode("utf-8") if isinstance(data, str) else data
                for name, data in files if name in trees]
    for i, (name, data) in enumerate(files):
        if name == "Preview/PrvText.txt":
            files[i] = (name, preview_text(sections))
        elif name.startswith("Preview/PrvImage"):
            files[i] = (name, blank_preview_image(data) or data)
    write_package(out, files)
    integrity.guard(src, out, changed=set(trees) | ({header_name} if styles is not None and styles.dirty else set()))
    print(f"저장했습니다: {out}")
    if normalized:
        print(f"안내문 서식(색·기울임)을 검정·바로 선 글자로 바꾼 곳: {', '.join(normalized)}")
    if unscripted:
        print(f"첨자 자리에 쓴 값을 보통 글자로 바꾼 곳: {', '.join(unscripted)}")
    for m in missed:
        print("주의:", m)


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
