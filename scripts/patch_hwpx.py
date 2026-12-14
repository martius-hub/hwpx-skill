#!/usr/bin/env python3
"""있는 한글 문서(.hwpx)를 편집용 글(.md)로 뽑아 글만 고친 뒤, 고친 내용을 원본 서식 그대로 되돌려 넣는다
(표준 라이브러리만 사용). 문단 글 수정·표 칸 수정·문단 추가·문단 삭제를 한 번에 반영한다.

  python3 patch_hwpx.py export 문서.hwpx 편집.md
      문단과 표 칸마다 주소 표지(<!-- @S0.P3 -->, <!-- @S0.T0.R1.C2 칸 -->)를 단 편집용 글을 만든다.
      주소는 fill_cells_hwpx.py inspect·para_hwpx.py --list 와 같다.

  python3 patch_hwpx.py apply 문서.hwpx 편집.md 결과.hwpx [--dry-run]
      편집한 글을 원본과 견주어 바뀐 것만 반영한다. --dry-run 은 무엇을 바꿀지만 JSON 으로 보인다.

편집 규칙 (export 한 파일 머리에도 적힌다)
  - 표지 줄(<!-- @… -->)은 지우거나 고치지 않는다. 표지 바로 아래 줄(빈 줄 전까지)이 그 문단의 글이다.
    문단 안 줄 나눔은 줄을 바꿔 적는다.
  - 문단 글을 고치면 바뀐 조각만 바꾼다. 그대로인 글자는 원래 run(굵기·글꼴)을 지킨다. 탭·줄 나눔이
    걸린 조각을 고치면 문단 글을 통째로 바꾸고(첫 run 서식) 결과 JSON 의 whole_text 에 알린다.
    줄 끝 빈칸·끝의 빈 줄만 다른 것은 바뀐 것으로 보지 않는다.
  - 문단 표지 아래에 빈 줄을 두고 적은 줄은 그 문단 뒤에 더할 새 문단이다(한 줄 = 한 문단).
    "○ 새 항목"처럼 기호를 쓰면 같은 기호 문단의 서식을 본뜬다(para_hwpx.py 규칙).
    표 뒤에 넣으려면 그 표를 품은 문단 표지("고정") 아래에 빈 줄을 두고 적는다.
  - 문단을 지우려면 표지 줄과 그 글을 함께 지운다.
  - 칸 표지(… 칸) 아래의 글 전체(다음 표지 전까지)가 그 칸의 글이다. 칸은 지우지 못한다(글만 비운다).
  - "고정" 표지(표·그림·글상자를 품은 문단, 빈 줄 나눔이 있는 문단)의 글은 고치지 않는다.
  - 표지의 차례를 바꾸지 않는다. 원본이 export 뒤에 바뀌었으면 apply 가 멈춘다.

동작
  - 글 수정은 이 스크립트가 직접 하고(fill_cells_hwpx.py 와 같은 저장·무결성 검사), 문단 추가·삭제는
    para_hwpx.py 의 ops 로 바꿔 이어서 실행한다. 결과 JSON 의 ops 에 그 내용이 있다.
  - 바꾼 문단은 줄 배치 캐시를 지우고, 미리보기는 새 글로 다시 만든다. 원본은 덮어쓰지 않는다.
  - 문제가 하나라도 있으면(없는 주소, 지운 칸, 고친 고정 문단, 차례가 바뀐 표지) 아무것도 저장하지 않고 exit 2.
"""
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fill_cells_hwpx as fc
import integrity
from hwpx_common import blank_png, png_size, preview_text, section_names, utf8_stdio, write_package

Q = fc.Q
HERE = os.path.dirname(os.path.abspath(__file__))
MARK = re.compile(r"^<!-- @(\S+)(?: ([^>]*?))? -->\s*$")
HEAD = re.compile(r"^<!-- patch_hwpx (?:sha256=([0-9a-f]{64}))?")
CONTROL_CHAR = {"tab": "\t", "lineBreak": "\n", "nbSpace": " ", "fwSpace": " "}
OBJECT_TAGS = {"tbl", "pic", "container", "rect", "ellipse", "arc", "polygon", "curve", "line", "connectLine",
               "textart", "ole", "equation", "chart", "video", "drawText"}
GUIDE = """<!-- patch_hwpx sha256={sha}
편집 규칙: 표지 줄(<!-- @… -->)은 그대로 둔다. 표지 바로 아래 줄(빈 줄 전까지)이 그 문단의 글이다.
문단 표지 아래에 빈 줄을 두고 적은 줄은 그 문단 뒤에 더할 새 문단(한 줄 = 한 문단, 기호로 서식을 고른다).
문단을 지우려면 표지 줄과 글을 함께 지운다. 칸(… 칸) 표지 아래 글 전체가 그 칸의 글이고, 칸은 지우지 못한다.
'고정' 표지의 글은 고치지 않는다(빈 줄 뒤에 새 문단은 적을 수 있다). 표지 차례는 바꾸지 않는다.
-->"""


def local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def tokens(p):
    """문단 p 자신의 글(표·글상자 안 글 제외)을 [(글자, (요소, 'text'|'tail'))]로. 탭·줄 나눔 같은 인라인
    컨트롤은 (표시 글자, None)이다. 표시 글은 이 글자들을 이은 것이다."""
    out = []
    for t in fc.own_paras(p):
        out.extend((c, (t, "text")) for c in t.text or "")
        for ch in t:
            shown = CONTROL_CHAR.get(local(ch.tag))
            if shown is not None:
                out.append((shown, None))
            out.extend((c, (ch, "tail")) for c in ch.tail or "")
    return out


def shown(p):
    return "".join(c for c, _ in tokens(p))


def has_object(p):
    return any(local(e.tag) in OBJECT_TAGS for e in p.iter() if e is not p)


def units(path):
    """[(주소, 종류, 문단들, 표시 글, 고정 여부)] — 문서 차례. 종류는 'p'(본문 문단) 또는 'cell'."""
    z, names = fc.load(path)
    secs = section_names(names)
    trees, index = {}, []
    for si, name in enumerate(secs):
        root, nsmap = fc.parse(z.read(name))
        trees[name] = (root, nsmap)
        fc.walk(root, f"S{si}", index)
    out = []
    for addr, obj in index:
        if isinstance(obj, list):
            fixed = any(has_object(p) for p in obj)
            out.append((addr, "cell", obj, "\n".join(shown(p) for p in obj), fixed))
        else:
            text = shown(obj)
            # 빈 줄 나눔·앞뒤 줄 나눔이 있는 문단은 편집 글에서 문단 경계와 구별되지 않아 고정한다
            odd = "\n\n" in text or text.startswith("\n") or text.endswith("\n") or any(
                MARK.match(x) for x in text.split("\n"))
            out.append((addr, "p", [obj], text, has_object(obj) or odd))
    return z, names, trees, out


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def export(src, dest):
    z, _names, _trees, us = units(src)
    z.close()
    lines = [GUIDE.format(sha=sha256(src)), ""]
    for addr, kind, _ps, text, fixed in us:
        note = " 칸" if kind == "cell" else ""
        note += " 고정" if fixed else ""
        lines.append(f"<!-- @{addr}{note} -->")
        if text:
            lines.append(text)
        lines.append("")
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    return {"output": dest, "units": len(us), "fixed": [u[0] for u in us if u[4]]}


def parse_edit(md):
    """편집한 글 → (원본 해시, 앞머리에 더한 줄들, [(주소, 덧말, 블록 줄들)])."""
    lines = md.replace("\r\n", "\n").split("\n")
    sha, i = None, 0
    if lines and HEAD.match(lines[0]):
        sha = HEAD.match(lines[0]).group(1)
        while i < len(lines) and lines[i].strip() != "-->":
            i += 1
        i += 1
    lead, blocks, cur = [], [], None
    for line in lines[i:]:
        m = MARK.match(line)
        if m:
            cur = (m.group(1), m.group(2) or "", [])
            blocks.append(cur)
        elif cur is None:
            lead.append(line)
        else:
            cur[2].append(line)
    return sha, lead, blocks


def split_para_block(lines):
    """문단 블록 → (문단 글, 뒤에 더할 새 문단들). 표지 바로 아래 줄부터 첫 빈 줄 전까지가 문단 글."""
    own = []
    k = 0
    while k < len(lines) and lines[k].strip():
        own.append(lines[k])
        k += 1
    new = [x.strip() for x in lines[k:] if x.strip()]
    return "\n".join(own), new


def cell_text(lines):
    """칸 블록 → 칸 글. 표지 바로 아래부터 읽고(앞의 빈 줄은 빈 문단), 끝의 빈 줄만 버린다."""
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    return "\n".join(lines)


def same(old, new):
    """편집기가 흔히 바꾸는 것(줄 끝 빈칸, 끝의 빈 줄, 빈칸뿐인 글)만 다르면 같은 글로 본다."""
    def norm(x):
        return "\n".join(line.rstrip() for line in x.split("\n")).strip("\n")
    return old == new or norm(old) == norm(new)


def edit_tokens(p, new):
    """문단 p의 표시 글을 new로. 글자 단위로 견주어(difflib) 바뀐 조각만 바꾸므로 그대로인 글자는 원래
    run(굵기·글꼴)을 지킨다. 바뀐 글은 그 조각 첫 글자의 자리에, 넣기만 할 때는 앞 글자의 자리에
    들어간다. 바뀌는 조각에 탭·줄 나눔이 걸리거나 붙일 자리가 없으면 문단 글을 통째로 바꾼다.
    통째로 바꿨으면 True."""
    toks = tokens(p)
    old = "".join(c for c, _ in toks)
    n = len(old)
    edits = []                                   # (시작, 끝, 새 글, 넣을 자리)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        piece, mid = new[j1:j2], toks[i1:i2]
        slot = None
        if any(s is None for _, s in mid) or any(c in "\t\n" for c in piece):
            slot = None
        elif mid:
            slot = mid[0][1]
        elif i1 > 0 and toks[i1 - 1][1] is not None:
            slot = toks[i1 - 1][1]
        elif i1 < n and toks[i1][1] is not None:
            slot = toks[i1][1]
        if slot is None:
            fc.set_para(p, new)
            return bool(old.strip())          # 빈 문단을 채운 것은 잃은 서식이 없다
        edits.append((i1, i2, piece, slot))
    if not edits:
        return False
    vals = {}
    for _c, s in toks:
        if s is not None:
            vals.setdefault(s, "")
    at = {}
    for i1, _i2, piece, slot in edits:
        at.setdefault(i1, []).append((piece, slot))
    skip = set()
    for i1, i2, _piece, _slot in edits:
        skip.update(range(i1, i2))
    for k, (c, s) in enumerate(toks):
        for piece, slot in at.get(k, []):
            vals[slot] += piece
        if k in skip or s is None:
            continue
        vals[s] += c
    for piece, slot in at.get(n, []):
        vals[slot] += piece
    for (el, attr), value in vals.items():
        setattr(el, attr, value or None)
    fc.drop_lineseg(p)
    return False


def edit_cell(ps, old, new):
    """칸 문단들 ps의 글을 new로. 줄 수가 그대로면 줄마다 원래 문단(줄 나눔 포함)에 되돌려 넣는다."""
    olds = [shown(p) for p in ps]
    old_lines, owner = [], []
    for i, t in enumerate(olds):
        for line in t.split("\n"):
            old_lines.append(line)
            owner.append(i)
    new_lines = new.split("\n")
    whole = []
    if len(new_lines) == len(old_lines):
        per = [[] for _ in ps]
        for line, i in zip(new_lines, owner):
            per[i].append(line)
        for i, p in enumerate(ps):
            text = "\n".join(per[i])
            if text != olds[i] and edit_tokens(p, text):
                whole.append(i)
        return whole
    fc.fill_cell(ps, new)
    return list(range(len(ps)))


def plan(src, md):
    """편집한 글을 원본과 견준다 → (바꿀 칸·문단 {주소: 새 글}, para_hwpx ops, 오류들)."""
    z, names, trees, us = units(src)
    sha, lead, blocks = parse_edit(md)
    errors = []
    if sha and sha != sha256(src):
        errors.append("원본이 export 뒤에 바뀌었습니다. export 를 다시 해서 편집하세요.")
    known = {u[0]: u for u in us}
    order = {u[0]: i for i, u in enumerate(us)}
    seen, last = set(), -1
    for addr, _note, _lines in blocks:
        if addr not in known:
            errors.append(f"{addr}: 원본에 없는 주소입니다.")
            continue
        if addr in seen:
            errors.append(f"{addr}: 표지가 두 번 있습니다.")
        seen.add(addr)
        if order[addr] < last:
            errors.append(f"{addr}: 표지 차례가 바뀌었습니다(옮기기는 지원하지 않습니다).")
        last = max(last, order[addr])
    edits, ops = {}, []
    lead_new = [x.strip() for x in lead if x.strip()]
    if lead_new:
        first = next((b[0] for b in blocks if b[0] in known and known[b[0]][1] == "p"), None)
        if first is None:
            errors.append("맨 앞에 더한 글을 붙일 문단이 없습니다.")
        else:
            ops.append({"before": first, "text": lead_new})
    for addr, _note, lines in blocks:
        if addr not in known:
            continue
        _a, kind, _ps, old, fixed = known[addr]
        if kind == "cell":
            new = cell_text(lines)
            extra = []
        else:
            new, extra = split_para_block(lines)
        if not same(old, new):
            if fixed:
                errors.append(f"{addr}: 고정 표지의 글은 고칠 수 없습니다(표·그림을 품은 문단). 원래 글로 되돌리세요.")
            else:
                edits[addr] = new
        if extra:
            # 표를 품은 문단 뒤는 본뜰 서식이 없을 수 있어, 같은 자리인 다음 글 문단 앞에 넣는다
            nxt = next((u[0] for u in us[order[addr] + 1:] if u[1] == "p"), None) if fixed else None
            if nxt is not None and not known[nxt][4]:
                ops.append({"before": nxt, "text": extra})
            else:
                ops.append({"after": addr, "text": extra})
    for addr, kind, _ps, _old, _fixed in us:
        if addr in seen:
            continue
        if kind == "cell":
            errors.append(f"{addr}: 칸 표지가 없습니다. 칸은 지울 수 없습니다(글만 비우려면 표지 아래를 비웁니다).")
        else:
            ops.append({"delete": addr})
    return (z, names, trees, known), edits, ops, errors


def save(src, out, z, names, trees):
    files = []
    for name in names:
        if name in trees:
            root, nsmap = trees[name]
            files.append((name, fc.serialize(root, nsmap)))
        else:
            files.append((name, z.read(name)))
    z.close()
    sections = [d.encode("utf-8") if isinstance(d, str) else d for n, d in files if n in trees]
    for i, (name, data) in enumerate(files):
        if name == "Preview/PrvText.txt":
            files[i] = (name, preview_text(sections))
        elif name.startswith("Preview/PrvImage") and name.lower().endswith(".png"):
            files[i] = (name, blank_png(*(png_size(data) or (724, 1024))))
    write_package(out, files)
    integrity.guard(src, out, changed=set(trees))


def apply(src, md_path, out, dry_run=False):
    with open(md_path, encoding="utf-8-sig") as f:
        md = f.read()
    (z, names, trees, known), edits, ops, errors = plan(src, md)
    report = {"input": src, "edited": sorted(edits, key=lambda a: list(known).index(a)), "ops": ops}
    if errors:
        z.close()
        report.update({"saved": False, "errors": errors})
        return report, 2
    if dry_run:
        z.close()
        report["dry_run"] = True
        report["changes"] = {a: {"old": known[a][3], "new": edits[a]} for a in report["edited"]}
        return report, 0
    whole = []
    for addr in report["edited"]:
        _a, kind, ps, old, _f = known[addr]
        if kind == "cell":
            if edit_cell(ps, old, edits[addr]):
                whole.append(addr)
        elif edit_tokens(ps[0], edits[addr]):
            whole.append(addr)
    report["whole_text"] = whole          # 서식 일부(run)를 지키지 못하고 문단 글을 통째로 바꾼 곳
    if not ops:
        save(src, out, z, names, trees)
        report.update({"output": out, "saved": True})
        return report, 0
    fd, mid = tempfile.mkstemp(suffix=".hwpx", dir=os.path.dirname(os.path.abspath(out)) or ".")
    os.close(fd)
    ops_fd, ops_path = tempfile.mkstemp(suffix=".json")
    try:
        if edits:
            save(src, mid, z, names, trees)
            base = mid
        else:
            z.close()
            base = src
        with os.fdopen(ops_fd, "w", encoding="utf-8") as f:
            json.dump(ops, f, ensure_ascii=False)
        r = subprocess.run([sys.executable, os.path.join(HERE, "para_hwpx.py"), base, out, ops_path],
                           capture_output=True, encoding="utf-8")
        try:
            para = json.loads(r.stdout)
        except ValueError:
            para = {"stdout": r.stdout, "stderr": r.stderr}
        report["para"] = para
        if r.returncode != 0:
            if os.path.exists(out):
                os.remove(out)
            report.update({"saved": False, "errors": para.get("errors") or [r.stderr.strip() or "para_hwpx 실패"]})
            return report, 2
    finally:
        for path in (mid, ops_path):
            if os.path.exists(path):
                os.remove(path)
    report.update({"output": out, "saved": True})
    return report, 0


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    if argv[:1] == ["export"] and len(argv) == 3:
        print(json.dumps(export(argv[1], argv[2]), ensure_ascii=False, indent=2))
        return 0
    if argv[:1] == ["apply"] and len(argv) == 4:
        src, md, out = argv[1:]
        if (os.path.realpath(out) == os.path.realpath(src)
                or os.path.exists(out) and os.path.samefile(out, src)):
            sys.exit("원본과 다른 파일 이름으로 저장해 주세요.")
        report, code = apply(src, md, out, dry)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return code
    sys.exit(__doc__)


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
