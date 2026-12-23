"""차례(목차)의 쪽 번호를 렌더러가 나눈 쪽에서 찾아 <출력>.toc.json에 적는다.

hwpx_diagrams.py --toc-pages(또는 설계서의 "toc_pages": true)가 부른다:
  1) 문서를 만든다(차례 쪽 번호는 빈칸)  2) render_hwpx.py --engine rhwp로 쪽 SVG를 만든다
  3) 장·절 제목이 놓인 쪽을 찾아 <출력>.toc.json에 적는다  4) 같은 설계서로 다시 만든다(엔진이 toc.json을 읽어 채운다)

- 렌더러(rhwp)가 나눈 쪽은 한글과 다를 수 있다. 쪽마다 page·page_break로 쪽을 정해 둔 문서가 아니면
  한글에서 차례의 쪽 번호를 꼭 대조한다.
- 쪽 번호의 1쪽: 차례 뒤에서 쪽 번호를 새로 시작하는 문서면 차례 다음 쪽, 표지가 있으면 표지 다음 쪽,
  아니면 첫 쪽.

yoorrard/hangeul-gosu(MIT) tools/toc.py·tools/pagetext.py(walk, toc_span)를 옮겼다. 쪽 글은
page_review.py의 SVG 글자 읽기를 쓴다(머리말·쪽 번호처럼 본문 영역 밖 글은 뺀다).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import page_review

HERE = Path(__file__).resolve().parent


def _norm(text):
    return re.sub(r"\s", "", text)


def page_texts(hwpx, svgs, sections=None):
    """쪽마다 본문 영역 안 글(빈칸 없음). sections: 쪽마다 구역 번호(render_hwpx.py page_details)."""
    areas = page_review.page_areas(Path(hwpx), sections, len(svgs))
    out = []
    for svg, area in zip(svgs, areas):
        top, bottom = area["top"] * page_review.PX_PER_MM, area["bottom"] * page_review.PX_PER_MM
        text = Path(svg).read_text(encoding="utf-8")
        out.append(_norm("".join(c for _x, y, _s, c in page_review.glyphs(text) if top - 1 <= y <= bottom + 2)))
    return out


def walk(texts, titles, start):
    """제목을 차례대로 쪽에서 찾는다(한 쪽 안에서는 앞에서 찾은 자리 뒤부터). (제목별 쪽(0부터)|None, 못 찾은 제목)."""
    res, miss, p, pos = [], [], start, 0
    for t in titles:
        q, at = p, pos
        while q < len(texts):
            k = texts[q].find(t, at)
            if k < 0 and q == p and at:      # 같은 쪽 안에서는 글 순서가 그림 순서와 다를 수 있다(도형 제목 등)
                k = texts[q].find(t)
            if k >= 0:
                p, pos = q, k + len(t)
                res.append(q)
                break
            q += 1
            at = 0
        else:
            res.append(None)
            miss.append(t)
    return res, miss


def toc_span(texts, heads):
    """차례가 차지한 쪽 (처음, 끝)(0부터). 차례를 찾지 못하면 None."""
    titles = [_norm(h[2]) for h in heads]
    if not titles:
        return None
    first, _ = walk(texts, titles[:1], 0)
    if first[0] is None:
        return None
    inside, _ = walk(texts, titles, first[0])
    return first[0], max(x for x in inside if x is not None)


def render_svgs(hwpx, out_dir):
    """rhwp로 쪽 SVG를 만든다. 만들지 못하면 (None, 까닭)."""
    cmd = [sys.executable, str(HERE / "render_hwpx.py"), str(hwpx), "--output-dir", str(out_dir),
           "--engine", "rhwp", "--no-png"]
    r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    svgs = sorted(Path(out_dir).glob("page-*.svg"))
    if not svgs:
        return None, ((r.stdout or "")[-300:] + (r.stderr or "")[-600:]).strip()
    return svgs, ""


def locate(hwpx, texts):
    """<hwpx>.heads.json과 쪽 글로 toc.json 내용을 만든다. (내용, 못 찾은 제목, 알림)."""
    info = json.loads(Path(str(hwpx) + ".heads.json").read_text(encoding="utf-8"))
    if not info.get("toc"):
        return None, [], "이 문서에는 toc 블록이 없습니다."
    heads = info["heads"]
    span = toc_span(texts, heads)
    if span is None:
        return None, [], f"차례에서 첫 제목을 찾지 못했습니다: {heads[0][2] if heads else '(제목 없음)'}"
    first, toc_end = span
    body, miss = walk(texts, [_norm(h[2]) for h in heads], toc_end + 1)
    if info.get("num_after_toc"):
        start = toc_end + 1
    elif info.get("cover"):
        start = 1
    else:
        start = 0
    pages = {str(i): p - start + 1 for i, p in enumerate(body) if p is not None}
    data = {"pages": pages, "toc_pages": [first + 1, toc_end + 1], "total": len(texts)}
    return data, miss, ""


def fill(build_and_save, out):
    """build_and_save(): 문서를 out에 만든다. 차례 쪽 번호를 채운 결과 보고(dict)를 돌려준다."""
    toc = Path(str(out) + ".toc.json")
    if toc.exists():
        toc.unlink()
    build_and_save()
    with tempfile.TemporaryDirectory() as tmp:
        svgs, why = render_svgs(out, tmp)
        if svgs is None:
            return {"toc_pages": "skipped", "toc_note": "렌더러가 쪽 그림을 만들지 못해 차례 쪽 번호를 비워 두었습니다. "
                    "한글에서 확인하세요. " + why[:300]}
        texts = page_texts(out, svgs)
    data, miss, note = locate(out, texts)
    if data is None:
        return {"toc_pages": "skipped", "toc_note": note}
    toc.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    build_and_save()
    with tempfile.TemporaryDirectory() as tmp:
        svgs, _ = render_svgs(out, tmp)
        total = len(svgs) if svgs else None
    report = {"toc_pages": "filled", "toc_file": str(toc), "pages": total,
              "toc_note": "렌더러(rhwp)가 나눈 쪽 기준입니다. 한글에서 차례의 쪽 번호와 실제 쪽을 대조하세요."}
    if miss:
        report["toc_missing"] = miss
    if total is not None and total != len(texts):
        report["toc_warning"] = (f"쪽 번호를 넣은 뒤 전체 쪽수가 {len(texts)}쪽에서 {total}쪽으로 달라졌습니다. "
                                 "다시 돌리세요.")
    return report
