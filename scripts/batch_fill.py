#!/usr/bin/env python3
"""명단(CSV·JSONL·JSON)의 한 줄마다 양식(.hwpx)을 채워 문서를 여러 부 만든다 (표준 라이브러리만 사용).

  python3 batch_fill.py 양식.hwpx 명단.csv 출력폴더 --map 틀.json
                        [--tool cells|fields|text] [--name "${성명}_신청서"] [--qa] [--mask-values]
                        [--allow-unmatched] [--force]

- 틀.json 은 채우기 도구 하나의 입력과 같은 모양이고, 글 안의 ${열이름} 을 줄마다 명단 값으로 바꾼다.
    cells  (fill_cells_hwpx.py fill):  {"cells": {"S0.T1.R0.C1": "${성명}"}, "replace": {"○○○": "${성명}"}}
    fields (fill_fields_hwpx.py fill): {"성명": "${성명}", "소속": "${학교} ${학년}학년"}
    text   (fill_hwpx.py):             [["○○기관", "${기관}"], {"find": "○○○", "replace": "${성명}", "occurrence": 0}]
  --tool 을 빼면 틀 모양으로 고른다(목록이면 text, replace·cells·rows·checkboxes 키가 있으면 cells,
  그 밖의 객체는 fields). ${열} 은 키에도 쓸 수 있다. 글 그대로 $ 를 쓰려면 $$.
- 명단: .csv(첫 줄이 열 이름, UTF-8 또는 엑셀의 CP949), .jsonl(한 줄에 객체 하나), .json(객체 목록).
- 만들기 전에 모든 줄을 검사한다. 명단에 없는 열을 틀이 쓰면 아무것도 만들지 않고 exit 2.
- 파일 이름: --name 의 ${열} 을 채워 쓴다(기본 "001", "002" …). 파일 이름에 못 쓰는 글자는 _ 로 바꾸고,
  겹치면 뒤에 -2, -3 을 붙인다. 출력 폴더에 같은 파일이 이미 있으면 만들지 않고 exit 2(--force 로 덮어씀).
- 줄마다 채우기 도구를 따로 부른다. 한 줄이 실패해도 나머지는 계속하고, 결과 JSON 에 줄마다 ok·exit 를 적는다.
  --qa 를 주면 만든 문서마다 qa_hwpx.py --origin 양식.hwpx 를 돌려 qa_ok·qa_errors·placeholders 를 더한다.
- --mask-values 는 채우기 도구에 넘기고, 결과 JSON 에는 도구 출력 대신 글자 수만 적는다(개인정보 명단).
  파일 이름에 이름을 넣으면 그 이름은 결과에 남으니 --name 을 빼거나 번호 열을 쓴다.
- --allow-unmatched 는 text·fields 도구에 넘긴다(문서에 없는 키가 있어도 저장).
- 모두 성공하면 exit 0, 한 부라도 실패하면 exit 1.

결과(JSON): {"ok", "tool", "total", "written", "failed", "items": [{"row", "output", "ok", "exit", ...}]}
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile

from hwpx_common import utf8_stdio

TOOLS = os.path.dirname(os.path.abspath(__file__))
COMMANDS = {"cells": ("fill_cells_hwpx.py", "fill"), "fields": ("fill_fields_hwpx.py", "fill"),
            "text": ("fill_hwpx.py", None)}
PLACE = re.compile(r"\$\$|\$\{([^{}]+)\}")
BAD_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
OUTPUT_LIMIT = 2000


def load_rows(path):
    low = path.lower()
    if low.endswith(".jsonl"):
        rows = []
        with open(path, encoding="utf-8-sig") as f:
            for n, line in enumerate(f, 1):
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except ValueError as e:
                        sys.exit(f"{path} {n}번째 줄이 JSON 이 아닙니다: {e}")
    elif low.endswith(".json"):
        with open(path, encoding="utf-8-sig") as f:
            rows = json.load(f)
        if not isinstance(rows, list):
            sys.exit(f"{path}: 객체 목록([{{...}}, ...])이어야 합니다")
    elif low.endswith((".csv", ".tsv")):
        raw = open(path, "rb").read()
        for enc in ("utf-8-sig", "cp949"):      # 엑셀이 저장한 한글 CSV 는 CP949 가 흔하다
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            sys.exit(f"{path}: UTF-8 도 CP949 도 아닌 글자 코드입니다. UTF-8 로 저장해 주세요")
        reader = csv.DictReader(text.splitlines(), delimiter="\t" if low.endswith(".tsv") else ",")
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items() if k is not None} for r in reader]
    else:
        sys.exit("명단은 .csv, .tsv, .jsonl, .json 가운데 하나여야 합니다")
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            sys.exit(f"명단 {i}번째 줄이 객체({{열: 값}})가 아닙니다")
    if not rows:
        sys.exit("명단이 비었습니다")
    return rows


def fill_template(obj, row, missing):
    """틀 안 모든 글(키 포함)의 ${열} 을 줄 값으로. 없는 열은 missing 에 모은다."""
    if isinstance(obj, str):
        def sub(m):
            if m.group(0) == "$$":
                return "$"
            key = m.group(1).strip()
            if key not in row:
                missing.add(key)
                return ""
            v = row[key]
            return "" if v is None else str(v)
        return PLACE.sub(sub, obj)
    if isinstance(obj, list):
        return [fill_template(x, row, missing) for x in obj]
    if isinstance(obj, dict):
        return {fill_template(k, row, missing): fill_template(v, row, missing) for k, v in obj.items()}
    return obj


def guess_tool(template):
    if isinstance(template, list):
        return "text"
    if isinstance(template, dict) and set(template) & {"replace", "cells", "rows", "checkboxes", "overwrite"}:
        return "cells"
    return "fields"


def file_name(pattern, row, index, used):
    missing = set()
    name = fill_template(pattern, row, missing) if pattern else f"{index:03d}"
    name = BAD_NAME.sub("_", name).strip(" .") or f"{index:03d}"
    if not name.lower().endswith(".hwpx"):
        name += ".hwpx"
    base, n = name[:-5], 2
    while name.lower() in used:
        name, n = f"{base}-{n}.hwpx", n + 1
    used.add(name.lower())
    return name, missing


def run(script, *args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run([sys.executable, os.path.join(TOOLS, script), *map(str, args)],
                           capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"{e.__class__.__name__}: {e}"
    return r.returncode, (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()


def parse_args(argv):
    opts = {"map": None, "tool": None, "name": None, "qa": False, "mask_values": False,
            "allow_unmatched": False, "force": False}
    files, it = [], iter(argv)
    for a in it:
        if a in ("--map", "--tool", "--name"):
            v = next(it, None)
            if v is None:
                sys.exit(f"{a} 뒤에 값이 필요합니다.\n\n" + __doc__)
            opts[a[2:]] = v
        elif a in ("--qa", "--mask-values", "--allow-unmatched", "--force"):
            opts[a[2:].replace("-", "_")] = True
        elif a.startswith("--"):
            sys.exit(f"알 수 없는 옵션: {a}\n\n" + __doc__)
        else:
            files.append(a)
    if len(files) != 3 or not opts["map"]:
        sys.exit(__doc__)
    if opts["tool"] and opts["tool"] not in COMMANDS:
        sys.exit("--tool 은 cells, fields, text 가운데 하나입니다")
    return files, opts


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    (form, roster, outdir), o = parse_args(sys.argv[1:])
    if not os.path.isfile(form):
        sys.exit(f"양식 파일이 없습니다: {form}")
    with open(o["map"], encoding="utf-8-sig") as f:
        template = json.load(f)
    tool = o["tool"] or guess_tool(template)
    rows = load_rows(roster)

    # 1) 만들기 전에 모든 줄 검사: 없는 열, 파일 이름, 이미 있는 파일
    plans, problems, used = [], [], set()
    for i, row in enumerate(rows, 1):
        missing = set()
        data = fill_template(template, row, missing)
        name, name_missing = file_name(o["name"], row, i, used)
        missing |= name_missing
        if missing:
            problems.append(f"{i}번째 줄: 명단에 없는 열 {', '.join(sorted(missing))}")
        out = os.path.join(outdir, name)
        if os.path.exists(out) and not o["force"]:
            problems.append(f"{i}번째 줄: 이미 있는 파일 {out} (--force 로 덮어씀)")
        if os.path.abspath(out) == os.path.abspath(form):
            problems.append(f"{i}번째 줄: 출력이 양식 파일과 같습니다")
        plans.append((i, data, out))
    if problems:
        cols = sorted({k for r in rows for k in r})
        print(json.dumps({"ok": False, "tool": tool, "total": len(rows), "written": 0,
                          "problems": problems[:50], "columns": cols}, ensure_ascii=False, indent=2))
        return 2
    os.makedirs(outdir, exist_ok=True)

    # 2) 줄마다 채우기
    script, sub = COMMANDS[tool]
    items = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, data, out in plans:
            if o["force"] and os.path.exists(out):
                os.remove(out)
            mp = os.path.join(tmp, f"map{i}.json")
            with open(mp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            args = ([sub] if sub else []) + ([form, out, mp] if sub else [form, mp, out])
            if o["mask_values"]:
                args.append("--mask-values")
            if o["allow_unmatched"] and tool in ("text", "fields"):
                args.append("--allow-unmatched")
            code, output = run(script, *args)
            item = {"row": i, "output": out, "ok": code == 0 and os.path.isfile(out), "exit": code}
            if not item["ok"]:
                item["tool_output"] = (f"[가림 {len(output)}자]" if o["mask_values"]
                                       else output[:OUTPUT_LIMIT])
            elif o["qa"]:
                qcode, qout = run("qa_hwpx.py", out, "--origin", form)
                try:
                    q = json.loads(qout[qout.index("{"):]) if "{" in qout else {}
                except ValueError:
                    q = {}
                item["qa_ok"] = qcode == 0
                item["qa_errors"] = q.get("errors", []) if q else [qout[:OUTPUT_LIMIT]]
                item["placeholders"] = len(q.get("placeholders", []))
                if o["mask_values"]:
                    item["qa_errors"] = [f"[가림 {len(e)}자]" for e in item["qa_errors"]]
            items.append(item)

    failed = [x["row"] for x in items if not x["ok"] or x.get("qa_ok") is False]
    report = {"ok": not failed, "tool": tool, "form": form, "total": len(rows),
              "written": sum(1 for x in items if x["ok"]), "failed": failed, "items": items}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
