#!/usr/bin/env python3
"""hwpx_check.py - run the inspection suite on a .hwpx (or .txt) file.

Runs in the workspace box (python3 + lxml; Pillow adds photo-GPS detection).

Usage:
  python3 hwpx_check.py FILE.hwpx [--letter] [--only structure,numbers,privacy,official]

Checks:
  structure  nested tables, narrow cells, oversized images, shape-text overflow
  numbers    headcount/percent consistency, table totals, unfilled ○○ placeholders
  privacy    resident-ID patterns, phone numbers, emails, names with class info,
             birthdates, addresses, GPS data left in embedded photos
  official   official-doc notation: item-marker order, date/time/amount notation
             (--letter also checks 금액 한글 병기, 붙임, 끝. for official letters)

Findings are review hints, not verdicts; a person makes the final call.
"""
import os
import subprocess
import sys

from hwpx_common import utf8_stdio

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "gosu", "tools")

CHECKS = [
    ("structure", "lint_hwpx.py", False),
    ("numbers", "check_numbers.py", False),
    ("privacy", "check_privacy.py", False),
    ("official", "check_official.py", True),
]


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
    for name, script, takes_letter in CHECKS:
        if only and name not in only:
            continue
        if name == "structure" and not is_hwpx:
            continue      # 구조 점검은 .hwpx 패키지에만
        cmd = [sys.executable, os.path.join(TOOLS, script), src]
        if takes_letter and letter:
            cmd.append("--letter")
        # 점검 도구는 UTF-8로 출력하므로(utf8io) 지역 코드 페이지가 아니라 UTF-8로 읽는다
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        out = (r.stdout + r.stderr).strip()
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
