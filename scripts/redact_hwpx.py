#!/usr/bin/env python3
"""한글 문서(.hwpx)의 개인정보 번호를 서식 그대로 가린 사본을 만든다 (표준 라이브러리만 사용).

  python3 redact_hwpx.py 문서.hwpx 가린문서.hwpx [--names] [--rules rrn,phone,...] [--mask ●]
  python3 redact_hwpx.py 문서.hwpx --dry-run [--names]   # 무엇을 가릴지만 보여 준다(저장 안 함)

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
- 저장한 뒤 결과를 다시 읽어 같은 규칙으로 검사한다. 남은 번호가 있으면 결과 파일을 지우고
  exit 2. 미리보기 글·그림은 새로 만든다.
- 그림 속 글자는 가리지 못한다(결과의 images 수를 보고 사람이 확인한다).
- 규칙은 kordoc(MIT) src/redact-rules.ts·src/redact-name-address.ts, 동작은 src/redact-hwpx.ts를 간추려 옮겼다.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

from hwpx_common import utf8_stdio
from hwpx_edit import Package, Q, local, own_ts, text_map
import pii_rules


def _shown(text, s, e):
    return text[max(0, s - 8):s] + "[" + text[s:e] + "]" + text[e:e + 8]


def cell_contexts(root, rules):
    """표 칸 문단마다 (왼쪽 칸 글, 오른쪽 칸 글, 열 머리칸 글 또는 None(첫 행)). 이름·주소 규칙이 "성명 | 홍길동",
    머리칸 "성명" 아래 칸, 결재란 "주무관 | 김서준" 같은 칸 문맥을 본다."""
    if not rules or not set(rules) & set(pii_rules.NAME_IDS):
        return {}

    def paras(tc):
        sub = tc.find(Q("subList"))
        return [] if sub is None else sub.findall(Q("p"))

    def text(tc):
        return " ".join(text_map(p, display=False)[0] for p in paras(tc)).replace("|", " ").strip()

    ctx = {}
    for tbl in root.iter(Q("tbl")):
        rows = tbl.findall(Q("tr"))
        first = {}
        for tc in rows[0].findall(Q("tc")) if rows else []:
            a, sp = tc.find(Q("cellAddr")), tc.find(Q("cellSpan"))
            c0 = int(a.get("colAddr", 0)) if a is not None else 0
            for dc in range(int(sp.get("colSpan", 1)) if sp is not None else 1):
                first[c0 + dc] = tc
        for ri, tr in enumerate(rows):
            tcs = tr.findall(Q("tc"))
            for i, tc in enumerate(tcs):
                a = tc.find(Q("cellAddr"))
                col = int(a.get("colAddr", i)) if a is not None else i
                head = first.get(col)
                header = None if ri == 0 or head is None or head is tc else text(head)
                left = text(tcs[i - 1]) if i else ""
                right = text(tcs[i + 1]) if i + 1 < len(tcs) else ""
                for p in paras(tc):
                    ctx[p] = (left, right, header)
    return ctx


def redact_paragraph(p, rules, mask, found, entry, ctx=None):
    text, locs = text_map(p, display=False)
    if ctx:
        left, right, header = ctx
        pre, post = (left + " | ") if left else "", (" | " + right) if right else ""
        joined, joined_hits = pii_rules.mask_text(pre + text + post, rules, mask, header,
                                                  limit=(len(pre), len(pre) + len(text)))
        masked = joined[len(pre):len(pre) + len(text)]
        hits = [(s - len(pre), e - len(pre), rid, label, sp) for s, e, rid, label, sp in joined_hits]
        hits = [(max(s, 0), min(e, len(text)), rid, label, sp) for s, e, rid, label, sp in hits]
    else:
        masked, hits = pii_rules.mask_text(text, rules, mask)
    if not hits:
        return False
    edits = {}
    for i, (a, b) in enumerate(zip(text, masked)):
        if a != b and locs[i] is not None:
            owner, kind, idx = locs[i]
            edits.setdefault((owner, kind if kind == "text" else id(kind[1])), [owner, kind, {}])[2][idx] = b
    for owner, kind, chars in edits.values():
        target = owner if kind == "text" else kind[1]
        attr = "text" if kind == "text" else "tail"
        s = list(getattr(target, attr) or "")
        for idx, ch in chars.items():
            s[idx] = ch
        setattr(target, attr, "".join(s))
    for s, e, rid, label, _span in hits:
        found.append({"rule": rid, "label": label, "entry": entry, "before": _shown(text, s, e),
                      "after": _shown(masked, s, e)})
    return True


def redact_tree(root, rules, mask, found, entry):
    """문단 글, 문단 밖 글, 속성값을 가린다. 바꿨으면 True."""
    changed = False
    ctx = cell_contexts(root, rules)
    for p in root.iter(Q("p")):
        changed |= redact_paragraph(p, rules, mask, found, entry, ctx.get(p))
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


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    rules, mask, dry, names = None, "●", False, False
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
    for name in list(pkg.names):
        if not (name.endswith(".xml") or name.endswith(".hpf")) or name == "mimetype":
            continue
        try:
            root = pkg.tree(name)
        except ET.ParseError:
            continue
        if redact_tree(root, rules, mask, found, name):
            pkg.touch(name)
    if not any(n in pkg.dirty for n in pkg.sections()):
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
    images = sum(1 for n in pkg.names if n.startswith("BinData/"))
    report = {"input": args[0], "masked": len(found), "found": found, "images": images}
    if images:
        report["note"] = f"그림 {images}개 안의 글자는 가리지 못했습니다. 그림을 눈으로 확인하세요."
    if dry:
        report["dry_run"] = True
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    out = args[1]
    pkg.text_only = set(pkg.sections())     # 글자만 바꾼다: 저장 뒤 태그 순서가 원본과 같은지 본다
    pkg.text_attrs = False                  # (하이퍼링크 주소 같은 속성값은 가릴 수 있다)
    pkg.save(out)
    check = Package(out)
    try:
        left = scan_package(check, rules)
    finally:
        check.close()            # Windows에서 지울 수 있게 먼저 닫는다
    report.update({"output": out, "remaining": left, "saved": not left})
    if left:
        os.remove(out)
        report["error"] = "가린 뒤에도 번호가 남아 결과 파일을 지웠습니다."
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if left else 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
