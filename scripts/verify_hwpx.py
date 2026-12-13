#!/usr/bin/env python3
"""verify_hwpx.py - confirm a .hwpx is a valid package and dump its text.

Standard library only (no lxml needed). Exit 0 when valid, 1 otherwise.

Usage:
  python3 verify_hwpx.py FILE.hwpx
"""
import sys, zipfile
import xml.etree.ElementTree as ET

from hwpx_common import t_preview_text, utf8_stdio

REQUIRED = ["mimetype", "Contents/content.hpf", "Contents/header.xml", "Contents/section0.xml"]
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    errors = []
    try:
        z = zipfile.ZipFile(path)
    except Exception as e:
        sys.exit(f"NOT A VALID HWPX: cannot open as zip: {e}")
    bad = z.testzip()
    if bad:
        errors.append(f"corrupt zip entry: {bad}")
    names = z.namelist()
    for req in REQUIRED:
        if req not in names:
            errors.append(f"missing required part: {req}")
    if names and names[0] == "mimetype":
        if z.read("mimetype") != b"application/hwp+zip":
            errors.append("mimetype content is wrong")
        if z.infolist()[0].compress_type != zipfile.ZIP_STORED:
            errors.append("mimetype must be stored uncompressed (ZIP_STORED)")
    else:
        errors.append("mimetype must be the first zip entry")
    text_count = 0
    first_lines, last_lines = [], []
    for name in names:
        if name.endswith(".xml") or name.endswith(".hpf"):
            try:
                root = ET.fromstring(z.read(name))
            except Exception as e:
                errors.append(f"unparseable XML in {name}: {e}")
                continue
            if name.startswith("Contents/section"):
                for t in root.iter(f"{{{HP}}}t"):
                    text = t_preview_text(t)      # 묶음 빈칸·탭 뒤 글까지
                    if text.strip():
                        text_count += 1
                        if len(first_lines) < 3:
                            first_lines.append(text)
                        last_lines = (last_lines + [text])[-3:]
    z.close()
    if errors:
        print("NOT A VALID HWPX:")
        for e in errors:
            print(" -", e)
        sys.exit(1)
    print(f"VALID HWPX: {path}")
    print(f"text runs: {text_count}")
    print("first:", " | ".join(first_lines))
    print("last:", " | ".join(last_lines))


if __name__ == "__main__":
    utf8_stdio()
    main()
