#!/usr/bin/env python3
"""pack_hwpx.py - 기관 서식 팩(.kpack): 같은 기관의 문서 여러 편에서 '늘 쓰는 모양'을 뽑아 한 파일로 묶는다.

문서 한 편을 본뜨면(like_hwpx.py) 그 문서만의 버릇까지 따라 온다. 팩은 문서 여러 편을 견주어
문단 종류(제목, 날짜·부서 줄, Ⅰ. 1. 가. 1), □ ㅇ - · ※, 붙임, 본문, 표)마다 가장 많이 쓴 모양을 고르고,
그 모양을 가장 잘 따르는 문서를 바탕으로 글을 모두 지운 견본(sample.hwpx)을 만든다.

Runs in the workspace box (python3 + lxml).

Usage:
  python3 pack_hwpx.py build 팩.kpack 문서1.hwpx 문서2.hwpx [...] [--name 기관명] [--guide 요령.md]
  python3 pack_hwpx.py info 팩.kpack [--guide]          # 팩 요약(JSON), --guide 는 작성 요령만
  python3 pack_hwpx.py write 팩.kpack 내용.txt 결과.hwpx  # 팩 모양으로 새 문서(내용 줄머리는 like_hwpx.py 와 같다)

build:
  - 문서는 둘 이상. .hwp 도 받는다(hwpx 로 바꿔 읽음).
  - 종류마다 글꼴·크기·굵게·정렬·들여쓰기·줄 간격을 견주어 다수 모양을 고른다. 다수와 다른 문서는 pack.json·guide.md 에 적는다.
  - 견본에는 본문 글·표 글·미리 보기 글·쓰지 않는 그림·작성자 정보를 남기지 않는다.
    머리말·꼬리말은 남기되 그 안의 전화번호·전자우편·주민번호·이름·주소 같은 개인정보는 ○ 로 가린다.
  - 바탕 문서에 없는 종류는 견본에 넣지 못한다(다른 문서의 글자 모양 번호를 옮기면 깨진다). pack.json 'missing' 에 적는다.
  - --guide 파일의 글은 guide.md 끝 '덧붙인 요령'에 그대로 들어간다.

.kpack 은 zip 이다: sample.hwpx(견본), pack.json(종류별 모양·문서 수·다른 점), guide.md(사람이 읽는 작성 요령).
"""
import collections
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
import zip_gate

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "gosu", "tools"))

FORMAT = "hwpx-kpack"
ORDER = ["title", "meta", "h1", "h2", "h3", "h4", "b1", "b2", "b3", "b4", "note", "body", "table", "att"]
STYLE_KEYS = ["font", "size", "bold", "align", "indent", "left", "line"]
DATE_FORMS = [
    ("YYYY. M. D.(요일)", re.compile(r"\d{4}\.\s+\d{1,2}\.\s+\d{1,2}\.\s*\([월화수목금토일]\)")),
    ("YYYY. M. D.", re.compile(r"\d{4}\.\s+\d{1,2}\.\s+\d{1,2}\.")),
    ("YYYY.M.D.", re.compile(r"\d{4}\.\d{1,2}\.\d{1,2}\.?")),
    ("YYYY년 M월 D일", re.compile(r"\d{4}년\s*\d{1,2}월\s*\d{1,2}일")),
    ("YYYY-MM-DD", re.compile(r"\d{4}-\d{2}-\d{2}")),
]
ALIGN_KO = {"LEFT": "왼쪽", "RIGHT": "오른쪽", "CENTER": "가운데", "JUSTIFY": "양쪽", "DISTRIBUTE": "배분", "DISTRIBUTE_SPACE": "나눔"}


def _like():
    import like  # gosu/tools/like.py (lxml)
    return like


def _first(el, name):
    return next((x for x in el.iter() if isinstance(x.tag, str) and x.tag.split("}")[-1] == name), None)


def style_of(ref, p):
    """문단 하나의 모양: 글꼴·크기·굵게(첫 글 조각)와 정렬·들여쓰기·왼쪽 여백·줄 간격(문단 모양)."""
    lk = _like()
    runs = [r for r in p.findall(lk.HP + "run") if "".join(lk._tx(t) for t in r.findall(lk.HP + "t")).strip()]
    cp = ref.cp.get(runs[0].get("charPrIDRef")) if runs else None
    pp = ref.pp.get(p.get("paraPrIDRef"))
    val = lambda name: (_first(pp, name).get("value") if pp is not None and _first(pp, name) is not None else "0")
    ls = _first(pp, "lineSpacing") if pp is not None else None
    return {"font": ref.font(p), "size": ref.size(p), "bold": bool(cp is not None and _first(cp, "bold") is not None),
            "align": ref.align(p), "indent": int(val("intent") or 0), "left": int(val("left") or 0),
            "line": f'{ls.get("value", "")}{"%" if ls is not None and ls.get("type", "PERCENT") == "PERCENT" else ""}' if ls is not None else ""}


def sig(style):
    return tuple(style[k] for k in STYLE_KEYS)


def describe(style):
    s = f'{style["font"] or "?"} {style["size"]:g}pt'
    if style["bold"]:
        s += " 굵게"
    s += f' {ALIGN_KO.get(style["align"], style["align"])} 정렬'
    if style["indent"]:
        s += f' 들여쓰기 {style["indent"] / 100:+g}pt'      # 첫 여백 값(switch 면 HwpUnitChar 쪽) = pt × 100
    if style["line"]:
        s += f' 줄 간격 {style["line"]}'
    return s


def diff_words(style, major):
    words = {"font": "글꼴", "size": "크기", "bold": "굵게", "align": "정렬", "indent": "들여쓰기", "left": "왼쪽 여백", "line": "줄 간격"}
    out = []
    for k in STYLE_KEYS:
        if style[k] != major[k]:
            show = lambda v: (f"{v:g}pt" if k == "size" else ("예" if v is True else "아니오" if v is False else ALIGN_KO.get(v, v) if k == "align" else v))
            out.append(f"{words[k]} {show(style[k])}(다수 {show(major[k])})")
    return out


class Doc:
    """문서 한 편의 종류별 모양."""

    def __init__(self, path, label):
        lk = _like()
        with contextlib.redirect_stdout(io.StringIO()):
            self.ref = lk.Ref(path)
        self.path, self.label = path, label
        self.styles = {}      # 종류 → 그 문서에서 가장 흔한 모양(dict)
        for k, ps in self.ref.groups.items():
            if k == "blank":
                continue
            tally = collections.Counter(sig(style_of(self.ref, p)) for p in ps)
            best = tally.most_common(1)[0][0]
            self.styles[k] = dict(zip(STYLE_KEYS, best))
        if self.ref.table is not None:
            self.styles["table"] = None
        self.texts = [lk.ptext(p).strip() for p in self.ref.paras]
        self.order = []
        for p in self.ref.paras:
            k = next((k for k, ps in self.ref.groups.items() if any(q is p for q in ps)), "table" if p is self.ref.table else None)
            if k and k != "blank" and (not self.order or self.order[-1] != k):
                self.order.append(k)


def mask_ctrls(ref):
    """머리말·꼬리말 글의 개인정보를 ○ 로. 가린 곳 수."""
    import pii_rules
    lk = _like()
    n = 0
    for c in ref.ctrls:
        for t in c.iter(lk.HP + "t"):
            for holder, attr in [(t, "text")] + [(ch, "tail") for ch in t]:
                s = getattr(holder, attr)
                if s and s.strip():
                    found = pii_rules.find(s, rules=pii_rules.RULE_IDS)
                    if found:      # 견본은 남에게 건넬 것이라 값 전체를 가린다(일부만 가리는 redact 와 다르다)
                        n += len(found)
                        chars = list(s)
                        for a, b, *_ in found:
                            for i in range(a, b):
                                if not chars[i].isspace():
                                    chars[i] = "○"
                        setattr(holder, attr, "".join(chars))
    return n


def specimen(ref, roles):
    """견본 내용 줄: 종류마다 한 문단, 기호·이름표 꼴은 바탕 문서 것을 따른다."""
    lk = _like()
    filler = {"title": "제목", "meta": "날짜·부서", "h1": "장 제목", "h2": "절 제목", "h3": "항 제목", "h4": "아래 항목",
              "b1": "항목", "b2": "항목", "b3": "항목", "b4": "항목", "note": "참고", "body": "본문", "att": "붙임 문서 1부."}
    lines, has_blank = [], "blank" in ref.tmpl
    for k in ORDER:
        if k not in roles:
            continue
        if k == "table":
            tbl = next(o for o in lk.objs(ref.table) if lk.lname(o) == "tbl")
            trs = tbl.findall(lk.HP + "tr")
            n = len(trs[0].findall(lk.HP + "tc")) if trs else 2
            row = lambda first: "| " + " | ".join([first] + ["내용"] * (n - 1)) + " |"
            lines += [row("구분").replace("내용", "항목"), row("내용")]
            first_txt = lambda tr: re.sub(r"\s", "", "".join(lk.ptext(q) for q in tr.findall(lk.HP + "tc")[0].iter(lk.HP + "p"))) if tr.findall(lk.HP + "tc") else ""
            if any(first_txt(tr) in lk.TOTAL for tr in trs[1:]):
                lines.append(row("계"))
            continue
        if k == "title":
            lines.append("# " + filler[k])
        elif k == "meta":
            lines.append("> " + filler[k])
        else:
            m = lk.HEAD.match(lk.ptext(ref.tmpl[k]).strip())
            mark = (m.group(1) or "") if k != "body" else ""
            label = m.group(2) or ""
            if label:
                label = "(구분) " if label.lstrip().startswith("(") else "구분: "
            if k == "att":
                mark = mark or "붙임 "
            lines.append(mark + label + filler[k])
        if has_blank and k in ("meta", "h1", "table"):
            lines.append("")
    return lines


def scrub_package(path):
    """작성자·날짜 같은 문서 정보를 비운다."""
    from lxml import etree
    with zip_gate.open_zip(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    out = []
    for info, raw in items:
        if info.filename == "Contents/content.hpf":
            root = etree.fromstring(raw)
            for m in root.iter("{http://www.idpf.org/2007/opf/}meta"):
                if m.get("name") in ("creator", "lastsaveby", "CreatedDate", "ModifiedDate", "date", "subject", "description", "keyword"):
                    m.text = None
                    if m.get("content") not in (None, "text"):
                        m.set("content", "text")
            raw = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        out.append((info, raw))
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w") as z:
        for info, raw in out:
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            z.writestr(zi, raw)
    os.replace(tmp, path)


def date_forms(docs):
    tally = collections.Counter()
    for d in docs:
        seen = set()
        for t in d.texts:
            for name, rx in DATE_FORMS:
                if rx.search(t):
                    seen.add(name)
                    break
        tally.update(seen)
    return dict(tally.most_common())


def build(pack, paths, name="", guide_extra=""):
    lk = _like()
    if len(paths) < 2:
        sys.exit("문서가 둘 이상 있어야 '늘 쓰는 모양'을 고를 수 있습니다(한 편이면 like_hwpx.py 로 본뜨세요)")
    for p in paths:
        if not os.path.exists(p):
            sys.exit(f"문서가 없습니다: {p}")
    if os.path.abspath(pack) in {os.path.abspath(p) for p in paths}:
        sys.exit("팩 파일 이름이 입력 문서와 같습니다")
    docs = [Doc(p, f"문서{i}") for i, p in enumerate(paths, 1)]

    roles = {}
    for k in ORDER:
        have = [d for d in docs if k in d.styles]
        if not have:
            continue
        if k == "table":
            roles[k] = {"name": lk.NAMES[k], "docs": len(have), "agree": len(have)}
            continue
        tally = collections.Counter(sig(d.styles[k]) for d in have)
        best, agree = max(tally.items(), key=lambda kv: (kv[1], -[sig(d.styles[k]) for d in have].index(kv[0])))
        roles[k] = {"name": lk.NAMES[k], "docs": len(have), "agree": agree, "count": sum(d.ref.count.get(k, 0) for d in have),
                    "style": dict(zip(STYLE_KEYS, best)), "text": describe(dict(zip(STYLE_KEYS, best)))}

    def score(d):
        same = sum(1 for k, r in roles.items() if k in d.styles and (k == "table" or sig(d.styles[k]) == sig(r["style"])))
        return (same, len(d.styles))
    base = max(docs, key=lambda d: (score(d), -docs.index(d)))

    deviations = []
    for d in docs:
        for k, r in roles.items():
            if k != "table" and k in d.styles and sig(d.styles[k]) != sig(r["style"]):
                deviations.append({"document": d.label, "role": k, "name": r["name"], "differs": diff_words(d.styles[k], r["style"])})

    # 바탕 문서에서 다수 모양을 따르는 문단을 견본으로 고른다(없으면 그 문서의 흔한 모양)
    ref = base.ref
    for k, r in roles.items():
        if k == "table" or k not in ref.groups:
            continue
        match = [p for p in ref.groups[k] if sig(style_of(ref, p)) == sig(r["style"])]
        own = [p for p in ref.groups[k] if sig(style_of(ref, p)) == sig(base.styles[k])]
        ref.tmpl[k] = (match or own or ref.groups[k])[0]
    in_base = [k for k in roles if k in base.styles]
    missing = [k for k in roles if k not in base.styles]
    masked = mask_ctrls(ref)

    work = tempfile.mkdtemp(prefix="kpack-")
    content = os.path.join(work, "specimen.txt")
    with open(content, "w", encoding="utf-8") as f:
        f.write("\n".join(specimen(ref, in_base)) + "\n")
    sample = os.path.join(work, "sample.hwpx")
    with contextlib.redirect_stdout(io.StringIO()):
        lk.build(base.path, content, sample, ref=ref)
    scrub_package(sample)
    with contextlib.redirect_stdout(io.StringIO()):
        check = lk.Ref(sample)
    lost = [k for k in in_base if k != "table" and k not in check.tmpl] + (["table"] if "table" in in_base and check.table is None else [])

    att_docs = sum(1 for d in docs if "att" in d.styles)
    end_docs = sum(1 for d in docs if any(re.search(r"끝\s*\.?\s*$", t) for t in d.texts if t))
    info = {
        "format": FORMAT, "version": 1, "name": name, "documents": len(docs),
        "base": base.label, "roles": roles, "missing": missing, "lost_in_sample": lost,
        "deviations": deviations, "dates": date_forms(docs), "order": base.order[:16],
        "attachments": att_docs, "ends_with_kkeut": end_docs, "masked_in_header_footer": masked,
        "per_document": [{"document": d.label, "roles": {k: d.ref.count.get(k, 0) for k in d.styles if k != "table"},
                          "table": "table" in d.styles} for d in docs],
    }
    guide = render_guide(info, guide_extra)
    tmp = pack + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(sample, "sample.hwpx")
        z.writestr("pack.json", json.dumps(info, ensure_ascii=False, indent=2))
        z.writestr("guide.md", guide)
    os.replace(tmp, pack)
    return info


def render_guide(info, extra=""):
    names = {k: r["name"] for k, r in info["roles"].items()}
    n = info["documents"]
    title = f'{info["name"]} 작성 요령' if info["name"] else "기관 서식 작성 요령"
    out = [f"# {title}", "", f"문서 {n}편을 견주어 가장 많이 쓴 모양을 골랐습니다. 견본은 {info['base']}을(를) 바탕으로 했습니다.", "",
           "## 문단 모양", "", "| 문단 | 모양 | 쓴 문서 | 같은 모양 |", "|---|---|---|---|"]
    for _k, r in info["roles"].items():
        shape = r.get("text", "첫 표의 모양(머리 줄·선·바탕)")
        out.append(f'| {r["name"]} | {shape} | {r["docs"]}/{n} | {r["agree"]}/{r["docs"]} |')
    if info["order"]:
        out += ["", "## 흔한 차례", "", " → ".join(names.get(k, k) for k in info["order"])]
    out += ["", "## 날짜·붙임·끝", ""]
    if info["dates"]:
        out.append("- 날짜: " + ", ".join(f"{f} ({c}편)" for f, c in info["dates"].items()))
    out.append(f'- 붙임: {info["attachments"]}/{n}편에 있음')
    out.append(f'- 본문 끝 \'끝.\': {info["ends_with_kkeut"]}/{n}편')
    if info["deviations"]:
        out += ["", "## 문서마다 다른 점", ""]
        for d in info["deviations"]:
            out.append(f'- {d["document"]} {d["name"]}: ' + ", ".join(d["differs"]))
    if info["missing"]:
        out += ["", "## 견본에 없는 종류", "", "바탕 문서에 없어 견본에 넣지 못했습니다. 쓰면 가까운 종류 모양으로 대신합니다: "
                + ", ".join(names[k] for k in info["missing"])]
    if info["masked_in_header_footer"]:
        out += ["", f'머리말·꼬리말의 개인정보 {info["masked_in_header_footer"]}곳을 ○ 로 가렸습니다. 견본을 쓸 때 실제 값으로 바꾸세요.']
    out += ["", "## 쓰는 법", "", "```", "python3 scripts/pack_hwpx.py write 팩.kpack 내용.txt 결과.hwpx", "```",
            "내용 줄머리: # 제목, > 날짜·부서 줄, Ⅰ. 1. 가. 1), □ ㅇ - · ※, | 표 |, 붙임, 빈 줄"]
    if extra.strip():
        out += ["", "## 덧붙인 요령", "", extra.strip()]
    return "\n".join(out) + "\n"


def read_pack(pack):
    try:
        z = zip_gate.open_zip(pack)
        info = json.loads(z.read("pack.json"))
    except (OSError, KeyError, zipfile.BadZipFile, ValueError) as e:
        sys.exit(f"팩을 읽지 못했습니다: {pack} ({e})")
    if info.get("format") != FORMAT:
        sys.exit(f"기관 서식 팩이 아닙니다: {pack}")
    return z, info


def write(pack, content, out):
    z, _ = read_pack(pack)
    if os.path.abspath(out) in (os.path.abspath(pack), os.path.abspath(content)):
        sys.exit("결과 파일 이름이 팩이나 내용 파일과 같습니다")
    work = tempfile.mkdtemp(prefix="kpack-")
    sample = os.path.join(work, "sample.hwpx")
    with open(sample, "wb") as f:
        f.write(z.read("sample.hwpx"))
    r = subprocess.run([sys.executable, os.path.join(HERE, "like_hwpx.py"), sample, content, out])
    return r.returncode


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    cmd, rest = argv[0], argv[1:]

    def opt(flag):
        if flag in rest:
            i = rest.index(flag)
            if i + 1 >= len(rest):
                sys.exit(f"{flag} 뒤에 값이 없습니다")
            v = rest[i + 1]
            del rest[i:i + 2]
            return v
        return None

    if cmd == "build":
        name = opt("--name") or ""
        gpath = opt("--guide")
        extra = open(gpath, encoding="utf-8").read() if gpath else ""
        if len(rest) < 3:
            sys.exit("사용: pack_hwpx.py build 팩.kpack 문서1.hwpx 문서2.hwpx [...] [--name 기관명] [--guide 요령.md]")
        info = build(rest[0], rest[1:], name, extra)
        print(json.dumps({"pack": rest[0], "documents": {f"문서{i}": os.path.basename(p) for i, p in enumerate(rest[1:], 1)},
                          "base": info["base"],
                          "roles": {k: f'{r["agree"]}/{r["docs"]}' for k, r in info["roles"].items()},
                          "missing": info["missing"], "lost_in_sample": info["lost_in_sample"],
                          "deviations": len(info["deviations"]), "masked_in_header_footer": info["masked_in_header_footer"]},
                         ensure_ascii=False, indent=2))
        return 0
    if cmd == "info":
        show_guide = "--guide" in rest
        rest = [a for a in rest if a != "--guide"]
        if len(rest) != 1:
            sys.exit("사용: pack_hwpx.py info 팩.kpack [--guide]")
        z, info = read_pack(rest[0])
        if show_guide:
            print(z.read("guide.md").decode("utf-8"), end="")
        else:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    if cmd == "write":
        if len(rest) != 3:
            sys.exit("사용: pack_hwpx.py write 팩.kpack 내용.txt 결과.hwpx")
        return write(*rest)
    sys.exit(f"모르는 명령: {cmd} (build, info, write)")


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
