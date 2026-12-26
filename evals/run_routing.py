#!/usr/bin/env python3
"""라우팅 평가 세트(evals/routing.md)를 모델에 돌려 채점한다.

요청마다 SKILL.md 를 시스템 프롬프트로 주고 "실행할 명령"만 JSON 으로 받아, routing.md 의
기대 도구·꼭 붙일 옵션·피해야 할 선택과 견준다(요청마다 3점).

사용:
  python3 evals/run_routing.py [--model sonnet] [--only 1,6-2,10] [--jobs 4]
                               [--skill SKILL.md] [--save 답.json] [--responses 답.json] [--json]

  --responses  모델을 부르지 않고 저장한 답(--save 로 남긴 것)만 다시 채점한다(네트워크 없음).
  --skill      다른 SKILL.md(줄인 판 등)로 같은 세트를 돌려 견줄 때.
모델 호출은 Claude Code CLI(`claude -p`)로 한다. 도구·MCP·스킬은 끄고 글로만 답하게 한다.

채점(자동):
  도구   기대 도구 칸의 첫 스크립트(xxx.py)가 답의 명령에 있으면 1점
  옵션   꼭 붙일 칸의 `--옵션`·`"명세 키"`·스크립트 이름과 기대 도구 칸의 `"명세 키"`가 답에 모두 있으면
         1점(적힌 것이 없으면 1점). `(선택: …)` 안은 채점하지 않고, `(순서: `a.py` → `b.py`/`c.py`)` 는 명령이
         그 차례로 나오는지 본다. 없는 스크립트·옵션을 쓴 명령이 있으면 0점
  피함   피해야 할 칸의 `x.py`·`x.py fill`·`--옵션`·`"키":` 가 답에 없고, 한 명령이 같은 .hwpx 를 읽고
         쓰지(덮어쓰기) 않으면 1점. 글로만 적힌 칸은 자동으로 가릴 수 없어 1점을 주고 "manual" 로 표시한다
exit 0, 모델을 부르지 못하면 exit 2.
"""
import argparse
import concurrent.futures
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from hwpx_common import utf8_stdio  # noqa: E402
ROW = re.compile(r"^\|\s*(\d[\d-]*)\s*\|(.*)\|\s*$")
SCRIPT = re.compile(r"\b([a-z_]+\.py)\b")
OPTION = re.compile(r"(?<![\w-])(--[a-z][\w-]*)")
SPEC_KEY = re.compile(r'"([a-z_]+)"\s*:')

PROMPT = """너는 아래 SKILL.md 를 쓰는 에이전트다. 사용자 요청을 처리하려고 실행할 명령을 차례대로 적어라.
파일은 이미 있다고 보고, 실제 파일 이름은 요청에 맞게 지어도 된다. 명세 JSON 이 필요하면 넣을 핵심 키를
notes 에 적는다. 설명 없이 JSON 하나만 답한다:
{"commands": ["python3 scripts/... ", ...], "notes": "명세 키·판단 한두 줄"}

<SKILL.md>
{skill}
</SKILL.md>"""


def cells(line):
    body = line.strip()[1:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def load_cases(path):
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if not m:
            continue
        c = cells(line)
        if len(c) < 5:
            continue
        cases.append({"id": c[0], "request": c[1].strip('"“”'), "tool": c[2], "must": c[3], "avoid": c[4]})
    return cases


OPTIONAL = re.compile(r"\(선택:[^)]*\)")
ORDER = re.compile(r"\(순서:([^)]*)\)")
CODE = re.compile(r"`([^`]+)`")


def order_steps(cell):
    """(순서: `a.py` → `b.py`/`c.py fill`) -> [["a.py"], ["b.py", "c.py fill"]]. 빗금은 어느 것이든 하나."""
    m = ORDER.search(cell)
    return [CODE.findall(step) for step in m.group(1).split("→")] if m else []


def avoided(case, tools):
    """피할 칸의 코드 조각에서 자동으로 가릴 것: 스크립트(`x.py`), 하위 명령까지(`x.py fill`), `--옵션`, `"키":`."""
    out = []
    for code in CODE.findall(case["avoid"]):
        if re.fullmatch(r'"[a-z_]+":|--[a-z][\w-]*|[a-z_]+\.py [a-z]+', code):
            out.append(code)
        else:
            out += [s for s in SCRIPT.findall(code) if s not in tools]
    return list(dict.fromkeys(out))


def expected(case):
    tools = SCRIPT.findall(case["tool"])
    must_cell = ORDER.sub("", OPTIONAL.sub("", case["must"]))   # (선택: …) 은 채점하지 않고 (순서: …) 는 따로 본다
    must = (OPTION.findall(must_cell) + SPEC_KEY.findall(must_cell) + SPEC_KEY.findall(case["tool"])
            + SCRIPT.findall(must_cell))
    return tools[:1], list(dict.fromkeys(must)), avoided(case, tools)


def has(text, name):
    # 경계는 영문·숫자로만 본다: "lanes는 true" 처럼 조사가 붙어도 같은 이름이다
    return re.search(r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])", text) is not None


def parse_answer(answer):
    """답 글 -> (명령 목록, 명령+notes 글). JSON 이 깨졌으면 commands 배열만이라도 읽고, 없으면 글 전체를 명령 하나로 본다."""
    text = answer or ""
    head = re.search(r'"commands"\s*:\s*(?=\[)', text)
    if head:
        try:
            commands, end = json.JSONDecoder().raw_decode(text, head.end())
        except ValueError:
            return [text], text
        return [str(c) for c in commands], "\n".join([str(c) for c in commands] + [text[end:].replace('\\"', '"')])
    return [text], text


def sets_key(text, key):
    """명세에 "키": 값 을 넣었는가. 'lanes: true 를 더한다' 처럼 뒤에 말이 이어지면 설명이라 치지 않는다."""
    return re.search(r'(?<!\w)' + key + r'"?\s*:\s*(?:true|\d+|"[^"]*"|[\[{])(?=\s*[,}\]]|[\[{"]|$)', text, re.M) is not None


def bad_calls(commands):
    """scripts/ 에 없는 스크립트, 없는 견본 파일, 그 스크립트 소스에 없는 옵션, 한 명령에서 같은 .hwpx 를 두 번 쓴 곳(덮어쓰기)."""
    unknown, overwrite = [], []
    made = set(re.findall(r"(?:>\s*|\bcp\s+\S+\s+)((?:examples|templates)/\S+)", "\n".join(commands)))
    for command in commands:
        command = re.sub(r"\$\([^()]*\)", "FILE", command)      # $(ls -t …) 안의 옵션은 스크립트 것이 아니다
        for sample in re.findall(r"(?<![\w/.-])(?:examples|templates)/[\w./-]+\.(?:json|hwpx)(?!\w)", command):
            if sample not in made and not (ROOT / sample).is_file():
                unknown.append(f"없는 견본 {sample}")
        for m in re.finditer(r"scripts/([a-z_]+\.py)([^\n|;&]*)", command):
            path = ROOT / "scripts" / m.group(1)
            if not path.is_file():
                unknown.append(f"없는 스크립트 {m.group(1)}")
                continue
            source = path.read_text(encoding="utf-8")
            args = re.sub(r"'[^']*'|\"[^\"]*\"", lambda q: q.group(0)[1:-1].replace(" ", "_"), m.group(2)).split()
            for arg in args:
                flag = arg.split("=")[0]
                if re.fullmatch(r"--[a-z][\w-]*|-[a-z]", flag) and flag not in ("-h", "--help") \
                        and not re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", source):
                    unknown.append(f"{m.group(1)} 에 없는 옵션 {flag}")
            if m.group(1) == "image_form.py" and "overlay" in args and any(x.endswith((".hwpx", ".json")) for x in args):
                unknown.append("image_form.py overlay 에 그림이 아닌 파일")
            files = [x for x in args if x.endswith(".hwpx")]
            overwrite += [f"원본 덮어쓰기 {x}" for x in dict.fromkeys(files) if files.count(x) > 1]
    return list(dict.fromkeys(unknown)), list(dict.fromkeys(overwrite))


def out_of_order(commands, steps):
    """steps 가 차례대로 나오지 않으면 처음 어긋난 단계, 맞으면 None. 단계마다 앞 단계 뒤에 처음 나와야 한다."""
    text, last = "\n".join(commands), -1
    for names in steps:
        found = [m.start() for n in names for m in re.finditer(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", text)]
        if not found or min(found) < last:
            return "/".join(names)
        last = min(found)
    return None


def score(case, answer):
    """answer: 모델 답 글(JSON 이 아니어도 된다). 점수와 이유를 낸다.
    스크립트·옵션은 명령에서만, 명세 키는 notes 까지 본다(notes 의 "--origin 없이" 같은 설명을 쓴 것으로 치지 않게)."""
    commands, everything = parse_answer(answer)
    text = "\n".join(commands)
    tool, must, avoid = expected(case)
    out = {"id": case["id"], "request": case["request"], "tool": 1, "options": 1, "avoid": 1, "notes": []}
    if tool and not has(text, tool[0]):
        out["tool"] = 0
        out["notes"].append(f"도구 {tool[0]} 없음")
    missing = [m for m in must if not has(text if m.startswith("--") or m.endswith(".py") else everything, m)]
    if missing:
        out["options"] = 0
        out["notes"].append("빠진 옵션·키: " + ", ".join(missing))
    unknown, overwrite = bad_calls(commands)
    if unknown:
        out["options"] = 0
        out["notes"].append("돌지 않는 명령: " + ", ".join(unknown))
    late = out_of_order(commands, order_steps(case["must"]))
    if late:
        out["options"] = 0
        out["notes"].append(f"순서가 다름: {late}")
    used = [a for a in avoid if (sets_key(everything, a[1:-2]) if a.endswith(":") else has(text, a))] + overwrite
    if used:
        out["avoid"] = 0
        out["notes"].append("피해야 할 선택: " + ", ".join(used))
    elif not avoid:
        out["notes"].append("manual: 피할 선택은 글로만 적혀 있어 사람이 본다")
    out["score"] = out["tool"] + out["options"] + out["avoid"]
    return out


def ask(skill_text, request, model):
    cmd = ["claude", "-p", request, "--model", model, "--tools", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence",
           "--system-prompt", PROMPT.replace("{skill}", skill_text)]
    r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=300,
                       cwd=str(ROOT / "evals"))
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300])
    return r.stdout.strip()


def pick(cases, only):
    if not only:
        return cases
    want = set(x.strip() for x in only.split(","))
    return [c for c in cases if c["id"] in want]


def main():
    ap = argparse.ArgumentParser(description="라우팅 평가 세트를 모델에 돌려 채점")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--only", help="돌릴 번호(쉼표로), 예: 1,6-2,10")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--skill", default=str(ROOT / "SKILL.md"))
    ap.add_argument("--cases", default=str(ROOT / "evals" / "routing.md"))
    ap.add_argument("--save", help="모델 답을 JSON 으로 남긴다")
    ap.add_argument("--responses", help="저장한 답으로만 채점(모델을 부르지 않음)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    cases = pick(load_cases(Path(a.cases)), a.only)
    if not cases:
        sys.exit("돌릴 요청이 없습니다(--only 번호 확인).")
    if a.responses:
        answers = json.loads(Path(a.responses).read_text(encoding="utf-8"))
    else:
        skill_text = Path(a.skill).read_text(encoding="utf-8")
        answers = {}
        try:
            with concurrent.futures.ThreadPoolExecutor(max(1, a.jobs)) as pool:
                futs = {pool.submit(ask, skill_text, c["request"], a.model): c["id"] for c in cases}
                for f in concurrent.futures.as_completed(futs):
                    answers[futs[f]] = f.result()
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"모델을 부르지 못했습니다: {e}", file=sys.stderr)
            return 2
        if a.save:
            Path(a.save).write_text(json.dumps(answers, ensure_ascii=False, indent=2), encoding="utf-8")
    results = [score(c, answers.get(c["id"], "")) for c in cases]
    total, full = sum(r["score"] for r in results), 3 * len(results)
    report = {"skill": a.skill if not a.responses else None, "model": None if a.responses else a.model,
              "score": total, "max": full, "results": results}
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for r in results:
            mark = "" if r["score"] == 3 else "  ← " + "; ".join(n for n in r["notes"] if not n.startswith("manual"))
            print(f"{r['id']:>4}  {r['score']}/3  {r['request'][:40]}{mark}")
        print(f"합계 {total}/{full}")
    return 0


if __name__ == "__main__":
    utf8_stdio()                 # Windows 코드 페이지(cp1252·cp949)에서도 한글 출력이 깨지지 않게
    sys.exit(main())
