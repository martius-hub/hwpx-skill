#!/usr/bin/env python3
"""한글 문서(.hwpx)의 문구에 한글 메모("메모 넣기")를 단 사본을 만든다 (표준 라이브러리만 사용).

  python3 memo_hwpx.py 문서.hwpx 검토본.hwpx memos.json [--author 검토자]
      memos.json: [{"anchor": "찾을 문구", "text": "메모 글", "occurrence": 0}, ...]
      occurrence는 같은 문구가 여럿일 때 몇 번째(0부터)인지. 문구가 여러 번 있는데 occurrence가 없으면
      자리마다 앞뒤 글을 보여 주고 저장하지 않는다(exit 2). 메모 글의 \\n은 메모 안 줄이 된다.

  python3 memo_hwpx.py 문서.hwpx 검토본.hwpx --lint [--writing] [--author 검토자]
      gonmun_lint.py(공문 표기)의 지적을 그 문구에 메모로 단다. --writing이면 slop_lint.py(AI 문체
      상투어) 지적도 단다. 사람이 한글에서 메모 창으로 읽고 고치는 검토본이다.

- 본문 글과 서식은 그대로 두고 문구 앞뒤에 메모 필드(fieldBegin type="MEMO" … fieldEnd)만 끼운다.
  문구는 한 문단 안에 있어야 하고(표 칸·글상자 포함, 머리말·각주 제외), 한컴 PUA 기호는 표시값
  ("(인)" 등)으로 찾는다.
- 문서에 메모 모양이 없으면 header.xml에 한글 기본 메모 모양을 넣고 구역의 memoShapeIDRef를 맞춘다.
- 메모를 단 문단은 줄 배치 캐시를 지운다. 찾지 못한 문구가 있으면 저장하지 않고 exit 2
  (--lint에서는 찾지 못한 지적을 건너뛰고 skipped로 알린다).
- 메모 XML 꼴은 kordoc(MIT) src/form/memo.ts(한글 저장본과 같은 꼴)를 옮겼다.
"""
import datetime
import json
import os
import re
import subprocess
import sys

from hwpx_common import esc, utf8_stdio
from hwpx_edit import (Package, Q, body_paragraphs, cut_point, drop_lineseg, fragment, max_numeric_id,
                       parents_of, split_t, text_map)

MEMO_FIELD_ID = 0x25256D65          # '%%me'
DEFAULT_MEMO_PR = ('<hh:memoProperties itemCnt="1"><hh:memoPr id="1" width="15591" lineWidth="3" lineType="SOLID" '
                   'lineColor="#A9A9A9" fillColor="#CBFF99" activeColor="#FDBCDD" memoType="NOMAL"/></hh:memoProperties>')
HERE = os.path.dirname(os.path.abspath(__file__))


def filetime(now):
    ft = int(now.timestamp() * 10_000_000) + 116444736000000000
    return ft & 0xFFFFFFFF, ft >> 32


def memo_begin(fid, num, author, text, now):
    low, high = filetime(now)
    who = author.replace("/", "")
    command = esc(f"MEMO/65535/{num}/{low}/{high}/{who}/")
    stamp = now.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = [
        '<hp:integerParam name="Prop">0</hp:integerParam>',
        f'<hp:stringParam name="Command">{command}\\;;</hp:stringParam>',
        f'<hp:stringParam name="ID">memo{num}</hp:stringParam>',
        f'<hp:integerParam name="Number">{num}</hp:integerParam>',
        f'<hp:stringParam name="Author">{esc(author)}</hp:stringParam>',
        '<hp:stringParam name="MemoShapeIDRef">65535</hp:stringParam>',
        f'<hp:stringParam name="CreateDateTime">{stamp}</hp:stringParam>',
    ]
    paras = "".join('<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                    f'<hp:run charPrIDRef="0"><hp:t>{esc(line)}</hp:t></hp:run></hp:p>'
                    for line in text.split("\n"))
    return fragment(
        f'<hp:ctrl><hp:fieldBegin id="{fid}" type="MEMO" name="" editable="1" dirty="1" zorder="{num}" '
        f'fieldid="{MEMO_FIELD_ID}"><hp:parameters cnt="{len(params)}" name="">{"".join(params)}</hp:parameters>'
        '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="TOP" linkListIDRef="0" '
        'linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
        f'{paras}</hp:subList></hp:fieldBegin></hp:ctrl>')


def memo_end(fid):
    return fragment(f'<hp:ctrl><hp:fieldEnd beginIDRef="{fid}" fieldid="{MEMO_FIELD_ID}"/></hp:ctrl>')


def insert_after(t, el, parents):
    run = parents[t]
    run.insert(list(run).index(t) + 1, el)
    parents[el] = run


def insert_before(t, el, parents):
    run = parents[t]
    run.insert(list(run).index(t), el)
    parents[el] = run


class Document:
    def __init__(self, pkg):
        self.pkg = pkg
        self.secs = []
        for name in pkg.sections():
            root = pkg.tree(name)
            self.secs.append((name, root, parents_of(root)))

    def locate(self, anchor):
        """문구가 맞은 자리 [(구역 이름, 루트, 부모 표, 문단, 시작 글자, 문단 글)]."""
        hits = []
        for name, root, parents in self.secs:
            for p in body_paragraphs(root, parents):
                text, _ = text_map(p)
                at = text.find(anchor)
                while at >= 0:
                    hits.append((name, root, parents, p, at, text))
                    at = text.find(anchor, at + len(anchor))
        return hits

    def add(self, anchor, text, occurrence, fid, num, author, now):
        hits = self.locate(anchor)
        if occurrence is None and len(hits) > 1:
            places = []
            for k, (_name, _r, _pa, _p, at, full) in enumerate(hits):
                places.append(f"{k}: {full[max(0, at - 15):at].lstrip()}[{anchor}]"
                              f"{full[at + len(anchor):at + len(anchor) + 15].rstrip()}")
            return (f"'{anchor}' 문구가 문서에 {len(hits)}번 있어 어느 자리인지 정할 수 없음. "
                    f"occurrence(0부터)로 고르세요: " + " / ".join(places))
        occurrence = occurrence or 0
        if occurrence >= len(hits):
            return f"'{anchor}' {occurrence}번째를 찾지 못함(문서에 {len(hits)}번 있음)"
        hit = hits[occurrence][:5]
        name, root, parents, p, at = hit
        full, locs = text_map(p)
        end_pt = cut_point(locs, at + len(anchor), len(full))
        start_pt = cut_point(locs, at, len(full))
        if start_pt is None or end_pt is None:
            return f"'{anchor}' 자리에 글이 없음"
        # 끝을 먼저 가른다(앞 자리는 그대로 남는다)
        t_end = end_pt[0]
        tail_t = split_t(t_end, end_pt[1], end_pt[2], parents)
        insert_before(tail_t, memo_end(fid), parents)
        head_t = split_t(start_pt[0], start_pt[1], start_pt[2], parents)
        insert_before(head_t, memo_begin(fid, num, author, text, now), parents)
        drop_lineseg(p)
        self.pkg.touch(name)
        return None


def ensure_memo_shape(pkg, secs):
    header_name = pkg.find(r"(^|/)header\.xml$")
    if header_name is None:
        sys.exit("header.xml이 없어 메모 모양을 넣을 수 없습니다.")
    header = pkg.read(header_name).decode("utf-8")
    m = re.search(r'<hh:memoPr\b[^>]*\bid="(\d+)"', header)
    if m:
        memo_id = m.group(1)
    else:
        if "</hh:refList>" not in header:
            sys.exit("header.xml에 refList가 없어 메모 모양을 넣을 수 없습니다.")
        header = header.replace("</hh:refList>", DEFAULT_MEMO_PR + "</hh:refList>", 1)
        pkg.put(header_name, header)
        memo_id = "1"
    for name, root, _parents in secs:
        for sec in root.iter(Q("secPr")):
            if sec.get("memoShapeIDRef", "0") == "0":
                sec.set("memoShapeIDRef", memo_id)
                pkg.touch(name)


def lint_memos(src, writing):
    """공문 표기(와 AI 문체) 지적을 메모 목록으로."""
    ops, counts = [], {}
    runs = [[sys.executable, os.path.join(HERE, "gonmun_lint.py"), "--hwpx", src, "--format", "json"]]
    if writing:
        runs.append([sys.executable, os.path.join(HERE, "slop_lint.py"), src, "--json"])
    for cmd in runs:
        res = subprocess.run(cmd, capture_output=True, encoding="utf-8")
        try:
            report = json.loads(res.stdout)
        except ValueError:
            sys.exit(f"검수 실행 실패: {' '.join(cmd[1:2])}\n{res.stderr[-400:]}")
        for f in report.get("findings", []):
            anchor = (f.get("match") or "").strip()
            if not anchor or f.get("scope") == "document":     # 문서 전체 지적(문서 정보 등)은 달 문구가 없다
                continue
            k = counts.get(anchor, 0)
            counts[anchor] = k + 1
            lines = [f"[{f.get('rule', '')}] {f.get('message', '')}".strip()]
            if f.get("suggest"):
                lines.append(f"제안: {f['suggest']}")
            ops.append({"anchor": anchor, "text": "\n".join(lines), "occurrence": k})
    return ops


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    author = "검토"
    if "--author" in argv:
        i = argv.index("--author")
        if i + 1 >= len(argv):
            sys.exit("--author 뒤에 값을 주세요.")
        author = argv[i + 1]
        del argv[i:i + 2]
    use_lint = "--lint" in argv
    writing = "--writing" in argv
    argv = [a for a in argv if a not in ("--lint", "--writing")]
    if len(argv) != (2 if use_lint else 3):
        sys.exit(__doc__)
    src, out = argv[0], argv[1]
    if use_lint:
        ops = lint_memos(src, writing)
    else:
        with open(argv[2], encoding="utf-8-sig") as f:
            ops = json.load(f)
        if not isinstance(ops, list) or not all(isinstance(o, dict) and o.get("anchor") and o.get("text")
                                                for o in ops):
            sys.exit('memos.json은 [{"anchor": "문구", "text": "메모 글"}] 목록이어야 합니다.')
        if any(o.get("occurrence") is not None and (isinstance(o["occurrence"], bool)
               or not isinstance(o["occurrence"], int) or o["occurrence"] < 0) for o in ops):
            sys.exit("occurrence 는 0 이상의 정수여야 합니다.")
    pkg = Package(src)
    doc = Document(pkg)
    num = 0
    for name in pkg.sections():
        for m in re.finditer(rb'integerParam name="Number">(\d{1,9})<', pkg.read(name)):
            num = max(num, int(m.group(1)))
    fid = max(max_numeric_id(pkg, ("id",)), 1_000_000_000) + 1
    now = datetime.datetime.now(datetime.timezone.utc)
    placed, missed = [], []
    for op in ops:
        occurrence = op.get("occurrence")
        err = doc.add(op["anchor"], str(op["text"]), None if occurrence is None else int(occurrence), fid, num + 1,
                      op.get("author", author), now)
        if err:
            missed.append(err)
            continue
        num += 1
        fid += 1
        placed.append({"anchor": op["anchor"], "occurrence": int(occurrence or 0), "number": num})
    report = {"output": out, "placed": placed}
    if missed and not use_lint:
        report.update({"missed": missed, "saved": False})
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("찾지 못한 문구가 있어 저장하지 않았습니다.", file=sys.stderr)
        return 2
    if missed:
        report["skipped"] = missed
    if not placed:
        report["saved"] = False
        report["note"] = "단 메모가 없어 저장하지 않았습니다."
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    ensure_memo_shape(pkg, doc.secs)
    pkg.save(out, refresh_preview=False)
    report["saved"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
