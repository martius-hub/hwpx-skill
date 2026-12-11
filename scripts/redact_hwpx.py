#!/usr/bin/env python3
"""한글 문서(.hwpx)의 개인정보 번호를 서식 그대로 가린 사본을 만든다 (표준 라이브러리만 사용).

  python3 redact_hwpx.py 문서.hwpx 가린문서.hwpx [--rules rrn,phone,...] [--mask ●]
  python3 redact_hwpx.py 문서.hwpx --dry-run         # 무엇을 가릴지만 보여 준다(저장 안 함)

가리는 것(--rules 기본은 모두): rrn 주민·외국인등록번호, phone 전화(+82 포함), email 전자우편,
card 카드번호(Luhn), account 계좌번호(계좌·은행 이름표 옆), passport 여권번호,
driver 운전면허번호, brn 사업자등록번호(검증 숫자). 이름·주소는 가리지 않는다.

- 글자 수는 그대로 두고 번호의 숫자·글자만 가림 글자(기본 ●)로 바꾼다. 붙임표·빈칸, 글자 모양,
  run, 표는 그대로다. 주민번호는 뒤 7자리, 전화는 가운데 자리, 전자우편은 첫 글자 뒤 로컬 부분,
  카드는 가운데 8자리, 계좌는 끝 묶음 앞, 사업자번호는 뒤 5자리를 가린다.
- 본문·표 칸·글상자·머리말·꼬리말·각주·메모의 글, 문단 밖 글(문서 정보 등), 모든 속성값
  (누름틀 안내문, 하이퍼링크 주소 등)을 본다. run이 갈라 놓은 번호도 문단 글을 이어서 찾는다.
- 저장한 뒤 결과를 다시 읽어 같은 규칙으로 검사한다. 남은 번호가 있으면 결과 파일을 지우고
  exit 2. 미리보기 글·그림은 새로 만든다.
- 그림 속 글자는 가리지 못한다(결과의 images 수를 보고 사람이 확인한다).
- 규칙은 kordoc(MIT) src/redact-rules.ts, 동작은 src/redact-hwpx.ts를 간추려 옮겼다.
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


def redact_paragraph(p, rules, mask, found, entry):
    text, locs = text_map(p, display=False)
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
    for p in root.iter(Q("p")):
        changed |= redact_paragraph(p, rules, mask, found, entry)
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
    rules, mask, dry = None, "●", False
    args = []
    i = 0
    while i < len(argv):
        a = argv[i]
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
        elif a == "--dry-run":
            dry = True
            i += 1
        else:
            args.append(a)
            i += 1
    if len(args) != (1 if dry else 2):
        sys.exit(__doc__)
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
    images = sum(1 for n in pkg.names if n.startswith("BinData/"))
    report = {"input": args[0], "masked": len(found), "found": found, "images": images}
    if images:
        report["note"] = f"그림 {images}개 안의 글자는 가리지 못했습니다. 그림을 눈으로 확인하세요."
    if dry:
        report["dry_run"] = True
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    out = args[1]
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
