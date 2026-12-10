#!/usr/bin/env python3
"""fill_hwpx.py - fill blanks in an existing .hwpx, preserving all formatting.

Runs in the workspace box (python3 + lxml). Never overwrites the input.

Usage:
  python3 fill_hwpx.py INPUT.hwpx REPLACEMENTS.json OUTPUT.hwpx

REPLACEMENTS JSON: [["○○기관", "oo초등학교"], ["2026.  ○. ○.", "2026. 12. 10."], ...]

Replacement works on the concatenated text of each paragraph (so it also
matches text split across runs); the new text is written back into the
paragraph's first run, keeping that run's formatting. Prints a JSON report
of how many paragraphs each replacement matched, so unfilled placeholders
can be reported back.
"""
import json, sys, zipfile
from lxml import etree

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def fill_section(data, replacements, counts):
    root = etree.fromstring(data)
    changed = False
    for p in root.iter(f"{{{HP}}}p"):
        ts = list(p.iter(f"{{{HP}}}t"))
        if not ts:
            continue
        joined = "".join(t.text or "" for t in ts)
        new = joined
        for i, (old, repl) in enumerate(replacements):
            if old in new:
                new = new.replace(old, repl)
                counts[i] += 1
        if new != joined:
            ts[0].text = new
            for t in ts[1:]:
                t.text = None
            changed = True
    if not changed:
        return data
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>' + etree.tostring(root)


def main():
    inp, repl_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    if inp == out:
        sys.exit("output must differ from input (original is never overwritten)")
    replacements = json.loads(open(repl_path, encoding="utf-8").read())
    counts = [0] * len(replacements)
    with zipfile.ZipFile(inp) as zin, zipfile.ZipFile(out, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("Contents/section") and item.filename.endswith(".xml"):
                data = fill_section(data, replacements, counts)
            compress = zipfile.ZIP_STORED if item.filename == "mimetype" else zipfile.ZIP_DEFLATED
            zout.writestr(item, data, compress_type=compress)
    print(json.dumps({"output": out, "matches": {r[0]: c for r, c in zip(replacements, counts)}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
