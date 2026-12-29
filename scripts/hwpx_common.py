"""HWPX 공통 상수와 도우미 (표준 라이브러리만 사용)."""
import re
import sys
import zipfile

NS = {
    "ha": "http://www.hancom.co.kr/hwpml/2011/app",
    "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    "hp10": "http://www.hancom.co.kr/hwpml/2016/paragraph",
    "hs": "http://www.hancom.co.kr/hwpml/2011/section",
    "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    "hh": "http://www.hancom.co.kr/hwpml/2011/head",
    "hhs": "http://www.hancom.co.kr/hwpml/2011/history",
    "hm": "http://www.hancom.co.kr/hwpml/2011/master-page",
    "hpf": "http://www.hancom.co.kr/schema/2011/hpf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "opf": "http://www.idpf.org/2007/opf/",
    "ooxmlchart": "http://www.hancom.co.kr/hwpml/2016/ooxmlchart",
    "hwpunitchar": "http://www.hancom.co.kr/hwpml/2016/HwpUnitChar",
    "epub": "http://www.idpf.org/2007/ops",
    "config": "urn:oasis:names:tc:opendocument:xmlns:config:1.0",
}

NS_DECL = " ".join(f'xmlns:{k}="{v}"' for k, v in NS.items())
XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
MIMETYPE = "application/hwp+zip"

# 패키지 구성 파일(본문 밖). make_hwpx_blocks.py 가 쓰는 값이고, finalize_hwpx.py --repair-package 가
# 빠진 파일을 같은 값으로 채운다. appVersion 은 rhwp 가 조판 프로필을 고르는 값이라 바꾸면 쪽 수가 달라진다.
APP_VERSION = "12, 0, 0, 0"
PACKAGE_STUBS = {
    "version.xml":
        f'{XML_DECL}<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" '
        'tagetApplication="WORDPROCESSOR" major="5" minor="1" micro="1" buildNumber="0" os="1" '
        f'xmlVersion="1.4" application="Hancom Office Hangul" appVersion="{APP_VERSION}"/>',
    "settings.xml":
        f'{XML_DECL}<ha:HWPApplicationSetting xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
        'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0">'
        '<ha:CaretPosition listIDRef="0" paraIDRef="0" pos="0"/></ha:HWPApplicationSetting>',
    "META-INF/container.xml":
        f'{XML_DECL}<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf"><ocf:rootfiles>'
        '<ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
        '<ocf:rootfile full-path="Preview/PrvText.txt" media-type="text/plain"/>'
        '</ocf:rootfiles></ocf:container>',
    "META-INF/manifest.xml":
        f'{XML_DECL}<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>',
}


def utf8_stdio():
    """화면 출력(stdout·stderr)을 UTF-8로 바꾼다. Windows 기본 코드 페이지(cp949)에서
    '❍' 같은 글자 때문에 UnicodeEncodeError 로 멈추지 않게 한다. 리눅스·맥은 원래 UTF-8이다."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


# ---- 묶음 빈칸 -----------------------------------------------------------
# kordoc(MIT) src/hwpx/gongmun-typo.ts 의 묶음 빈칸 규칙. 날짜·시각 범위·금액 안의 빈칸을
# 한글 묶음 빈칸(<hp:nbSpace/>)으로 써서 줄 끝에서 "2026. 1. / 22." 처럼 갈라지지 않게 한다.
NBSP = " "
_BIND = [
    (re.compile(r"(\d{4}|['’]\d{2})\. (\d{1,2})\. (\d{1,2})\.(?!\d)"), "\\1." + NBSP + "\\2." + NBSP + "\\3."),
    (re.compile(r"(\d{4}|['’]\d{2})\. (\d{1,2})\.(?!\d)"), "\\1." + NBSP + "\\2."),
    (re.compile(r"(?<![\d. ])(\d{1,2})\. (\d{1,2})\.(?!\d)"), "\\1." + NBSP + "\\2."),
    (re.compile(r"(\d{1,2}:\d{2}) ([~∼～-]) (\d{1,2}:\d{2})"), "\\1" + NBSP + "\\2" + NBSP + "\\3"),
    (re.compile(r"(\d\. \d{1,2}\.) ([~∼～-]) ((?:\d{4}\. )?\d{1,2}\.(?!\d))"),
     "\\1" + NBSP + "\\2" + NBSP + "\\3"),
    (re.compile(r"(\d(?:조|억|만|천)?) 원"), "\\1" + NBSP + "원"),
]


def bind_spaces(text):
    """날짜(2026. 9. 23.)·월일·시각 범위(14:00 ~ 16:00)·금액(3억 원)의 빈칸을 묶음 빈칸으로."""
    for rx, repl in _BIND:
        text = rx.sub(repl, text)
    return text


def t_xml(text):
    """hp:t 안에 넣을 XML: 글자를 이스케이프하고 묶음 빈칸은 <hp:nbSpace/> 로."""
    return esc(bind_spaces(text)).replace(NBSP, "<hp:nbSpace/>")


# ---- 문서 정보(문서요지·키워드) ---------------------------------------------
# 「행정업무의 운영 및 혁신에 관한 규정」 제5조제2항제1호(2026. 5. 19. 개정): 개방형 문서 형식으로
# 문서요지와 키워드를 포함하여 작성. 한글의 [파일 → 문서 정보]에서 '설명'(description)이 요지,
# '키워드'(keyword)가 키워드 칸이다. content.hpf 의 opf:meta 값(요소 글자)으로 저장된다.
# 그림·도형 대체텍스트(hp:shapeComment) -------------------------------------
# 한글이 넣는 기본 설명("그림입니다." 와 "원본 그림의 이름: …" 줄)은 화면낭독기에 쓸모가 없다.
_HPNS = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
ALT_DEFAULT = re.compile(r"^(그림|사각형|타원|직사각형|다각형|곡선|호|글상자|묶음 개체|개체|OLE 개체|차트|수식)입니다\.?$")
ALT_INFO_LINE = re.compile(r"^원본 그림의 (이름|크기)\s*:")
ALT_SHAPES = ("pic", "rect", "ellipse", "polygon", "curve", "arc", "container", "ole", "chart")
ALT_KIND = {"pic": "그림", "rect": "사각형", "ellipse": "타원", "polygon": "다각형", "curve": "곡선",
            "arc": "호", "container": "묶음 개체", "ole": "OLE 개체", "chart": "차트"}


def alt_text_issues(root):
    """대체텍스트가 비었거나 한글 기본값인 그림·도형 목록 [(종류, 설명, 이유)].
    글이 든 도형(글상자)과 선은 뺀다. 묶음 안의 개체는 묶음 하나로 본다."""
    out = []
    inside = set()
    for el in root.iter():
        kind = el.tag.rsplit("}", 1)[-1]
        if el.tag.startswith(_HPNS) and kind in ALT_SHAPES and el not in inside:
            if kind == "container":
                inside.update(x for x in el.iter() if x is not el)
            if kind != "pic":
                body = el.find(f"{_HPNS}drawText")
                if body is not None and "".join(body.itertext()).strip():
                    continue
            c = el.find(f"{_HPNS}shapeComment")
            text = (c.text or "").strip() if c is not None else ""
            lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ALT_INFO_LINE.match(ln.strip())]
            if not lines:
                out.append((ALT_KIND[kind], text, "대체텍스트 없음"))
            elif len(lines) == 1 and ALT_DEFAULT.match(lines[0]):
                out.append((ALT_KIND[kind], text, "한글 기본 설명뿐"))
    return out


DOC_INFO_FIELDS = {"summary": "description", "keywords": "keyword"}


def _keywords_text(value):
    if not isinstance(value, (list, tuple)):
        value = re.split(r"[,，、]", str(value or ""))
    return ", ".join(str(v).strip() for v in value if str(v).strip())


def doc_info_from(meta, summary=None, keywords=None):
    """명세·머리글(meta)의 요지·키워드. 한글 키(요지·키워드)와 영문 키(summary·keywords)를 함께 받고,
    summary/keywords 인자(명령행)가 있으면 그것이 앞선다."""
    meta = meta or {}
    s = summary if summary is not None else meta.get("요지", meta.get("summary"))
    k = keywords if keywords is not None else meta.get("키워드", meta.get("keywords"))
    return s, k


def set_doc_info(hpf, summary=None, keywords=None):
    """content.hpf(bytes/str)의 문서 정보에 요지(description)·키워드(keyword)를 쓴다. None은 그대로 둔다."""
    text = hpf.decode("utf-8") if isinstance(hpf, bytes) else hpf
    for name, value in (("description", summary), ("keyword", keywords)):
        if value is None:
            continue
        value = _keywords_text(value) if name == "keyword" else str(value).strip()
        elem = f'<opf:meta name="{name}" content="text">{esc(value)}</opf:meta>'
        rx = re.compile(r'<opf:meta\s+name="%s"[^>]*?(?:/>|>.*?</opf:meta>)' % name, re.S)
        if rx.search(text):
            text = rx.sub(lambda _m: elem, text, count=1)
        elif "</opf:metadata>" in text:
            text = text.replace("</opf:metadata>", elem + "</opf:metadata>", 1)
    return text.encode("utf-8") if isinstance(hpf, bytes) else text


def read_doc_info(path):
    """.hwpx 의 문서 정보: {"title", "summary", "keywords"} (없으면 빈 글자)."""
    import html
    with zipfile.ZipFile(path) as z:
        name = next((n for n in z.namelist() if n.lower().endswith(".hpf")), None)
        text = z.read(name).decode("utf-8", "replace") if name else ""
    def meta(n):
        m = re.search(r'<opf:meta\s+name="%s"[^>]*?(?:/>|>(.*?)</opf:meta>)' % n, text, re.S)
        return html.unescape((m.group(1) or "").strip()) if m else ""
    t = re.search(r"<opf:title>(.*?)</opf:title>", text, re.S)
    return {"title": html.unescape(t.group(1).strip()) if t else "",
            "summary": meta("description"), "keywords": meta("keyword")}


def write_package(path, files):
    """files: list of (name, str|bytes). mimetype는 맨 앞, 무압축으로 넣는다."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), MIMETYPE, compress_type=zipfile.ZIP_STORED)
        for name, data in files:
            if name == "mimetype":
                continue
            if isinstance(data, str):
                data = data.encode("utf-8")
            z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)


# ---- 혼동 문자 접기(비교 전용) -------------------------------------------------
# 눈으로 구별이 안 되는 문자들(·/‧, 따옴표, 물결, 대시, 전각 공백)을 한 대표 문자로 접는다.
# jkf87/hwpx-skill scripts/map_preflight.py(MIT License, Copyright (c) 2026 jkf87)의 접기 표.
# 비교·진단에만 쓰고 바꿔 넣는 글에는 쓰지 않는다. fill_hwpx·fill_cells_hwpx·map_preflight가 함께 쓴다.
FOLD = {}
for _src, _dst in (("·‧・•∙⋅", "·"), ("‘’‛`´", "'"), ('“”„', '"'),
                   ("~∼〜～", "~"), ("-–—―‐‑", "-"), ("\u3000\u00a0\u2002\u2003\u2009", " ")):
    for _ch in _src:
        FOLD[_ch] = _dst


def is_pua(c):
    """한컴 글머리 글리프(사설 영역). 글로 옮길 때 빠지기 쉬워 비교에서 뺀다."""
    o = ord(c)
    return 0xE000 <= o <= 0xF8FF or 0xF0000 <= o <= 0x10FFFD


def mask_value(value):
    """--mask-values 로 결과(콘솔·JSON)에 실제 값 대신 보일 글: 글자 수만 ("[가림 3자]").
    개인정보를 채울 때 AI 대화 기록에 값이 남지 않게 한다. 빈 값은 그대로 빈 값."""
    text = "" if value is None else str(value)
    return f"[가림 {len(text)}자]" if text else text


def fold(s):
    """비교용 정규화: NFC + 혼동 문자 접기 + 공백·글머리 글리프 제거."""
    import unicodedata
    s = unicodedata.normalize("NFC", s)
    return "".join(FOLD.get(c, c) for c in s if not c.isspace() and not is_pua(c))


# 한 글자 ○ 빈자리에 붙는 단위. 긴 것을 앞에 둔다("개월"이 "개"보다 먼저).
_HOLE_UNIT = (r"(?:개월|개소|개|주간|주|박|일|월|년도|년|학년도|학년|학기|분기|차시|차례|차|회|시간|시|분|"
              r"[십백천만억조]*\s?원|명|인|세|건|곳|권|부|대|점|팀|학급|반|호|쪽|장|매|퍼센트|[%％]|㎡|㎞|km)")
# 단위 뒤에 와도 되는 말. 이 밖의 한글이 이어지면 낱말의 일부로 본다(○일정, ○회의, ○시설).
_HOLE_TAIL = (r"(?![가-힣A-Za-z])|(?:간|까지|부터|에서|에|이상|이하|이내|미만|초과|씩|당|동안|째|정도|내외|"
              r"을|를|은|는|이|가|으로|로)(?![가-힣])")
# 줄 첫머리에 붙여 쓴 "○시간 엄수"·"○반 편성"은 글머리표일 수 있어, 낱말로 시작할 일이 드문 단위만 본다.
_HOLE_HEAD = r"(?:개월|개|주간|주|박|일|월|년|회|시|분|[십백천만억조]*원|명|건|[%％])"
_SINGLE_HOLE = re.compile("|".join((
    r"\d\s*\.\s*○\s*\.",                             # 2027. ○. / 3. ○.
    r"(?<!\d)\d{4}\s*\.\s*○\s*(?:$|[(~∼～])",         # 2027. ○ (끝 온점 없이)
    r"○\s*\.\s*(?:○|\d{1,2})\s*(?:\.|$|[(~∼～])",      # ○. ○. / ○. 15.
    r"\d{4}-○|○-○",                                    # 2027-○-○
    r"○요일",
    r"○\s?:\s?(?:○|\d{2})|\d\s?:\s?○",                # ○:○, 14:○
    rf"(?<=\S)\s*(?<!○)○{_HOLE_UNIT}(?:{_HOLE_TAIL})",  # 총 ○명, 3박 ○일간
    rf"^\s*○{_HOLE_UNIT}\s*[.,)]?\s*$",                # 칸·문단이 "○명"뿐
    rf"^\s*○{_HOLE_HEAD}(?:(?<!시)간|까지|부터|이상|이하|이내|미만|씩)?(?![가-힣A-Za-z])(?!\s*:)(?!\s*\d)",   # ○박 ○일, ○명 참석 ("○주 1회 운영"은 글머리표)
)))
_WEEKDAY_HOLE = re.compile(r"\(\s*○\s*\)(?!\s*(?:표|로 표시))")
_MARK_LEGEND = re.compile(r"\(\s*[×✕✗Xx△▲●◎]\s*\)")       # 해당(○), 비해당(×)


# 날짜·시각 사이 물결표(공문 표기 '∼'로 바꿀 곳). make_hwpx_blocks.py 의 Markdown 원고와 gonmun_lint.py --fix 가 함께 쓴다.
# 둘째 갈래는 끝이 월·일 하나뿐인 기간(2027. 4.~11., 2027. 4. 1.~5.). '1.~3.' 같은 항목 번호와 헷갈리지 않게
# 앞에 연도가 있을 때만 본다.
DATE_TILDE = re.compile(
    r"((?:\d\.|\d:\d\d|\([월화수목금토일]\))(?=[ \t]*[~～∼][ \t]*(?:\d{1,4}\.\s*\d|\d{1,2}:\d{2}|['’]\d{2}\.))"
    r"|(?<![\d.])(?:19|20)\d{2}\.[ \t]*\d{1,2}\.(?:[ \t]*\d{1,2}\.)?(?:[ \t]*\([월화수목금토일]\))?"
    r"(?=[ \t]*[~～∼][ \t]*\d{1,2}\.(?!\d)))[ \t]*[~～∼][ \t]*")


def has_placeholder(text):
    """채울 자리(○)가 있는 글인가. check_hwpx 의 placeholders 와 qa_hwpx 의 holes 가 같이 쓴다.

    "○○"는 어디에 있든 빈자리다. 한 글자 ○는 글머리표(○ 추진 배경)나 표 칸의 해당 표시로도 쓰므로
    날짜(2027. ○. ○.)·요일((○), ○요일)·기간(○박 ○일)·시각(○시, 14:○)·단위(○명, ○백만원) 자리일 때만 본다.
    글은 문단 하나 또는 표 칸 하나씩 준다(줄 첫머리인지를 본다)."""
    if "○" not in text:
        return False
    if "○○" in text or _SINGLE_HOLE.search(text):
        return True
    m = _WEEKDAY_HOLE.search(text)
    if not m or _MARK_LEGEND.search(text):
        return False
    return bool(text[:m.start()].strip() or not text[m.end():].strip())   # 줄 첫머리 "(○) 추진 배경"은 글머리표


def section_names(names):
    secs = [n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n)]
    return sorted(secs, key=lambda n: int(re.findall(r"\d+", n)[-1]))


# ---- 미리보기(Preview/PrvText.txt, Preview/PrvImage.png) ----------------------
# 한컴은 저장할 때 본문으로 미리보기를 새로 만든다. 본문만 바꾸고 미리보기를 그대로
# 두면 파일 탐색기·한컴 열기 창에 원래 글과 그림이 남는다.

_HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
# hp:t 안의 인라인 컨트롤이 미리보기 글에서 차지하는 글자. 나머지(형광펜·변경 추적
# 표시 등)는 글자가 없다.
PREVIEW_CONTROL_TEXT = {"tab": "\t", "lineBreak": " ", "nbSpace": " ", "fwSpace": " "}
PREVIEW_LIMIT = 1024          # 한컴도 앞부분 1024자 안팎만 넣는다


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def t_preview_text(t):
    """hp:t 하나의 글: 앞 글 + 각 인라인 컨트롤 글자 + 그 뒤(tail) 글."""
    out = [t.text or ""]
    for child in t:
        out.append(PREVIEW_CONTROL_TEXT.get(_local(child.tag), ""))
        out.append(child.tail or "")
    return "".join(out)


def deleted_parts(ts):
    """한 문단의 hp:t 목록(문서 차례)에서 변경 추적으로 지운 글의 자리. 지운 글은 파일에 그대로 남아 있고
    <hp:deleteBegin Id>∼<hp:deleteEnd Id> 표시만 붙는다. 앞 글이 지워진 hp:t 와, 바로 뒤(tail) 글이 지워진 안쪽
    요소를 모은 집합. 지운 자리는 여러 run 에 걸칠 수 있고 문단마다 닫힌다. 같은 문단에 짝이 없는 표시는 한글처럼 무시한다."""
    ts, opened, paired = list(ts), [], set()
    for t in ts:
        for child in t:
            name = _local(child.tag)
            if name == "deleteBegin":
                opened.append((child.get("Id"), child))
            elif name == "deleteEnd":
                hit = next((o for o in opened if o[0] == child.get("Id")), None)
                if hit:
                    opened.remove(hit)
                    paired.update((hit[1], child))
    dead, depth = set(), 0
    for t in ts if paired else ():
        if depth:
            dead.add(t)
        for child in t:
            if child in paired:
                depth += 1 if _local(child.tag) == "deleteBegin" else -1
            if depth:
                dead.add(child)
    return dead


def kept_texts(ts, char=None):
    """한 문단의 hp:t 마다 지금 읽히는 글(변경 추적으로 지운 글은 뺀다). char(요소 이름)는 인라인 컨트롤 자리에 넣을 글자."""
    char = char or (lambda name: PREVIEW_CONTROL_TEXT.get(name, ""))
    ts = list(ts)
    dead = deleted_parts(ts)
    return ["".join([t.text or "" if t not in dead else ""]
                    + [char(_local(c.tag)) + (c.tail or "") for c in t if c not in dead]) for t in ts]


def track_changes(z):
    """변경 추적 기록 {"insert": 넣은 곳, "delete": 지운 곳}. z 는 연 zip. 기록이 없으면 둘 다 0."""
    count = {"insert": 0, "delete": 0}
    for name in section_names(z.namelist()):
        data = z.read(name)
        for kind in count:
            count[kind] += len(re.findall(rb"<(?:\w+:)?" + kind.encode() + rb"Begin\b", data))
    return count


def _nearest(el, name, parents):
    """el 의 조상 가운데 이름이 name 인 가장 가까운 요소(없으면 None)."""
    node = parents.get(el)
    while node is not None and _local(node.tag) != name:
        node = parents.get(node)
    return node


def _cell_text(tc, parents):
    """표 칸 글: 칸 안 문단을 빈칸 하나로 잇는다. 칸 안의 표 글도 함께 들어간다."""
    paras = [q for q in tc.iter(_HP + "p") if _nearest(q, "tc", parents) is tc]
    return " ".join("".join(kept_texts(q.iter(_HP + "t"))) for q in paras)


def _preview_paragraph(p, parents, lines):
    """바깥 문단 하나를 한컴 미리보기 꼴로: 글이 있으면 한 줄, 그 문단에 놓인 표는
    행마다 '<칸><칸>' 한 줄(행 병합으로 이어지는 행은 같은 줄)."""
    own, tables = [], []
    for el in p.iter():
        name = _local(el.tag)
        if name in ("t", "tbl") and _nearest(el, "p", parents) is p:
            (own if name == "t" else tables).append(el)
    text = "".join(kept_texts(own))
    if text or not tables:
        lines.append(text)
    for tbl in tables:
        line, until = None, -1          # until: 행 병합이 끝나는 행 번호
        rows = [r for r in tbl.iter(_HP + "tr") if _nearest(r, "tbl", parents) is tbl]
        for row, tr in enumerate(rows):
            cells = []
            for tc in tr.iter(_HP + "tc"):
                if _nearest(tc, "tr", parents) is not tr:
                    continue
                span = tc.find(_HP + "cellSpan")
                until = max(until, row + (int(span.get("rowSpan", "1")) if span is not None else 1))
                cells.append("<" + _cell_text(tc, parents) + ">")
            if line is not None and row < line[1]:
                line[0].extend(cells)
                line[1] = until
            else:
                if line is not None:
                    lines.append("".join(line[0]))
                line = [cells, until]
        if line is not None:
            lines.append("".join(line[0]))


def preview_text(section_xmls, limit=PREVIEW_LIMIT):
    """구역 XML(bytes)들로 Preview/PrvText.txt 내용(bytes, UTF-8, CRLF)을 만든다.

    바깥 문단마다 한 줄, 그 문단에 놓인 표는 행마다 '<칸><칸>' 한 줄로 쓴다
    (한컴이 쓰는 꼴). 앞에서부터 limit 자를 넘지 않는 줄까지만 넣는다.
    """
    import xml.etree.ElementTree as ET
    lines = []
    for data in section_xmls:
        root = ET.fromstring(data)
        parents = {child: parent for parent in root.iter() for child in parent}
        for p in root.iter(_HP + "p"):
            if _nearest(p, "p", parents) is None:     # 표·글상자 안 문단은 표 줄에서 쓴다
                _preview_paragraph(p, parents, lines)
    out = ""
    for line in lines:
        if len(out) + len(line) + 2 > limit:
            if not out:                       # 첫 줄부터 넘치면 그 줄을 자른다
                out = line[:limit]
            break
        out += line + "\r\n"
    return out.encode("utf-8")


def png_size(data):
    """PNG 머리(IHDR)에서 (너비, 높이). PNG가 아니면 None."""
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def image_size(data):
    """PNG·JPEG·GIF·BMP 머리에서 (너비, 높이). 모르는 형식이면 None."""
    import struct
    size = png_size(data)
    if size:
        return size
    if data[:3] == b"\xff\xd8\xff":
        o = 2
        while o + 9 <= len(data) and data[o] == 0xFF:
            m = data[o + 1]
            if m == 0xFF:
                o += 1
                continue
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):       # 프레임 머리(SOF)
                h, w = struct.unpack(">HH", data[o + 5:o + 9])
                return w, h
            if m == 0xDA:
                break
            o += 2 + struct.unpack(">H", data[o + 2:o + 4])[0]
        return None
    if data[:3] == b"GIF" and len(data) >= 10:
        return struct.unpack("<HH", data[6:10])
    if data[:2] == b"BM" and len(data) >= 26:
        w, h = struct.unpack("<ii", data[18:26])
        return abs(w), abs(h)
    return None


def blank_preview_image(data):
    """미리보기 그림(Preview/PrvImage.*)을 같은 크기의 흰 그림으로. PNG·JPEG·GIF는 흰 PNG를 쓰고(한컴은 내용으로
    형식을 읽는다), BMP는 머리를 두고 화소만 흰색으로 채운다. 형식을 모르면 None."""
    size = image_size(data)
    if size is None:
        return None
    if data[:2] == b"BM":
        out = bytearray(data)
        offset = int.from_bytes(data[10:14], "little")
        if 0 < offset < len(out):
            out[offset:] = b"\xff" * (len(out) - offset)
        return bytes(out)
    w, h = size
    return blank_png(w, h) if 0 < w <= 8192 and 0 < h <= 8192 else blank_png(1, 1)


def blank_png(width=724, height=1024):
    """흰 바탕 PNG(표준 라이브러리만). 한컴 미리보기 그림 자리에 쓴다."""
    import struct
    import zlib

    def chunk(kind, body):
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))

    row = b"\x00" + b"\xff" * (3 * width)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height, 9))
            + chunk(b"IEND", b""))


# 항목 번호가 아니라 날짜로 시작하는 줄: "2026. 3. 2.(월)", "26. 3. 2.", "3. 2.(월)". "1. 3. 2.(월) 개학"은 1번 항목이다.
_MONTH, _DAY = r"(?:1[0-2]|0?[1-9])", r"(?:3[01]|[12]\d|0?[1-9])"
_DATE_LINE = re.compile(
    rf"\s*(?:\d{{4}}\.[ \t]+{_MONTH}\."
    rf"|(?:1[3-9]|[2-9]\d)\.[ \t]+{_MONTH}\.[ \t]+{_DAY}\."
    rf"|{_MONTH}\.[ \t]+{_DAY}\.(?![ \t]+\d{{1,2}}\.)(?=$|[\s(~∼〜～,–-]|까지|부터))")


def starts_with_date(text):
    return bool(_DATE_LINE.match(text or ""))
