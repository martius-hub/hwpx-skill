#!/usr/bin/env python3
"""residue_check.py - 채운·복제한 .hwpx에 예시 값·작년 문구가 남았는지 문서 전체에서 찾는다 (표준 라이브러리만 사용).

작년 문서를 복제해 올해 문서를 만들 때 생기는 실수를 잡는다. 본문뿐 아니라 표 칸, 머리말·꼬리말,
각주·미주, 글상자, 누름틀 안의 글, 문서 정보(제목·요약·키워드), 미리보기 글(Preview/PrvText.txt)까지 본다.

사용:
  python3 residue_check.py FILE.hwpx [--forbid 글 ...] [--forbid-file 목록.json] [--no-defaults] [--mask-values]

  --forbid 글       남으면 안 되는 글(작년 연도·전임자 이름·이전 사업명 등). 여러 번 줄 수 있다.
                    비교는 공백과 눈에 안 띄는 문자 차이(·/‧, 따옴표, 물결)를 무시한다.
  --forbid-file F   금지어 목록 JSON(["2025년", "김전임"]).
  --no-defaults     기본 잔존 예시 패턴을 보지 않는다.
  --mask-values     결과에 문단 글 대신 글자 수만 보인다(개인정보가 든 문서).

기본 잔존 예시 패턴(참고용, 종료 코드에 영향 없음):
  □□(두 칸 이상 붙은 빈 상자), OOO(라틴 대문자 O 세 개 이상), (예시)·[예시], YYYY·yyyy
  ○○ 자리는 check_hwpx.py 가 따로 알려 주므로 여기서는 보지 않는다. 사람 이름 예시(홍길동 등)는
  실제 이름일 수 있어 기본 목록에 넣지 않았다. 필요하면 --forbid 로 준다.

출력(JSON): {"file", "ok", "forbidden": [찾은 금지어], "residue": [찾은 잔존 예시]}
  각 항목: {"pattern", "where", "part", "text"}
종료 코드: --forbid 로 준 글이 하나라도 남았으면 1, 아니면 0.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET

import zip_gate
from hwpx_common import fold, mask_value, section_names, t_preview_text, utf8_stdio

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
DEFAULT_PATTERNS = [
    ("□□", re.compile(r"[□☐]\s*[□☐]")),
    ("OOO", re.compile(r"[OＯ]{3,}")),
    ("(예시)", re.compile(r"[(\[［（]\s*예\s*시\s*[)\]］）]")),
    ("YYYY", re.compile(r"YYYY|yyyy")),
]
# 조상 요소 이름 → 사람이 읽는 자리 이름(가까운 조상이 먼저)
PLACES = {"header": "머리말", "footer": "꼬리말", "footNote": "각주", "endNote": "미주",
          "tc": "표", "drawText": "글상자", "memo": "메모"}


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def paragraphs(root):
    """(자리 이름, 문단 글) — 문단 자신의 글만(안에 든 표·글상자 문단은 따로 센다)."""
    parents = {c: p for p in root.iter() for c in p}
    for p in root.iter(HP + "p"):
        text = "".join(t_preview_text(t) for run in p.findall(HP + "run") for t in run.findall(HP + "t"))
        if not text.strip():
            continue
        where, node = "본문", parents.get(p)
        while node is not None:
            name = _local(node.tag)
            if name in PLACES:
                where = PLACES[name]
                break
            node = parents.get(node)
        yield where, text


def doc_texts(z):
    """(자리 이름, 파트 이름, 글) 을 문서 전체에서."""
    names = z.namelist()
    for name in section_names(names):
        try:
            root = ET.fromstring(z.read(name))
        except ET.ParseError:
            continue
        for where, text in paragraphs(root):
            yield where, name, text
    hpf = next((n for n in names if n.lower().endswith(".hpf")), None)
    if hpf:
        try:
            root = ET.fromstring(z.read(hpf))
        except ET.ParseError:
            root = None
        if root is not None:
            for e in root.iter():
                tag = _local(e.tag)
                if tag == "title" and (e.text or "").strip():
                    yield "문서 정보(제목)", hpf, e.text
                elif tag == "meta" and e.get("name") in ("description", "keyword", "subject"):
                    value = e.text or e.get("content", "")
                    if value.strip() and value != "text":
                        yield "문서 정보(요약·키워드)", hpf, value
    if "Preview/PrvText.txt" in names:
        text = z.read("Preview/PrvText.txt").decode("utf-8", "replace")
        for line in text.splitlines():
            if line.strip():
                yield "미리보기 글", "Preview/PrvText.txt", line


def scan(path, forbid=(), defaults=True):
    forbidden, residue = [], []
    keys = [(w, fold(w)) for w in forbid if fold(w)]
    with zip_gate.open_zip(path) as z:
        for where, part, text in doc_texts(z):
            folded = fold(text)
            for word, key in keys:
                if key in folded:
                    forbidden.append({"pattern": word, "where": where, "part": part, "text": text.strip()})
            if defaults:
                for label, rx in DEFAULT_PATTERNS:
                    if rx.search(text):
                        residue.append({"pattern": label, "where": where, "part": part, "text": text.strip()})
    return forbidden, residue


def main():
    argv = sys.argv[1:]
    if argv in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    forbid, files, defaults, masked = [], [], True, False
    it = iter(argv)
    for a in it:
        if a in ("--forbid", "--forbid-file"):
            value = next(it, None)
            if value is None:
                sys.exit(f"{a} 뒤에 값이 필요합니다.\n\n" + __doc__)
            if a == "--forbid":
                forbid.append(value)
            else:
                with open(value, encoding="utf-8-sig") as f:
                    words = json.load(f)
                if not (isinstance(words, list) and all(isinstance(w, str) for w in words)):
                    sys.exit("--forbid-file 은 글 목록 JSON(예: [\"2025년\", \"김전임\"])이어야 합니다.")
                forbid += words
        elif a == "--no-defaults":
            defaults = False
        elif a == "--mask-values":
            masked = True
        elif a.startswith("--"):
            sys.exit(f"알 수 없는 옵션: {a}\n\n" + __doc__)
        else:
            files.append(a)
    if len(files) != 1:
        sys.exit(__doc__)
    try:
        forbidden, residue = scan(files[0], forbid, defaults)
    except Exception as e:  # noqa: BLE001 - 열 수 없는 파일은 JSON으로 알린다
        print(json.dumps({"file": files[0], "ok": False, "error": str(e)}, ensure_ascii=False, indent=2))
        return 2
    if masked:
        for hit in forbidden:
            hit["pattern"] = mask_value(hit["pattern"])
        for hit in forbidden + residue:
            hit["text"] = mask_value(hit["text"])
    else:
        for hit in forbidden + residue:
            if len(hit["text"]) > 80:
                hit["text"] = hit["text"][:80] + "…"
    print(json.dumps({"file": files[0], "ok": not forbidden, "forbidden": forbidden, "residue": residue},
                     ensure_ascii=False, indent=2))
    return 1 if forbidden else 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
