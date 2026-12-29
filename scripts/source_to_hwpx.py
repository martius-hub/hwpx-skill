#!/usr/bin/env python3
r"""PDF·DOCX·XLSX·스캔 이미지 원본을 Markdown 원고로 뽑아 .hwpx 로 만든다.

사용: python3 source_to_hwpx.py 원본.pdf [-o 결과.hwpx] [--md 원고.md] [--md-only]
                                [--title 제목] [--summary 요지] [--keywords 키워드1,키워드2]
                                [--ocr auto|on|off|force] [--offline] [--drop-covered] [--force] [--json]

**내용만** 옮긴다. 색·글꼴·칸 너비·쪽 배치는 옮기지 않는다.

흐름
  1. kordoc(설치돼 있을 때만 부르는 선택 엔진, kordoc_bridge.py)으로 원본을 Markdown 원고로 뽑는다.
     `kordoc 원본 -o 원고.md` 와 같은 일을 하되, 경고(OCR 여부)를 읽으려고 --format json 으로 받아
     원고.md 를 쓴다. 그림은 원고 옆 images/<원고 이름>/ 에 꺼낸다.
  2. 원고.md 를 make_hwpx_blocks.py 의 Markdown 변환으로 .hwpx 로 만든다. 병합 칸이 있는 표는 kordoc 이
     HTML <table>(colspan·rowspan)로 내고, make_hwpx_blocks 가 그대로 합친 칸으로 만든다.
  원고.md 는 지우지 않는다. 고친 뒤 `make_hwpx_blocks.py 원고.md 결과.hwpx` 로 다시 만들 수 있다.

옵션
  -o          결과 .hwpx (기본: 원본과 같은 이름 .hwpx)
  --md        원고 .md (기본: 결과와 같은 이름 .md)
  --md-only   원고.md 만 뽑고 .hwpx 는 만들지 않는다(원고를 먼저 다듬을 때)
  --ocr       kordoc 텍스트 OCR(--ocr-mode). auto(기본): 이미지는 늘, PDF 는 모델이 있을 때 글 없는 쪽만.
              on: 필요한 쪽을 읽는다(첫 사용 때 모델 약 18MB를 내려받음). off: 끈다. force: PDF 전 쪽
  --offline   KORDOC_OFFLINE=1 로 부른다(외부 통신 차단. OCR 모델이 캐시에 없으면 OCR 은 실패한다).
              환경 변수 KORDOC_OFFLINE=1 도 같다
  --drop-covered  PDF 에서 불투명한 그림·채움에 가려진 글을 원고에서 뺀다. 어느 줄인지 하나로 정해질 때만
              빼고, 애매하면 남긴 뒤 "covered_text_kept" 에 이유와 함께 적는다
  --force     결과·원고·그림 폴더가 이미 있어도 덮어쓴다(없으면 멈춘다)
  --json      결과를 JSON 한 줄로

OCR 을 쓴 원고는 결과에 그렇게 표시한다(JSON "ocr": {"used": true, ...}, 사람용 출력 "OCR 사용").
가려진 글: 원본이 PDF 면 PyMuPDF 로 따로 확인해(pdf_covered.py) 원고에 섞였을 수 있는 가려진 글을 "covered_text"
([{"page": 쪽, "lines": [글]}])로 알린다. 없으면 키도 없다. PyMuPDF 가 없으면 변환은 그대로 하고
"covered_text_unchecked" 에 확인하지 못한 이유를 적는다.

OCR 글자는 틀릴 수 있으니 원본과 대조한 뒤 쓴다. 확신도가 낮은 쪽은 "low_confidence_pages" 에 있다.

.hwp·.hwpx 원본은 받지 않는다: 서식을 살리려면 convert_hwp.py(.hwp) 로 바꾸거나 .hwpx 를 그대로 고친다.
kordoc·Node.js 가 없으면 이유를 알리고 exit 3. 그때는 원고.md 를 직접 써서 make_hwpx_blocks.py 로 만든다.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pdf_covered
from kordoc_bridge import kordoc_unavailable, run_kordoc

COVERED_SHOWN = 20          # 사람용 출력에 쪽마다 보일 가려진 줄 수
OCR_CODES = {"OCR_APPLIED", "OCR_LOW_CONF", "OCR_FALLBACK"}
REFUSE = {".hwp": "convert_hwp.py 로 .hwpx 로 바꾸면 서식이 그대로 남습니다",
          ".hwpx": "이미 .hwpx 입니다. 그대로 고치거나 export_md.py 로 원고를 뽑으세요",
          ".hml": "convert_hwp.py 나 한글에서 .hwpx 로 저장하세요"}


class SourceError(RuntimeError):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def ocr_report(result: dict) -> dict:
    """kordoc 파싱 결과(JSON)에서 OCR 을 썼는지, 어느 쪽인지, 확신도 낮은 쪽, OCR 이 필요했던 쪽을 뽑는다."""
    warnings = [w for w in result.get("warnings") or [] if isinstance(w, dict)]
    pages = sorted({w["page"] for w in warnings if w.get("code") in OCR_CODES and isinstance(w.get("page"), int)})
    low = sorted({w["page"] for w in warnings if w.get("code") == "OCR_LOW_CONF" and isinstance(w.get("page"), int)})
    needs = sorted({w["page"] for w in warnings if w.get("code") == "NEEDS_OCR" and isinstance(w.get("page"), int)})
    image = result.get("fileType") == "image"
    used = image or any(w.get("code") in OCR_CODES for w in warnings)
    report = {"used": used}
    if used:
        report["pages"] = pages or ([1] if image else [])
        report["low_confidence_pages"] = low
        report["note"] = "OCR로 읽은 글입니다. 원본과 대조해 틀린 글자·숫자를 고친 뒤 쓰세요."
    if needs or (result.get("isImageBased") and not used):
        report["needs_ocr_pages"] = needs
        report["needs_ocr_note"] = ("글자층이 없는 쪽이 있어 글이 빠졌을 수 있습니다. "
                                    "--ocr on 으로 다시 뽑으세요(첫 사용 때 모델을 내려받음)")
    return report


def drop_unusable_images(spec: dict, base: Path) -> list[str]:
    """make_hwpx_blocks 가 넣지 못하는 그림(없는 파일, PNG·JPG·GIF·BMP 아닌 형식)을 '[그림: …]' 문단으로 바꾼다."""
    from hwpx_edit import image_kind
    dropped = []
    for k, block in enumerate(spec.get("blocks", [])):
        img = block.get("image") if isinstance(block, dict) else None
        if not isinstance(img, dict):
            continue
        path = base / img["path"]
        try:
            ok = image_kind(path.read_bytes())[0] is not None
        except OSError:
            ok = False
        if not ok:
            dropped.append(img["path"])
            spec["blocks"][k] = {"text": f"[그림: {img.get('alt') or Path(img['path']).name}]", "align": "center"}
    return dropped


def extract(source: Path, md_path: Path, ocr: str, offline: bool, force: bool) -> dict:
    """kordoc 으로 원본을 원고.md 로. 돌려주는 값: kordoc 결과 요약(fileType, ocr, images, warnings)."""
    reason = kordoc_unavailable()
    if reason:
        raise SourceError(f"kordoc 을 쓸 수 없습니다: {reason}. 원고.md 를 직접 써서 make_hwpx_blocks.py 로 만드세요", 3)
    images_dir = md_path.parent / "images" / md_path.stem
    if images_dir.exists() and not force:
        raise SourceError(f"그림 폴더가 이미 있습니다: {images_dir} (덮어쓰려면 --force)")
    md_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=md_path.parent, prefix=f".{md_path.stem}.kordoc.") as tmp:
        raw = Path(tmp) / f"{md_path.stem}.json"
        args = [str(source.resolve()), "--format", "json", "--image-refs", "--no-script-tags", "-o", str(raw)]
        if ocr != "auto":
            args += ["--ocr-mode", ocr]
        try:
            done = run_kordoc(args, offline=True if offline else None, timeout=1800)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            raise SourceError(f"kordoc 을 부르지 못했습니다: {e}") from e
        result = None
        if raw.is_file():
            try:
                result = json.loads(raw.read_text(encoding="utf-8"))
            except ValueError:
                result = None
        if result is None:
            try:
                result = json.loads(done.stdout)
            except ValueError:
                result = None
        if done.returncode != 0 or not isinstance(result, dict) or not result.get("success"):
            detail = (result or {}).get("error") if isinstance(result, dict) else None
            detail = detail or (done.stderr or done.stdout).strip().splitlines()[-1:] or ["알 수 없는 오류"]
            detail = detail if isinstance(detail, str) else detail[0]
            if "모델" in detail and "kordoc models" not in detail:
                detail += (" — OCR 모델이 없습니다. 인터넷이 되는 곳에서 `kordoc check-ocr-models` 로 받거나 "
                           "`kordoc models --export/--import` 로 반입하세요")
            if "모델" in detail:
                detail += ". 글자층이 있는 PDF 는 --ocr off 로 OCR 없이 뽑을 수 있습니다"
            raise SourceError(f"kordoc 이 원본을 읽지 못했습니다: {detail}")
        markdown = result.get("markdown") or ""
        extracted = Path(tmp) / "images" / md_path.stem
        if extracted.is_dir():
            if images_dir.exists():
                shutil.rmtree(images_dir)
            images_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(extracted), str(images_dir))
    md_path.write_text(markdown.rstrip("\n") + "\n", encoding="utf-8")
    return {"file_type": result.get("fileType"), "ocr": ocr_report(result),
            "images": len(result.get("images") or []),
            "warnings": [f"{w.get('code')}: {w.get('message')}" for w in result.get("warnings") or []
                         if isinstance(w, dict) and w.get("code") not in OCR_CODES | {"NEEDS_OCR"}][:20]}


def check_covered(source: Path, md_path: Path, remove: bool) -> dict:
    """PDF 의 가려진 글을 알리고, remove 면 확실한 줄만 원고에서 뺀다."""
    scanned = pdf_covered.scan(source)
    report = pdf_covered.public(scanned)
    if remove and scanned["covered_text"]:
        text = md_path.read_text(encoding="utf-8")
        cut, report["covered_text_kept"] = pdf_covered.drop(text, scanned)
        if cut != text:
            md_path.write_text(cut.strip("\n") + "\n", encoding="utf-8")
    return report


def print_covered(report: dict) -> None:
    if report.get("covered_text_unchecked"):
        print(f"  그림에 가려진 글이 있는지는 확인하지 못했습니다: {report['covered_text_unchecked']}")
    if not report.get("covered_text"):
        return
    kept = report.get("covered_text_kept")
    print("  주의: 그림이나 채움에 가려 원본에서 보이지 않는 글이 있습니다. "
          + ("원고에 섞였는지 보고 지우세요(--drop-covered 는 확실한 줄만 뺌)" if kept is None else
             "확실한 줄은 원고에서 뺐습니다" if len(kept) == 0 else "아래에 '남김'으로 적은 글은 직접 확인하세요"))
    for page in report["covered_text"]:
        for line in page["lines"][:COVERED_SHOWN]:
            print(f"    {page['page']}쪽: {line}")
        if len(page["lines"]) > COVERED_SHOWN:
            print(f"    {page['page']}쪽: … 모두 {len(page['lines'])}줄(--json 에 전체)")
    for item in (kept or [])[:COVERED_SHOWN]:
        print(f"    남김 {item['page']}쪽: {item['text']} — {item['reason']}")
    if kept and len(kept) > COVERED_SHOWN:
        print(f"    남김: … 모두 {len(kept)}개(--json 에 전체)")


def build(md_path: Path, out: Path, title: str | None, summary: str | None, keywords: str | None) -> dict:
    import make_hwpx_blocks as mhb
    spec = mhb.markdown_to_spec(md_path.read_text(encoding="utf-8"), title)
    if summary is not None:
        spec["summary"] = summary
    if keywords is not None:
        spec["keywords"] = [k.strip() for k in keywords.split(",") if k.strip()]
    dropped = drop_unusable_images(spec, md_path.parent)
    problems = mhb.validate_spec(spec)
    if problems:
        raise SourceError("원고를 명세로 바꾸는 데 문제가 있어 만들지 않았습니다: " + "; ".join(problems[:5]))
    try:
        mhb.Doc(spec, str(md_path.parent)).build(str(out))
    except SystemExit as e:
        raise SourceError(f"만들지 못했습니다: {e}") from None
    blocks = spec.get("blocks", [])
    tables = [b["table"] for b in blocks if isinstance(b, dict) and "table" in b]
    merged = sum(1 for t in tables for r in t["rows"] for c in r
                 if isinstance(c, dict) and (c.get("colspan", 1) > 1 or c.get("rowspan", 1) > 1))
    return {"tables": len(tables), "merged_cells": merged, "dropped_images": dropped}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PDF·DOCX·XLSX·스캔 이미지 → Markdown 원고 → .hwpx (kordoc 선택 엔진)",
                                 usage="source_to_hwpx.py 원본 [-o 결과.hwpx] [--md 원고.md] [--md-only] [옵션]")
    ap.add_argument("source")
    ap.add_argument("-o", "--output")
    ap.add_argument("--md")
    ap.add_argument("--md-only", action="store_true")
    ap.add_argument("--title")
    ap.add_argument("--summary")
    ap.add_argument("--keywords")
    ap.add_argument("--ocr", choices=["auto", "on", "off", "force"], default="auto")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--drop-covered", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    source = Path(a.source)
    out = Path(a.output) if a.output else source.with_suffix(".hwpx")
    md_path = Path(a.md) if a.md else out.with_suffix(".md")
    try:
        if not source.is_file():
            raise SourceError(f"파일을 찾을 수 없습니다: {source}")
        if source.suffix.lower() in REFUSE:
            raise SourceError(f"{source.suffix} 원본은 받지 않습니다: {REFUSE[source.suffix.lower()]}", 2)
        if out.suffix.lower() != ".hwpx" and not a.md_only:
            raise SourceError("결과(-o)는 .hwpx 로 끝나야 합니다", 2)
        if md_path.resolve() == source.resolve():
            raise SourceError("원고(--md) 경로가 원본과 같습니다", 2)
        for target in ([md_path] if a.md_only else [md_path, out]):
            if target.exists() and not a.force:
                raise SourceError(f"파일이 이미 있습니다: {target}\n  덮어쓰지 않았습니다. 다른 경로를 주거나 --force 를 붙이세요.")
        info = extract(source, md_path, a.ocr, a.offline, a.force)
        report = {"source": str(source), "markdown": str(md_path), **info}
        if info["file_type"] == "pdf":
            report.update(check_covered(source, md_path, a.drop_covered))
        if not a.md_only:
            report.update(output=str(out), **build(md_path, out, a.title, a.summary, a.keywords))
    except SourceError as e:
        if a.json:
            print(json.dumps({"source": str(source), "ok": False, "error": str(e)}, ensure_ascii=False))
        else:
            print(f"오류: {e}", file=sys.stderr)
        return e.code
    report["ok"] = True
    if a.json:
        print(json.dumps(report, ensure_ascii=False))
        return 0
    print(f"원고: {md_path} ({report['file_type']}, 그림 {report['images']}개)")
    if not a.md_only:
        print(f"만들었습니다: {out} (표 {report['tables']}개, 합친 칸 {report['merged_cells']}개)")
        for path in report["dropped_images"]:
            print(f"  그림을 넣지 못해 [그림: …] 자리로 남김: {path} (PNG·JPG·GIF·BMP만)")
    ocr = report["ocr"]
    if ocr["used"]:
        pages = ", ".join(map(str, ocr.get("pages") or [])) or "?"
        low = ocr.get("low_confidence_pages")
        print(f"  OCR 사용(쪽 {pages}){' — 확신도 낮은 쪽 ' + ', '.join(map(str, low)) if low else ''}: {ocr['note']}")
    if ocr.get("needs_ocr_note"):
        print(f"  주의: {ocr['needs_ocr_note']}")
    print_covered(report)
    for w in report["warnings"]:
        print(f"  kordoc 경고 {w}")
    print("  원고를 고쳤으면: make_hwpx_blocks.py " + f"{md_path} {out if not a.md_only else '결과.hwpx'}")
    return 0


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    sys.exit(main())
