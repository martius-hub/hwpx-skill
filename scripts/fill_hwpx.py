#!/usr/bin/env python3
"""fill_hwpx.py - fill blanks in an existing .hwpx, preserving all formatting.

Runs in the workspace box (python3 + lxml). Never overwrites the input.

Usage:
  python3 fill_hwpx.py INPUT.hwpx REPLACEMENTS.json OUTPUT.hwpx [--allow-unmatched]

REPLACEMENTS JSON: [["○○기관", "oo초등학교"], ["2026.  ○. ○.", "2026. 12. 10."], ...]

Replacement works on the concatenated text of each paragraph (so it also
matches text split across runs, and text after inline controls such as
<hp:fwSpace/>, <hp:tab/> or <hp:lineBreak/> inside an hp:t). Inline controls
count as no characters, exactly as `map_preflight.py dump` prints the text.
Only the matched text changes: the new text takes the formatting of the run
where the match starts, other runs keep their text and formatting, and inline
controls outside a match stay where they are (a control inside a matched
span is removed together with the text it sat in).

When anything was replaced, the preview is rebuilt from the filled text:
Preview/PrvText.txt gets the new text (the layout Hancom writes) and
Preview/PrvImage.png becomes a blank white page of the same size, so neither
shows the template's original text. Hancom draws a real thumbnail again the
next time the file is saved.

Every paragraph whose text was replaced loses its line-layout cache
(<hp:linesegarray>), which still describes the old text; viewers then lay the
new text out afresh. Paragraphs that did not change keep their cache, a cell
paragraph is handled on its own (the paragraph anchoring the table is left
alone), and a paragraph that anchors a table or text box keeps its cache.
The count is reported as "lineseg_removed". No finalize_hwpx.py
--strip-linesegarray pass is needed after this script.

Substitution gate (adapted from jkf87/hwpx-skill, see the notice below):

  1. Preflight: before anything is written, every key must match at least
     one paragraph. A key that matches nothing aborts the run with exit 2
     and a diagnostic; when a confusable-character mismatch is likely
     ('·' vs '‧', quote variants, dash variants), the actual document text
     is suggested. Pass --allow-unmatched to proceed anyway.
  2. Residue check: after writing, the output is scanned for the original
     key strings. Any key still present is reported and the run fails with
     exit 2, so a partially-filled file is never reported as success.

Prints a JSON report: {"output", "ok", "matches", "lineseg_removed", ...}. Exit 0 on success,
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import integrity
from hwpx_common import blank_png, png_size, preview_text, section_names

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


def para_tokens(p):
    """Paragraph p as a token list in document order: (char, hp:t) for every
    character, including text that follows an inline control (its tail), and
    (None, control) for each inline control inside an hp:t (fwSpace, tab,
    lineBreak, nbSpace, markpen, ...). Controls are zero-width for matching."""
    toks = []
    for t in own_texts(p):
        toks.extend((c, t) for c in t.text or "")
        for child in t:
            toks.append((None, child))
            toks.extend((c, t) for c in child.tail or "")
    return toks


def tokens_text(toks):
    return "".join(c for c, _ in toks if c is not None)


def replace_tokens(toks, old, repl):
    """str.replace on the token list: every non-overlapping match, left to
    right. The new characters belong to the hp:t of the match's first
    character; controls strictly inside a match are dropped with it."""
    if not old:
        return toks, 0
    idx = [i for i, (c, _) in enumerate(toks) if c is not None]
    text = "".join(toks[i][0] for i in idx)
    out, done, count = [], 0, 0
    start = text.find(old)
    if start == -1:
        return toks, 0
    while start != -1:
        first, last = idx[start], idx[start + len(old) - 1]
        out.extend(toks[done:first])
        owner = toks[first][1]
        out.extend((c, owner) for c in repl)
        done = last + 1
        count += 1
        start = text.find(old, start + len(old))
    out.extend(toks[done:])
    return out, count


def write_tokens(ts, toks):
    """Write a token list back into the paragraph's own hp:t elements."""
    segs = {t: [[]] for t in ts}
    kept = {t: [] for t in ts}
    for c, x in toks:
        if c is None:
            t = x.getparent()
            kept[t].append(x)
            segs[t].append([])
        else:
            segs[x][-1].append(c)
    for t in ts:
        for child in list(t):
            if not any(child is k for k in kept[t]):
                t.remove(child)
        t.text = "".join(segs[t][0]) or None
        for child, seg in zip(kept[t], segs[t][1:]):
            child.tail = "".join(seg) or None


def paragraph_texts(data):
    """Joined text of every paragraph in one section XML, matching the
    matcher's unit exactly (run text per paragraph, inline controls as
    nothing, text after them included)."""
    root = etree.fromstring(data)
    return [tokens_text(para_tokens(p)) for p in root.iter(f"{{{HP}}}p")]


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


def drop_lineseg(p):
    """Remove the line-layout cache (<hp:linesegarray>) of paragraph p only,
    as fill_cells_hwpx.py does for the paragraphs it rewrites. The cache still
    describes the old text, so rhwp spreads shortened text over the old lines
    (and adds pages) and Hancom may warn about damage; without it the line
    layout is computed afresh. Only p's own direct child is removed: a cell
    paragraph never touches the paragraph that anchors its table, and a
    paragraph that anchors a table or text box (it contains nested paragraphs)
    keeps its cache, which also carries the object's height."""
    if next(p.iterdescendants(f"{{{HP}}}p"), None) is not None:
        return 0
    segs = p.findall(f"{{{HP}}}linesegarray")
    for ls in segs:
        p.remove(ls)
    return len(segs)


def fill_section(data, replacements, counts, stats=None):
    root = etree.fromstring(data)
    changed = False
    for p in root.iter(f"{{{HP}}}p"):
        ts = own_texts(p)
        if not ts:
            continue
        toks = para_tokens(p)
        new = toks
        for i, (old, repl) in enumerate(replacements):
            new, n = replace_tokens(new, old, repl)
            if n:
                counts[i] += 1
        if new is not toks:
            write_tokens(ts, new)
            removed = drop_lineseg(p)
            if stats is not None:
                stats["lineseg_removed"] = stats.get("lineseg_removed", 0) + removed
            changed = True
    if not changed:
        return data
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>' + etree.tostring(root)


def rebuild_preview(entries):
    """Preview/PrvText.txt from the filled sections, Preview/PrvImage.png as a
    blank page of the same size. entries: list of [ZipInfo, bytes], in place."""
    data = {info.filename: d for info, d in entries}
    sections = [data[n] for n in section_names(list(data))]
    done = {}
    for entry in entries:
        name = entry[0].filename
        if name == "Preview/PrvText.txt":
            entry[1] = preview_text(sections)
            done["text"] = True
        elif name.startswith("Preview/PrvImage") and name.lower().endswith(".png"):
            entry[1] = blank_png(*(png_size(entry[1]) or (724, 1024)))
            done["image"] = "blank"
    return done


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
    stats = {"lineseg_removed": 0}
    changed = False
    with zipfile.ZipFile(inp) as zin:
        entries = []
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("Contents/section") and item.filename.endswith(".xml"):
                filled = fill_section(data, replacements, counts, stats)
                changed = changed or filled is not data
                data = filled
            entries.append([item, data])
    preview = rebuild_preview(entries) if changed else {}
    with zipfile.ZipFile(out, "w") as zout:
        for item, data in entries:
            compress = zipfile.ZIP_STORED if item.filename == "mimetype" else zipfile.ZIP_DEFLATED
            zout.writestr(item, data, compress_type=compress)
    # 글만 바꾼다: 구역 밖 파일은 그대로, 구역은 태그·속성 순서가 원본과 같아야 한다.
    sections = section_names([item.filename for item, _ in entries])
    integrity.guard(inp, out, changed=set(sections), text_only=set(sections))

    # Gate step 2: residue check on the written output.
    with zipfile.ZipFile(out) as z:
        residue = find_residue(collect_texts(z), replacements)

    report = {"output": out, "ok": not residue,
              "matches": {r[0]: c for r, c in zip(replacements, counts)},
              "lineseg_removed": stats["lineseg_removed"]}
    if preview:
        report["preview"] = preview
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
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    main()
