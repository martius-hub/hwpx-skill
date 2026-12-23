#!/usr/bin/env python3
r""".hwpx 를 Markdown 으로 내보낸다 (표준 라이브러리만).

사용: python3 export_md.py 문서.hwpx [-o 문서.md] [--assets 그림폴더] [--meta] [--memos]
  -o        저장할 .md (없으면 화면에 출력)
  --assets  본문 그림을 이 폴더에 꺼내고 ![설명](폴더/파일) 로 잇는다(없으면 그림 자리만 적는다)
  --meta    문서 정보(제목·요지·키워드)를 맨 앞 YAML 머리글로 싣는다
  --memos   한글 메모(메모 넣기)를 맨 끝 "## 메모 (N)" 절에 싣는다: 쓴 사람, 메모를 단 문구, 메모 글.
            맨 앞에는 <!-- 메모 N개 --> 한 줄을 둔다(memo_hwpx.py 로 단 검토 메모를 돌려받아 읽을 때)

옮기는 것
  제목       본문보다 25% 이상 큰 글자 문단은 크기 순서대로 #, ##, ### 제목
  항목 깊이  문단 왼쪽 여백 순서로 단계를 매긴다(내어쓰기가 문단마다 다른 개조식 문서면 □ ㅇ - 기호로). 0단계는 문단, 1단계부터는 - 목록을 2칸씩 들여 쓴다.
             1. 가. 1) 같은 항목 기호는 Markdown 이 번호를 다시 매기지 않게 `1\.` `1\)` 로 적는다.
  굵게       문단 일부만 굵으면 **굵게**
  표         합친 칸이 없으면 파이프 표, 있으면 rowspan·colspan 을 살린 HTML <table>
  그림       대체텍스트(개체 설명문)를 설명으로 쓴다. 한글 기본값("그림입니다.")이면 '그림'
  붙임·끝.   글자 그대로 둔다
머리말·꼬리말·쪽 번호·각주는 싣지 않는다. 메모는 --memos 일 때만 싣는다.
"""
import argparse
import html
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zip_gate
from collections import Counter

import doc_lines
from hwpx_common import ALT_DEFAULT, ALT_INFO_LINE, read_doc_info, section_names, utf8_stdio
from pua import map_pua

HP, HH, HC = doc_lines.HP, doc_lines.HH, doc_lines.HC
OPF = "{http://www.idpf.org/2007/opf/}"
ITEM_MARK = re.compile(r"^(\s*)(\d+|[가-힣])([.)])(\s)")      # 1. 가. 1) 가) → 1\. 가\. …
MD_LEAD = re.compile(r"^(\s*)([#>+\-*=]|\|)")                   # 줄 앞에서 Markdown 문법이 되는 글자
INLINE = re.compile(r"([\\`*_\[\]<>])")
SHAPES = ("rect", "ellipse", "polygon", "curve", "arc", "container")


def esc_inline(text):
    return INLINE.sub(r"\\\1", text)


def esc_line(text):
    text = esc_inline(text)
    text = ITEM_MARK.sub(r"\1\2\\\3\4", text)
    text = re.sub(r"^(\s*)\((\d+|[가-힣])\)(\s)", r"\1\\(\2)\3", text)
    return MD_LEAD.sub(r"\1\\\2", text)


class Exporter:
    def __init__(self, path, assets=None, link_base="."):
        self.path = path
        self.link_base = link_base
        self.z = zip_gate.open_zip(path)
        self.assets = assets
        self.saved = {}
        head = ET.fromstring(self.z.read("Contents/header.xml"))
        self.height, self.bold = {}, set()
        for cp in head.iter(HH + "charPr"):
            self.height[cp.get("id")] = int(cp.get("height", "1000"))
            if cp.find(HH + "bold") is not None:
                self.bold.add(cp.get("id"))
        self.align = {pp.get("id"): (pp.find(HH + "align").get("horizontal", "")
                                     if pp.find(HH + "align") is not None else "")
                      for pp in head.iter(HH + "paraPr")}
        names = section_names(self.z.namelist())
        self.roots = [ET.fromstring(self.z.read(n)) for n in names]
        starts = doc_lines.para_starts(self.z.read("Contents/header.xml"))
        self.levels = doc_lines.ParaLevels(self.roots, starts)
        self.bin = {}
        try:
            hpf = ET.fromstring(self.z.read("Contents/content.hpf"))
            for it in hpf.iter(OPF + "item"):
                self.bin[it.get("id")] = it.get("href")
        except (KeyError, ET.ParseError):
            pass
        self.heading = self._heading_sizes()

    # 글자 크기 --------------------------------------------------------------
    def _runs(self, p):
        """[(text, charPr id)] — 문단의 글자만(표·그림 안 글자 제외)."""
        out = []
        for run in p.findall(HP + "run"):
            cid = run.get("charPrIDRef")
            for el in run:
                if el.tag != HP + "t":
                    continue
                parts = [el.text or ""]
                for ch in el:
                    if ch.tag in doc_lines.SPACE_CONTROLS:
                        parts.append(" ")
                    parts.append(ch.tail or "")
                out.append((map_pua("".join(parts)), cid))
        return out

    def _heading_sizes(self):
        sizes = Counter()
        para_size = []
        for root in self.roots:
            for p in root.findall(HP + "p"):
                runs = self._runs(p)
                for t, cid in runs:
                    sizes[self.height.get(cid, 1000)] += len(t.strip())
                big = max((self.height.get(cid, 1000) for t, cid in runs if t.strip()), default=0)
                if big:
                    para_size.append(big)
        if not sizes:
            return {}
        body = sizes.most_common(1)[0][0]
        heads = sorted({s for s in para_size if s >= body * 1.25}, reverse=True)[:3]
        return {s: i + 1 for i, s in enumerate(heads)}

    # 문단 -----------------------------------------------------------------
    def para_text(self, p, in_cell=False):
        """(Markdown 글, 맨 글). 표 칸 안은 줄 앞 문법이 없으므로 줄 앞 이스케이프를 하지 않는다."""
        line = esc_inline if in_cell else esc_line
        runs = [(t, cid) for t, cid in self._runs(p)]
        plain = re.sub(r"[ \t 　]+", " ", "".join(t for t, _ in runs)).strip()
        if not plain:
            return "", plain
        bolds = [cid in self.bold for t, cid in runs if t.strip()]
        if all(bolds) or not any(bolds):
            return line(plain), plain
        # 자간·색만 다른 이웃 조각은 잇는다. 따로 감싸면 `**국정****과제**` 처럼 굵게가 깨진다.
        joined = []
        for t, cid in runs:
            if not t:
                continue
            strong = cid in self.bold
            if joined and joined[-1][1] == strong:
                joined[-1][0] += t
            else:
                joined.append([t, strong])
        pieces = []
        for t, strong in joined:
            t = re.sub(r"[ \t 　]+", " ", t)
            if strong and t.strip():
                lead, core, tail = re.match(r"^(\s*)(.*?)(\s*)$", t).groups()
                pieces.append(f"{lead}**{esc_inline(core)}**{tail}")
            else:
                pieces.append(esc_inline(t))
        text = "".join(pieces).strip()
        if in_cell:
            return text, plain
        text = ITEM_MARK.sub(r"\1\2\\\3\4", text)
        return MD_LEAD.sub(r"\1\\\2", text), plain

    def block(self, p, out, in_cell=False):
        """문단 하나를 (종류, 깊이, 글) 블록으로. 문단에 딸린 표·그림은 뒤에 붙인다."""
        text, plain = self.para_text(p, in_cell)
        if text:
            size = max((self.height.get(cid, 1000) for t, cid in self._runs(p) if t.strip()), default=0)
            depth = 0 if in_cell else self.levels.of(p)
            if not in_cell and size in self.heading and len(plain) <= 80:
                out.append(("heading", self.heading[size], esc_line(plain)))
            else:
                out.append(("para", depth, text))
        for run in p.findall(HP + "run"):
            for obj in run:
                tag = obj.tag.rsplit("}", 1)[-1]
                if obj.tag == HP + "tbl":
                    out.append(("table", 0, self.table(obj)))
                elif obj.tag == HP + "pic":
                    out.append(("para", 0, self.picture(obj)))
                elif tag in SHAPES or obj.tag == HP + "textart":
                    for dt in obj.iter(HP + "drawText"):
                        for sl in dt.findall(HP + "subList"):
                            for q in sl.findall(HP + "p"):
                                self.block(q, out, in_cell)

    def picture(self, pic):
        c = pic.find(HP + "shapeComment")
        text = (c.text or "").strip() if c is not None else ""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ALT_INFO_LINE.match(ln.strip())]
        alt = " ".join(lines) if lines and not (len(lines) == 1 and ALT_DEFAULT.match(lines[0])) else "그림"
        img = pic.find(f".//{HC}img")
        ref = img.get("binaryItemIDRef") if img is not None else None
        href = self.bin.get(ref)
        if self.assets and href and href in self.z.namelist():
            if href not in self.saved:
                os.makedirs(self.assets, exist_ok=True)
                dest = os.path.join(self.assets, os.path.basename(href))
                with open(dest, "wb") as f:
                    f.write(self.z.read(href))
                self.saved[href] = os.path.relpath(dest, self.link_base).replace(os.sep, "/")
            return f"![{esc_inline(alt)}]({self.saved[href]})"
        return f"[그림: {esc_inline(alt)}]"

    # 표 -------------------------------------------------------------------
    def cell_text(self, tc):
        out = []
        for sl in tc.findall(HP + "subList"):
            for p in sl.findall(HP + "p"):
                self.block(p, out, in_cell=True)
        parts = []
        for kind, _, text in out:
            if kind == "table":       # 표 안의 표는 글만 이어 붙인다
                text = " / ".join(re.sub(r"<[^>]+>", " ", text).split("\n"))
            parts.append(text.strip())
        return [x for x in parts if x]

    def table(self, tbl):
        cells, merged = [], False
        for r, tr in enumerate(tbl.findall(HP + "tr")):
            for c, tc in enumerate(tr.findall(HP + "tc")):
                a, sp = tc.find(HP + "cellAddr"), tc.find(HP + "cellSpan")
                row = int(a.get("rowAddr", r)) if a is not None else r
                col = int(a.get("colAddr", c)) if a is not None else c
                rs = int(sp.get("rowSpan", 1)) if sp is not None else 1
                cs = int(sp.get("colSpan", 1)) if sp is not None else 1
                merged |= rs > 1 or cs > 1
                cells.append((row, col, rs, cs, self.cell_text(tc)))
        if not cells:
            return ""
        nrow = max(r + rs for r, _, rs, _, _ in cells)
        ncol = max(c + cs for _, c, _, cs, _ in cells)
        if nrow * ncol > doc_lines.MAX_GRID:
            return ""
        if not merged:
            grid = [[""] * ncol for _ in range(nrow)]
            for r, c, _, _, lines in cells:
                grid[r][c] = "<br>".join(lines).replace("|", "\\|")
            out = ["| " + " | ".join(grid[0]) + " |", "|" + "---|" * ncol]
            out += ["| " + " | ".join(row) + " |" for row in grid[1:]]
            return "\n".join(out)
        rows = [[] for _ in range(nrow)]
        for r, _c, rs, cs, lines in sorted(cells):
            span = (f' rowspan="{rs}"' if rs > 1 else "") + (f' colspan="{cs}"' if cs > 1 else "")
            body = "<br>".join(html_inline(x) for x in lines)
            rows[r].append(f"<td{span}>{body}</td>")
        out = ["<table>"] + [f"  <tr>{''.join(cs)}</tr>" for cs in rows if cs] + ["</table>"]
        return "\n".join(out)

    # 메모 -----------------------------------------------------------------
    def memos(self):
        """[(쓴 사람, 메모를 단 문구, 메모 글)] — 문서 차례. 메모는 fieldBegin type="MEMO" 의 subList 에
        글이 있고, 그 fieldBegin 과 fieldEnd(beginIDRef) 사이의 본문 글이 메모를 단 문구다."""
        found, opened = [], {}

        def body(field):
            lines = []
            for sl in field.findall(HP + "subList"):
                for q in sl.iter(HP + "p"):
                    lines.append(re.sub(r"[ \t 　]+", " ", "".join(t for t, _ in self._runs(q))).strip())
            return "\n".join(x for x in lines if x)

        def walk(el):
            for ch in el:
                if ch.tag == HP + "fieldBegin":
                    if ch.get("type") == "MEMO":
                        author = next((sp.text or "" for sp in ch.iter(HP + "stringParam")
                                       if sp.get("name") == "Author"), "")
                        entry = [author.strip(), [], body(ch)]
                        found.append(entry)
                        opened[ch.get("id")] = entry
                    continue                         # 필드 안(메모 글)은 본문 글이 아니다
                if ch.tag == HP + "fieldEnd":
                    opened.pop(ch.get("beginIDRef"), None)
                    continue
                if ch.tag == HP + "t" and opened:
                    parts = [ch.text or ""]
                    for c in ch:
                        if c.tag in doc_lines.SPACE_CONTROLS:
                            parts.append(" ")
                        parts.append(c.tail or "")
                    for entry in opened.values():
                        entry[1].append(map_pua("".join(parts)))
                    continue
                walk(ch)
                if ch.tag == HP + "p":
                    for entry in opened.values():
                        entry[1].append(" ")

        for root in self.roots:
            walk(root)
        return [(a, re.sub(r"\s+", " ", "".join(anchor)).strip(), text) for a, anchor, text in found]

    # 전체 -----------------------------------------------------------------
    def blocks(self):
        out = []
        for root in self.roots:
            for p in root.findall(HP + "p"):
                self.block(p, out)
        return out

    def markdown(self, meta=False, memos=False):
        md = []
        notes = self.memos() if memos else []
        if meta:
            info = read_doc_info(self.path)
            fm = [f"{k}: {yaml_str(v)}" for k, v in (("title", info["title"]), ("summary", info["summary"]),
                                                      ("keywords", info["keywords"])) if v]
            if fm:
                md += ["---", *fm, "---"]
        if notes:
            md.append(f"<!-- 메모 {len(notes)}개: 맨 끝 '메모' 절 -->")
        prev = None
        stack = []      # 목록 단계: 한 번에 한 단계씩만 깊어진다(4칸 이상 들여 써서 코드 블록이 되지 않게)
        for kind, depth, text in self.blocks():
            if not text:
                continue
            listy = kind == "para" and depth > 0
            if md and not (listy and prev == "list"):
                md.append("")
            if not listy:
                stack = []
            if kind == "heading":
                md.append("#" * depth + " " + text)
            elif listy:
                while stack and stack[-1] > depth:
                    stack.pop()
                if not stack or stack[-1] < depth:
                    stack.append(depth)
                md.append("  " * (len(stack) - 1) + "- " + text)
            else:
                md.append(text)
            prev = "list" if listy else kind
        if memos:
            md += ["", f"## 메모 ({len(notes)})", ""]
            for i, (author, anchor, text) in enumerate(notes, 1):
                who = f"**{esc_inline(author)}** " if author else ""
                quoted = f"「{esc_inline(anchor)}」" if anchor else "(문구 없음)"
                note = " / ".join(esc_inline(x) for x in text.split("\n")) or "(빈 메모)"
                md.append(f"{i}. {who}{quoted}: {note}")
            if not notes:
                md.append("메모 없음")
        return "\n".join(md).strip("\n") + "\n"


def html_inline(text):
    """Markdown 이스케이프(\\*)를 HTML 칸 안에서 쓸 글로 되돌린다(**굵게**는 <b>)."""
    text = re.sub(r"(?<!\\)\*\*(.+?)(?<!\\)\*\*", lambda m: "\x00b" + m.group(1) + "\x00/b", text)
    text = re.sub(r"\\(.)", r"\1", text)
    text = html.escape(text, quote=False)
    return text.replace("\x00b", "<b>").replace("\x00/b", "</b>")


def yaml_str(v):
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    ap = argparse.ArgumentParser(description=".hwpx → Markdown")
    ap.add_argument("hwpx")
    ap.add_argument("-o", "--output")
    ap.add_argument("--assets", help="그림을 꺼낼 폴더")
    ap.add_argument("--meta", action="store_true", help="문서 정보를 YAML 머리글로")
    ap.add_argument("--memos", action="store_true", help="한글 메모를 맨 끝 '메모' 절로")
    args = ap.parse_args()
    try:
        base = os.path.dirname(os.path.abspath(args.output)) if args.output else os.getcwd()
        ex = Exporter(args.hwpx, args.assets, base)
    except (OSError, zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        sys.exit(f"읽을 수 없는 .hwpx: {e}")
    md = ex.markdown(meta=args.meta, memos=args.memos)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"저장했습니다: {args.output}")
    else:
        sys.stdout.write(md)


if __name__ == "__main__":
    utf8_stdio()
    main()
