#!/usr/bin/env python3
"""용어 흔들림 점검: 한 문서 안에서 같은 대상을 다른 표현으로 섞어 쓴 곳을 찾는다.

    python3 scripts/check_terms.py 문서.hwpx|원고.txt [terms.json] [--no-spacing] [--json]

1) 용어 묶음(terms.json): {"묶음 이름": ["표준 표현", "다른 표현", ...]}. 한 묶음의 표현이 둘 이상
   함께 쓰이면 알린다. 첫 표현을 표준으로 보고 나머지를 그쪽으로 맞추라고 권한다. 표현은 정규식이다.
   '_'로 시작하는 키는 설명으로 보고 건너뛴다. 보기: examples/terms.json
   여러 표현이 같은 자리에 걸리면(예: "기록"과 "독서 기록") 긴 쪽 하나로만 센다.
2) 띄어쓰기 흔들림(기본으로 켜짐): 같은 두 낱말을 띄어 쓴 곳과 붙여 쓴 곳이 함께 있으면 알린다
   (예: "학급 문고" 3회, "학급문고" 1회). 두 쪽 모두 두 글자 이상 한글 낱말일 때만 본다.
   어느 쪽이 맞는지는 판단하지 않는다(표준국어대사전·기관 표기 기준으로 사람이 정한다).

내용·맞춤법은 보지 않고 표기만 본다. 결과는 사람이 판단할 힌트다.
종료 코드: 흔들림이 있으면 1, 없으면 0, 입력 오류는 2.

용어 묶음 점검은 yoorrard/hangeul-gosu(MIT) tools/lint_style.py의 terms.json 기능을 옮겨 왔다
(THIRD_PARTY_NOTICES.md 참조). 겹친 표현 처리와 띄어쓰기 흔들림은 여기서 보탰다.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from review_text import read_text

HANGUL = "가-힣"
_WORD = re.compile(rf"[{HANGUL}]+")


def check_groups(text, terms):
    """[(묶음, [(표현, 횟수), ...]), ...]: 두 표현 이상이 쓰인 묶음만."""
    out = []
    for group, variants in terms.items():
        if group.startswith("_") or not isinstance(variants, list) or len(variants) < 2:
            continue
        order = sorted(range(len(variants)), key=lambda k: -len(variants[k]))
        pattern = re.compile("|".join(f"(?P<v{k}>{variants[k]})" for k in order))
        counts = Counter(m.lastgroup for m in pattern.finditer(text))
        used = [(variants[k], counts[f"v{k}"]) for k in range(len(variants)) if counts[f"v{k}"]]
        if len(used) > 1:
            out.append((group, used))
    return out


def check_spacing(text, min_len=2):
    """[(띄운 꼴, 띄운 횟수, 붙인 꼴, 붙인 횟수), ...].

    낱말 a 뒤에 낱말 b…가 오고, 문서 어딘가에 a로 시작해 b…와 앞부분이 두 글자 이상 같은 낱말이 있으면
    한 쌍으로 본다. 조사가 붙어도("학급 문고를" / "학급문고에") 같은 쌍 "학급 문고"로 센다."""
    spaced = Counter()
    for line in text.splitlines():
        words = line.split()
        for a, b in zip(words, words[1:]):
            if re.fullmatch(rf"[{HANGUL}]{{{min_len},}}", a):
                head = _WORD.match(b)
                if head and len(head.group()) >= min_len:
                    spaced[(a, head.group())] += 1
    if not spaced:
        return []
    tokens = Counter(m.group() for m in _WORD.finditer(text))
    by_head = {}
    for tok in tokens:
        for k in range(min_len, len(tok) - min_len + 1):
            by_head.setdefault(tok[:k], []).append(tok)
    pairs = {}
    for (a, b), n in spaced.items():
        for tok in by_head.get(a, ()):
            rest = tok[len(a):]
            k = 0
            while k < min(len(rest), len(b)) and rest[k] == b[k]:
                k += 1
            if k < min_len:
                continue
            seen = pairs.setdefault((a, b[:k]), [set(), set()])
            seen[0].add((b, n))
            seen[1].add(tok)
    out = []
    for (a, p), (spaced_words, joined_words) in sorted(pairs.items()):
        out.append((f"{a} {p}", sum(n for _, n in spaced_words), a + p, sum(tokens[t] for t in joined_words)))
    return out


def main():
    parser = argparse.ArgumentParser(description="용어 흔들림 점검(같은 대상을 다른 표현으로 섞어 씀)")
    parser.add_argument("document", help="HWPX 또는 UTF-8 텍스트")
    parser.add_argument("terms", nargs="?", type=Path, help='용어 묶음 JSON: {"묶음": ["표준", "다른 표현", ...]}')
    parser.add_argument("--no-spacing", action="store_true", help="띄어쓰기 흔들림은 보지 않는다")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        text = read_text(args.document)
        terms = json.loads(args.terms.read_text(encoding="utf-8-sig")) if args.terms else {}
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    if not isinstance(terms, dict):
        parser.exit(2, "용어 묶음 JSON은 {\"묶음 이름\": [표현, ...]} 꼴이어야 합니다.\n")
    try:
        groups = check_groups(text, terms)
    except re.error as exc:
        parser.exit(2, f"용어 묶음의 정규식 오류: {exc}\n")
    spacing = [] if args.no_spacing else check_spacing(text)
    if args.json:
        print(json.dumps({
            "terms": [{"group": g, "used": [{"term": t, "count": n} for t, n in used], "preferred": terms[g][0]}
                      for g, used in groups],
            "spacing": [{"spaced": s, "spaced_count": n, "joined": j, "joined_count": m}
                        for s, n, j, m in spacing],
        }, ensure_ascii=False, indent=2))
    else:
        if args.terms:
            print("== 용어 묶음 흔들림 ==")
            for g, used in groups:
                print(f"  [{g}] " + ", ".join(f"{t} {n}회" for t, n in used) + f" → 표준: {terms[g][0]}")
            print(f"  {len(groups)}묶음")
        if not args.no_spacing:
            print("== 띄어쓰기 흔들림(어느 쪽이 맞는지는 사람이 정함) ==")
            for s, n, j, m in spacing:
                print(f"  '{s}' {n}회 / '{j}' {m}회")
            print(f"  {len(spacing)}쌍")
    return int(bool(groups or spacing))


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    sys.exit(main())
