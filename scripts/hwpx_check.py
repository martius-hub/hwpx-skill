#!/usr/bin/env python3
"""hwpx_check.py - run the inspection suite on a .hwpx (or .txt) file.

Runs in the workspace box (python3 + lxml; Pillow adds photo-GPS detection).

Usage:
  python3 hwpx_check.py FILE.hwpx [--letter] [--only structure,layout,numbers,privacy,official]

Checks:
  structure  nested tables, narrow cells, oversized images, shape-text overflow
  layout     layout_lint.py: deep cell merges, runs of blank paragraphs, Hancom-only fonts,
             long tables without a repeated header row (hints; never fails the structure check)
  numbers    headcount/percent consistency, table totals, unfilled ○○ placeholders
  privacy    resident-ID patterns, phone numbers, emails, names with class info,
             birthdates, addresses, GPS data left in embedded photos
  official   official-doc notation: item-marker order, date/time/amount notation
             (--letter also checks 금액 한글 병기, 붙임, 끝. for official letters)

Findings are review hints, not verdicts; a person makes the final call.
The checks run inside this process (one Python start-up instead of one per check);
each still behaves as if called from the command line.
"""
import contextlib
import io
import os
import runpy
import sys
import traceback

from hwpx_common import utf8_stdio

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "gosu", "tools")

CHECKS = [
    ("structure", "lint_hwpx.py", False),
    ("layout", os.path.join(HERE, "layout_lint.py"), False),
    ("numbers", "check_numbers.py", False),
    ("privacy", "check_privacy.py", False),
    ("official", "check_official.py", True),
]


def run_check(script, argv):
    """gosu/tools의 점검 도구를 이 프로세스 안에서 명령줄로 부른 것처럼 실행하고 화면 출력(stdout·stderr)을 돌려준다."""
    path = os.path.join(TOOLS, script)
    buf = io.StringIO()
    saved_argv, saved_path = sys.argv, list(sys.path)
    sys.argv = [path, *argv]
    sys.path.insert(0, TOOLS)
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                runpy.run_path(path, run_name="__main__")
            except SystemExit as e:      # sys.exit("메시지")는 명령줄에서처럼 메시지를 남긴다
                if e.code is not None and not isinstance(e.code, int):
                    print(e.code, file=sys.stderr)
            except Exception:      # 한 도구가 죽어도 나머지 점검은 계속한다(따로 실행하던 때와 같다)
                traceback.print_exc()
    finally:
        sys.argv = saved_argv
        sys.path[:] = saved_path
    return buf.getvalue()


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    args = list(sys.argv[1:])
    letter = "--letter" in args
    only = None
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--only="):
            only = a.split("=", 1)[1].split(",")
            args.pop(i)
        elif a == "--only" and i + 1 < len(args):
            only = args[i + 1].split(",")
            del args[i:i + 2]
        else:
            i += 1
    src = next((a for a in args if not a.startswith("--")), None)
    if not src:
        sys.exit(__doc__)
    if not os.path.exists(src):
        sys.exit(f"파일이 없습니다: {src}")

    ran, failed = [], []
    is_hwpx = src.lower().endswith(".hwpx")
    if is_hwpx:
        import zip_gate
        try:
            zip_gate.guard(src)          # 점검 도구들이 zip을 직접 열기 전에 압축 폭탄·이상한 파트를 거른다
        except zip_gate.UnsafeArchive as e:
            print("열지 않았습니다(안전하지 않은 zip):", "; ".join(e.problems))
            sys.exit(1)
    for name, script, takes_letter in CHECKS:
        if only and name not in only:
            continue
        if name in ("structure", "layout") and not is_hwpx:
            continue      # 구조 점검은 .hwpx 패키지에만
        out = run_check(script, [src, *(["--letter"] if takes_letter and letter else [])]).strip()
        ran.append(name)
        print(f"##### {name} ({script}) #####")
        print(out)
        print()
        if name == "structure" and not out.rstrip().endswith("OK"):
            failed.append(name)
    summary = "요약: 실행 " + ", ".join(ran)
    if is_hwpx:
        summary += " | 구조 점검 " + ("실패" if failed else "통과")
    print(summary)


if __name__ == "__main__":
    utf8_stdio()
    main()
