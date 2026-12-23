"""Page evidence: Hancom PDF + PNG, or rhwp SVG + PNG where Hancom is absent.

Rendering never implies visual approval. The rhwp engine is an approximation:
its page facts are advisory and Hancom remains the final check.

--highlight TEXT (repeatable) or --highlights-file list.json paints each text
with a translucent yellow marker on the page SVGs, pages.html and PNGs, so a
filled value or patched phrase is quick to find by eye (highlight.py). The
.hwpx is never touched. Hancom PDFs are painted only when PyMuPDF is
installed. The report lists, per text, its index, length, match count and
pages (not the text itself, which may be personal data) under "highlights".

--no-png skips the page PNGs for a quick check while editing: rhwp still
writes the page SVGs, pages.html and page_review (fill, bottom gap, tail
lines), Hancom still writes the PDF. Leave it off for the final check.

--grid also puts every page PNG on one contact sheet (pages-grid.png, needs
Pillow): one picture shows page flow, empty space and table overflow at a
glance. The report gets a "grid" entry; without Pillow it says not_run.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile
import zip_gate
from hancom_worker import run_hancom

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
    "msedge",
)


def _hancom_available() -> bool:
    """Hancom COM needs Windows with pywin32; otherwise the rhwp fallback."""
    if os.name != "nt":
        return False
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        return False
    return True


def page_count_check(expected, actual=None):
    return {
        "expected": expected,
        "actual": actual,
        "status": "not_run"
        if actual is None
        else ("passed" if actual == expected else "failed"),
        "ok": None if actual is None else actual == expected,
    }


def _find_chrome():
    override = os.environ.get("HWPX_CHROME")
    for candidate in ([override] if override else []) + list(CHROME_CANDIDATES):
        if os.path.isabs(candidate):
            if Path(candidate).is_file():
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    return None


def _rasterize(pdf: Path, output: Path) -> list[str]:
    """PDF pages to PNG with Poppler, else PyMuPDF. Empty list when neither."""
    poppler = shutil.which("pdftoppm")
    if poppler:
        subprocess.run(
            [poppler, "-scale-to", "1600", "-png", str(pdf), str(output / "page")],
            check=True,
            capture_output=True,
            timeout=120,
        )
    else:
        try:
            import fitz  # PyMuPDF
        except ImportError:
            return []
        with fitz.open(pdf) as document:
            for number, page in enumerate(document, 1):
                zoom = 1600 / max(page.rect.height, 1)
                page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(
                    output / f"page-{number:03d}.png"
                )
    return [str(p) for p in sorted(output.glob("page-*.png"))]


def _font_cache_dir() -> Path:
    """Where bundled WOFF2 fonts are unpacked to TTF for resvg (HWPX_FONT_CACHE overrides)."""
    override = os.environ.get("HWPX_FONT_CACHE")
    if override:
        return Path(override)
    base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else os.environ.get("XDG_CACHE_HOME")
    return Path(base or Path.home() / ".cache") / "hwpx-skill" / "fonts"


def _resvg_font_files() -> tuple[list[str], str | None]:
    """TTF/OTF copies of the bundled WOFF2 fonts (resvg cannot read WOFF2), and a warning if unavailable.

    The copies are made once with fontTools (`pip install fonttools[woff]`) and kept in the
    font cache, named by the WOFF2's SHA-256 so a changed font is unpacked again.
    """
    bundled = [font for font in BUNDLED_FONTS if font.is_file()]
    if not bundled:
        return [], None
    cache = _font_cache_dir()
    files = []
    for font in bundled:
        data = font.read_bytes()
        digest = hashlib.sha256(data).hexdigest()[:16]
        # WOFF2 header bytes 4-8 hold the sfnt flavor: "OTTO" means CFF outlines (RHWP Old Hangul).
        suffix = ".otf" if data[4:8] == b"OTTO" else ".ttf"
        target = cache / f"{font.stem}-{digest}{suffix}"
        if not target.is_file():
            try:
                from fontTools.ttLib import TTFont
                cache.mkdir(parents=True, exist_ok=True)
                unpacked = TTFont(font)
                unpacked.flavor = None
                partial = target.with_name(f"{target.name}.{os.getpid()}.tmp")
                unpacked.save(partial)
                os.replace(partial, target)
            except Exception as exc:  # fontTools/brotli missing or cache not writable
                return files, (f"번들 글꼴을 resvg용 TTF로 풀지 못해 설치된 글꼴로 그렸다({type(exc).__name__}: {exc}). "
                               "pip install fonttools[woff] 로 해결된다.")
        files.append(str(target))
    return files, None


def _resvg_pngs(svgs: list[Path], output: Path, report: dict) -> list[str]:
    """Page SVGs straight to PNG with resvg-py, for when Chromium is missing or fails.

    Same size as the PDF route (long side 1600 px). rhwp writes bold either as a stroke
    around the glyph (drawn the same as in Chromium) or as font-weight="bold"; for the
    latter resvg, unlike Chromium, does not fake bold when the font has no bold face.
    The bundled fonts cover it: Pretendard Bold for 고딕, and NanumMyeongjo Bold, which
    rhwp_render.mjs puts in bold 바탕 font lists (the 바탕 substitute is Regular only).
    """
    import resvg_py

    fonts, warning = _resvg_font_files()
    if warning:
        report.setdefault("warnings", []).append(warning)
    images = []
    for number, svg in enumerate(svgs, 1):
        size = (report.get("page_details") or [{}] * len(svgs))[number - 1].get("size_px") or {}
        side = {"width": 1600} if (size.get("width") or 0) > (size.get("height") or 1) else {"height": 1600}
        png = resvg_py.svg_to_bytes(svg_path=str(svg), background="#ffffff", font_files=fonts or None, **side)
        target = output / f"page-{number:03d}.png"
        target.write_bytes(bytes(png))
        images.append(str(target))
    return images


_FLOW_TABLE = re.compile(
    rb'(<hp:tbl\b[^>]*\btextWrap="TOP_AND_BOTTOM"[^>]*\brepeatHeader="1"[^>]*>\s*'
    rb'<hp:sz\b[^>]*/>\s*<hp:pos\b[^>]*?)\btreatAsChar="0"'
)


def _vendored_rhwp_version() -> str:
    """Version of the bundled rhwp, from scripts/vendor/rhwp/package.json ("" if unknown)."""
    package = Path(__file__).resolve().parent / "vendor" / "rhwp" / "package.json"
    try:
        return str(json.loads(package.read_text(encoding="utf-8")).get("version", ""))
    except (OSError, ValueError):
        return ""


def _rhwp_preview_copy(source: Path, target: Path) -> int:
    """Copy for rhwp 0.7.x only (see _render_rhwp); the source file is not changed.

    rhwp 0.7.12 splits a table that is treated as a character and repeats its
    header, but after a split table that is NOT treated as a character it places
    the following content too low (by the height of the part on the first page)
    and can draw it below the page. Hancom does the opposite on both counts. So
    header-repeating flow tables are drawn as inline tables in the preview copy.
    Returns the number of tables changed; 0 means no copy was written.
    """
    changed = 0
    with zip_gate.open_zip(source) as archive:
        entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
    replaced = []
    for info, data in entries:
        if re.fullmatch(r"Contents/section\d+\.xml", info.filename):
            data, count = _FLOW_TABLE.subn(rb'\1treatAsChar="1"', data)
            changed += count
        replaced.append((info, data))
    if changed:
        with zipfile.ZipFile(target, "w") as archive:
            for info, data in replaced:
                archive.writestr(info, data)
    return changed


# rhwp SVG의 글꼴 목록에 든 한국어 글꼴(rhwp-compatibility.md). 하나도 없으면 숫자·기호가
# 이모지 글꼴로 그려져 PNG에서 가늘게 찌그러진다(문서 오류가 아니다). 저장소의 번들 글꼴
# (scripts/vendor/fonts)이 있으면 rhwp_render.mjs가 바탕·고딕 계열 모두에 넣어 주므로 해당하지 않는다.
KOREAN_FONTS = ("Noto Sans CJK KR", "Noto Serif CJK KR", "Malgun Gothic", "맑은 고딕", "Batang", "바탕",
                "HCR Batang", "함초롬바탕", "AppleGothic", "Apple SD Gothic Neo")
RHWP_WASM = Path(__file__).resolve().parent / "vendor" / "rhwp" / "rhwp_bg.wasm"
# 가벼운 클론(README)에서 scripts/vendor를 빼고 받았을 때 알려 줄 명령
VENDOR_HINT = ("scripts/vendor가 없습니다(가벼운 클론). 저장소 폴더에서 "
               "`git sparse-checkout add scripts/vendor`로 받으세요")
BUNDLED_FONTS = tuple(Path(__file__).resolve().parent / "vendor" / "fonts" / name
                      for name in ("RHWPPublicBatang-Regular.woff2", "Pretendard-Regular.woff2",
                                   "Pretendard-Bold.woff2", "NanumMyeongjo-Bold.woff2",
                                   "RHWPOldHangul-Regular.woff2"))


def _font_warning() -> str | None:
    """번들 글꼴이 없고 Linux 등의 fc-list에 한국어 글꼴도 없으면 안내 문장을 돌려준다."""
    if all(font.is_file() for font in BUNDLED_FONTS):
        return None
    if sys.platform in ("win32", "darwin") or not shutil.which("fc-list"):
        return None
    try:
        names = subprocess.run(["fc-list", ":", "family"], capture_output=True,
                               encoding="utf-8", errors="replace", timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    if any(f in names for f in KOREAN_FONTS):
        return None
    return ("번들 글꼴(scripts/vendor/fonts)과 한국어 글꼴이 없어 PNG의 숫자·기호가 가늘게 찌그러져 "
            "보일 수 있다(문서 오류 아님). 가벼운 클론이면 `git sparse-checkout add scripts/vendor`로 "
            "번들 글꼴을 받고, Debian·Ubuntu는 fonts-noto-cjk를 설치해도 바로 맞게 그려진다.")


def _render_rhwp(source: Path, output: Path, highlights=None, png=True) -> dict:
    """Extend the Node diagnostics with page review and available page images."""
    from page_review import review_pages

    if not RHWP_WASM.is_file():
        return {
            "ok": False,
            "status": "not_run",
            "engine": "rhwp",
            "message": VENDOR_HINT,
        }
    node = shutil.which("node")
    if not node:
        return {
            "ok": False,
            "status": "not_run",
            "engine": "rhwp",
            "message": "node unavailable",
        }
    output.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).resolve().with_name("rhwp_render.mjs")
    preview = output / ".rhwp-preview.hwpx"
    # 0.9.x places content after a split flow table correctly; the 0.7.x
    # workaround there would turn those tables into unsplittable inline ones.
    adjusted = (_rhwp_preview_copy(source, preview)
                if _vendored_rhwp_version().startswith("0.7.") else 0)
    try:
        run = subprocess.run(
            [node, str(script), str(preview if adjusted else source), str(output)],
            capture_output=True,
            encoding="utf-8",
            timeout=120,
        )
    finally:
        preview.unlink(missing_ok=True)
    try:
        report = json.loads(run.stdout)
    except ValueError:
        report = {"ok": False, "message": (run.stderr or run.stdout)[-400:]}
    report.update(engine="rhwp", fidelity="approximate; Hancom is the final check")
    if adjusted:
        report["rhwp_adjustments"] = [
            f"{adjusted} header-repeating flow table(s) drawn as inline tables: "
            "rhwp 0.7.12 misplaces the content after a split flow table. Page "
            "split and header repeat of these tables are not confirmed in Hancom."
        ]
    if not report.get("ok"):
        report["status"] = "failed"
        return report
    svgs = [output / name for name in report["svgs"]]
    report["page_svgs"] = [str(p) for p in svgs]
    report["page_review"] = review_pages(
        source, svgs, [d.get("section") for d in report.get("page_details") or []])   # 형광펜을 칠하기 전 그림으로 본다
    if highlights:
        from highlight import highlight_rhwp
        report["highlights"] = highlight_rhwp(output, report["svgs"], report.get("html"), highlights)
    report["page_images"] = []
    if not png:
        # 빠른 중간 확인: SVG·pages.html·page_review 만 만들고 PNG 는 건너뛴다
        report.update(ok=True, status="passed", image_engine="none", page_images_status="skipped (--no-png)")
        return report
    warning = _font_warning()
    if warning:
        report.setdefault("warnings", []).append(warning)
    chrome = _find_chrome()
    pdf = output / "document.pdf"
    stage = "chrome"
    try:
        if not chrome:
            raise RuntimeError("Chromium unavailable (set HWPX_CHROME)")
        profile = output / ".chrome-profile"
        try:
            subprocess.run(
                [
                    chrome,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-first-run",
                    "--allow-file-access-from-files",
                    f"--user-data-dir={profile}",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}",
                    (output / report["html"]).as_uri(),
                ],
                check=True,
                capture_output=True,
                timeout=120,
            )
        finally:
            shutil.rmtree(profile, ignore_errors=True)
        if not pdf.is_file() or not pdf.stat().st_size:
            raise RuntimeError("Chromium did not write a PDF")
        report["pdf_sha256"] = hashlib.sha256(pdf.read_bytes()).hexdigest()
        stage = "rasterize"
        report["page_images"] = _rasterize(pdf, output)
        if len(report["page_images"]) != len(svgs):
            raise RuntimeError("PNG count does not match SVG count (check the PDF and rasterizer)")
    except Exception as exc:
        failure = {"stage": stage, "message": str(exc)}
        for stale in output.glob("page-*.png"):
            stale.unlink()
        try:
            # Chromium missing or failed: draw the page SVGs with resvg instead.
            report["page_images"] = _resvg_pngs(svgs, output, report)
            report["image_engine"] = "resvg"
            report["image_fallback"] = failure
        except Exception as resvg_exc:
            failure["resvg"] = f"{type(resvg_exc).__name__}: {resvg_exc}"
            report["image_error"] = failure
            report["page_images"] = [str(p) for p in sorted(output.glob("page-*.png"))]
    else:
        report["image_engine"] = "chromium"
    report["ok"] = "image_error" not in report
    report["status"] = "passed" if report["ok"] else "partial"
    if not report["ok"]:
        report["message"] = "Page SVGs and page_review written, PNG rendering incomplete."
    return report


def _rhwp_report(source: Path, output: Path, expected_pages, highlights=None, png=True) -> dict:
    report = _render_rhwp(source, output, highlights, png)
    report.update(
        source=str(source),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        visual_review={"status": "not_run", "ok": None},
    )
    report["render_ok"] = report["ok"]
    if expected_pages is not None:
        actual = report.get("pages")
        report["page_count_check"] = page_count_check(expected_pages, actual)
        if actual is not None and actual != expected_pages:
            report.update(
                ok=False,
                status="failed",
                message=f"Expected {expected_pages} pages, rendered {actual} "
                "(rhwp; confirm in Hancom).",
            )
    if output.is_dir():
        (output / "render.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return report


GRID_NAME = "pages-grid.png"
GRID_MAX_WIDTH = 2400


def make_grid(images, target: Path) -> dict:
    """쪽 그림을 한 장(컨택트 시트)으로 모은다. 쪽 배치·빈 공간·표 넘침을 그림 한 장으로 훑어보게 한다.
    Pillow가 없으면 만들지 않고 이유를 돌려준다."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return {"status": "not_run", "message": "Pillow is not installed; no contact sheet."}
    pages = [Path(p) for p in images if Path(p).is_file()]
    if not pages:
        return {"status": "not_run", "message": "no page images"}
    count = len(pages)
    cols = 1 if count == 1 else 2 if count <= 4 else 3 if count <= 9 else 4 if count <= 16 else 6
    rows = -(-count // cols)
    gap, label = 16, 28
    cell_w = max(200, min(600, (GRID_MAX_WIDTH - gap * (cols + 1)) // cols))
    thumbs = []
    for path in pages:
        with Image.open(path) as im:
            im = im.convert("RGB")
            ratio = cell_w / im.width
            thumbs.append(im.resize((cell_w, max(1, round(im.height * ratio)))))
    cell_h = max(t.height for t in thumbs)
    sheet = Image.new("RGB", (gap + cols * (cell_w + gap), gap + rows * (cell_h + label + gap)), "#d9d9d9")
    draw = ImageDraw.Draw(sheet)
    for i, thumb in enumerate(thumbs):
        x = gap + (i % cols) * (cell_w + gap)
        y = gap + (i // cols) * (cell_h + label + gap)
        draw.text((x, y + 6), f"{i + 1} / {count}", fill="#000000")
        sheet.paste(thumb, (x, y + label))
        draw.rectangle((x - 1, y + label - 1, x + thumb.width, y + label + thumb.height), outline="#7f7f7f")
    sheet.save(target)
    return {"status": "ok", "path": str(target), "pages": count, "columns": cols}


def render_document(
    source: Path, output: Path, expected_pages=None, engine: str = "hancom", highlights=None, grid=False,
    png=True,
) -> dict:
    report = _render_document(source, output, expected_pages, engine, highlights, png)
    if grid:
        images = report.get("page_images") or []
        report["grid"] = (make_grid(images, Path(output).resolve() / GRID_NAME) if images
                          else {"status": "not_run", "message": "no page images"})
        (Path(output).resolve() / "render.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return report


def _render_document(
    source: Path, output: Path, expected_pages=None, engine: str = "hancom", highlights=None, png=True
) -> dict:
    source = source.resolve()
    output = output.resolve()
    if expected_pages is not None and (
        type(expected_pages) is not int or expected_pages < 1
    ):
        raise ValueError("expected-pages must be a positive integer")
    if engine not in {"auto", "hancom", "rhwp"}:
        raise ValueError("engine must be auto, hancom or rhwp")
    if not source.is_file() or source.suffix.lower() != ".hwpx":
        raise ValueError("source must be an existing HWPX file")
    if output.exists() and any(output.iterdir()):
        raise ValueError(
            "render output directory must be new or empty; preserve earlier evidence"
        )
    auto = engine == "auto"
    if auto:
        engine = "hancom" if _hancom_available() else "rhwp"
    highlights = [h for h in (highlights or []) if isinstance(h, str) and h.strip()]
    if engine == "rhwp":
        return _rhwp_report(source, output, expected_pages, highlights, png)
    output.mkdir(parents=True, exist_ok=True)
    pdf = output / "document.pdf"
    report = run_hancom(source, pdf=pdf)
    if auto and report.get("unavailable"):
        # pywin32는 있지만 한컴 한글이 없는 Windows: rhwp로 넘어간다.
        pdf.unlink(missing_ok=True)
        fallback = _rhwp_report(source, output, expected_pages, highlights, png)
        fallback["hancom_unavailable"] = report.get("message")
        return fallback
    report.update(
        source=str(source),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        visual_review={"status": "not_run", "ok": None},
    )
    if report["ok"]:
        report["pdf_sha256"] = hashlib.sha256(pdf.read_bytes()).hexdigest()
        pages_pdf = pdf
        if highlights:
            from highlight import highlight_pdf
            marked = output / "highlighted.pdf"
            report["highlights"] = highlight_pdf(pdf, marked, highlights)
            if marked.is_file():
                pages_pdf = marked                # 쪽 그림은 칠한 사본으로, document.pdf 는 그대로
        rasterizer = png and (shutil.which("pdftoppm") or importlib.util.find_spec("fitz"))
        report["page_images"] = _rasterize(pages_pdf, output) if rasterizer else []
        if not png:
            report["page_images_status"] = "skipped (--no-png)"
        elif rasterizer:
            report["ok"] = bool(report["page_images"])
        else:
            report["page_images_status"] = "not_run"
            report["message"] = "PDF exported; neither pdftoppm nor PyMuPDF available, so no PNG pages."
    report["render_ok"] = report["ok"]
    if expected_pages is not None:
        actual = None
        if report["render_ok"]:
            actual = len(report["page_images"]) if report["page_images"] else report.get("pages")
        report["page_count_check"] = page_count_check(expected_pages, actual)
        if actual is not None and actual != expected_pages:
            report.update(
                ok=False,
                status="failed",
                message=f"Expected {expected_pages} pages, rendered {actual}.",
            )
    (output / "render.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--expected-pages", type=int, help="explicit user-requested page count"
    )
    parser.add_argument(
        "--engine",
        choices=("auto", "hancom", "rhwp"),
        default="auto",
        help="auto: Hancom on Windows, vendored rhwp elsewhere (approximate)",
    )
    parser.add_argument(
        "--highlight", action="append", default=[], metavar="TEXT",
        help="paint this text with a marker on the page images (repeatable)",
    )
    parser.add_argument(
        "--grid", action="store_true",
        help=f"also put every page on one contact sheet ({GRID_NAME}; needs Pillow)",
    )
    parser.add_argument(
        "--no-png", action="store_true",
        help="skip page PNGs (rhwp: SVG, pages.html and page_review only; Hancom: PDF only) for a quick check",
    )
    parser.add_argument(
        "--highlights-file", type=Path, help='JSON list of texts to paint, e.g. ["홍길동", "2026. 12. 10."]'
    )
    args = parser.parse_args()
    marks = list(args.highlight)
    try:
        if args.highlights_file:
            extra = json.loads(args.highlights_file.read_text(encoding="utf-8-sig"))
            if not isinstance(extra, list) or not all(isinstance(x, str) for x in extra):
                raise ValueError("--highlights-file must hold a JSON list of strings")
            marks += extra
        result = render_document(
            args.source, args.output_dir, args.expected_pages, engine=args.engine, highlights=marks,
            grid=args.grid, png=not args.no_png,
        )
    except Exception as exc:
        result = {
            "ok": False,
            "status": "failed",
            "message": str(exc),
            "visual_review": {"status": "not_run"},
            "render_ok": False,
            **(
                {"page_count_check": page_count_check(args.expected_pages)}
                if args.expected_pages is not None
                else {}
            ),
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["ok"] else 2)
