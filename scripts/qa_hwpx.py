#!/usr/bin/env python3
"""qa_hwpx.py - 만든·채운 .hwpx를 한 번에 검증하고 JSON 보고서 하나로 알려 준다.

사용:
  python3 qa_hwpx.py FILE.hwpx [--origin 원본.hwpx] [--official] [--letter] [--review]
                     [--writing] [--render 출력폴더] [--expected-pages N] [--highlight 글 ...]
                     [--forbid 글 ...] [--forbid-file 목록.json] [--ai-friendly] [--no-png] [--all-holes]
                     [--source-pdf 원본.pdf]

필수 검증(실패하면 ok=false, exit 1):
  verify   verify_hwpx.py   zip·mimetype(맨 앞, 무압축)·필수 파트·XML 파싱
  check    check_hwpx.py    서식 번호 참조·표 칸 수, --origin 을 주면 글자 말고 바뀐 구조가 없는지
  forbid   residue_check.py --forbid 를 줄 때만: 남으면 안 되는 글(작년 연도·전임자 이름·이전 사업명)이
                            본문·표·머리말·꼬리말·누름틀·문서 정보·미리보기 글 어디에도 없는지

선택 점검(참고용, ok 에 영향 없음 — 사람이 판단할 힌트):
  (늘)        residue_check.py 잔존 예시(□□, OOO, (예시), YYYY). 결과의 residue 항목
  --origin    form_review.py 채운 양식의 남은 빈칸: 필수 칸(* 범례·"필수")·직접 기입 칸(서명·날인)·그 밖의 빈칸,
              원본에서 비어 있던 서명·날인 칸에 글이 들어간 곳(personal_filled). 결과의 form 항목
              drift_check.py 글이 길어져 늘어난 줄·커지는 표 행·더 생길 쪽(page_spill). 결과의 drift 항목
  --source-pdf P  pdf_compare.py PDF 원본에서 옮긴 문서의 글자 대조: 원본에 있고 결과에 없는 글자(missing),
              결과에만 있는 글자(extra). --render 도 주면 쪽 수와, 쪽 나눔이 같을 때 쪽별 차이도 본다.
              PyMuPDF 가 필요하다. 없으면 통과가 아니라 tool_error 로 알린다. --origin(.hwpx 원본)과 다른 옵션이다
  --official  gonmun_lint.py 공문서 표기 검수(2025 편람, 요일·금액 한글 병기·맞춤법·외래어 포함)
  --letter    --official 과 함께: 시행문(기안문) 전용 규칙도 본다(hwpx_check official --letter).
              --review 도 주면 별도 항목(official-letter) 없이 review 항목의 official 점검이 --letter 로 돈다
  --review    hwpx_check.py 구조·수치·개인정보·공문 표기 점검(lxml 필요),
              number_lint.py 본문 수치 ↔ 표 수치 대조
  --official·--review·--writing 가운데 하나라도 주면 budget_lint.py 산출근거 식·표 합계 재계산도 한 번 돈다(budget 항목)
  --ai-friendly  layout_lint.py --ai-friendly: 행정안전부 「인공지능(AI) 친화적 문서 작성」 핵심 원칙(2026. 8.)에
              맞춰 보고서의 표 안의 표·표 제목·제목 꾸미기 표·기간 줄임말을 본다(보고서·계획서용).
              결과의 advisory 항목 이름은 ai-friendly
  --writing   slop_lint.py 윤문(AI 문체 상투어), logic_lint.py 구성(배경→방안→일정·기대효과 목표치).
              보고서·계획서에 쓴다. 기안문·통지문은 구성 규칙이 거의 걸리지 않는다
  --render D  render_hwpx.py 쪽별 그림을 D 에 만든다(Node.js 18+ 필요). 그림은 직접 눈으로 본다.
              모든 쪽을 한 장에 모은 D/pages-grid.png 도 만든다(Pillow 필요). 먼저 이 한 장으로
              쪽 배치·빈 공간·표 넘침을 훑고, 이상한 쪽만 쪽별 그림으로 자세히 본다.
  --no-png    --render 와 함께: 쪽 PNG·쪽 모음 그림 없이 SVG·pages.html·page_review(쪽 채움·아래 빈 곳·꼬리 줄)만
              만든다(빠른 중간 확인). 마지막 확인은 이것 없이 한다.
  --all-holes 빈자리가 40개를 넘어도 holes 에 모두 싣는다(기본은 앞의 40개와 전체 수 holes_total)
  --highlight T  --render 와 함께: 쪽 그림에서 글 T 를 형광펜으로 칠한다(여러 번 줄 수 있다).
              채운 값·고친 문구를 찾아 보기 쉽게 한다. 결과의 render 항목 highlights 에 찾은 수·쪽.

표준 라이브러리만 쓴다(선택 점검이 부르는 도구는 각자의 의존성이 필요하다).
출력: {"file", "ok", "todo": [고칠 것], "errors": [check 오류], "holes_total": 빈자리 수,
       "holes": [{"address", "block", "text"}], "alt_text": [설명을 확인할 그림·도형],
       "forbidden": [남은 금지어], "residue": [남은 예시 값], "required": [...], "advisory": [...]}
각 항목: {"name", "ok", "exit", "output"}; 도구가 없거나 실행하지 못하면 "error".

todo: 선택 점검(advisory) 안에서 전달 전에 고치거나 사용자에게 꼭 알려야 할 것만 위로 모은 목록이다.
  ok 는 바꾸지 않는다. 항목 {"source": 점검 이름, "rule", "message", "suggest"?, "address"?}.
  모으는 것: severity 가 error 인 지적(표기·예산 합계·윤문·구성 등), 렌더의 table_overflow(잘린 표 행),
  양식의 남은 필수 칸(form_required)·본인이 쓸 칸에 들어간 글(personal_filled), 쪽이 늘어남(page_spill),
  돌리지 못한 점검(tool_error: 패키지 없음, 도구가 멈춤, 렌더 실패·쪽 그림을 못 만듦),
  --expected-pages 와 다른 쪽 수(page_count), --source-pdf 원본에서 빠진 글자(source_missing)·다른 쪽 수
  (source_page_count)·글자층이 없어 견주지 못한 쪽(source_no_text), 변경 추적 기록이 남음(track_changes). 사용자가 준 문장에서 나온 지적이면 고치지 말고 알리기만 한다.
  --render 폴더는 새 폴더나 빈 폴더여야 한다. 비어 있지 않으면 그리지 않고(있던 파일은 그대로 둔다)
  tool_error 로 알린다. 그때 폴더에 있는 쪽 그림은 이번 결과가 아니다.
holes: 채울 빈자리(○○, 그리고 "2027. ○. ○."·"(○)"·"○박 ○일"·"○시"·"○명"처럼 날짜·요일·
  기간·시각·단위 자리의 한 글자 ○. 글머리표 ○와 표 칸의 ○ 표시는 뺀다)를 블록 주소(S0.P3 문단, S0.T1.R2.C1 표 칸)와 함께 낸다(.hwpx 만).
  머리말·꼬리말·각주의 빈자리는 주소 없이 "block": "other". 40개까지만 싣고(--all-holes 면 모두) 전체 수는 holes_total.
  "채울 곳 목록"을 만들거나 fill_cells_hwpx.py fill 의 "cells" 에 그대로 넣을 때 쓴다.
"""
import json
import os
import re
import subprocess
import sys

import zip_gate
from hwpx_common import has_placeholder, track_changes, utf8_stdio
from pua import map_pua

TOOLS = os.path.dirname(os.path.abspath(__file__))
OUTPUT_LIMIT = 4000


def _crash_reason(out, code):
    """JSON 보고서를 못 낸 도구의 출력에서 실행 실패 이유. 실패가 아니면 None.
    hwpx_check.py 는 안에서 부른 점검이 죽어도 나머지를 돌리고 exit 0 으로 끝나므로 Traceback 도 본다."""
    reasons, section, lines = [], "", out.splitlines()
    for i, line in enumerate(lines):
        head = re.match(r"##### (\S+) \(", line)
        if head:
            section = head.group(1) + ": "
        elif line.startswith("Traceback (most recent call last)"):
            last = next((x.strip() for x in lines[i + 1:] if x and not x[0].isspace()), line)
            reasons.append(section + last)
    if not reasons and code:
        reasons.append(next((x.strip() for x in reversed(lines) if x.strip()), f"exit {code}"))
    return "; ".join(dict.fromkeys(reasons))[:300] or None


def run_tool(name, script, *args):
    cmd = [sys.executable, os.path.join(TOOLS, script), *map(str, args)]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace",
                           env=env, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"name": name, "ok": False, "exit": None, "error": f"{e.__class__.__name__}: {e}"}
    out = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
    entry = {"name": name, "ok": r.returncode == 0, "exit": r.returncode}
    if r.stdout.lstrip().startswith(("{", "[")):
        try:
            entry["report"] = json.loads(r.stdout)
        except ValueError:
            pass
    if "report" not in entry:
        entry["output"] = out if len(out) <= OUTPUT_LIMIT else out[:OUTPUT_LIMIT] + "\n…(생략)"
    missing = re.search(r"No module named '?([\w.]+)", out)
    if missing:
        entry["error"] = f"필요한 패키지가 없습니다: {missing.group(1)}"
    elif "report" not in entry:
        reason = _crash_reason(out, r.returncode)
        if reason:
            entry["error"] = reason
    return entry


HOLES_LIMIT = 40
TODO_RENDER_CODES = {"table_overflow"}


def _walk_findings(node):
    """보고서 안의 지적 목록(dict 의 list)을 모두 훑는다."""
    if isinstance(node, dict):
        for v in node.values():
            yield from _walk_findings(v)
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, dict) and ("severity" in v or "code" in v):
                yield v
            else:
                yield from _walk_findings(v)


def _tool_failure(entry):
    """점검을 돌리지 못했으면 (이유, 고칠 방법), 돌았으면 None. 지적이 나와 ok=false 인 것은 실패가 아니다."""
    rep = entry.get("report")
    rep = rep if isinstance(rep, dict) else {}
    reason, suggest = entry.get("error") or rep.get("error"), None
    if entry["name"] == "render" and not reason:
        image_error = rep.get("image_error")
        if image_error:                                  # 쪽 SVG 는 있고 PNG 만 못 만들었다
            reason = f"쪽 그림(PNG)을 만들지 못함: {image_error.get('message')}"
        elif not rep.get("render_ok", rep.get("ok", entry.get("ok"))):
            reason = rep.get("message") or f"렌더 실패(exit {entry.get('exit')})"
        elif rep.get("page_images_status") == "not_run":
            reason = rep.get("message") or "쪽 그림(PNG)을 만들지 못함"
        if reason and "must be new or empty" in reason:
            reason = f"--render 폴더가 비어 있지 않아 그리지 않음. 폴더의 쪽 그림은 이번 결과가 아님 ({reason})"
            suggest = "새 폴더나 빈 폴더를 지정"
    return (reason, suggest) if reason else None


def add_source_pdf(add, rep):
    """PDF 원본 대조 결과에서 전달 전에 볼 것: 빠진 글자, 다른 쪽 수, 견주지 못한 쪽."""
    if rep.get("missing_total"):
        first = rep["missing"][0]
        add({"source": "source-pdf", "rule": "source_missing", "address": f"{first['page']}쪽" if first["page"] else None,
             "message": f"원본 PDF에 있는 글자 {rep['missing_chars']}자({rep['missing_total']}곳)가 결과에 없음",
             "match": first["text"], "suggest": "advisory 의 source-pdf 항목 missing 을 보고 채운다"})
    pages = rep.get("pages") or {}
    if pages.get("result") is not None and pages["result"] != pages.get("source"):
        add({"source": "source-pdf", "rule": "source_page_count",
             "message": f"쪽 수가 원본과 다름: 원본 {pages.get('source')}쪽, 렌더 {pages['result']}쪽"})
    if rep.get("pages_without_text"):
        add({"source": "source-pdf", "rule": "source_no_text",
             "message": "원본에서 글자층이 없어 견주지 못한 쪽: " + ", ".join(map(str, rep["pages_without_text"][:20]))
                        + ("…" if len(rep["pages_without_text"]) > 20 else ""),
             "suggest": "원본 쪽 그림과 눈으로 대조한다"})


def collect_todo(advisory):
    """advisory 에서 전달 전에 꼭 볼 것만 모은다(ok 는 바꾸지 않는다)."""
    todo, seen = [], set()

    def add(item):
        key = (item["source"], item.get("rule"), item.get("address"), item.get("message"))
        if key not in seen:
            seen.add(key)
            todo.append({k: v for k, v in item.items() if v not in (None, "")})

    for entry in advisory:
        name = entry["name"]
        failure = _tool_failure(entry)
        if failure:                    # 일부만 실패했으면(PNG 만 없음 등) 아래에서 나온 지적도 마저 모은다
            add({"source": name, "rule": "tool_error", "message": f"점검을 돌리지 못함: {failure[0]}",
                 "suggest": failure[1]})
        rep = entry.get("report")
        if not isinstance(rep, dict):
            continue
        if name == "form":
            for it in rep.get("required", []):
                add({"source": name, "rule": "form_required", "address": it.get("address"),
                     "message": f"남은 필수 칸: {it.get('label') or it.get('address')}"})
            for it in rep.get("personal_filled", []):
                add({"source": name, "rule": "personal_filled", "address": it.get("address"),
                     "message": f"본인이 직접 쓸 칸에 글이 들어감: {it.get('label') or it.get('address')}",
                     "suggest": "원본처럼 빈칸으로 되돌린다"})
            continue
        if name == "drift" and rep.get("page_spill"):
            add({"source": name, "rule": "page_spill",
                 "message": f"채운 글로 늘어난 높이 {rep.get('total_added_mm')}mm 가 마지막 쪽 남은 자리"
                            f" {rep.get('last_page_slack_mm')}mm 를 넘어 쪽이 늘어날 수 있음"})
            continue
        if name == "source-pdf":
            add_source_pdf(add, rep)
            continue
        if name == "render":
            count = rep.get("page_count_check") or {}
            if count.get("actual") is not None and count["actual"] != count.get("expected"):
                add({"source": name, "rule": "page_count",
                     "message": f"쪽 수가 다름: 기대 {count.get('expected')}쪽, 렌더 {count['actual']}쪽"})
            rep = rep.get("page_review") or {}
        for f in _walk_findings(rep):
            code = f.get("code")
            if f.get("severity") == "error" or code in TODO_RENDER_CODES:
                add({"source": name, "rule": f.get("rule") or f.get("type") or code,
                     "address": f.get("address") or (f"{f['page']}쪽" if f.get("page") else None),
                     "message": f.get("message"), "suggest": f.get("suggest"), "match": f.get("match")})
    return todo


def placeholder_holes(path, found):
    """빈자리(hwpx_common.has_placeholder)를 블록 주소와 함께. 표 행 줄이면 빈자리가 든 칸마다 하나씩.
    found(check_hwpx 가 찾은 빈자리 문단) 가운데 본문·표에 없는 것(머리말·꼬리말·각주)은 주소 없이 덧붙인다."""
    try:
        import doc_lines
        lines, addrs = doc_lines.lines_with_addresses(path)
    except Exception:                                  # 읽지 못하면 주소 없이(check 가 오류를 따로 낸다)
        lines, addrs = [], []
    holes, seen = [], []
    for line, info in zip(lines, addrs):
        if not info:
            continue
        if "address" in info:
            if has_placeholder(line):
                holes.append({"address": info["address"], "block": info["block"], "text": line.strip()[:60]})
                seen.append(line)
            continue
        for a, t in zip(info.get("cells", []), info.get("texts", [])):
            if a and has_placeholder(t):
                holes.append({"address": a, "block": "cell", "text": t.strip()[:60]})
                seen.append(t)
    known = re.sub(r"[\s\\]+", "", "\n".join(seen))       # 칸 글은 문단을 잇고 | 를 이스케이프한 글이다
    holes += [{"block": "other", "text": t.strip()[:60]} for t in dict.fromkeys(map(map_pua, found))
              if re.sub(r"[\s\\]+", "", t) not in known]
    return holes


def track_todo(path):
    """변경 추적 기록이 남은 문서면 todo 항목. 지운 글은 화면에 안 보여도 파일 안에 있어 받는 사람이 되살릴 수 있다."""
    try:
        with zip_gate.open_zip(path) as z:
            n = track_changes(z)
    except Exception:                                  # 읽지 못하는 파일은 verify 가 알린다
        return []
    if not any(n.values()):
        return []
    return [{"source": "track", "rule": "track_changes",
             "message": f"변경 추적 기록이 남아 있음: 넣은 곳 {n['insert']}, 지운 곳 {n['delete']}."
                        " 지운 글도 파일 안에 남아 받는 사람이 볼 수 있음",
             "suggest": "한글에서 변경 내용을 모두 적용하고 저장한 파일을 보낸다"}]


def compact_json(node, pad=""):
    """짧은 항목은 한 줄에 하나씩 적는 JSON. 들여쓰기로 늘어나는 글자를 줄인다."""
    flat = json.dumps(node, ensure_ascii=False)
    if not node or not isinstance(node, (dict, list)) or (pad and len(flat) <= 240):
        return flat
    inner = pad + " "
    if isinstance(node, dict):
        items = [f"{json.dumps(str(k), ensure_ascii=False)}: {compact_json(v, inner)}" for k, v in node.items()]
    else:
        items = [compact_json(v, inner) for v in node]
    a, b = "{}" if isinstance(node, dict) else "[]"
    return a + "\n" + ",\n".join(inner + x for x in items) + "\n" + pad + b


def parse_args(argv):
    opts = {"origin": None, "official": False, "letter": False, "review": False,
            "writing": False, "render": None, "expected_pages": None, "highlight": [], "forbid": [],
            "forbid_file": None, "ai_friendly": False, "no_png": False, "all_holes": False, "source_pdf": None}
    files = []
    it = iter(argv)
    for a in it:
        if a in ("--origin", "--render", "--expected-pages", "--highlight", "--forbid", "--forbid-file", "--source-pdf"):
            value = next(it, None)
            if value is None:
                sys.exit(f"{a} 뒤에 값이 필요합니다.\n\n" + __doc__)
            if a in ("--highlight", "--forbid"):
                opts[a[2:]].append(value)
            else:
                opts[a[2:].replace("-", "_")] = value
        elif a in ("--official", "--letter", "--review", "--writing", "--ai-friendly", "--no-png", "--all-holes"):
            opts[a[2:].replace("-", "_")] = True
        elif a.startswith("--"):
            sys.exit(f"알 수 없는 옵션: {a}\n\n" + __doc__)
        else:
            files.append(a)
    if len(files) != 1:
        sys.exit(__doc__)
    if opts["no_png"] and not opts["render"]:
        sys.exit("--no-png 는 --render 와 함께 씁니다.")
    if opts["highlight"] and not opts["render"]:
        sys.exit("--highlight 는 --render 와 함께 씁니다.")
    return files[0], opts


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    path, o = parse_args(sys.argv[1:])
    if not os.path.isfile(path):
        sys.exit(f"파일이 없습니다: {path}")
    if o["origin"] and not os.path.isfile(o["origin"]):
        sys.exit(f"원본 파일이 없습니다: {o['origin']}")
    if o["source_pdf"] and not os.path.isfile(o["source_pdf"]):
        sys.exit(f"PDF 원본 파일이 없습니다: {o['source_pdf']}")

    required = [run_tool("verify", "verify_hwpx.py", path),
                run_tool("check", "check_hwpx.py", path, *([o["origin"]] if o["origin"] else []), "--json")]
    forbid = [x for w in o["forbid"] for x in ("--forbid", w)]
    if o["forbid_file"]:
        forbid += ["--forbid-file", o["forbid_file"]]
    residue = run_tool("forbid" if forbid else "residue", "residue_check.py", path, *forbid)
    (required if forbid else []).append(residue)
    advisory = [] if forbid else [residue]
    if o["origin"]:
        advisory.append(run_tool("form", "form_review.py", path, "--origin", o["origin"]))
        advisory.append(run_tool("drift", "drift_check.py", path, "--origin", o["origin"]))
    if o["official"]:
        advisory.append(run_tool("official", "gonmun_lint.py", "--hwpx", path, "--format", "json"))
        if o["letter"] and not o["review"]:      # --review 가 있으면 그 안의 official 점검이 --letter 로 한 번만 돈다
            advisory.append(run_tool("official-letter", "hwpx_check.py", path, "--only", "official",
                                     "--letter"))
    if o["review"]:
        letter = ["--letter"] if o["official"] and o["letter"] else []
        advisory.append(run_tool("review", "hwpx_check.py", path, *letter))
    if o["review"] or o["writing"] or o["official"]:     # 합계가 틀린 문서가 나가지 않게 어느 점검에서든 한 번
        advisory.append(run_tool("budget", "budget_lint.py", path, "--json"))
    if o["review"]:
        advisory.append(run_tool("numbers", "number_lint.py", path, "--json"))
    if o["ai_friendly"]:
        advisory.append(run_tool("ai-friendly", "layout_lint.py", path, "--ai-friendly", "--json"))
    if o["writing"]:
        advisory.append(run_tool("slop", "slop_lint.py", path, "--json"))
        advisory.append(run_tool("logic", "logic_lint.py", path, "--json"))
    if o["render"]:
        extra = ["--expected-pages", o["expected_pages"]] if o["expected_pages"] else []
        for mark in o["highlight"]:
            extra += ["--highlight", mark]
        extra += ["--no-png"] if o["no_png"] else ["--grid"]
        advisory.append(run_tool("render", "render_hwpx.py", path, "--output-dir", o["render"], *extra))
    if o["source_pdf"]:
        rendered = o["render"] and (advisory[-1].get("report") or {}).get("render_ok")
        advisory.append(run_tool("source-pdf", "pdf_compare.py", path, o["source_pdf"],
                                 *(["--rendered", o["render"]] if rendered else [])))

    checked = required[1].get("report", {})
    holes = placeholder_holes(path, checked["placeholders"]) if checked.get("placeholders") else []
    alt_text = [f"{a['kind']}: {a['why']}" + (f" ('{a['text']}')" if a.get("text") else "")
                for a in checked.get("alt_text", [])]
    errors = list(checked.get("errors", []))
    if not checked and not required[1]["ok"]:       # JSON을 못 냈다(도구 오류 등): 받은 글을 그대로 오류로
        errors.append(required[1].get("error") or required[1].get("output", "check_hwpx 실행 실패"))
    ok = all(e["ok"] for e in required)
    found = residue.get("report", {})
    forbidden, residue_items = found.get("forbidden", []), found.get("residue", [])
    for rep in (checked, found):                    # 위로 올린 목록은 점검 보고서 안에 되풀이하지 않는다
        for key in ("placeholders", "alt_text", "forbidden", "residue"):
            rep.pop(key, None)
    report = {"file": path, "ok": ok, "todo": collect_todo(advisory) + track_todo(path), "errors": errors,
              "holes_total": len(holes), "holes": holes if o["all_holes"] else holes[:HOLES_LIMIT],
              "alt_text": alt_text, "forbidden": forbidden, "residue": residue_items,
              "required": required, "advisory": advisory}
    print(compact_json(report))
    return 0 if ok else 1


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
