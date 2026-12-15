#!/usr/bin/env python3
"""make_previews.py - examples/ 의 예시마다 첫 쪽 미리보기 그림(examples/previews/<이름>.png)을 다시 만든다.

  python3 examples/make_previews.py [이름 ...] [--engine rhwp|auto]

예시를 고치면 이 스크립트로 그림을 새로 만든다. 이름을 주면 그 예시만(예: quote resume plan).
예시를 만드는 도구(make_hwpx_blocks.py·fill_fields_hwpx.py·hwpx_diagrams.py)로 .hwpx 를 만들고
render_hwpx.py 로 첫 쪽을 그린 뒤 가로 640px 로 줄여 저장한다. Node.js 18+·Pillow 필요.
rhwp 렌더는 근사라 한컴 화면과 몇 mm 다를 수 있다(그림은 고르기 위한 참고용).
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
SCRIPTS = ROOT / "scripts"
OUT = EXAMPLES / "previews"
WIDTH = 640


def run(*args, cwd=None):
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, encoding="utf-8", cwd=cwd)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout)[-600:])
    return r.stdout


def jobs():
    """(이름, 만드는 함수(tmp)->hwpx 경로)."""
    out = []
    for spec in sorted((EXAMPLES / "forms").glob("*.json")):
        data = json.loads(spec.read_text(encoding="utf-8"))
        if "blocks" in data:
            out.append((spec.stem, lambda tmp, spec=spec: _blocks(spec, tmp)))
    for name, template in (("gian-fields", "gian.hwpx"), ("gian-simple-fields", "gian-simple.hwpx")):
        out.append((name, lambda tmp, n=name, t=template: _fields(n, t, tmp)))
    for spec in sorted([*EXAMPLES.glob("diagram-*.json"), *EXAMPLES.glob("school-*.json")]):
        out.append((spec.stem, lambda tmp, spec=spec: _diagram(spec, tmp)))
    out.append(("plan", lambda tmp: _blocks(EXAMPLES / "plan" / "plan.md", tmp, "plan")))
    return out


def _blocks(spec, tmp, name=None):
    doc = tmp / f"{name or spec.stem}.hwpx"
    run(SCRIPTS / "make_hwpx_blocks.py", spec, doc)
    return doc


def _fields(name, template, tmp):
    doc = tmp / f"{name}.hwpx"
    run(SCRIPTS / "fill_fields_hwpx.py", "fill", ROOT / "templates" / "standard-forms" / template, doc,
        EXAMPLES / "forms" / f"{name}.json")
    return doc


def _diagram(spec, tmp):
    data = json.loads(spec.read_text(encoding="utf-8"))
    data["output"] = str(tmp / f"{spec.stem}.hwpx")
    patched = tmp / f"{spec.stem}.json"
    patched.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    run(SCRIPTS / "hwpx_diagrams.py", patched, cwd=tmp)
    return Path(data["output"])


def shrink(png, target):
    from PIL import Image
    with Image.open(png) as img:
        img = img.convert("RGB")
        img = img.resize((WIDTH, round(img.height * WIDTH / img.width)), Image.Resampling.LANCZOS)
        img.quantize(colors=64, method=Image.Quantize.MEDIANCUT).save(target, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--engine", default="rhwp", choices=("rhwp", "auto"))
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    todo = [(n, f) for n, f in jobs() if not a.names or n in a.names]
    unknown = set(a.names) - {n for n, _ in todo}
    if unknown:
        sys.exit(f"없는 예시: {', '.join(sorted(unknown))}")
    failed = 0
    for name, make in todo:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            try:
                doc = make(tmp)
                report = json.loads(run(SCRIPTS / "render_hwpx.py", doc, "--output-dir", tmp / "r",
                                        "--engine", a.engine))
                pages = report.get("page_images") or []
                if not pages:
                    raise RuntimeError(report.get("message", "쪽 그림이 없습니다"))
                shrink(pages[0], OUT / f"{name}.png")
                print(f"{name}: {OUT / (name + '.png')} ({report.get('pages', len(pages))}쪽 중 첫 쪽)")
            except Exception as exc:  # noqa: BLE001 - 하나가 실패해도 나머지를 만든다
                failed += 1
                print(f"{name}: 실패 - {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
