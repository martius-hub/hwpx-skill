#!/usr/bin/env python3
"""Finalize and quality-check an HWPX file after generation or template filling.

This tool covers failure modes that basic XML validation does not catch:

* stale hp:linesegarray layout caches after text replacement
* table cells that are likely to squeeze long text into too little height
* body paragraphs after headings that lost visible indentation
* optional real Hancom Office open validation through Windows COM
* missing package parts in files made by other tools (kordoc 등): --repair-package

Usage:
    python scripts/finalize_hwpx.py output.hwpx --strip-linesegarray --layout
    python scripts/finalize_hwpx.py output.hwpx --hancom
    python scripts/finalize_hwpx.py 받은.hwpx --repair-package -o 보정.hwpx [--title 제목] [--summary 요지] [--keywords 가,나]

--repair-package (패키지 구성 파일 보정):
    version.xml, settings.xml, META-INF/container.xml, META-INF/manifest.xml 가운데 없는 것을
    make_hwpx_blocks.py 와 같은 값으로 채우고, content.hpf 에 settings 항목과 문서 정보
    (제목·설명·키워드) 자리가 없으면 더한다. --title·--summary·--keywords 를 주면 그 값을 쓴다.
    이미 있는 파일과 값은 건드리지 않는다(content.hpf 는 빠진 항목만 더하고, 준 옵션의 값만 바꾼다).
    원본은 덮어쓰지 않는다: -o 로 다른 파일 이름을 준다.
    rhwp 는 version.xml 의 appVersion 으로 조판 프로필을 고르므로 version.xml 을 더하면 렌더 쪽 수가
    바뀔 수 있다(references/rhwp-compatibility.md).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import zipfile
import zip_gate
from pathlib import Path
from typing import Any

from lxml import etree
from atomic_io import replace_file
from hwpx_common import APP_VERSION, MIMETYPE, PACKAGE_STUBS, esc, set_doc_info


NS = {
    "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    "hs": "http://www.hancom.co.kr/hwpml/2011/section",
}

LINESEG_RE = re.compile(
    rb"<hp:linesegarray\b[^>]*/>|<hp:linesegarray\b[^>]*>.*?</hp:linesegarray>",
    re.DOTALL,
)


def strip_linesegarray_from_bytes(data: bytes) -> tuple[bytes, int]:
    """Remove cached line-layout arrays from one XML payload."""

    new_data, count = LINESEG_RE.subn(b"", data)
    return new_data, count


def strip_linesegarray(hwpx_path: str | Path, output_path: str | Path | None = None) -> int:
    """Strip hp:linesegarray elements from all Contents/*.xml files.

    HWPX files edited outside Hancom can keep stale line layout caches. Hancom
    may then show a corruption/restore warning even when XML is well-formed.
    Removing these caches lets Hancom recalculate layout on open.
    """

    src = Path(hwpx_path)
    dst = Path(output_path) if output_path else src
    total_removed = 0

    fd, tmp_name = tempfile.mkstemp(suffix=".hwpx", dir=str(dst.parent))
    os.close(fd)
    tmp = Path(tmp_name)

    try:
        with zip_gate.open_zip(src) as zin:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
                for item in zin.infolist():
                    data = zin.read(item.filename)
                    if item.filename.startswith("Contents/") and item.filename.endswith(".xml"):
                        data, removed = strip_linesegarray_from_bytes(data)
                        total_removed += removed

                    if item.filename == "mimetype":
                        zout.writestr(item, data, compress_type=zipfile.ZIP_STORED)
                    else:
                        zout.writestr(item, data)

        replace_file(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()

    return total_removed


# ---- 패키지 구성 파일 보정(--repair-package) -------------------------------------------------

APP_VERSION_RE = re.compile(rb'appVersion="([^"]*)"')
PAGE_NOTE = ("rhwp 는 version.xml 의 appVersion 으로 조판 프로필을 고릅니다. version.xml 을 더했거나 "
             "appVersion 이 다르면 렌더 쪽 수가 보정 전과 달라질 수 있습니다(같은 문서가 version.xml 없음·"
             "appVersion 10 에서 97쪽, 12·13 에서 108쪽으로 나온 예가 있음). 보정본으로 다시 렌더해 확인하세요.")


def _repair_hpf(text: str, *, has_settings: bool, title: str | None, summary: str | None,
                keywords: str | None) -> tuple[str, list[str]]:
    """content.hpf 에 빠진 settings 항목·문서 정보 자리를 더하고, 준 값만 쓴다."""
    changes: list[str] = []
    text = re.sub(r"<opf:metadata\s*/>", "<opf:metadata></opf:metadata>", text, count=1)
    if "<opf:metadata" not in text:
        text = re.sub(r"(<opf:package\b[^>]*>)", r"\1<opf:metadata></opf:metadata>", text, count=1)
        changes.append("opf:metadata 추가")
    has_title = re.search(r"<opf:title\b", text) is not None
    if not has_title:
        text = re.sub(r"(<opf:metadata\b[^>]*>)",
                      lambda m: m.group(1) + f"<opf:title>{esc(title or '')}</opf:title>", text, count=1)
        changes.append("제목(opf:title) 추가")
    elif title is not None:
        text = re.sub(r"<opf:title\s*/>|<opf:title\b[^>]*>.*?</opf:title>",
                      lambda _m: f"<opf:title>{esc(title)}</opf:title>", text, count=1, flags=re.S)
        changes.append("제목(opf:title) 바꿈")
    for name, value, label in (("description", summary, "설명(문서요지)"), ("keyword", keywords, "키워드")):
        present = re.search(r'<opf:meta\s+name="%s"' % name, text) is not None
        if not present:
            text = set_doc_info(text, **{"summary" if name == "description" else "keywords": value or ""})
            changes.append(f"{label} 자리 추가" + (" (값 넣음)" if value else ""))
        elif value is not None:
            text = set_doc_info(text, **{"summary" if name == "description" else "keywords": value})
            changes.append(f"{label} 바꿈")
    if has_settings and not re.search(r'<opf:item\b[^>]*href="settings\.xml"', text):
        ids = set(re.findall(r'<opf:item\b[^>]*\bid="([^"]*)"', text))
        item_id, k = "settings", 1
        while item_id in ids:
            k += 1
            item_id = f"settings{k}"
        item = f'<opf:item id="{item_id}" href="settings.xml" media-type="application/xml"/>'
        if "</opf:manifest>" in text:
            text = text.replace("</opf:manifest>", item + "</opf:manifest>", 1)
        else:
            text = re.sub(r"<opf:manifest\s*/>", f"<opf:manifest>{item}</opf:manifest>", text, count=1)
        changes.append("manifest 에 settings.xml 항목 추가")
    return text, changes


def repair_package(src: str | Path, dst: str | Path, *, title: str | None = None,
                   summary: str | None = None, keywords: str | None = None) -> dict[str, Any]:
    """빠진 패키지 구성 파일을 make_hwpx_blocks.py 와 같은 값으로 채운 사본을 dst 에 쓴다.

    있는 파일은 바이트 그대로 옮긴다. content.hpf 만 빠진 항목을 더하거나 준 값을 쓴다.
    """
    src, dst = Path(src), Path(dst)
    if dst.exists() and dst.resolve() == src.resolve():
        raise ValueError("원본은 덮어쓰지 않습니다. -o 로 다른 파일 이름을 주세요.")
    with zip_gate.open_zip(src) as zin:
        infos = zin.infolist()
        names = [i.filename for i in infos]
        data = {i.filename: zin.read(i.filename) for i in infos}
    hpf_name = "Contents/content.hpf"
    if hpf_name not in data:
        hpf_name = next((n for n in names if n.lower().endswith(".hpf")), "")
    if not hpf_name:
        raise ValueError("content.hpf 가 없어 보정할 수 없습니다(본문 목록이 없는 파일).")

    added = [n for n in PACKAGE_STUBS if n not in data]
    if hpf_name != "Contents/content.hpf" and "META-INF/container.xml" in added:
        # 남이 다른 경로에 둔 hpf: container 가 그 경로를 가리키게 한다
        added.remove("META-INF/container.xml")
    hpf_old = data[hpf_name].decode("utf-8")
    hpf_new, hpf_changes = _repair_hpf(hpf_old, has_settings=("settings.xml" in data or "settings.xml" in added),
                                       title=title, summary=summary, keywords=keywords)
    m = APP_VERSION_RE.search(data.get("version.xml", b""))
    app_version = APP_VERSION if "version.xml" in added else (m.group(1).decode() if m else "")

    fd, tmp_name = tempfile.mkstemp(suffix=".hwpx", dir=str(dst.parent.resolve()))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            zout.writestr(zipfile.ZipInfo("mimetype"), data.get("mimetype", MIMETYPE.encode()),
                          compress_type=zipfile.ZIP_STORED)
            if "version.xml" in added:
                zout.writestr("version.xml", PACKAGE_STUBS["version.xml"])
            for info in infos:
                if info.filename == "mimetype":
                    continue
                body = hpf_new.encode("utf-8") if info.filename == hpf_name else data[info.filename]
                zout.writestr(info, body)
            for name in added:
                if name != "version.xml":
                    zout.writestr(name, PACKAGE_STUBS[name])
        replace_file(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()

    result: dict[str, Any] = {"output": str(dst.resolve()), "added": added, "content_hpf": hpf_changes,
                              "app_version": app_version, "changed": bool(added or hpf_changes)}
    if "version.xml" in added:
        result["note"] = PAGE_NOTE
    elif app_version and app_version != APP_VERSION:
        result["note"] = (f"version.xml 은 그대로 두었습니다(appVersion=\"{app_version}\"). " + PAGE_NOTE)
    def filled(name: str) -> bool:
        return re.search(r'<opf:meta\s+name="%s"[^>]*>\s*[^<\s]' % name, hpf_new) is not None
    if not (filled("description") and filled("keyword")):
        result["hint"] = "문서요지·키워드가 비어 있으면 qa_hwpx.py --official 이 알립니다. --summary·--keywords 로 넣으세요."
    return result


def _text_of(elem: etree._Element) -> str:
    return "".join(elem.xpath(".//hp:t/text()", namespaces=NS))


def _is_heading(text: str) -> bool:
    text = text.strip()
    if not text:
        return False
    return bool(
        # Korean-letter prefixes (가./나.) are sub-items in official documents,
        # not headings.  Treating them as headings produced a false warning on
        # the following sender/footer paragraph.
        re.match(r"^(\[|【|▶|\d+[.)]\s|[A-Z][.)]\s|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+[.)]\s)", text)
        or len(text) <= 18 and text.endswith(":")
    )


def _has_visible_indent(text: str) -> bool:
    return bool(re.match(r"^(\s+|[-*]\s+|[▶※]\s*|\d+[.)]\s+|[가-힣][.)]\s+)", text))


def find_layout_warnings(hwpx_path: str | Path) -> list[dict[str, Any]]:
    """Find likely text-format and table-layout risks.

    These are warnings, not schema errors. They point to areas that need human
    layout review or template-specific row height adjustments.
    """

    from package_inspection import inspect_package
    warnings: list[dict[str, Any]] = inspect_package(Path(hwpx_path))["layout"]["warnings"]

    with zip_gate.open_zip(hwpx_path) as zf:
        section_names = [
            name for name in zf.namelist()
            if name.startswith("Contents/section") and name.endswith(".xml")
        ]

        for section_name in section_names:
            root = etree.fromstring(zf.read(section_name))

            # Visible indentation checks for top-level paragraphs after headings.
            top_paras = root.xpath("./hp:p[not(.//hp:tbl)]", namespaces=NS)
            prev_text = ""
            for p in top_paras:
                text = _text_of(p)
                if not text:
                    continue
                if _is_heading(prev_text) and not _is_heading(text) and not _has_visible_indent(text):
                    warnings.append({
                        "type": "body_paragraph_without_visible_indent",
                        "section": section_name,
                        "message": (
                            "Body paragraph after a heading has no visible indent/list marker. "
                            "Use the template body paragraph style or add a list/indent."
                        ),
                        "heading": prev_text[:80],
                        "sample": text[:120],
                    })
                prev_text = text

    return warnings


def hancom_open_check(hwpx_path: str | Path, *, visible: bool = False) -> tuple[bool, str]:
    """Bounded independent worker; visible is retained for API compatibility."""
    from hancom_worker import run_hancom
    result = run_hancom(Path(hwpx_path))
    return result["ok"], result["message"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Finalize and quality-check an HWPX file")
    parser.add_argument("input", help="Path to .hwpx file")
    parser.add_argument("-o", "--output", help="Output path when stripping line layout caches")
    parser.add_argument(
        "--strip-linesegarray",
        action="store_true",
        help="Remove hp:linesegarray layout caches so Hancom recalculates layout",
    )
    parser.add_argument("--repair-package", action="store_true",
                        help="빠진 패키지 구성 파일(version.xml·settings.xml·META-INF/manifest.xml 등)과 "
                             "content.hpf 의 settings 항목·문서 정보 자리를 채운 사본을 -o 에 쓴다")
    parser.add_argument("--title", help="--repair-package: content.hpf 문서 제목")
    parser.add_argument("--summary", help="--repair-package: 문서요지(문서 정보 '설명')")
    parser.add_argument("--keywords", help="--repair-package: 키워드(쉼표로 구분)")
    parser.add_argument("--layout", action="store_true", help="Run table density and text indentation warnings")
    parser.add_argument("--hancom", action="store_true", help="Open the file with Hancom Office through Windows COM")
    parser.add_argument("--visible", action="store_true", help="Show the Hancom window during --hancom validation")
    parser.add_argument("--json", dest="json_path", help="Write machine-readable report JSON")
    args = parser.parse_args()

    report: dict[str, Any] = {
        "input": str(Path(args.input).resolve()),
        "status": "PASS",
        "actions": [],
        "warnings": [],
        "errors": [],
    }

    target = Path(args.output) if args.output else Path(args.input)
    if (args.title or args.summary or args.keywords) and not args.repair_package:
        parser.error("--title·--summary·--keywords 는 --repair-package 와 함께 씁니다")
    strip_source = Path(args.input)

    if args.repair_package:
        if not args.output:
            parser.error("--repair-package 는 원본을 덮어쓰지 않습니다. -o 결과.hwpx 를 주세요")
        try:
            repaired = repair_package(args.input, target, title=args.title, summary=args.summary,
                                      keywords=args.keywords)
        except (ValueError, OSError, zipfile.BadZipFile, zip_gate.UnsafeArchive) as e:
            print(f"error: {e}", file=sys.stderr)
            sys.exit(2)
        report["actions"].append({"repair_package": repaired})
        if repaired.get("note"):
            report.setdefault("notes", []).append(repaired["note"])
        if repaired.get("hint"):
            report.setdefault("notes", []).append(repaired["hint"])
        strip_source = target

    if args.strip_linesegarray:
        removed = strip_linesegarray(strip_source, target)
        report["actions"].append({"strip_linesegarray_removed": removed, "output": str(target.resolve())})

    check_path = target if (args.strip_linesegarray or args.repair_package) else Path(args.input)

    if args.layout:
        layout_warnings = find_layout_warnings(check_path)
        report["warnings"].extend(layout_warnings)

    if args.hancom:
        ok, message = hancom_open_check(check_path, visible=args.visible)
        report["hancom"] = {"ok": ok, "message": message}
        if not ok:
            report["errors"].append(message)

    if report["errors"]:
        report["status"] = "FAIL"
    elif report["warnings"]:
        report["status"] = "WARN"

    print(f"HWPX FINALIZE: {report['status']}")
    for action in report["actions"]:
        if "repair_package" in action:
            r = action["repair_package"]
            print(f"  action: repair_package -> {r['output']}")
            print(f"    더한 파일: {', '.join(r['added']) or '없음'}")
            print(f"    content.hpf: {', '.join(r['content_hpf']) or '그대로'}")
            if r.get("app_version"):
                print(f"    appVersion: {r['app_version']}")
        else:
            print(f"  action: {action}")
    for note in report.get("notes", []):
        print(f"  note: {note}")
    for warning in report["warnings"][:30]:
        location = ""
        if "table" in warning:
            location = f" table={warning['table']} row={warning['row']} col={warning['col']}"
        print(f"  warning: {warning['type']}{location}: {warning['message']}")
    if len(report["warnings"]) > 30:
        print(f"  warning: ... {len(report['warnings']) - 30} more")
    for error in report["errors"]:
        print(f"  error: {error}", file=sys.stderr)

    if args.json_path:
        Path(args.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    sys.exit(1 if report["status"] == "FAIL" else 0)


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    main()
