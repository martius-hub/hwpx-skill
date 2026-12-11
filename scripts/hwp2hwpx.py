#!/usr/bin/env python3
"""hwp2hwpx.py - convert a legacy .hwp (5.0) form to .hwpx before filling it.

Runs in the workspace box. Needs: pip install python-hwpx

Usage:
  python3 hwp2hwpx.py INPUT.hwp [OUTPUT.hwpx] [--force]

- If the output .hwpx already exists, it stops without overwriting;
  pass --force to overwrite it.
- Distribution-locked or password-protected .hwp files cannot be converted;
  ask the user to save as HWPX from Hangul instead.
- Open the converted file in Hangul once to confirm it looks the same.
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
    r = subprocess.run([sys.executable, os.path.join(HERE, "gosu", "tools", "hwp2hwpx.py")] + sys.argv[1:])
    sys.exit(r.returncode)
