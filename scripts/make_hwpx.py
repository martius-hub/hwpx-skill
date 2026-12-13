#!/usr/bin/env python3
"""make_hwpx.py - build a real .hwpx (OWPML) document from a JSON spec.

Runs in the workspace box (needs python3 + lxml + internet for first run).

Usage:
  python3 make_hwpx.py SPEC.json
  cat spec.json | python3 make_hwpx.py -

SPEC JSON (simple school-doc mode, default):
{
  "output": "/tmp/out.hwpx",
  "title": "문서 제목",
  "summary": "문서요지 한두 문장",      # optional, 모든 모드: 문서 정보 '설명' 칸
  "keywords": ["키워드1", "키워드2"],   # optional, 모든 모드: 문서 정보 '키워드' 칸
  "paragraphs": [
    "일반 문단은 문자열로",
    {"text": "기안문", "style": "title"},
    {"text": "1. 목적", "style": "bold"},
    ...
  ]
}

SPEC JSON (formal official-doc mode, 두문-본문-결문):
{
  "output": "/tmp/out.hwpx",
  "doc_type": "formal",
  "org": "oo초등학교",
  "doc_number": "oo-2026-oo호",
  "date": "2026. 12. 10.",
  "recipient": "교육장",
  "reference": "교무기획부장",        # optional
  "subject": "겨울방학 안전교육 계획 보고",
  "paragraphs": ["1. ...", "  가. ..."],
  "attachments": ["안전교육 시간표 1부."],  # optional; 마지막 붙임 줄 뒤에 "  끝."
  "closing_date": "2026. 12. 10.",   # optional, defaults to date
  "signatory": "교장 ooo"             # "(직인)" is appended
}

SPEC JSON (internal report mode, 내부 보고자료):
{
  "output": "/tmp/out.hwpx",
  "doc_type": "report",
  "title": "겨울방학 안전교육 추진 보고서",
  "date": "2026. 12. 10.",
  "author": "김교사",
  "paragraphs": ["1. 개요", "  가. ...", "2. 추진 내용", "3. 향후 계획"]
}

styles: "body" (default, 12pt) / "title" (16pt bold, centered) /
        "bold" (12pt bold) / "center" (12pt, centered)
"""
import copy, json, os, re, subprocess, sys, zipfile
from lxml import etree
from hwpx_common import doc_info_from, set_doc_info
from atomic_io import replace_file

SKELETON_URL = "https://github.com/airmang/python-hwpx/raw/302e91e6/src/hwpx/data/Skeleton.hwpx"
SKELETON_CACHE = os.path.expanduser("~/.cache/hwpx-skill/Skeleton.hwpx")
# 저장소에 함께 넣은 뼈대(python-hwpx 7.3.1, Apache-2.0; THIRD_PARTY_NOTICES.md). 네트워크 없이 쓴다.
SKELETON_BUNDLED = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "assets", "Skeleton.hwpx")
SKELETON_SHA256 = "c91fb77a9933a3e5645a25778e2d2b99e98137ed99572a5d1dd29ef0c0fd4c98"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HH = "http://www.hancom.co.kr/hwpml/2011/head"

# style -> (paraPrIDRef, charPrIDRef)
STYLES = {"body": ("0", "9"), "title": ("20", "7"), "bold": ("0", "8"), "center": ("20", "9")}


SKELETON_MEMBER = "hwpx/data/Skeleton.hwpx"
SKELETON_PYPI = "python-hwpx==7.3.1"  # 이 버전의 Skeleton으로 서식 ID(STYLES)를 검증함


def _valid_skeleton(path):
    try:
        with zipfile.ZipFile(path) as z:
            return "Contents/header.xml" in z.namelist()
    except Exception:
        return False


def _from_installed_package(dest):
    """python-hwpx가 이미 설치돼 있으면 그 안의 Skeleton.hwpx를 쓴다(import 없이 경로만 찾음)."""
    import importlib.util, shutil
    spec = importlib.util.find_spec("hwpx")
    if not spec or not spec.submodule_search_locations:
        return False
    for base in spec.submodule_search_locations:
        src = os.path.join(base, "data", "Skeleton.hwpx")
        if _valid_skeleton(src):
            shutil.copyfile(src, dest)
            return True
    return False


def _from_url(dest):
    subprocess.run(["curl", "-fsSL", "-o", dest, SKELETON_URL], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return _valid_skeleton(dest)


def _from_pip_wheel(dest):
    """GitHub이 막힌 환경용: PyPI에서 python-hwpx wheel만 받아 Skeleton.hwpx를 꺼낸다(설치 안 함)."""
    import glob, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "pip", "download", SKELETON_PYPI,
                        "--no-deps", "--only-binary=:all:", "-d", tmp, "-q"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for whl in glob.glob(os.path.join(tmp, "*.whl")):
            with zipfile.ZipFile(whl) as z:
                if SKELETON_MEMBER in z.namelist():
                    with open(dest, "wb") as f:
                        f.write(z.read(SKELETON_MEMBER))
                    return _valid_skeleton(dest)
    return False


def _bundled_ok():
    import hashlib
    try:
        with open(SKELETON_BUNDLED, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest() == SKELETON_SHA256
    except OSError:
        return False


def get_skeleton():
    """저장소의 assets/Skeleton.hwpx(sha256 확인)를 먼저 쓴다. 없거나 바뀌었으면
    캐시 → GitHub 고정 커밋(curl) → 설치된 python-hwpx → PyPI wheel(고정 버전) 순서로 구한다.
    모두 같은 파일(python-hwpx 7.3.1의 Skeleton.hwpx)이므로 결과는 바뀌지 않는다."""
    if _bundled_ok():
        return os.path.normpath(SKELETON_BUNDLED)
    if _valid_skeleton(SKELETON_CACHE):
        return SKELETON_CACHE
    os.makedirs(os.path.dirname(SKELETON_CACHE), exist_ok=True)
    tmp = SKELETON_CACHE + ".part"
    errors = []
    for name, fetch in (("GitHub", _from_url),
                        ("installed python-hwpx", _from_installed_package),
                        ("PyPI wheel", _from_pip_wheel)):
        try:
            if fetch(tmp):
                replace_file(tmp, SKELETON_CACHE)
                return SKELETON_CACHE
            errors.append(f"{name}: unavailable")
        except Exception as e:
            errors.append(f"{name}: {e.__class__.__name__}")
    if os.path.exists(tmp):
        os.remove(tmp)
    sys.exit("Skeleton.hwpx를 구하지 못했습니다 (" + "; ".join(errors) + "). "
             f"python-hwpx wheel의 {SKELETON_MEMBER}를 {SKELETON_CACHE}에 직접 넣어 주세요.")


def add_bold(charpr):
    bold = etree.SubElement(charpr, f"{{{HH}}}bold")
    underline = charpr.find(f"{{{HH}}}underline")
    charpr.remove(bold)
    charpr.insert(list(charpr).index(underline), bold)


def build_header(skeleton_path):
    with zipfile.ZipFile(skeleton_path) as z:
        data = z.read("Contents/header.xml")
    root = etree.fromstring(data)
    charprops = root.find(f".//{{{HH}}}charProperties")
    paraprops = root.find(f".//{{{HH}}}paraProperties")
    by_id = {c.get("id"): c for c in charprops}
    if "7" not in by_id:
        title = copy.deepcopy(by_id["5"])  # 16pt base
        title.set("id", "7")
        title.set("textColor", "#000000")
        add_bold(title)
        charprops.append(title)
    if "8" not in by_id:
        bold = copy.deepcopy(by_id["0"])  # 12pt bold
        bold.set("id", "8")
        bold.set("height", "1200")
        add_bold(bold)
        charprops.append(bold)
    if "9" not in by_id:
        body = copy.deepcopy(by_id["0"])  # 12pt body
        body.set("id", "9")
        body.set("height", "1200")
        charprops.append(body)
    charprops.set("itemCnt", str(len(charprops)))
    p_by_id = {p.get("id"): p for p in paraprops}
    if "20" not in p_by_id:
        centered = copy.deepcopy(p_by_id["0"])
        centered.set("id", "20")
        centered.find(f"{{{HH}}}align").set("horizontal", "CENTER")
        paraprops.append(centered)
    # 문단 사이 간격(아래 3mm)을 줘서 항목이 붙어 보이지 않게 한다
    HC = "http://www.hancom.co.kr/hwpml/2011/core"
    base = p_by_id["0"]
    for margin in base.iter(f"{{{HH}}}margin"):
        nxt = margin.find(f"{{{HC}}}next")
        if nxt is not None:
            nxt.set("value", "850")
    paraprops.set("itemCnt", str(len(paraprops)))
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>' + etree.tostring(root)


def assemble_report(spec):
    """내부 보고자료: 제목 + 보고일자/보고자 + 본문 + 끝."""
    items = [{"text": spec["title"], "style": "title"}, ""]
    items.append("보고일자: " + spec.get("date", "○○"))
    items.append("보고자: " + spec.get("author", "○○"))
    items.append("")
    items.extend(spec["paragraphs"])
    items.append("")
    items.append("끝.")
    return items


def _with_end_mark(item):
    """문단 하나에 '  끝.'을 붙인 문단 목록. 이미 '끝.'으로 끝나면 그대로, 글이 없는 문단이면 '끝.' 문단을 덧붙인다."""
    text = item.get("text", "") if isinstance(item, dict) else item if isinstance(item, str) else None
    if text is not None and text.rstrip().endswith("끝."):
        return [item]
    if not text or not text.strip():
        return [item, "끝."]
    text = text.rstrip() + "  끝."
    return [dict(item, text=text) if isinstance(item, dict) else text]


def assemble_formal(spec):
    """두문-본문-결문 paragraph list for an official document"""
    items = [{"text": spec["org"], "style": "title"}, ""]
    items.append("문서번호: " + spec.get("doc_number", "○○"))
    items.append("시행일자: " + spec.get("date", "○○"))
    items.append("수신: " + spec.get("recipient", "○○"))
    if spec.get("reference"):
        items.append("참조: " + spec["reference"])
    items.append({"text": "제목: " + spec["subject"], "style": "bold"})
    items.append("")
    items.extend(spec["paragraphs"])
    last = len(items) - 1                     # 본문 마지막 문단
    items.append("")
    attachments = spec.get("attachments", [])
    # 붙임 표기(행정업무운영 편람): 하나면 '붙임  계획서 1부.', 둘 이상이면 첫 줄 '붙임  1. …',
    # 다음 줄부터는 '붙임' 자리(한글 2자 + 2타 = 반각 6칸)만큼 들여 '2. …'.
    for i, att in enumerate(attachments, start=1):
        if len(attachments) == 1:
            items.append("붙임  " + att)
        else:
            items.append(("붙임  " if i == 1 else " " * 6) + f"{i}. " + att)
    if attachments:
        last = len(items) - 1                 # 마지막 붙임 줄
        items.append("")
    # '끝.'은 마지막 붙임 줄(붙임이 없으면 본문 마지막 문장) 뒤에 2타 띄워 붙인다(행정업무운영 편람).
    items[last:last + 1] = _with_end_mark(items[last])
    closing = spec.get("closing_date", spec.get("date", "○○"))
    items.append({"text": closing, "style": "center"})
    items.append("")
    items.append({"text": spec.get("signatory", "○○") + " (직인)", "style": "center"})
    return items


def set_text(t, text):
    """hp:t 글: 날짜·시각 범위·금액 안의 빈칸은 묶음 빈칸(<hp:nbSpace/>)으로 넣어 줄 끝에서 갈라지지 않게."""
    from hwpx_common import NBSP, bind_spaces
    parts = bind_spaces(text or "").split(NBSP)
    t.text = parts[0] or None
    for part in parts[1:]:
        etree.SubElement(t, f"{{{HP}}}nbSpace").tail = part or None


def build_section(skeleton_path, items):
    with zipfile.ZipFile(skeleton_path) as z:
        sec = z.read("Contents/section0.xml")
    root = etree.fromstring(sec)
    paras = root.findall(f"{{{HP}}}p")
    for p in paras[1:]:
        root.remove(p)
    for i, item in enumerate(items, start=1):
        if isinstance(item, str):
            text, style = item, "body"
        else:
            text, style = item.get("text", ""), item.get("style", "body")
        if style == "body" and TOP_ITEM.match(text or ""):
            style = "bold"  # 대항목은 굵게
        para_id, char_id = STYLES[style]
        p = etree.SubElement(root, f"{{{HP}}}p")
        p.set("id", str(i))
        p.set("paraPrIDRef", para_id)
        p.set("styleIDRef", "0")
        p.set("pageBreak", "0")
        p.set("columnBreak", "0")
        p.set("merged", "0")
        run = etree.SubElement(p, f"{{{HP}}}run")
        run.set("charPrIDRef", char_id)
        t = etree.SubElement(run, f"{{{HP}}}t")
        set_text(t, text)
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>' + etree.tostring(root)


def set_hpf_title(data, title):
    root = etree.fromstring(data)
    for el in root.iter():
        if etree.QName(el).localname == "title":
            el.text = title
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>' + etree.tostring(root)


def clear_fixture_author(data):
    """뼈대(Skeleton.hwpx)에 든 시험용 지은이 이름을 지운다."""
    return re.sub(rb'(<opf:meta name="(?:creator|lastsaveby)" content="text">)synthetic-fixture-author(</opf:meta>)',
                  rb"\1\2", data)


TOP_ITEM = re.compile(r"^\d{1,2}\.\s")


def insert_blanks(items):
    """대항목(1. 2. ...) 앞에 빈 줄을 넣는다. 연도(2026.)는 제외."""
    out = []
    for i, item in enumerate(items):
        text = item if isinstance(item, str) else item.get("text", "")
        if i > 0 and text and TOP_ITEM.match(text):
            prev = out[-1] if out else ""
            prev_text = prev if isinstance(prev, str) else prev.get("text", "")
            if prev_text != "":
                out.append("")
        out.append(item)
    return out


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    spec = json.loads(sys.stdin.read() if src == "-" else open(src, encoding="utf-8").read())
    skel = get_skeleton()
    if spec.get("doc_type") == "formal":
        items = assemble_formal(spec)
        doc_title = spec.get("subject", "")
    elif spec.get("doc_type") == "report":
        items = assemble_report(spec)
        doc_title = spec.get("title", "")
    else:
        items = spec["paragraphs"]
        doc_title = spec.get("title", "")
    items = insert_blanks(items)
    section = build_section(skel, items)
    header = build_header(skel)
    plain = [i if isinstance(i, str) else i.get("text", "") for i in items]
    preview = " ".join(x for x in plain if x)[:200]
    with zipfile.ZipFile(skel) as zin, zipfile.ZipFile(spec["output"], "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "Contents/section0.xml":
                data = section
            elif item.filename == "Contents/header.xml":
                data = header
            elif item.filename == "Preview/PrvText.txt":
                data = preview.encode("utf-8")
            elif item.filename == "Contents/content.hpf":
                if doc_title:
                    data = set_hpf_title(data, doc_title)
                summary, keywords = doc_info_from(spec)    # 한글 키(요지·키워드)도 받는다
                data = set_doc_info(data, summary or "", keywords or "")
                data = clear_fixture_author(data)
            compress = zipfile.ZIP_STORED if item.filename == "mimetype" else zipfile.ZIP_DEFLATED
            zout.writestr(item, data, compress_type=compress)
    print(spec["output"])


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    main()
