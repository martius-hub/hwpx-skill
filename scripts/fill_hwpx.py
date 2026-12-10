#!/usr/bin/env python3
"""fill_hwpx.py - fill blanks in an existing .hwpx, preserving all formatting.

Runs in the workspace box (python3 + lxml). Never overwrites the input.

Usage:
  python3 fill_hwpx.py INPUT.hwpx REPLACEMENTS.json OUTPUT.hwpx [--allow-unmatched]

REPLACEMENTS JSON: [["○○기관", "oo초등학교"], ["2026.  ○. ○.", "2026. 12. 10."], ...]

Replacement works on the concatenated text of each paragraph (so it also
matches text split across runs); the new text is written back into the
paragraph's first run, keeping that run's formatting.

Substitution gate (adapted from jkf87/hwpx-skill, see the notice below):

  1. Preflight: before anything is written, every key must match at least
     one paragraph. A key that matches nothing aborts the run with exit 2
     and a diagnostic; when a confusable-character mismatch is likely
     ('·' vs '‧', quote variants, dash variants), the actual document text
     is suggested. Pass --allow-unmatched to proceed anyway.
  2. Residue check: after writing, the output is scanned for the original
     key strings. Any key still present is reported and the run fails with
     exit 2, so a partially-filled file is never reported as success.

Prints a JSON report: {"output", "ok", "matches", ...}. Exit 0 on success,
exit 2 when the gate rejects the run.

----------------------------------------------------------------------
The substitution-gate logic (preflight-fail, confusable-character fold
table, residue check) is adapted from jkf87/hwpx-skill
(https://github.com/jkf87/hwpx-skill), files scripts/map_preflight.py and
scripts/fill_hwpx.py, under the MIT License:

MIT License

Copyright (c) 2026 jkf87

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
----------------------------------------------------------------------
"""
import json, os, sys, zipfile, unicodedata
from lxml import etree

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"

# Confusable-character fold table, ported from jkf87/hwpx-skill
# scripts/map_preflight.py (MIT License, Copyright (c) 2026 jkf87).
# Visually indistinguishable characters fold to one representative;
# used only for comparison/diagnosis, never for the replacement itself.
FOLD = {}
for src, dst in (("·‧・•∙⋅", "·"), ("‘’‛`´", "'"), ('“”„', '"'),
                 ("~∼〜～", "~"), ("-–—―‐‑", "-"), ("　    ", " ")):
    for ch in src:
        FOLD[ch] = dst


def fold(s):
    """Comparison-only normalization: NFC + confusable fold + strip whitespace."""
    s = unicodedata.normalize("NFC", s)
    return "".join(FOLD.get(c, c) for c in s if not c.isspace())


def own_texts(p):
    """hp:t elements that belong to paragraph p itself. A table or text box is
    anchored inside a paragraph run, so p.iter() would also reach the hp:t of
    every nested cell; those belong to the inner paragraphs and are skipped."""
    tag = f"{{{HP}}}p"
    return [t for t in p.iter(f"{{{HP}}}t") if next(t.iterancestors(tag), None) is p]


def paragraph_texts(data):
    """Joined hp:t text of every paragraph in one section XML, matching the
    matcher's unit exactly (concatenated run text per paragraph)."""
    root = etree.fromstring(data)
    return ["".join(t.text or "" for t in own_texts(p))
            for p in root.iter(f"{{{HP}}}p")]


def collect_texts(zf):
    texts = []
    for name in zf.namelist():
        if name.startswith("Contents/section") and name.endswith(".xml"):
            try:
                texts += paragraph_texts(zf.read(name))
            except Exception:
                continue
    return [t for t in texts if t.strip()]


def preflight(texts, replacements):
    """Keys that match no paragraph, plus a suggestion when a confusable-
    character mismatch is the likely cause (folded key found in folded text)."""
    unmatched, suggestions = [], {}
    for old, _repl in replacements:
        if any(old in t for t in texts):
            continue
        unmatched.append(old)
        fk = fold(old)
        hit = next((t for t in texts if fk and fk in fold(t)), None)
        if hit:
            suggestions[old] = hit
    return unmatched, suggestions


def find_residue(texts, replacements):
    """Original key strings still present after filling. A key whose
    replacement contains the key itself is exempt by definition."""
    residue = []
    for old, repl in replacements:
        if old in repl:
            continue
        if any(old in t for t in texts):
            residue.append(old)
    return residue


def fill_section(data, replacements, counts):
    root = etree.fromstring(data)
    changed = False
    for p in root.iter(f"{{{HP}}}p"):
        ts = own_texts(p)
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
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    argv = sys.argv[1:]
    allow_unmatched = "--allow-unmatched" in argv
    argv = [a for a in argv if a != "--allow-unmatched"]
    if len(argv) != 3:
        sys.exit(__doc__)
    inp, repl_path, out = argv
    if os.path.realpath(inp) == os.path.realpath(out) or (
            os.path.exists(out) and os.path.samefile(inp, out)):
        sys.exit("output must differ from input (original is never overwritten)")
    replacements = json.loads(open(repl_path, encoding="utf-8").read())

    # Gate step 1: preflight. Nothing is written when a key cannot match.
    with zipfile.ZipFile(inp) as zin:
        input_texts = collect_texts(zin)
    unmatched, suggestions = preflight(input_texts, replacements)
    if unmatched and not allow_unmatched:
        print(json.dumps({"ok": False, "not_found": unmatched,
                          "suggestions": suggestions}, ensure_ascii=False))
        for old in unmatched:
            print(f"[치환 실패] 키를 문서에서 찾지 못함: {old}", file=sys.stderr)
            if old in suggestions:
                print(f"  · 혼동문자 불일치 가능 — 실제 원문: {suggestions[old]}",
                      file=sys.stderr)
        print("  키를 고친 뒤 다시 실행. 의도적으로 무시하려면 --allow-unmatched.",
              file=sys.stderr)
        sys.exit(2)

    counts = [0] * len(replacements)
    with zipfile.ZipFile(inp) as zin, zipfile.ZipFile(out, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("Contents/section") and item.filename.endswith(".xml"):
                data = fill_section(data, replacements, counts)
            compress = zipfile.ZIP_STORED if item.filename == "mimetype" else zipfile.ZIP_DEFLATED
            zout.writestr(item, data, compress_type=compress)

    # Gate step 2: residue check on the written output.
    with zipfile.ZipFile(out) as z:
        residue = find_residue(collect_texts(z), replacements)

    report = {"output": out, "ok": not residue,
              "matches": {r[0]: c for r, c in zip(replacements, counts)}}
    if allow_unmatched and unmatched:
        report["unmatched_allowed"] = unmatched
    if residue:
        report["residue"] = residue
        print(json.dumps(report, ensure_ascii=False))
        print("[잔재 검사 실패] 출력에 원본 문구가 남아 있음: " + ", ".join(residue),
              file=sys.stderr)
        sys.exit(2)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
