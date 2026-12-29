#!/usr/bin/env python3
"""한글 문서(.hwpx)의 개인정보 번호를 서식 그대로 가린 사본을 만든다 (표준 라이브러리만 사용).

  python3 redact_hwpx.py 문서.hwpx 가린문서.hwpx [--names] [--rules rrn,phone,...] [--mask ●]
  python3 redact_hwpx.py 문서.hwpx --dry-run [--names]   # 무엇을 가릴지만 보여 준다(저장 안 함)
  python3 redact_hwpx.py 문서.hwpx 가린문서.hwpx --strip-exif   # 번호를 가리고 사진 정보도 지운다
  python3 redact_hwpx.py 문서.hwpx 사본.hwpx --exif-only      # 사진 정보만 지운다(글은 그대로)

가리는 것(--rules 기본은 번호 규칙 모두): rrn 주민·외국인등록번호, phone 전화(+82 포함), email 전자우편,
card 카드번호(Luhn), account 계좌번호(계좌·은행 이름표 옆), passport 여권번호,
driver 운전면허번호, brn 사업자등록번호(검증 숫자).
crn 법인등록번호("법인(등록)번호" 이름표 옆, 검증 숫자)는 기본에서 빠져 있어 --rules 에 넣어야 가린다.
--names 를 주면 name 사람 이름, address 주소도 가린다(--rules 에 name,address 를 넣어도 된다).
  이름은 "성명:"·표 머리칸 "성명"·신청인·보호자·과장·씨·님·연락처 괄호·나이 괄호 같은 문맥이 있을 때만
  잡고 성은 남긴다(홍●●). 주소는 시·도·시·군·구를 남기고 읍·면·동·도로명부터 가린다. 문맥 없는 맨
  이름은 못 잡으니 --dry-run 결과를 보고 빠진 이름은 사람이 확인한다.

- 글자 수는 그대로 두고 번호의 숫자·글자만 가림 글자(기본 ●)로 바꾼다. 붙임표·빈칸, 글자 모양,
  run, 표는 그대로다. 주민번호는 뒤 7자리, 전화는 가운데 자리, 전자우편은 첫 글자 뒤 로컬 부분,
  카드는 가운데 8자리, 계좌는 끝 묶음 앞, 사업자번호는 뒤 5자리를 가린다.
- 본문·표 칸·글상자·머리말·꼬리말·각주·메모의 글, 문단 밖 글(문서 정보 등), 모든 속성값
  (누름틀 안내문, 하이퍼링크 주소 등)을 본다. run이 갈라 놓은 번호도 문단 글을 이어서 찾는다.
- 표는 병합을 센 실제 열의 머리(제목 행·두 줄 머리·세로 병합을 건너뛴)를 문맥으로 본다. 좁은 칸에서 줄이 바뀐
  번호(900101-⏎1234568, 010-2345-⏎6789), 칸을 나눠 적은 번호(주민등록번호(앞) | (뒤)), 한 칸에 한 글자씩 적은
  별지 서식 번호도 칸 글을 이어 찾는다.
- 저장한 뒤 결과를 다시 읽어 같은 규칙으로 검사한다. 남은 번호가 있으면 결과 파일을 지우고
  exit 2. 미리보기 글은 새로 만들고, 미리보기 그림(PNG·JPEG·GIF·BMP)은 같은 크기의 흰 그림으로 바꾼다.
  형식을 모르는 미리보기 그림이 있으면 저장하지 않고 exit 2.
- 그림 속 글자는 가리지 못한다(결과의 images 수를 보고 사람이 확인한다).
- --strip-exif: 문서 안 JPEG·PNG 사진의 사진 정보(EXIF 찍은 곳(GPS)·기기·날짜, XMP, IPTC)도 지운다.
  그림은 다시 압축하지 않고(화질 그대로) 정보 덩이만 떼며, JPEG 방향 값은 남겨 보이는 모양이 같다.
  저장한 뒤 다시 읽어 사진 정보가 남았으면 결과 파일을 지우고 exit 2. --exif-only 는 번호는 두고 이것만 한다.
- 규칙은 kordoc(MIT) src/redact-rules.ts·src/redact-name-address.ts, 표 문맥은 src/redact-table.ts·
  src/redact-cells.ts, 동작은 src/redact-hwpx.ts를 간추려 옮겼다(v4.26.30 기준).
"""
import json
import os
import sys
import xml.etree.ElementTree as ET

from hwpx_common import PREVIEW_CONTROL_TEXT, blank_preview_image, deleted_parts, utf8_stdio
from hwpx_edit import Package, Q, local, own_ts, text_map
import photo_meta
import pii_rules
import pii_table

PHOTO_EXT = (".jpg", ".jpeg", ".png")


def _shown(text, s, e):
    return text[max(0, s - 8):s] + "[" + text[s:e] + "]" + text[e:e + 8]


def _cell_paras(tc):
    sub = tc.find(Q("subList"))
    return [] if sub is None else sub.findall(Q("p"))


def _para_text(p):
    """문단 글, 글자마다의 자리(text_map과 같다), 강제 줄 나눔 자리(가상 구분자)."""
    text, locs = text_map(p, display=False)
    gaps, k = [], 0
    for t in own_ts(p):
        k += len(t.text or "")
        for child in t:
            ch = PREVIEW_CONTROL_TEXT.get(local(child.tag), "")
            if local(child.tag) == "lineBreak":
                gaps += range(k, k + len(ch))
            k += len(ch) + len(child.tail or "")
    return text, locs, gaps


def _cell_text(tc):
    """칸 글(문단 사이는 빈칸 한 글자), 자리, 가상 구분자(문단 사이·강제 줄 나눔) 자리."""
    text, locs, gaps = "", [], []
    for i, p in enumerate(_cell_paras(tc)):
        if i:
            gaps.append(len(text))
            text += " "
            locs.append(None)
        t, lc, g = _para_text(p)
        gaps += [len(text) + x for x in g]
        text += t
        locs += lc
    return text, locs, gaps


def table_rows(root):
    """표마다 행마다 [(칸, 열 머리 글 또는 None)]. 머리는 pii_table.heading_tracker가 정한다(병합·제목 행·두 줄 머리)."""
    out = []
    for tbl in root.iter(Q("tbl")):
        track = pii_table.heading_tracker()
        for tr in tbl.findall(Q("tr")):
            tcs = tr.findall(Q("tc"))
            grid = []
            for i, tc in enumerate(tcs):
                a, sp = tc.find(Q("cellAddr")), tc.find(Q("cellSpan"))
                col = int(a.get("colAddr", i)) if a is not None else i
                span = int(sp.get("colSpan", 1)) if sp is not None else 1
                down = int(sp.get("rowSpan", 1)) if sp is not None else 1
                text = " ".join(text_map(p, display=False)[0] for p in _cell_paras(tc)).replace("|", " ").strip()
                grid.append((col, span, down, text))
            heads = track(grid)
            out.append([(tc, heads[i], grid[i][3]) for i, tc in enumerate(tcs)])
    return out


def cell_contexts(rows):
    """표 칸 문단마다 (왼쪽 칸 글, 오른쪽 칸 글, 열 머리 글 또는 None). 이름 규칙의 "성명 | 홍길동", 머리칸 "성명" 아래 칸,
    결재란 "주무관 | 김서준"과, 열 머리로만 걸리는 번호("계좌번호" 열 아래 붙여 쓴 번호)가 칸 문맥을 본다."""
    ctx = {}
    for row in rows:
        for i, (tc, header, _t) in enumerate(row):
            left = row[i - 1][2] if i else ""
            right = row[i + 1][2] if i + 1 < len(row) else ""
            for p in _cell_paras(tc):
                ctx[p] = (left, right, header)
    return ctx


def _apply(text, locs, pos, mask):
    """글자 자리 pos(글 기준)를 가림 글자로 바꾼다. 자리가 없는 글자(인라인 컨트롤·가상 구분자)는 건너뛴다."""
    edits = {}
    for i in pos:
        if locs[i] is not None and text[i] != mask:
            owner, kind, idx = locs[i]
            edits.setdefault((owner, kind if kind == "text" else id(kind[1])), [owner, kind, {}])[2][idx] = mask
    for owner, kind, chars in edits.values():
        target = owner if kind == "text" else kind[1]
        attr = "text" if kind == "text" else "tail"
        s = list(getattr(target, attr) or "")
        for idx, ch in chars.items():
            s[idx] = ch
        setattr(target, attr, "".join(s))
    return bool(edits)


def _record(found, entry, text, pos, rid, label, mask, where=None):
    s, e = min(pos), max(pos) + 1
    masked = "".join(mask if i in set(pos) else ch for i, ch in enumerate(text))
    item = {"rule": rid, "label": label, "entry": entry, "before": _shown(text, s, e), "after": _shown(masked, s, e)}
    if where:
        item["where"] = where
    found.append(item)


def redact_paragraph(p, rules, mask, found, entry, ctx=None):
    text, locs = text_map(p, display=False)
    changed = _redact_text(text, locs, rules, mask, found, entry, ctx)
    # 변경 추적으로 지운 글도 파일에 남아 있어 위에서 함께 가린다. 번호 가운데를 고쳐 지운 글이 끼어 있으면
    # ("010-23[99]45-6789") 이어 보아서는 번호로 읽히지 않으므로, 지운 글을 뺀 글로 한 번 더 본다.
    dead = deleted_parts(own_ts(p))
    if dead:
        text, locs = text_map(p, display=False)
        live = [i for i, at in enumerate(locs)
                if at is None or (at[0] if at[1] == "text" else at[1][1]) not in dead]
        changed |= _redact_text("".join(text[i] for i in live), [locs[i] for i in live], rules, mask, found, entry, ctx)
    return changed


def _redact_text(text, locs, rules, mask, found, entry, ctx):
    if ctx:
        left, right, header = ctx
        pre, post = (left + " | ") if left else "", (" | " + right) if right else ""
        joined = pre + text + post
        hits = pii_rules.find(joined, rules, header)
        hits = [h for h in hits if all(len(pre) <= s and e <= len(pre) + len(text) for s, e in h[4])]
        hits = [(h[2], h[3], [i - len(pre) for i in pii_rules.positions(joined, h)]) for h in hits]
    else:
        hits = [(h[2], h[3], pii_rules.positions(text, h)) for h in pii_rules.find(text, rules)]
    changed = False
    for rid, label, pos in hits:
        if pos and _apply(text, locs, pos, mask):
            changed = True
            _record(found, entry, text, pos, rid, label, mask)
    return changed


def redact_tree(root, rules, mask, found, entry):
    """문단 글, 문단·칸을 넘는 번호, 문단 밖 글, 속성값을 가린다. 바꿨으면 True."""
    changed = False
    rules_set = set(rules) if rules is not None else set(pii_rules.NUMBER_IDS)
    rows = table_rows(root)
    ctx = cell_contexts(rows)
    for p in root.iter(Q("p")):
        changed |= redact_paragraph(p, rules, mask, found, entry, ctx.get(p))
    # 줄이 바뀐 번호: 표 칸은 칸 글 전체(문단 사이·강제 줄 나눔), 표 밖 문단은 강제 줄 나눔
    in_cells = set(ctx)
    for row in rows:
        for i, (tc, header, _t) in enumerate(row):
            text, locs, gaps = _cell_text(tc)
            left = row[i - 1][2] if i else ""
            for rid, label, pos in pii_table.broken_hits(text, gaps, left, header, rules_set):
                if _apply(text, locs, pos, mask):
                    changed = True
                    _record(found, entry, text, pos, rid, label, mask, "cell")
    for p in root.iter(Q("p")):
        if p in in_cells:
            continue
        text, locs, gaps = _para_text(p)
        for rid, label, pos in pii_table.broken_hits(text, gaps, "", None, rules_set) if gaps else []:
            if _apply(text, locs, pos, mask):
                changed = True
                _record(found, entry, text, pos, rid, label, mask)
    # 칸을 넘는 번호: 한 행의 칸 글을 이어 본다("주민등록번호 | 900101 | 1234568", 한 칸에 한 글자씩 적은 서식)
    for row in rows:
        parts = [_cell_text(tc) for tc, _h, _t in row]
        texts = [t for t, _l, _g in parts]
        starts, k = [], 0
        for t in texts:
            starts.append(k)
            k += len(t) + 1
        joined = " ".join(texts)
        for rid, label, pos in pii_table.cross_cell_hits(texts, [h for _tc, h, _t in row], rules_set):
            done = False
            for ci, (t, locs, _g) in enumerate(parts):
                mine = [x - starts[ci] for x in pos if starts[ci] <= x < starts[ci] + len(t)]
                done |= bool(mine) and _apply(t, locs, mine, mask)
            if done:
                changed = True
                _record(found, entry, joined, pos, rid, label, mask, "row")
    in_t = set()
    for t in root.iter(Q("t")):
        in_t.update(t.iter())
    for el in root.iter():
        for attr in ("text", "tail"):
            value = getattr(el, attr)
            if not value or (el in in_t and (attr == "text" or el.tag != Q("t"))):
                continue          # hp:t 안 글은 문단에서 이미 봤다
            new, hits = pii_rules.mask_text(value, rules, mask)
            if hits:
                setattr(el, attr, new)
                changed = True
                found += [{"rule": h[2], "label": h[3], "entry": entry, "where": local(el.tag),
                           "before": _shown(value, h[0], h[1]), "after": _shown(new, h[0], h[1])} for h in hits]
        for key, value in list(el.attrib.items()):
            new, hits = pii_rules.mask_text(value, rules, mask)
            if hits:
                el.set(key, new)
                changed = True
                found += [{"rule": h[2], "label": h[3], "entry": entry, "where": f"{local(el.tag)}@{local(key)}",
                           "before": _shown(value, h[0], h[1]), "after": _shown(new, h[0], h[1])} for h in hits]
    return changed


def scan_package(pkg, rules):
    """남은 번호: 문단 글·문단 밖 글·속성값·미리보기 글."""
    left = []
    for name in pkg.names:
        if name.endswith(".xml") or name.endswith(".hpf"):
            root = pkg.tree(name)
            found = []
            redact_tree(root, rules, "●", found, name)   # 사본 트리에서 검사만 한다
            left += found
        elif name.endswith(".txt"):
            text = pkg.read(name).decode("utf-8", "replace")
            left += [{"rule": h[2], "label": h[3], "entry": name, "before": _shown(text, h[0], h[1])}
                     for h in pii_rules.find(text, rules)]
    return left


def photo_names(pkg):
    return [n for n in pkg.names if n.startswith("BinData/") and n.lower().endswith(PHOTO_EXT)]


def strip_photos(pkg):
    """사진 정보를 지운 그림 이름 목록."""
    done = []
    for name in photo_names(pkg):
        new = photo_meta.strip(pkg.read(name))
        if new:
            pkg.put(name, new)
            done.append(name)
    return done


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    rules, mask, dry, names = None, "●", False, False
    exif, exif_only = False, False
    args = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--rules", "--mask") and i + 1 >= len(argv):
            sys.exit(f"{a} 뒤에 값을 주세요.")
        if a == "--rules":
            rules = set(argv[i + 1].split(","))
            bad = rules - set(pii_rules.RULE_IDS)
            if bad:
                sys.exit(f"모르는 규칙: {', '.join(sorted(bad))} (쓸 수 있는 것: {', '.join(pii_rules.RULE_IDS)})")
            i += 2
        elif a == "--mask":
            mask = argv[i + 1]
            if len(mask) != 1 or mask.isalnum():
                sys.exit("--mask 는 글자·숫자가 아닌 한 글자여야 합니다(예: ● *).")
            i += 2
        elif a == "--names":
            names = True
            i += 1
        elif a == "--strip-exif":
            exif = True
            i += 1
        elif a == "--exif-only":
            exif = exif_only = True
            i += 1
        elif a == "--dry-run":
            dry = True
            i += 1
        else:
            args.append(a)
            i += 1
    if len(args) != (1 if dry else 2):
        sys.exit(__doc__)
    if names:
        rules = (set(rules) if rules is not None else set(pii_rules.NUMBER_IDS)) | set(pii_rules.NAME_IDS)
    pkg = Package(args[0])
    found = []
    for name in [] if exif_only else list(pkg.names):
        if not (name.endswith(".xml") or name.endswith(".hpf")) or name == "mimetype":
            continue
        try:
            root = pkg.tree(name)
        except ET.ParseError:
            continue
        if redact_tree(root, rules, mask, found, name):
            pkg.touch(name)
    if not exif_only and not any(n in pkg.dirty for n in pkg.sections()):
        # 미리보기 글(Preview/PrvText.txt)은 본문이 바뀔 때만 저장하면서 새로 만들어진다. 본문은 그대로인데
        # 옛 미리보기나 문서 정보에만 번호가 남은 문서는 여기서 미리보기 글을 직접 가린다.
        for name in [n for n in pkg.names if n.endswith(".txt")]:
            try:
                text = pkg.read(name).decode("utf-8")
            except UnicodeDecodeError:
                continue         # 다른 인코딩은 건드리지 않는다(재검사가 남은 번호를 알려 준다)
            new, hits = pii_rules.mask_text(text, rules, mask)
            if hits:
                pkg.put(name, new)
                found += [{"rule": h[2], "label": h[3], "entry": name, "where": "text",
                           "before": _shown(text, h[0], h[1]), "after": _shown(new, h[0], h[1])} for h in hits]
    # 미리보기 그림(첫 쪽 그림)은 본문을 가려도 이름·번호가 그대로 보인다: 형식(PNG·JPEG·GIF·BMP)과 상관없이
    # 같은 크기의 흰 그림으로 바꾼다. 형식을 모르면 검사하지 못한 것으로 보고 저장하지 않는다(exit 2).
    unchecked = []
    for name in [] if exif_only else [n for n in pkg.names if n.startswith("Preview/PrvImage")]:
        data = pkg.read(name)
        blank = blank_preview_image(data) if data else data
        if blank is None:
            unchecked.append(name)
        elif blank != data:
            pkg.put(name, blank)
    images = sum(1 for n in pkg.names if n.startswith("BinData/"))
    report = {"input": args[0], "masked": len(found), "found": found, "images": images}
    if exif:
        report["exif_stripped"] = strip_photos(pkg)
    if images and not exif_only:
        report["note"] = f"그림 {images}개 안의 글자는 가리지 못했습니다. 그림을 눈으로 확인하세요."
    if unchecked:
        report["unchecked"] = unchecked
        report["error"] = ("형식을 모르는 미리보기 그림이 있어 가리지 못했습니다(첫 쪽 그림에 개인정보가 보일 수 있음). "
                           "한글에서 열어 다시 저장한 뒤 실행하세요.")
    if dry:
        report["dry_run"] = True
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if unchecked:
        report["saved"] = False
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    out = args[1]
    pkg.text_only = set(pkg.sections())     # 글자만 바꾼다: 저장 뒤 태그 순서가 원본과 같은지 본다
    pkg.text_attrs = False                  # (하이퍼링크 주소 같은 속성값은 가릴 수 있다)
    pkg.save(out)
    check = Package(out)
    try:
        left = [] if exif_only else scan_package(check, rules)
        if exif:
            left += [{"rule": "exif", "entry": n} for n in photo_names(check)
                     if photo_meta.has_meta(check.read(n))]
    finally:
        check.close()            # Windows에서 지울 수 있게 먼저 닫는다
    report.update({"output": out, "remaining": left, "saved": not left})
    if left:
        os.remove(out)
        report["error"] = "가린 뒤에도 번호나 사진 정보가 남아 결과 파일을 지웠습니다."
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if left else 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
