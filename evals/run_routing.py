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
         1점(없으면 1점). `(선택: …)` 안은 채점하지 않는다
  피함   피해야 할 칸에 스크립트 이름이 있으면 그것이 답에 없을 때 1점. 글로만 적힌 칸은
         자동으로 가릴 수 없어 1점을 주고 "manual" 로 표시한다(사람이 답을 보고 판단)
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


def expected(case):
    tools = SCRIPT.findall(case["tool"])
    must_cell = OPTIONAL.sub("", case["must"])           # (선택: …) 은 요청에 따라 붙이는 것이라 채점하지 않는다
    must = (OPTION.findall(must_cell) + SPEC_KEY.findall(must_cell) + SPEC_KEY.findall(case["tool"])
            + SCRIPT.findall(must_cell))
    avoid = [s for s in SCRIPT.findall(case["avoid"]) if s not in tools]
    return tools[:1], list(dict.fromkeys(must)), list(dict.fromkeys(avoid))


def has(text, name):
    return re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", text) is not None


def score(case, answer):
    """answer: 모델 답 글(JSON 이 아니어도 된다). 점수와 이유를 낸다."""
    text = answer or ""
    tool, must, avoid = expected(case)
    out = {"id": case["id"], "request": case["request"], "tool": 1, "options": 1, "avoid": 1, "notes": []}
    if tool and not has(text, tool[0]):
        out["tool"] = 0
        out["notes"].append(f"도구 {tool[0]} 없음")
    missing = [m for m in must if not has(text, m)]
    if missing:
        out["options"] = 0
        out["notes"].append("빠진 옵션·키: " + ", ".join(missing))
    used = [a for a in avoid if has(text, a)]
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
