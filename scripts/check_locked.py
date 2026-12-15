"""확정 문구 누락·변경을 점검한다 (hangeul-gosu MIT 이식, THIRD_PARTY_NOTICES.md 참조)."""
import argparse
from collections import Counter
import difflib
from pathlib import Path
import re

from review_text import read_text


def norm(text):
    return re.sub(r'\s+', '', text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('document', help='HWPX 또는 UTF-8 텍스트')
    parser.add_argument('locked', type=Path, help="고정할 문구를 한 줄에 하나씩 적은 UTF-8 파일('#'으로 시작하는 줄은 건너뜀)")
    args = parser.parse_args()
    try:
        document = read_text(args.document)
        locked = [p.strip() for p in args.locked.read_text(encoding='utf-8-sig').splitlines()
                  if p.strip() and not p.lstrip().startswith('#')]   # '#' 줄은 설명
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')
    if not locked:
        parser.error('점검할 확정 문구가 없습니다.')
    # Don't join adjacent paragraphs or cells into a fictitious match. In a
    # table line emitted by dumptext, split the explicit cell/paragraph markers.
    parts = []
    for line in document.splitlines():
        if line.lstrip().startswith('▦ '):
            parts.extend(re.split(r' \| | / ', line.lstrip()[2:]))
        elif line.lstrip().startswith(('† ', '◇ ', '◈ ')):
            parts.extend(line.lstrip()[2:].split(' / '))
        else:
            parts.append(line)
    normalized = [norm(p) for p in parts if p.strip()]
    seen = Counter()
    missing = 0
    for phrase in locked:
        key = norm(phrase)
        seen[key] += 1
        if sum(line.count(key) for line in normalized) >= seen[key]:
            continue
        missing += 1
        near = difflib.get_close_matches(key, normalized, n=1, cutoff=0.6)
        print(f'누락 또는 변경: {phrase}' + (f' (비슷한 문구: {near[0]})' if near else ''))
    print(f'확정 문구 {len(locked)}개 가운데 누락 또는 변경 {missing}개')
    return int(bool(missing))


if __name__ == '__main__':
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    raise SystemExit(main())
