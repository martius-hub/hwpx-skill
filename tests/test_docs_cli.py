"""문서–CLI 정합성: SKILL.md·README.md·references/*.md·evals/*.md 의 명령 예시가 실제 스크립트와 맞는지.

코드 블록과 `백틱` 안에 쓴 `이름.py --플래그` 만 본다(산문 속 언급은 다른 도구 이야기일 수 있어 뺀다).
- 이름.py 가 저장소에 있어야 한다(scripts/, examples/ 아래).
- 그 뒤에 붙은 --플래그 글자가 스크립트 소스에 있어야 한다(argparse·수동 파싱 모두 소스에 플래그 글이 남는다).
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / 'SKILL.md', ROOT / 'README.md', *sorted((ROOT / 'references').glob('*.md')),
        *sorted((ROOT / 'evals').glob('*.md'))]
# 다른 저장소의 스크립트를 출처로 밝히는 언급(이 저장소에 없는 것이 맞다)
EXTERNAL = {'bodojaryo.py'}
CMD = re.compile(r'(?<![\w/.-])(?:\S*/)?([a-z][a-z0-9_]*\.py)\b')
FLAG = re.compile(r'(?<![\w-])(--[a-z][a-z0-9-]*)')


def scripts():
    found = {}
    for base in ('scripts', 'examples', 'evals'):
        for p in (ROOT / base).rglob('*.py'):
            if 'vendor' not in p.parts:
                found.setdefault(p.name, []).append(p)
    return found


def snippets(text):
    """(줄 번호, 코드 조각): 코드 블록의 줄과 산문 속 `백틱` 조각."""
    in_code = False
    for ln, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith('```'):
            in_code = not in_code
            continue
        if in_code:
            yield ln, line
        else:
            for m in re.finditer(r'`([^`]+)`', line):
                yield ln, m.group(1)


def drift():
    known = scripts()
    sources = {}
    problems = []
    for doc in DOCS:
        rel = doc.relative_to(ROOT)
        for ln, snip in snippets(doc.read_text(encoding='utf-8')):
            hits = list(CMD.finditer(snip))
            for i, m in enumerate(hits):
                name = m.group(1)
                if name in EXTERNAL:
                    continue
                if name not in known:
                    problems.append(f'{rel}:{ln}: 없는 스크립트 {name}')
                    continue
                if name not in sources:
                    sources[name] = '\n'.join(p.read_text(encoding='utf-8') for p in known[name])
                seg = snip[m.end():hits[i + 1].start() if i + 1 < len(hits) else len(snip)]
                for flag in FLAG.findall(seg):
                    if flag not in sources[name]:
                        problems.append(f'{rel}:{ln}: {name} 에 없는 옵션 {flag}')
    return problems


def slug(heading):
    """GitHub 제목 앵커: 소문자, 글자·숫자·_·-·빈칸만 남기고 빈칸은 -."""
    return re.sub(r'[^\w\- ]', '', heading.strip().lower()).replace(' ', '-')


def anchors(path):
    found, in_code = set(), False
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.lstrip().startswith('```'):
            in_code = not in_code
        elif not in_code and (m := re.match(r'#{1,6} (.+)', line)):
            found.add(slug(m.group(1)))
    return found


def broken_links():
    """문서 안 상대 링크(파일·#앵커)가 가리키는 곳이 있는지."""
    problems, cache = [], {}
    for doc in DOCS:
        rel = doc.relative_to(ROOT)
        text = re.sub(r'```.*?```', '', doc.read_text(encoding='utf-8'), flags=re.S)
        text = re.sub(r'`[^`\n]*`', '', text)          # 인라인 코드 속 예시 링크는 문서 링크가 아니다
        for target in re.findall(r'\]\(([^)\s]+)\)', text):
            if re.match(r'[a-z]+:', target):          # http:, https:, mailto:
                continue
            file, _, anchor = target.partition('#')
            dest = (doc.parent / file).resolve() if file else doc
            if not dest.exists():
                problems.append(f'{rel}: 없는 파일 {target}')
                continue
            if anchor and dest.suffix == '.md':
                if dest not in cache:
                    cache[dest] = anchors(dest)
                if anchor not in cache[dest]:
                    problems.append(f'{rel}: 없는 앵커 {target}')
    return problems


class DocsMatchCli(unittest.TestCase):
    def test_doc_links_resolve(self):
        problems = broken_links()
        self.assertEqual(problems, [], '깨진 문서 링크:\n' + '\n'.join(problems))

    def test_documented_commands_exist(self):
        problems = drift()
        self.assertEqual(problems, [], '문서의 명령 예시가 실제 CLI와 다릅니다:\n' + '\n'.join(problems))

    def test_checker_catches_drift(self):
        """검사기 자체가 없는 옵션·스크립트를 잡는지(조용히 통과하는 검사가 되지 않게)."""
        text = '```\npython3 scripts/check_hwpx.py a.hwpx --no-such-flag\n```\n`ghost_tool.py --x`'
        got = list(snippets(text))
        self.assertEqual([ln for ln, _ in got], [2, 4])
        known = scripts()
        self.assertIn('check_hwpx.py', known)
        self.assertNotIn('ghost_tool.py', known)
        src = known['check_hwpx.py'][0].read_text(encoding='utf-8')
        self.assertNotIn('--no-such-flag', src)


if __name__ == '__main__':
    unittest.main()
