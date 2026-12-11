#!/usr/bin/env python3
"""like_hwpx.py - write a new document in the exact style of a sample .hwpx.

Fonts, sizes, paragraph shapes, bullets, table style, margins and header are
taken from the sample; only the text is new. Use for "작년 보고서 모양으로",
"이 양식처럼" requests. Never overwrites the sample.

Runs in the workspace box (python3 + lxml).

Usage:
  python3 like_hwpx.py SAMPLE.hwpx --show                  # list the sample's paragraph kinds and fonts
  python3 like_hwpx.py SAMPLE.hwpx CONTENT.txt OUT.hwpx    # build OUT.hwpx in the sample's style

CONTENT.txt: one line = one paragraph; the leading marker picks the sample's
matching paragraph style:
  # 제목                         title paragraph
  > 2026. 12. 10.(목) 교무기획부  right-aligned meta line
  Ⅰ. 장 제목    1. 절 제목    가. 항 제목    1) 아래 항목
  □ ㅇ(○) - · ※ 붙임            same-marker sample paragraphs
  | 구분 | 신청(명) | 참여(명) |   table: first line is the header row
  (빈 줄)                          blank paragraph
  그 밖의 줄                        body paragraph
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        sys.exit(0)
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    args = [a for a in sys.argv[1:] if a != "--show"]
    if "--show" not in sys.argv and len(args) >= 3:
        sample, out = args[0], args[2]
        if os.path.realpath(sample) == os.path.realpath(out) or (
                os.path.exists(out) and os.path.exists(sample) and os.path.samefile(sample, out)):
            sys.exit("output must differ from the sample (the sample is never overwritten)")
    r = subprocess.run([sys.executable, os.path.join(HERE, "gosu", "tools", "like.py")] + sys.argv[1:])
    sys.exit(r.returncode)
