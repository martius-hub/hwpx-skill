#!/usr/bin/env python3
"""hwpx_diagrams.py - make a .hwpx document with editable diagrams and charts.

The diagrams are real Hangul tables and shapes (not pasted images), so the
recipient can edit text, values and colors directly in Hancom Hangul.

Runs in the workspace box. First run needs: pip install Pillow resvg-py
(lxml is already needed by the other scripts).

Usage:
  python3 hwpx_diagrams.py SPEC.json [OUT.hwpx | -o OUT.hwpx] [--toc-pages]
  cat spec.json | python3 hwpx_diagrams.py - [OUT.hwpx]
  python3 hwpx_diagrams.py --parts        # every engine block and its arguments

--toc-pages (or "toc_pages": true in the spec): fill the page numbers of a "toc"
block. The document is built, split into pages with rhwp (Node.js), the page of
each chapter/section title is written to <output>.toc.json, and the document is
built again. Pages are rhwp's: compare the table of contents in Hancom.

SPEC JSON:
{
  "output": "/downloads/도식.hwpx",       # required unless OUT.hwpx is given (OUT.hwpx wins)
  "preset": "formal",                     # formal|refined|plain|casual|report-box|report-band|school (default formal)
  "theme": "navy-amber",                  # optional: theme name or ["#주색", "#강조색"]
  "running_head": "2027 ○○ 사업 계획",   # optional header on every page
  "fonts": "basic",                       # optional font set (basic|classic|modern|myeongjo|...) or 5 fonts
  "margins": [20, 20, 15, 15],            # optional page margins mm (top, bottom, left, right)
  "blocks": [ ... ]                       # content, in order
}

Block types (one JSON object each):

  For school worksheets and formative assessments, see references/school-worksheets.md.

  Headings and text
  {"type": "cover", "title": "...", "subtitle": "...", "org": "...", "date": "..."}
  {"type": "chapter", "num": "Ⅰ", "title": "사업 개요", "lede": "한 줄 요약(선택)"}
  {"type": "section", "num": 1, "title": "추진 배경"}
  {"type": "sub", "text": "가. 세부 항목"}
  {"type": "para", "text": "본문 문단."}
  {"type": "bullets", "items": ["항목 하나", "항목 둘"]}
  {"type": "note", "text": "참고 사항."}
  {"type": "caption", "text": "[그림 1] 설명"}
  {"type": "page_break"}

  Tables
  {"type": "table", "cols": [34, 116, 30], "header": ["항목", "산출 근거", "금액"],
   "rows": [["실습 수당", "120명 × 3개월", "360"]], "unit": "백만 원", "total": true,
   "caption": "<표 1> 설명"}
  {"type": "keyvalue", "pairs": [["사업 기간", "2027. 1. 1.~12. 31."]]}
  {"type": "callout", "label": "운영 중점", "text": "강조할 한 문장."}

  Diagrams and charts (all editable Hangul objects)
  {"type": "org", "top": ["운영 위원회", "교장, 교감"],
   "children": [["실행 팀", "▸⇥할 일 하나\n▸⇥할 일 둘"], ["지원 팀", "▸⇥할 일"]]}
  {"type": "swot", "s": ["강점 1", "강점 2"], "w": ["약점"], "o": ["기회"], "t": ["위협"],
   "strategy": {"SO": "...", "ST": "...", "WO": "...", "WT": "..."},   # optional
   "style": "circle"}                                                 # optional: "circle"|"petal"
   - "labels": {"S": "잘하는 점"} or {"S": ["잘하는 점", "Good"]} renames the headings in every style
  {"type": "roadmap", "phases": [["1~2월", "준비", ["할 일", "할 일"], "이정표"], ...]}  # 3~5단계
  {"type": "gantt", "months": ["1", "2", ..., "12"],
   "rows": [["준비", "협의체 구성", ["1", "2"]], ...], "caption": "<표 2> 월별 일정"}  # [분류, 내용, [달]] 또는 [내용, [달]]
  {"type": "flow", "steps": [["준비(3월)", "▸⇥현황 조사"], ["실행(4~10월)", "▸⇥운영"]]}
  {"type": "cards", "items": [["과제 1", "설명"], ["과제 2", "설명"]]}
  {"type": "cycle", "steps": [["고르기", "설명"], ...], "center": "독서 모형"}
  {"type": "pyramid", "items": [["비전", "", "설명"], ["목표", "70%", "설명"], ...]}
  {"type": "matrix", "items": [["과제", 0.66, 0.84], ...], "x_title": "비용", "y_title": "효과"}
  {"type": "venn", "items": [["자율성", "설명"], ...], "center": "내적 동기"}
  {"type": "chevrons", "items": [["신청", "설명"], ["면담", "설명"], ...]}
  {"type": "funnel", "items": [["신청", 300, "공고 4주"], ["선발", 120, "면담"]], "unit": "명"}
  {"type": "stack", "items": [["항목", 360], ...], "unit": "백만 원", "label": "예산 비율"}
  {"type": "pillars", "items": [["과제", "담당", ["세부"], "지표"], ...]}

  Bar / line charts
  {"type": "bars", "items": [["3~4학년", [46.0, 63.0]]], "unit": "%", "series": ["3월", "12월"]}
   - one value per label (["학생", 86.0]) = single-series bars
  {"type": "colchart", "labels": ["2024", "2025", "2026"], "series": [[41.3, 40.2, 39.0]],
   "names": ["계열 이름"], "unit": "천 명", "kind": "line", "ymin": 30, "fmt": "{:.1f}",
   "caption": "[그림 1] ...", "source": "자료 출처"}
   - kind "bar"(기본, 세로 막대, 0부터) / "line"(꺾은선, ymin 가능)
   - "source" becomes a "자료: ..." line under the chart; "note" is a separate line above it.

  Flowchart / swimlane / fishbone from Mermaid text (flowchart needs Node.js 20+; Mermaid 13.0.0)
  {"type": "mermaid", "source": ["flowchart TD", "  A[신청 접수] --> B{요건 검토}",
                                 "  B -->|적합| C(결재)", "  B -.->|부적합| D[반려]"],
   "caption": "[그림 2] 처리 절차", "width_mm": 120, "size": 10, "alt": "설명"}  # 뒤 셋은 선택
   - flowchart/graph only. Nodes [ ] ( ) ([ ]) (( )) { } {{ }} [[ ]] [/ /] >] become Hangul
     shapes, links --> -.-> ==> <--> --o become lines, subgraph becomes a dashed box.
   - Laid out by Mermaid, then scaled to the body width (never above 0.9x); the report's
     "mermaid" entry gives the size and font, and a warning when the text gets below 7.5pt.
   - "lanes": true = swimlanes: each top-level subgraph is one lane (LR: rows, TD: columns),
     steps follow the links, loops go round inside the source lane.
   - "ishikawa" source (fishbone, no Node needed): first line "ishikawa 결과", then indented
     causes and deeper-indented sub-causes, as in Mermaid 13.

"caption" works on every diagram/chart block: it is printed below the block as
"[그림 n] ..." (for table and gantt it is a table caption in the engine's own place).

Keys: every engine argument shown by --parts works as a key, also for the block types above
({"type": "cycle", "size": 40, "source": "..."}). A key nobody reads stops the run with exit code 2 and
the block number, type and key; no file is written. The top level of the spec
is checked the same way. Keys starting with "_" or "$" are notes.

Alt text: diagrams and charts get a description built from their own labels and values
("순환 도식: 만들기 → 점검 → 고치기"). "alt": "설명" on the block replaces it.

Inline marks inside any text: **굵게**, {b:1D4E89:굵은 색 글자}, {c:1D4E89:색 글자},
"▸⇥" (bullet + hanging tab), "\\n" inside a cell string = line break.

Any other engine block (radial, ring, hexagons, linechart, donuts, likert, prepost,
tiles, timeline, compare, system, rule_title, lead_box, calendar, slip, bogi,
answer_key, idea_web, ... — see --parts) is called by name with its own
argument names as keys, or as a list [name, positional..., {keyword: value}]:
  {"type": "radial", "center": "독서 문화", "items": [["학급 문고", "설명"], ...]}
  ["keyline", "핵심 한 줄"]

[[확인]], [[확인: 출처]] and [[○○]] in any text become a red check mark.

Numbers must come from the user's source material; unknown values stay ○○.
"""
import inspect
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "gosu", "engine"))


def _pairs(x):
    return [tuple(v) if isinstance(v, list) else v for v in x]


def _params(name):
    """Keyword names the engine block accepts (self and **kw left out)."""
    from gosu import Book
    return [p.name for p in inspect.signature(getattr(Book, name)).parameters.values()
            if p.name != "self" and p.kind is not inspect.Parameter.VAR_KEYWORD]


def _kw(blk, *used):
    """The keys of an _EXPLICIT block that go to the engine as they are: every engine argument except
    the ones build() places itself (used) and "caption" (printed below the block by build())."""
    allowed = _params(blk["type"]) + list(_EXTRA_KEYS.get(blk["type"], ()))
    return {k: blk[k] for k in allowed if k in blk and k not in used and k != "caption"}


# Book methods that are not document blocks (helpers, state, context managers).
_NOT_BLOCKS = {"add", "save", "unsure", "hue", "ico", "slot", "series", "plate", "art_direction",
               "pp_body", "pp_bul", "pp_cell_bul"}
_ART_KEYS = {"art", "scene", "fallback"}
# Block types with their own JSON shape below (older, documented keys). Every other engine block
# goes through _generic(), which maps JSON keys onto the method's parameter names.
_EXPLICIT = {"cover", "toc", "chapter", "section", "sub", "para", "bullets", "note", "caption", "page_break", "page", "table", "keyvalue", "callout", "org", "swot", "roadmap", "gantt", "flow", "cards", "cycle", "pyramid", "matrix", "venn", "chevrons", "funnel", "stack", "pillars", "bars", "sheet_head", "goal", "step_head", "work_table", "thinking_frame", "passage", "question", "write_area", "colchart", "mermaid"}
# JSON names that are not engine arguments: swot takes s/w/o/t as well as S/W/O/T, para hands these to
# the paragraph writer, mermaid is drawn by mermaid_hwpx.py.
_SWOT = ("s", "w", "o", "t")
_EXTRA_KEYS = {"para": ("bold", "font", "page_break")}
_TOP_KEYS = {"output", "blocks", "preset", "theme", "running_head", "fonts", "margins", "page_number", "toc_pages", "lint",
             "overrides", "tabs", "toc_state"}
_MERMAID_KEYS = {"source", "layout", "lanes", "width_mm", "size", "alt"}


def parts():
    """Every engine block this script can call: {name: (signature, first doc line)}."""
    from gosu import Book
    out = {}
    for name, fn in inspect.getmembers(Book, predicate=inspect.isfunction):
        if name.startswith("_") or name in _NOT_BLOCKS:
            continue
        sig = str(inspect.signature(fn)).replace("(self, ", "(").replace("(self)", "()")
        out[name] = (sig, (inspect.getdoc(fn) or "").split("\n")[0])
    return out


def _mark(text):
    """[[확인]] / [[확인: 출처]] / [[○○]] -> red check mark (a value still to be confirmed)."""
    def rep(m):
        t = m.group(1).strip()
        if t.startswith("○"):
            return "{c:C00000:" + t + "}"
        mm = re.match(r"^확인\s*[:：]\s*(.+)$", t)
        if mm:
            t = mm.group(1).strip() + " 확인"
        return "{c:C00000:[" + t + "]}"
    return re.sub(r"\[\[(.+?)\]\]", rep, text)


def _conv(x, key=None):
    """JSON value -> what the engine takes: check marks in strings, art references as tuples."""
    if isinstance(x, str):
        return _mark(x)
    if isinstance(x, dict):
        return {k: _conv(v, k) for k, v in x.items()}
    if isinstance(x, list):
        y = [_conv(v) for v in x]
        if len(y) == 2 and y[0] in ("scene", "spot") and isinstance(y[1], str):
            return tuple(y)
        if key in _ART_KEYS:
            return tuple(y)
        return y
    return x


def spec_problems(spec):
    """Spec and block keys nobody reads (typos, wrong names): [message, ...]. They used to vanish without a word.
    Keys starting with "_" or "$" are notes and are left out, as in make_hwpx_blocks.py."""
    from gosu import Book
    from make_hwpx_blocks import _unknown
    problems = []
    _unknown(spec, _TOP_KEYS, "명세 맨 위", problems)
    names = parts()
    for i, blk in enumerate(spec["blocks"]):
        if isinstance(blk, dict):
            name, keys = blk.get("type"), blk
        elif blk and isinstance(blk[-1], dict) and len(blk) > 1:
            name, keys = blk[0], blk[-1]
        else:
            continue
        found = []
        if name == "mermaid":
            _unknown(keys, _MERMAID_KEYS | {"type", "caption"}, f'block {i} "mermaid"', found)
            problems += found
        if name not in names:          # unknown block type: build() says so
            continue
        params = inspect.signature(getattr(Book, name)).parameters.values()
        explicit = isinstance(blk, dict) and name in _EXPLICIT
        if not explicit and any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params):
            continue
        allowed = set(_params(name)) | {"caption"}
        if isinstance(blk, dict):
            allowed |= {"type"} if explicit else {"type", "args"}
        if explicit:
            allowed |= set(_EXTRA_KEYS.get(name, ())) | (set(_SWOT) if name == "swot" else set())
        _unknown(keys, allowed, f'block {i} "{name}"', found)
        problems += [f"{line}. Form: {name}{names[name][0]}" for line in found]
    return problems


def _notes_out(d):
    return {k: v for k, v in d.items() if not k.startswith(("_", "$"))}


def _generic(b, i, blk, names):
    """Call any engine block by name: {"type": name, param: value, ...} or [name, arg, ..., {param: value}]."""
    if isinstance(blk, dict):
        kwargs = {k: v for k, v in _notes_out(blk).items() if k != "type"}
        name, args = blk["type"], kwargs.pop("args", [])
    else:
        name, args = blk[0], list(blk[1:])
        kwargs = _notes_out(args.pop()) if args and isinstance(args[-1], dict) else {}
    if name not in names:
        raise SystemExit(f"block {i}: unknown block type: {name} (list them: hwpx_diagrams.py --parts)")
    sig = names[name][0]
    params = inspect.signature(getattr(type(b), name)).parameters
    cap_after = kwargs.pop("caption", None) if "caption" not in params else None
    try:
        getattr(b, name)(*[_conv(a) for a in args], **{k: _conv(v, k) for k, v in kwargs.items()})
    except ImportError as e:
        raise SystemExit(f"block {i} \"{name}\": {e}") from None
    except TypeError as e:
        raise SystemExit(f"block {i} \"{name}\": arguments do not fit ({e}). Form: {name}{sig}") from None
    except Exception as e:
        raise SystemExit(f"block {i} \"{name}\": {type(e).__name__}: {e}. Form: {name}{sig} "
                         "(check that rows have as many cells as the header and lists have the right shape)") from None
    if cap_after:
        b.caption(_mark(cap_after))


MERMAID_NOTES = []      # mermaid 블록마다 그린 크기·글자 크기·경고(결과 JSON 의 "mermaid")


def build(spec):
    from gosu import Book
    MERMAID_NOTES.clear()

    theme = spec.get("theme")
    if isinstance(theme, list):
        theme = tuple(theme)
    opts = {k: spec[k] for k in ("overrides", "tabs", "fonts", "toc_state") if k in spec}
    if spec.get("margins"):
        opts["margins"] = tuple(spec["margins"])
    b = Book(preset=spec.get("preset", "formal"), theme=theme,
             running_head=spec.get("running_head", ""), **opts)
    if spec.get("page_number") is False:
        b.page_number = False
    names = None

    for i, blk in enumerate(spec["blocks"]):
        if isinstance(blk, list) or blk.get("type") not in _EXPLICIT:
            names = names or parts()
            _generic(b, i, blk, names)
            continue
        raw, blk = blk, _conv(blk)     # mermaid 원문은 그대로 둔다([[하위 절차]] 가 확인 표시로 바뀌지 않게)
        t = blk["type"]
        cap_after = blk.get("caption") if t not in ("table", "gantt") else None
        if t == "cover":
            b.cover(blk["title"], **_kw(blk, "title"))
        elif t == "toc":
            b.toc(**_kw(blk))
        elif t == "chapter":
            b.chapter(blk["num"], blk["title"], **_kw(blk, "num", "title"))
        elif t == "section":
            b.section(blk["num"], blk["title"], **_kw(blk, "num", "title"))
        elif t in ("sub", "para", "note", "caption", "goal"):
            getattr(b, t)(blk["text"], **_kw(blk, "text"))
        elif t == "bullets":
            b.bullets(blk["items"], **_kw(blk, "items"))
        elif t == "page_break":
            b.page_break()
        elif t == "page":
            b.page(blk["n"])
        elif t == "table":
            b.table(blk["cols"], blk["header"], _pairs(blk["rows"]),
                    **_kw(blk, "cols", "header", "rows"), caption=blk.get("caption"))
        elif t == "keyvalue":
            b.keyvalue(_pairs(blk["pairs"]), **_kw(blk, "pairs"))
        elif t == "callout":
            b.callout(blk["label"], blk["text"], **_kw(blk, "label", "text"))
        elif t == "org":
            b.org(tuple(blk["top"]), _pairs(blk["children"]), **_kw(blk, "top", "children"))
        elif t == "swot":
            b.swot(*[blk.get(k, blk.get(k.upper(), ())) for k in _SWOT], **_kw(blk, "S", "W", "O", "T"))
        elif t == "gantt":
            kw = _kw(blk, "months", "rows")
            # [분류, 추진 내용, [달]] 행은 분류 칸이 있어야 한다. cat_w가 없으면
            # 엔진이 '추진 내용'을 달 목록으로 읽으므로 기본 너비를 준다.
            if "cat_w" not in kw and any(len(r) >= 3 and isinstance(r[2], list) for r in blk["rows"]):
                kw["cat_w"] = 24.0
            b.gantt(blk["months"], _pairs(blk["rows"]), caption=blk.get("caption"), **kw)
        elif t in ("cycle", "flow"):
            getattr(b, t)(_pairs(blk["steps"]), **_kw(blk, "steps"))
        elif t == "roadmap":
            b.roadmap(_pairs(blk["phases"]), **_kw(blk, "phases"))
        elif t in ("cards", "pyramid", "matrix", "venn", "chevrons", "funnel", "stack", "pillars", "bars"):
            getattr(b, t)(_pairs(blk["items"]), **_kw(blk, "items"))
        elif t == "sheet_head":
            b.sheet_head(blk["kind"], blk["title"], **_kw(blk, "kind", "title"))
        elif t == "step_head":
            b.step_head(blk["num"], blk["title"], **_kw(blk, "num", "title"))
        elif t == "work_table":
            b.work_table(blk["header"], **_kw(blk, "header"))
        elif t == "thinking_frame":
            b.thinking_frame(**_kw(blk))
        elif t == "passage":
            b.passage(blk.get("text", ""), **_kw(blk, "text"))
        elif t == "question":
            b.question(blk["num"], blk["text"], **_kw(blk, "num", "text"))
        elif t == "write_area":
            b.write_area(**_kw(blk))
        elif t == "colchart":
            b.colchart(blk["labels"], blk["series"], **_kw(blk, "labels", "series"))
        elif t == "mermaid":
            import mermaid_hwpx
            try:
                info = mermaid_hwpx.render(b, raw)
            except mermaid_hwpx.MermaidError as e:
                raise SystemExit(f"block {i} \"mermaid\": {e}") from None
            MERMAID_NOTES.append({"block": i, **info})
        if cap_after:
            b.caption(cap_after)
    return b


def main():
    argv = sys.argv[1:]
    if argv in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    if argv == ["--parts"]:
        for name, (sig, doc) in sorted(parts().items()):
            print(f"{name}{sig}\n    {doc}" if doc else f"{name}{sig}")
        return
    toc_pages = "--toc-pages" in argv
    argv = [a for a in argv if a != "--toc-pages"]
    given = None
    if "-o" in argv:
        i = argv.index("-o")
        if i + 1 >= len(argv):
            sys.exit("-o 뒤에 만들 파일 이름이 필요합니다. 예: hwpx_diagrams.py spec.json -o 결과.hwpx")
        given = argv[i + 1]
        del argv[i:i + 2]
    elif len(argv) == 2:
        given = argv.pop()
    if len(argv) != 1 or (argv[0].startswith("-") and argv[0] != "-"):
        sys.exit(__doc__)
    if given is not None and not given.lower().endswith(".hwpx"):
        sys.exit(f"만들 파일은 .hwpx 여야 합니다: {given}")
    src = argv[0]
    spec = json.loads(sys.stdin.read() if src == "-" else open(src, encoding="utf-8").read())
    toc_pages = toc_pages or bool(spec.get("toc_pages"))
    if given is not None and isinstance(spec, dict):
        spec["output"] = given                           # 명령에 적은 이름이 명세의 output 보다 먼저다
    out = spec.get("output")
    if not out:
        sys.exit('만들 파일 이름이 없습니다. 명세에 "output": "결과.hwpx" 를 넣거나 hwpx_diagrams.py spec.json 결과.hwpx 로 부르세요.')
    problems = spec_problems(spec)
    if problems:
        print("명세에 문제가 있어 만들지 않았습니다:", file=sys.stderr)
        for line in problems:
            print("  - " + line, file=sys.stderr)
        sys.exit(2)

    def build_and_save():
        return build(spec).save(out)

    report = {"output": out}
    if toc_pages:
        import toc_pages as tp
        report.update(tp.fill(build_and_save, out))
    else:
        build_and_save()
    if MERMAID_NOTES:
        report["mermaid"] = list(MERMAID_NOTES)
    report.update({"lint": "skipped" if spec.get("lint") is False else "OK", "lint_output": ""})
    if spec.get("lint") is not False:
        lint = os.path.join(HERE, "gosu", "tools", "lint_hwpx.py")
        # lint 도구는 UTF-8로 쓴다(utf8io). 지역 코드 페이지가 아니라 UTF-8로 읽어야 Windows에서 깨지지 않는다.
        r = subprocess.run([sys.executable, lint, out], capture_output=True, encoding="utf-8",
                           errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        report["lint_output"] = ((r.stdout or "") + (r.stderr or "")).strip()
        report["lint"] = "OK" if report["lint_output"].rstrip().endswith("OK") else "FAIL"
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    main()
