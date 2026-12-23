#!/usr/bin/env python3
"""layout_lint.py - 사람과 AI 모두 읽기 어렵게 만드는 표·문단 구조를 찾는다 (표준 라이브러리만 사용).

모두 참고용 힌트다. 서식(별표·법정 서식)이 일부러 그렇게 만든 경우가 많으니 사람이 판단한다.
결과의 address 는 fill_cells_hwpx.py inspect·para_hwpx.py 와 같은 주소(S0.T2, S0.P12, S0.T1.R2.C0)다.

기본 규칙(늘 본다, hwpx_check.py 의 layout 점검):
  deep_merge         세로로 3행 이상 합친 칸이 있거나, 병합 점유율 sum(행폭×열폭−1)/(행×열)이 1/3 이상인 표
  blank_run          빈 문단이 5개 이상 이어진 곳(쪽 나누기나 문단 간격 대신 빈 줄로 띄운 자리)
  hangul_only_font   한컴 한글에만 딸린 글꼴(한양·휴먼·신명·HCI·#·- 로 시작하는 글꼴 등)을 쓴 글자.
                     한글이 없는 PC·뷰어·변환기에서 다른 글꼴로 바뀌어 줄과 쪽이 달라진다
  repeat_header      쪽을 넘길 만큼 긴 표에 '제목 줄 반복'이 꺼져 있음(다음 쪽에서 열 이름이 안 보인다)
  inline_table_too_tall  글자처럼 취급(treatAsChar="1")한 표의 높이(hp:sz)가 본문 높이를 넘음. 쪽에서 나뉘지
                     않아 아래 행이 잘린다. table_flow_hwpx.py --tables 주소 로 흐름 표로 바꾼다
  double_mark        자동 번호·글머리표가 붙는 문단인데 글도 □·1.·가. 같은 기호로 시작함. 한글에서 "5. □ 추진 배경"
                     처럼 겹쳐 보인다(글만 뽑아 보면 드러나지 않는다)

--ai-friendly: 행정안전부 「인공지능(AI) 친화적 문서 작성 가이드라인」 핵심 원칙(2026. 8. 24. 보도자료,
  혁신행정담당관)에 맞춰 보고서를 본다. 원칙 ① 표·그림 데이터의 구조 명확화(상단 제목·번호, 셀은 단순하게
  병합) ② 보고서 맥락의 명확화(서술식 문장, 항목 표시 Ⅰ. 1. 가. 1) 가), 불필요한 시각적 꾸미기 지양).
  보도자료·서식 문서가 아니라 보고서·계획서에 쓴다.
  nested_table       표 안의 표("적용 전" 예시: 표 안의 표 등 복잡한 구조)
  table_caption      3행 이상 표 위에 제목이 없음. 제목은 표 바로 앞 문단의 "< ○○ 추진일정 >"·"[표 1] …"·
                     "표 1. …" 꼴("적용 전" 예시: 표 제목 부재). 보도자료 머리말 표(보도시점·담당 부서)는 뺀다
  heading_table      제목·목차를 표로 꾸밈: 1행 표에 번호 칸(1, Ⅰ)과 짧은 제목 칸만 있음, 또는 "서면보고 | 날짜 |
                     부서" 머리정보를 표 칸에 나눔("적용 전" 예시: 디자인 표를 활용한 제목·목차 꾸미기)
  period_abbrev      '25하), '26상) 같은 기간 줄임말("적용 후": '25년 하반기)
--strict(--ai-friendly 와 함께): 원문 예시에 있으나 서식·보도자료에서는 오탐이 많은 규칙
  title_box          글이 든 1칸 표(제목 상자). 법정 간이기안문·보도자료 제목 상자도 이 꼴이다
  letter_spacing     "내  용"·"심  사"처럼 낱자 사이를 띄운 짧은 글(서식 라벨 "성   명"도 걸린다)
  noun_ending        ○·- 항목이 명사로 끝남("… 개선 요구 지속"). 원문의 "서술식"은 "~합니다"가 아니라 주어와
                     서술어를 갖춘 문장이다("적용 후": "… 제기되고 있음", "… 마련할 예정임")
  한컴 전용 글꼴·빈 줄 연속은 이 원칙에 없는 일반 호환성 힌트다.

사용:
  python3 layout_lint.py FILE.hwpx [--ai-friendly [--strict]] [--json]
찾은 것이 없으면 마지막 줄이 OK. 종료 코드는 늘 0(힌트일 뿐이다). 열 수 없는 파일은 2.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET

import zip_gate
from fill_cells_hwpx import own_text, walk
from hwpx_common import section_names, starts_with_date, utf8_stdio

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
MM = 7200 / 25.4
BLANK_RUN = 5
DEEP_ROWSPAN = 3
MERGE_SHARE = 1 / 3
CAPTION_MIN_ROWS = 3
RULESET = "mois-ai-friendly-2026-08"
SOURCE = "행정안전부 보도자료(2026. 8. 24., 혁신행정담당관) 「인공지능(AI) 친화적 보고서 전면 도입」의 핵심 원칙"
# 한컴 한글과 함께 설치되는 글꼴. HY·맑은 고딕·바탕·굴림·돋움은 Windows·MS Office에도 있어 뺀다.
HANGUL_ONLY = re.compile(r"^(?:#|-|한양|휴먼|신명|HCI |양재|한컴|태 |문화)")
OBJECTS = {"tbl", "pic", "rect", "ellipse", "line", "polygon", "curve", "arc", "container", "equation",
           "ole", "textart", "connectLine", "colPr", "secPr", "pageNum", "fieldBegin"}
CAPTION = re.compile(r"^\s*(?:[<〈《＜]\s*.+[>〉》＞]|[\[［【]\s*(?:표|그림)?\s*[\dⅠ-Ⅻ][^\]］】]*[\]］】].*"
                     r"|(?:표|그림)\s*[\dⅠ-Ⅻ][\d.\-]*\s*[.:：)]?\s*\S.*)\s*$")
NUMERAL_CELL = re.compile(r"^\s*(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]|[IVX]{1,4}|0?\d{1,2}|[가-하])\s*[.)]?\s*$")
REPORT_KIND = re.compile(r"^\s*(?:서면|대면|구두|전화|메일)?\s*보\s*고\s*$|^\s*(?:참고|회의)\s*자료\s*$")
DATE = re.compile(r"\d{4}\s*\.\s*\d{1,2}\s*\.|\d{1,2}\s*\.\s*\d{1,2}\s*\.?\s*\(\s*[월화수목금토일]\s*\)")
PERIOD_ABBREV = re.compile(r"[‘’'`]\s?\d{2}\s?(?:상|하)(?!\s?반)")
LETTER_SPACED = re.compile(r"^\s*[가-힣](?:\s+[가-힣]){1,3}\s*$")
# 보도자료 머리말·담당자 표(보도시점·지면, 담당 부서·책임자). 자료가 아니라 문서 정보라 표 제목을 따지지 않는다.
# 이음오피스(pblsketch/ieumoffice) docs/plans/ai-friendly-docs.md 8.1: 행안부 보도자료 40개에서 "표 제목 없음"
# 131곳 중 119곳이 이런 머리말 표였다.
PRESS_LABEL = re.compile(r"^(?:보도(?:시점|일시|일자|시간)?|배포(?:일시|일자)?|엠바고)$")
OWN_MARK = re.compile(r"(?:\d{1,3}[.)]|[가-하][.)]|\((?:\d{1,3}|[가-하])\)|[①-⑳㉮-㉻]|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ][.)]?"
                      r"|[□■○●◦∘◎◇◆▷▶❍❏ㅇㅁo•·ㆍ※*–-])\s")
ITEM = re.compile(r"^\s*[○◦∘□❍ㅇ\-–·ㆍ]\s*(.+)$")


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


def add(out, rule, severity, address, message, **extra):
    out.append(dict(type=rule, rule=rule, severity=severity, address=address, message=message, **extra))


class Section:
    """한 구역: 주소(fill_cells_hwpx 와 같은 S0.T2·S0.P12)와 부모 관계."""

    def __init__(self, root, index):
        self.root = root
        self.prefix = f"S{index}"
        self.index, tables = [], {}
        walk(root, self.prefix, self.index, None, tables)
        self.table_addr = {id(t): a for a, t in tables.items()}
        self.tables = list(tables.items())
        self.parents = {c: p for p in root.iter() for c in p}
        self.body = root.findall(HP + "p")

    def nested(self, tbl):
        node = self.parents.get(tbl)
        while node is not None:
            if node.tag == HP + "tc":
                return True
            node = self.parents.get(node)
        return False

    def holder_index(self, tbl):
        """표를 담은 본문(맨 위) 문단의 차례."""
        node = self.parents.get(tbl)
        while node is not None and self.parents.get(node) is not self.root:
            node = self.parents.get(node)
        return self.body.index(node) if node in self.body else None


def cells_of(tbl):
    return [tc for tr in tbl.findall(HP + "tr") for tc in tr.findall(HP + "tc")]


def cell_text(tc):
    sub = tc.find(HP + "subList")
    return " ".join(own_text(p) for p in sub.findall(HP + "p")).strip() if sub is not None else ""


def check_tables(sec, out, ai):
    body = body_height(sec.root)
    for address, tbl in sec.tables:
        cells = cells_of(tbl)
        if not cells:
            continue
        rows = int(tbl.get("rowCnt") or len(tbl.findall(HP + "tr")))
        cols = int(tbl.get("colCnt") or max(len(tr.findall(HP + "tc")) for tr in tbl.findall(HP + "tr")))
        spans = []
        for tc in cells:
            span = tc.find(HP + "cellSpan")
            spans.append((int(span.get("rowSpan", "1")), int(span.get("colSpan", "1"))) if span is not None
                         else (1, 1))
        share = sum(r * c - 1 for r, c in spans) / max(rows * cols, 1)
        deepest = max(r for r, _ in spans)
        if deepest >= DEEP_ROWSPAN or share >= MERGE_SHARE:
            why = []
            if deepest >= DEEP_ROWSPAN:
                why.append(f"세로로 {deepest}행을 합친 칸")
            if share >= MERGE_SHARE:
                why.append(f"병합 점유율 {share:.0%}")
            add(out, "deep_merge", "check", address,
                f"표 {address}: {', '.join(why)}. 칸을 나누거나 표를 둘로 나누면 읽는 순서가 분명해진다"
                "(서식이 정한 모양이면 그대로 둔다)", merge_share=round(share, 3), max_row_span=deepest)
        size = tbl.find(HP + "sz")
        height = int(size.get("height", "0")) if size is not None and size.get("height", "").isdigit() else 0
        if body and height > body and rows >= 3 and tbl.get("repeatHeader") != "1":
            pos = tbl.find(HP + "pos")
            inline = pos is not None and pos.get("treatAsChar") == "1"
            add(out, "repeat_header", "suggestion", address,
                f"표 {address}: 높이 약 {height / MM:.0f}mm로 본문 높이({body / MM:.0f}mm)를 넘는데 제목 줄 "
                "반복이 꺼져 있다(표 속성 → 여러 쪽 지원 → 제목 줄 자동 반복)"
                + ("; 글자처럼 취급한 표라 쪽에서 나뉘지도 않는다" if inline else ""),
                height_mm=round(height / MM), body_mm=round(body / MM))
        pos = tbl.find(HP + "pos")
        if body and height > body and pos is not None and pos.get("treatAsChar") == "1" and not sec.nested(tbl):
            add(out, "inline_table_too_tall", "check", address,
                f"표 {address}: 글자처럼 취급한 표인데 높이 약 {height / MM:.0f}mm로 본문 높이({body / MM:.0f}mm)를 "
                f"넘는다. 쪽에서 나뉘지 않아 아래 약 {(height - body) / MM:.0f}mm가 잘린다. "
                f"table_flow_hwpx.py 문서.hwpx 결과.hwpx --tables {address} 로 흐름 표(쪽에서 나뉨, 제목 줄 반복)로 바꾼다",
                height_mm=round(height / MM), body_mm=round(body / MM),
                fix=f"table_flow_hwpx.py --tables {address}")
        if ai:
            check_ai_table(sec, address, tbl, rows, cols, cells, out, ai)


def press_metadata(texts):
    """보도자료 머리말 표: '보도시점'·'배포일시'·'엠바고' 칸이 있거나, '담당 부서'와 '책임자'·'담당자' 칸이 함께 있다."""
    labels = {re.sub(r"\s+", "", t) for t in texts}
    if any(PRESS_LABEL.match(t) for t in labels):
        return True
    return "담당부서" in labels and bool(labels & {"책임자", "담당자"})


def check_ai_table(sec, address, tbl, rows, cols, cells, out, ai):
    texts = [cell_text(tc) for tc in cells]
    filled = [t for t in texts if t]
    if sec.nested(tbl):
        add(out, "nested_table", "check", address,
            f"표 {address}가 다른 표의 칸 안에 있다. 바깥 표를 없애고 독립된 표로 나누면 AI와 화면낭독기가 "
            "읽는 순서가 분명해진다(가이드라인 원칙 ①)")
        return
    if rows == 1 and filled:
        numeral = any(NUMERAL_CELL.match(t) for t in filled)
        titles = [t for t in filled if not NUMERAL_CELL.match(t)]
        if numeral and titles and len(titles[0]) <= 20 and len(titles) == 1:
            number = next(t for t in filled if NUMERAL_CELL.match(t)).strip().rstrip(".)")
            add(out, "heading_table", "check", address,
                f"표 {address}: 번호와 제목('{titles[0]}')을 표로 꾸몄다. 본문 글로 '{number}. {titles[0]}'처럼 "
                "적는다(가이드라인 원칙 ②, 디자인 표를 활용한 제목·목차 꾸미기 지양)")
            return
        if any(REPORT_KIND.match(t) for t in filled) and any(DATE.search(t) for t in filled):
            add(out, "heading_table", "check", address,
                f"표 {address}: 보고 형식·날짜·부서를 표 칸에 나눴다. '서면보고 / 2026. 8. 24.(월) / "
                "혁신행정담당관 ○○○'처럼 한 줄 글로 적는다(가이드라인 원칙 ②)")
            return
        if ai == "strict" and len(filled) == 1 and cols == 1 and len(filled[0]) <= 60:
            add(out, "title_box", "suggestion", address,
                f"표 {address}: 글이 든 1칸 표('{filled[0][:20]}'). 제목 상자라면 본문 글로 적는다"
                "(법정 서식·보도자료 제목 상자는 그대로 둔다)")
            return
    if rows >= CAPTION_MIN_ROWS and cols >= 2 and not press_metadata(texts):
        i = sec.holder_index(tbl)
        candidates = []
        if i is not None:
            candidates.append(own_text(sec.body[i]))
            j = i - 1
            while j >= 0 and not own_text(sec.body[j]).strip() and sec.body[j].find(f".//{HP}tbl") is None:
                j -= 1
            if j >= 0:
                candidates.append(own_text(sec.body[j]))
        if not any(CAPTION.match(c) for c in candidates if c.strip()):
            add(out, "table_caption", "check", address,
                f"표 {address} 위에 제목이 없다. 바로 앞 줄에 '< ○○사업 세부 추진일정 >'처럼 제목을 적고 "
                "번호 등으로 순서를 보인다(가이드라인 원칙 ①)")
    if ai == "strict":
        for (cell_addr, ps) in sec.index:
            if not isinstance(ps, list) or not cell_addr.startswith(address + ".R"):
                continue
            text = " ".join(own_text(p) for p in ps).strip()
            if LETTER_SPACED.match(text):
                joined = re.sub(r"\s+", "", text)
                add(out, "letter_spacing", "suggestion", cell_addr,
                    f"칸 {cell_addr}: '{text}'처럼 낱자 사이를 띄웠다. '{joined}'로 붙여 쓴다")


def _hangul_final(ch):
    code = ord(ch) - 0xAC00
    return code % 28 if 0 <= code < 11172 else None


def noun_ending(text):
    """○·- 항목이 명사로 끝나는가: 끝 글자가 한글이고 받침이 ㅁ(…함·…임·…음)도 아니고 다·요·까도 아님."""
    m = ITEM.match(text)
    if not m:
        return False
    body = re.sub(r"\s*[⇨→].*$", "", m.group(1)).strip()
    body = re.sub(r"[\s.。,;:!?…\"'”’]+$", "", body)
    if len(body) < 8 or body.startswith(("(", "（")) and body.endswith((")", "）")):
        return False
    last = body[-1]
    final = _hangul_final(last)
    return final is not None and final != 16 and last not in "다요까"


def check_ai_text(sec, out, ai):
    for address, obj in sec.index:
        ps = obj if isinstance(obj, list) else [obj]
        for p in ps:
            text = own_text(p)
            if not text.strip():
                continue
            m = PERIOD_ABBREV.search(text)
            if m:
                add(out, "period_abbrev", "check", address,
                    f"{address}: '{m.group(0).strip()}' 같은 기간 줄임말. \"'25년 하반기\"처럼 풀어 쓴다"
                    "(가이드라인 원칙 ②)")
            if ai == "strict" and not isinstance(obj, list):
                if noun_ending(text):
                    add(out, "noun_ending", "suggestion", address,
                        f"{address}: 항목이 명사로 끝난다('…{text.strip()[-12:]}'). 주어와 서술어를 갖춘 문장"
                        "('… 제기되고 있음', '… 마련할 예정임')으로 쓴다(가이드라인 원칙 ②)")
                if LETTER_SPACED.match(text):
                    add(out, "letter_spacing", "suggestion", address,
                        f"{address}: '{text.strip()}'처럼 낱자 사이를 띄웠다")


def check_blank_runs(sec, out):
    containers = [(sec.root, sec.prefix)] + [(sub, None) for sub in sec.root.iter(HP + "subList")]
    for holder, prefix in containers:
        ps = holder.findall(HP + "p")
        run = start = 0
        for i, p in enumerate(ps + [None]):
            if p is not None and _blank(p):
                if not run:
                    start = i
                run += 1
                continue
            if run >= BLANK_RUN:
                place = "본문" if prefix else "표 칸·글상자"
                address = f"{prefix}.P{start}" if prefix else None
                add(out, "blank_run", "suggestion", address,
                    f"{place} {address or ''} 부터 빈 문단 {run}개가 이어진다. 쪽 나누기·문단 위·아래 간격으로 "
                    "바꾸면 다른 환경에서도 배치가 같다".replace("  ", " "), where=place, start=start, count=run)
            run = 0


def check_double_marks(header, sections, out):
    """문단 모양이 번호·글머리표를 붙이는데 글에도 기호를 친 문단. 이음오피스 0.14.4의 사례에서 착상, 코드는 새로 썼다."""
    heads = {pp.get("id"): h for pp in header.iter(HH + "paraPr")
             for h in pp.iter(HH + "heading") if h.get("type") in ("NUMBER", "OUTLINE", "BULLET")}
    shown = {(num.get("id"), int(ph.get("level", "1")))
             for num in header.iter(HH + "numbering") for ph in num.findall(HH + "paraHead") if (ph.text or "").strip()}
    hits = []
    for sec in sections:
        outline = None
        for address, obj in sec.index:
            for p in (obj if isinstance(obj, list) else [obj]):
                pr = p.find(f"{HP}run/{HP}secPr")
                outline = pr.get("outlineShapeIDRef") if pr is not None else outline
                h = heads.get(p.get("paraPrIDRef"))
                if h is None:
                    continue
                ref = outline if h.get("type") == "OUTLINE" else h.get("idRef")
                if h.get("type") != "BULLET" and (ref, int(h.get("level", "0")) + 1) not in shown:
                    continue                     # 번호 꼴이 비어 있어 아무것도 찍히지 않는다
                text = own_text(p).strip()
                if OWN_MARK.match(text) and not starts_with_date(text):
                    hits.append((address, text))
    if hits:
        where, text = hits[0]
        add(out, "double_mark", "check", where,
            f"자동 번호·글머리표가 붙는 문단 {len(hits)}개가 글에도 기호를 쳤다(처음 {where}: '{text[:20]}'). 한글에서 "
            "'5. □'처럼 겹쳐 보이니 문단 번호를 끄거나 친 기호를 지운다", count=len(hits),
            addresses=[a for a, _ in hits[:20]])


def check_fonts(header, sections, out):
    faces = {}
    for fontface in header.iter(HH + "fontface"):
        lang = fontface.get("lang", "").upper()
        for font in fontface.findall(HH + "font"):
            faces[(lang, font.get("id"))] = font.get("face", "")
    char = {cp.get("id"): cp for cp in header.iter(HH + "charPr")}
    used, first = {}, {}
    for sec in sections:
        for address, obj in sec.index:
            for p in (obj if isinstance(obj, list) else [obj]):
                for run in p.findall(HP + "run"):
                    if "".join(t.text or "" for t in run.iter(HP + "t")).strip():
                        ref = run.get("charPrIDRef")
                        used[ref] = used.get(ref, 0) + 1
                        first.setdefault(ref, address)
    hits = {}
    for ref, count in used.items():
        cp = char.get(ref)
        fr = cp.find(HH + "fontRef") if cp is not None else None
        if fr is None:
            continue
        for lang in ("HANGUL", "LATIN"):
            face = faces.get((lang, fr.get(lang.lower())), "")
            if face and HANGUL_ONLY.match(face):
                n, where = hits.get(face, (0, first[ref]))
                hits[face] = (n + count, where)
    for face, (count, where) in sorted(hits.items()):
        serif = any(k in face for k in ("명조", "바탕", "신명", "세명"))
        alt = "함초롬바탕·바탕" if serif else "맑은 고딕·함초롬돋움"
        add(out, "hangul_only_font", "suggestion", where,
            f"'{face}' 글꼴을 쓴 글 조각 {count}개(처음 {where}): 한컴 한글에만 딸린 글꼴이라 다른 프로그램·"
            f"뷰어에서는 다른 글꼴로 바뀐다. 밖으로 보낼 문서는 {alt} 같은 글꼴을 권한다", font=face, runs=count)


def lint(path, ai=None):
    """ai: None(기본 규칙), "on"(--ai-friendly), "strict"."""
    out = []
    with zip_gate.open_zip(path) as z:
        names = z.namelist()
        header = ET.fromstring(z.read("Contents/header.xml")) if "Contents/header.xml" in names else None
        sections = []
        for i, name in enumerate(section_names(names)):
            sec = Section(ET.fromstring(z.read(name)), i)
            sections.append(sec)
            check_tables(sec, out, ai)
            check_blank_runs(sec, out)
            if ai:
                check_ai_text(sec, out, ai)
        if header is not None:
            check_fonts(header, sections, out)
            check_double_marks(header, sections, out)
    return out


def main():
    argv = sys.argv[1:]
    if argv in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    flags = {a for a in argv if a.startswith("--")}
    files = [a for a in argv if not a.startswith("--")]
    if len(files) != 1 or flags - {"--json", "--ai-friendly", "--strict"} or (
            "--strict" in flags and "--ai-friendly" not in flags):
        sys.exit(__doc__)
    as_json = "--json" in flags
    ai = ("strict" if "--strict" in flags else "on") if "--ai-friendly" in flags else None
    try:
        found = lint(files[0], ai)
    except (zip_gate.UnsafeArchive, KeyError, ET.ParseError, OSError) as e:
        if as_json:
            print(json.dumps({"file": files[0], "ok": False, "error": str(e)}, ensure_ascii=False))
        else:
            print(f"열 수 없습니다: {e}")
        return 2
    if as_json:
        counts = {}
        for f in found:
            counts[f["severity"]] = counts.get(f["severity"], 0) + 1
        report = {"file": files[0], "findings": found, "counts": counts}
        if ai:
            report.update(ruleset=RULESET, source=SOURCE, strict=ai == "strict")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    for f in found:
        print(f"  [{f['type']}] {f['message']}")
    print("OK" if not found else f"힌트 {len(found)}개")
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
