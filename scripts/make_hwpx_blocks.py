#!/usr/bin/env python3
r"""JSON 명세로 새 .hwpx 파일을 만든다 (표준 라이브러리만 사용).

사용: python3 make_hwpx_blocks.py spec.json out.hwpx
      python3 make_hwpx_blocks.py 원고.md out.hwpx [--title 제목] [--summary 요지] [--keywords 키워드1,키워드2] [--print-spec]

Markdown 입력(.md/.markdown)은 아래 명세로 바꿔서 만든다. --print-spec 은 바꾼 명세(JSON)만 출력한다.
  # 제목            가운데 16pt 굵게(제목 글꼴), 문서 속성 제목으로도 쓴다(--title 이 우선)
  ## / ### 머리     굵은 문단(## 앞에는 빈 줄 하나)
  1. 가. 1) 가) (1) (가) ①   공문 항목 기호. 기호 종류로 깊이(0~6)를 정하고, 기호 뒤 줄바꿈은 내어쓰기
  - 항목 / * 항목   글머리 '-' 항목. 앞 공백 2칸마다 한 단계 깊게
  **굵게**          굵은 글자(문단 안 일부만)
  <u>밑줄</u>       밑줄(문단 안 일부만, 굵게와 겹쳐도 됨). 표 칸은 칸 전체일 때만. 짝 없는 태그와 \<u> 는 글자 그대로
  AI 채팅에서 붙여 넣은 흔적(폭 없는 공백, 【4:0†source】 인용 표시, \*\*이스케이프된 굵게\*\*)은 먼저 지운다
  도구 조회 잔재(법령명 뒤 (282791)·(법령ID: …), DT_… 통계표 ID, 법정동코드 …, "○○ MCP 조회"의 MCP)도 지운다
  | 표 | 머리 |      파이프 표. 둘째 줄이 |---| 이면 첫 줄은 머리 행, :---: 은 가운데, ---: 은 오른쪽
                    칸 안의 | 는 \| 로, 칸 안 줄바꿈은 <br> 로 쓴다(칸 전체를 **…** 로 감싸면 굵게)
  <table>…</table>  HTML 표(kordoc·export 도구가 병합 칸이 있는 표를 이렇게 쓴다). colspan·rowspan 은 합친 칸으로,
                    첫 행이 모두 <th> 면 머리 행, 다른 <th> 는 굵게·회색 바탕. 표 안의 표는 글로 풀어 칸에 넣는다
  <!-- pagebreak --> 또는 \newpage    쪽 나누기
  ![설명](그림.png)  줄 하나에 그림만 있으면 가운데 그림 블록(설명은 대체텍스트, 경로는 원고 파일 기준)
  [글](주소)·[글][이름]  글만 넣는다(뺀 웹 주소는 만들 때 알려 준다). <주소>·<전자우편>은 꺾쇠만 뺀다. "[계획](안)"은 글자 그대로
  - [ ] / - [x]     □ / ■
  > 인용            기호를 빼고 본문으로(>> 는 보도자료 소제목 기호라 남긴다). <!-- 주석 --> 은 넣지 않는다
  빈 줄은 문단 구분일 뿐이고, 빈 줄을 두 번 이상 연달아 두면 빈 문단 하나가 들어간다.
  ``` 코드 ```(또는 ~~~) 안의 줄은 그대로 본문 문단. 수평선(---)은 무시한다.
  ```mermaid 흐름도·어골도 ```   한글 도형 묶음(아래 "mermaid" 블록). ```mermaid lanes 면 subgraph 를 담당 띠로.
                    바로 뒤 줄이 '그림 1. …'·'[그림 1] …' 이면 그 도식의 캡션(가운데)

명세 형식 (모든 키는 생략 가능, blocks만 필수). 아래에 없는 키(오타)가 있으면 만들지 않고
비슷한 키를 알려 준 뒤 exit 2로 끝난다. "_"·"$"로 시작하는 키는 메모로 보고 넘어간다:
{
  "title": "문서 속성에 들어갈 제목",
  "summary": "문서요지: 무엇을 왜 하는지 한두 문장(문서 정보 '설명' 칸)",
  "keywords": ["키워드", "두세 개"],      # 문서 정보 '키워드' 칸(행정업무규정 제5조제2항제1호)
  "font": "함초롬바탕",          # 본문 글꼴
  "title_font": "함초롬돋움",    # font_idx 1 로 쓰는 글꼴 (제목용)
  "size": 12,                     # 본문 글자 크기(pt)
  "line_spacing": 160,            # 줄 간격(%)
  "page_number": true,             # 쪽 번호(아래 가운데 1, 2, 3). "bottom_right"·"top_right" 등, "page_number_style": "dash"(- 1 -)
  "margins_mm": {"top": 20, "bottom": 15, "left": 20, "right": 20, "header": 10, "footer": 10},
  "landscape": false,              # true 면 A4 가로
  "header": "기관명 · 문서 제목",   # 머리말(모든 쪽 위). {"text": ..., "align": "left", "size": 9} 처럼 글자 모양도 준다
  "footer": "대외비",               # 꼬리말(모든 쪽 아래). 기본은 머리말 오른쪽, 꼬리말 가운데(쪽 번호가 아래
                                   #   가운데면 왼쪽). 글자는 본문보다 3pt 작게
  "hide_first": true,              # 첫 쪽(표지)에는 머리말·꼬리말·쪽 번호를 숨긴다. 일부만: ["page_number"]
                                   #   ("header"·"footer"·"page_number" 가운데). section 블록에 주면 그 구역 첫 쪽
  "columns": 2,                    # 다단(1~6). {"count": 2, "gap_mm": 8, "line": true} 로 단 간격·구분선.
                                   #   표·그림 너비는 한 단 폭에 맞춘다
  "blocks": [
    "그냥 문자열은 본문 한 문단",
    {"text": "제목", "align": "center", "size": 18, "bold": true, "font": 1, "space_after": 6},
    {"text": "1. 항목", "level": 0},       # level: 항목 깊이(0부터). 기호 뒤 줄바꿈은 자동 내어쓰기
    {"text": [{"text": "굵게 ", "bold": true}, {"text": "보통"}]},
    {"blank": 1},                          # 빈 줄 n개
    {"page_break": true},
    {"image": {"path": "logo.png", "width_mm": 40, "align": "center",   # 그림(PNG·JPG·GIF·BMP). 경로는 명세 파일 기준
               "alt": "기관 로고", "caption": "그림 1. 기관 로고"}},     # height_mm 를 빼면 그림 비율대로
    {"mermaid": {"source": ["flowchart TD", "  A[접수] --> B{검토}"],   # 흐름도·어골도를 고칠 수 있는 한글 도형으로
                 "caption": "그림 1. 처리 절차", "lanes": false,       #   (흐름도는 Node.js 20+). lanes: subgraph 를 담당 띠로
                 "width_mm": 150, "size": 9, "alt": "설명"}},       #   references/diagrams.md#mermaid-흐름도
    {"part": "title_band", "label": "붙임 1", "text": "제목"},   # 보도자료·안건 부품(보통 블록으로 펼친다).
                                                                #   종류와 키: python3 scripts/gov_parts.py
    {"section": {"landscape": true, "header": "붙임 1"}},   # 여기서 새 구역(새 쪽). 이 구역에만 다른 용지 방향·여백
                                                           #   ·머리말·꼬리말·쪽 번호·hide_first·columns 를 준다(안 준 것은 문서 설정을 따름)
                                                           #   "start_page": 1 이면 쪽 번호를 1부터 다시 매긴다
    {"table": {
        "widths": [25, 75],                # 비율(합이 100일 필요 없음)
        "header_row": true,                # 첫 줄 회색 바탕·굵게·가운데, 쪽이 넘어가면 다음 쪽에 되풀이
        "size": 11, "align": ["center", "left"],
        "width_mm": 80, "position": "right",   # 선택: 표 전체 너비(mm, 본문 폭까지)와 놓을 자리(left/center/right)
        "heights_mm": [null, 40, null],        # 선택: 행마다 최소 높이(mm). null은 글자 높이대로
        "rows": [["구분", "내용"], ["일시", "2026. 12. 9.(수) 14:00"],
                 [{"text": "합친 칸", "colspan": 2, "align": "center", "bold": true, "fill": true}]]
    }}                                     # 칸 선택 키: "size", "font", "color": "#808080"(글자색),
                                           #   "fill": true(회색) 또는 "#DDEBF7"(바탕색), "valign": top/center/bottom,
                                           #   "border": false(없음) 또는 "bottom"(아래 선만), 또는 변마다
                                           #     {"top": {"color": "#003366", "mm": 0.4, "type": "SOLID"}, "left": false}
                                           #   "hang": 1.5(내어쓰기 글자 수), "line_spacing": 145
                                           #   "text" 는 글자 조각 목록도 된다
                                           # 표 선택 키: "lines": "form"(별표 서식처럼 안쪽 회색 선,
                                           #   위아래 바깥 검정 굵은 선, 좌우 바깥 선 없음)
                                           # 글자 조각과 문단에도 "color" 를 쓸 수 있다
  ]
}
"""
import json
import re
import sys
from html.parser import HTMLParser

import os

import gov_parts
from hwpx_common import DATE_TILDE, NS_DECL, PACKAGE_STUBS, XML_DECL, doc_info_from, esc, starts_with_date, t_xml, write_package

LANGS = ["HANGUL", "LATIN", "HANJA", "JAPANESE", "OTHER", "SYMBOL", "USER"]
LANG_ATTRS = ["hangul", "latin", "hanja", "japanese", "other", "symbol", "user"]
ALIGN = {"left": "LEFT", "center": "CENTER", "right": "RIGHT", "justify": "JUSTIFY",
         "distribute": "DISTRIBUTE"}
MM = 283.465  # HWPUNIT per mm

MARKER_RE = re.compile(
    r"^\s*(\d+\.|[가-하]\.|\d+\)|[가-하]\)|\(\d+\)|\([가-하]\)|[①-⑳]|[㉮-㉻]|[ㅇ○□■◦•※\-]|붙임(?:\s*\d+\.)?)\s+")


LEVEL_OF = [(re.compile(r"^\d+\.\s"), 0), (re.compile(r"^[가-하]\.\s"), 1), (re.compile(r"^\d+\)\s"), 2),
            (re.compile(r"^[가-하]\)\s"), 3), (re.compile(r"^\(\d+\)\s"), 4), (re.compile(r"^\([가-하]\)\s"), 5),
            (re.compile(r"^[①-⑳]\s"), 6)]


def _level_of(text):
    """줄머리 항목 기호의 단계. 기호가 없거나 날짜(2026. 3. 2.)로 시작하면 None."""
    return None if starts_with_date(text) else next((lv for rx, lv in LEVEL_OF if rx.match(text)), None)


HEAD_FILL = "#E5E5E5"      # 칸 "fill": true 의 회색
FORM_GRAY = "#A6A6A6"      # 표 "lines": "form" 의 안쪽 선
VALIGN = {"top": "TOP", "center": "CENTER", "bottom": "BOTTOM"}


def hex_color(value, what):
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(value or "")):
        raise SystemExit(f'{what}은 "#RRGGBB" 꼴로 씁니다: {value!r}')
    return str(value).upper()


PAGE_NUM_POS = {"bottom_center": "BOTTOM_CENTER", "bottom_right": "BOTTOM_RIGHT", "bottom_left": "BOTTOM_LEFT",
                "top_center": "TOP_CENTER", "top_right": "TOP_RIGHT", "top_left": "TOP_LEFT"}
MD_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


MD_CAPTION = re.compile(r"^[\[<(]?\s*(그림|도표|Figure|Fig\.)\s*[\d\-]+\s*[\]>).:]")   # 도식 바로 뒤 캡션 줄
MD_ESC = re.compile(r"\\([!-/:-@\[-`{-~])")      # CommonMark 역슬래시 이스케이프(ASCII 문장부호)


def md_unmark(text):
    """줄 앞 항목 기호의 이스케이프(export_md.py 가 쓰는 1\\. 가\\) \\(1) \\- \\>)를 푼다."""
    text = re.sub(r"^(\d+|[가-하])\\([.)])", r"\1\2", text)
    return re.sub(r"^\\([(\-*+>#|])", r"\1", text)


# 숫자 칸: 금액·수량·비율(단위가 붙어도). 이런 칸만 있는 열은 오른쪽 정렬
NUMERIC_CELL = re.compile(r"[-+△▲▽▼]?\s*[₩$]?\s*\d[\d,]*(?:\.\d+)?\s*"
                          r"(?:%|%p|원|천원|만원|백만원|억원|명|개|건|권|회|대|곳|점|일|개월|시간|분|kg|km|m|㎡|㎞)?")


# 가린 이름 목록의 다음 이름까지: "홍**, 김**" 의 ", 김**"
NEXT_MASKED_NAME = re.compile(r"[,/·ㆍ、]\s*[^\W\d_]{1,2}\*\*(?!\*)")


def _is_mask(text, i, j):
    """별 묶음 [i, j)이 가린 번호인가: 010-****-1234, 110-***-123456, ab****@naver.com. "**가****나**"의 별 넷은 표지다."""
    n, a, b = j - i, text[i - 1:i] or " ", text[j:j + 1] or " "
    if n < 4:
        return n == 3 and bool(re.match(r"[\d-]", a) and re.match(r"[\d-]", b))
    return n > 4 or bool(re.match(r"[\d@-]", a) or re.match(r"[\s\d@-]", b))


U_TAG = re.compile(r"\\.|<(/?)u\s*>", re.I | re.S)     # 이스케이프(\\<u>)는 통째로 건너뛴다


def _take_underline(text):
    """짝이 맞는 <u>…</u> 태그를 뺀 글과, 그 글에서 밑줄 칠 (시작, 끝) 목록. 짝 없는 태그·\\<u> 는 글자로 남는다."""
    opened, pairs = [], []
    for m in U_TAG.finditer(text):
        if m.group(1) == "":
            opened.append(m)
        elif m.group(1) and opened:
            pairs.append((opened.pop(), m))
    tags = sorted(m.span() for pair in pairs for m in pair)

    def moved(at):
        return at - sum(b - a for a, b in tags if a < at)
    out, at = [], 0
    for a, b in tags:
        out.append(text[at:a])
        at = b
    return "".join(out) + text[at:], sorted((moved(a.start()), moved(b.start())) for a, b in pairs)


def _bold_spans(text, cuts=()):
    """굵게 짝의 (여는 표지 시작, 끝, 닫는 표지 시작, 끝) 목록. 가린 번호·이름의 별과 짝 없는 별은 넣지 않는다.
    cuts 는 뺀 태그가 있던 자리다. 별 묶음이 거기서 갈리면(**가**<u>**나**</u>) 두 표지로 본다.
    규칙은 kordoc(MIT) src/hwpx/md-emphasis.ts의 isMaskStars·opensEmphasis를 간추렸다(기울임은 다루지 않음)."""
    marks = []
    for m in re.finditer(r"(?<!\\)\*{2,}", text):
        i, j = m.span()
        cut = next((c for c in cuts if i + 2 <= c <= j - 2), None)
        if cut is not None:
            marks += [(i, cut), (cut, j)]
        elif not _is_mask(text, i, j):
            marks += [(i, i + 2), (i + 2, j)] if j - i == 4 else [(i, j)]
    spans, opened = [], None
    for i, j in marks:
        before, after = text[i - 1:i], text[j:j + 1]
        if opened is None:
            word = before.isalnum()
            if (not after or (word and after.isspace()) or (before.isdigit() and after == "-")
                    or (word and NEXT_MASKED_NAME.match(text, j))):
                continue
            opened = (i, j)
        elif i == opened[1]:                     # 안이 빈 "****"
            opened = None
        elif not before.isspace() or text[opened[1]].isspace():
            spans.append(opened + (i, j))
            opened = None
    return spans


def md_inline(text):
    r"""**굵게** 와 <u>밑줄</u> 을 run 목록으로. 둘 다 없으면 문자열 그대로. \* \| \\ \. 같은 이스케이프는 글자로.
    가린 번호·이름(010-****-1234, 홍**, 김**)의 별과 짝이 안 맞는 **·<u> 는 글자 그대로 둔다.
    날짜·시각 사이 ' ~ ' 는 붙여 쓴 '∼' 로 바꾼다."""
    text, lines = _take_underline(DATE_TILDE.sub(lambda m: m.group(1) + "∼", text))
    edges = {x for span in lines for x in span}
    parts, at = [], 0

    def add(start, end, bold):
        stops = [start, *sorted(x for x in edges if start < x < end), end]
        for a, b in zip(stops, stops[1:]):
            run = {"text": MD_ESC.sub(r"\1", text[a:b])}
            if bold:
                run["bold"] = True
            if any(x <= a and b <= y for x, y in lines):
                run["underline"] = True
            if run["text"]:
                parts.append(run)
    for a, b, c, d in _bold_spans(text, sorted(edges)):
        add(at, a, False)
        add(b, c, True)
        at = d
    add(at, len(text), False)
    if not any(len(p) > 1 for p in parts):
        return "".join(p["text"] for p in parts)
    return parts


def md_plain(inline):
    return inline if isinstance(inline, str) else "".join(r["text"] for r in inline)


def md_cells(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", line)]


def md_cell(c):
    """표 칸: 글자만(표 칸은 run 목록을 받지 않는다). 칸 전체가 **…** 면 굵게, <u>…</u> 면 밑줄, <br> 은 칸 안 줄바꿈."""
    c = re.sub(r"<br\s*/?>", "\n", c, flags=re.I)
    inline = md_inline(c)
    text = md_plain(inline)
    if isinstance(inline, str):
        return text
    shown = [r for r in inline if r["text"].strip()]
    whole = {"bold": True} if all(r.get("bold") for r in shown) else {}
    if shown and all(r.get("underline") for r in shown):
        whole["underline"] = True
    return {"text": text, **whole} if whole else text


# 생성형 AI 채팅창에서 붙여 넣은 원고의 흔적. kordoc(MIT) src/hwpx/paste-clean.ts를 옮겼다:
# 폭 없는 공백·BOM(이모지를 잇는 \u200d는 남김), "【4:0†source】" 같은 인용 표시(†가 든 것만, 【붙임】은 남김),
# 양쪽이 다 이스케이프된 굵게 짝 "\*\*강조\*\*". 숫자 각주 "[1]"과 코드 펜스 안은 건드리지 않는다.
# 도구로 자료를 찾아 쓴 원고에 남는 내부 식별자도 지운다. 숫자만 든 괄호는 우편번호·금액·문서번호일 수
# 있어, 식별자라는 문맥(법령명 바로 뒤, "법령ID"·"DT_"·"법정동코드" 같은 이름표, "MCP 조회")이 있을 때만:
#   「개인정보 보호법」(282791) → 「개인정보 보호법」   (법령ID: 011357) → (지움)
#   (통계청 KOSIS, DT_1B04005N) → (통계청 KOSIS)       (법정동코드 1168010100) → (지움)
#   법제처 MCP 조회 결과 → 법제처 조회 결과           (… MCP 조회 …) 같은 괄호 안의 MCP도 같은 방식
_INVISIBLE = re.compile("[\u200b\u200c\u2060\ufeff]")
_CITATION = re.compile(r"[ \t]?【[^【】†\n]*†[^【】\n]*】")
_ESCAPED_BOLD = re.compile(r"(?<![\\*])\\\*\\\*(?=[^\s\\*<])([^\\\n<]+?)(?<=[^\s\\*>])\\\*\\\*(?!\\\*)")
# 법령명(「」·『』 또는 …법·령·규칙·조례) 바로 뒤의 6자리 법령ID·MST. 연월(202412)처럼 읽히는 수는 남긴다.
_LAW_ID = re.compile(r"(?<=[」』법령칙례])[ \t]?\((?!(?:19|20)\d\d(?:0[1-9]|1[0-2])\))\d{6}\)")
_LAW_ID_LABELED = re.compile(r"[ \t]?\((?:법령\s?(?:ID|일련번호)|법령일련번호|MST|lawId)\s*[:：=]?\s*\d{4,7}\)", re.I)
# 이름표가 붙은 식별자(괄호 안에서 다른 말과 함께 있어도 그 조각만 지운다)
_ID_TOKEN = re.compile(r"(?:\s*[,;]\s*|[ \t]?)(?:(?:통계표\s*|표\s*)?(?:ID|tblId)\s*[:：=]?\s*)?(?<![A-Za-z0-9])DT_[0-9A-Za-z_]+"
                       r"|(?:\s*[,;]\s*|[ \t]?)(?:법정동|행정동|행정표준|지역)\s?코드\s*[:：=]?\s*\d{5,10}", re.I)
# 지운 자리(\x00)로 비거나 쉼표로 시작하게 된 괄호, 줄 머리에서 지워져 남은 빈칸만 정리한다
_CUT_PAREN = re.compile(r"[ \t]?\([\s\x00]*\x00[\s\x00]*\)|(?<=\()\x00+\s*[,;]\s*")
_CUT_LEAD = re.compile(r"^(\s*)\x00+[ \t]*")
# "OO MCP 조회", "MCP로 검색한" 의 MCP(도구 이름)만 지운다. 조회한 기관 이름은 출처라 남긴다.
_MCP = re.compile(r"[ \t]?(?<![A-Za-z])MCP(?![A-Za-z])(?=\s?(?:로|으로|에서|를 통해|을 통해|를 써서)?\s?(?:조회|검색|호출|확인))")


def clean_pasted(md):
    """붙여 넣은 원고의 흔적을 지운 원고와 지운 수."""
    removed = 0
    fence = None
    out = []
    for line in md.split("\n"):
        f = re.match(r"^\s*(```+|~~~+)", line)
        if f:
            mark = f.group(1)[0]
            fence = mark if fence is None else (None if fence == mark else fence)
            out.append(line)
            continue
        if fence is not None:
            out.append(line)
            continue
        line, a = _INVISIBLE.subn("", line)
        line, b = _CITATION.subn("", line)
        line, c = _ESCAPED_BOLD.subn(r"**\1**", line)
        removed += a + b + c
        ids = 0
        for rx in (_LAW_ID, _LAW_ID_LABELED, _ID_TOKEN, _MCP):
            line, n = rx.subn("\x00", line)
            ids += n
        if ids:
            line = _CUT_LEAD.sub(r"\1", _CUT_PAREN.sub("", line)).replace("\x00", "")
        removed += ids
        out.append(line)
    return "\n".join(out), removed


class _HtmlTable(HTMLParser):
    """<table> 하나를 [[{"text", "colspan", "rowspan", "th"}]] 행 목록으로. 안쪽 표는 글로 풀어 바깥 칸에 넣는다."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.depth, self.cell = [], 0, None
        self.underlines = 0                    # 지금 칸에서 열려 있는 <u>

    def _end_cell(self):
        if self.cell is not None:              # 닫지 않은 <u> 는 칸 끝에서 닫는다
            self.cell["text"] += "</u>" * self.underlines
        self.cell, self.underlines = None, 0

    def handle_starttag(self, tag, attrs):
        tag, a = tag.lower(), dict(attrs)
        if tag == "u":                         # md_cell 이 밑줄로 바꾼다
            if self.cell is not None:
                self.cell["text"] += "<u>"
                self.underlines += 1
        elif tag == "table":
            self.depth += 1
            if self.depth > 1 and self.cell is not None and self.cell["text"].strip():
                self.cell["text"] += "\n"
        elif self.depth > 1:
            if self.cell is not None:
                if tag == "tr" and not self.cell["text"].endswith("\n"):
                    self.cell["text"] += "\n"
                elif tag in ("td", "th") and self.cell["text"] and not self.cell["text"].endswith(("\n", " ")):
                    self.cell["text"] += " "
                elif tag == "br":
                    self.cell["text"] += "\n"
        elif tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self._end_cell()
            if not self.rows:
                self.rows.append([])

            def span(name):
                try:
                    return max(1, int(str(a.get(name) or "1").strip()))
                except ValueError:
                    return 1
            self.cell = {"text": "", "colspan": span("colspan"), "rowspan": span("rowspan"), "th": tag == "th"}
            self.rows[-1].append(self.cell)
        elif tag == "br" and self.cell is not None:
            self.cell["text"] += "\n"
        elif tag in ("p", "div", "li") and self.cell is not None and self.cell["text"] and not self.cell["text"].endswith("\n"):
            self.cell["text"] += "\n"

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "u":
            if self.underlines:
                self.cell["text"] += "</u>"
                self.underlines -= 1
        elif tag == "table":
            self.depth -= 1
            if self.depth == 0:
                self._end_cell()
        elif self.depth == 1 and tag in ("td", "th"):
            self._end_cell()

    def handle_data(self, data):
        if self.cell is not None:
            data = re.sub(r"(?<!\\)<(?=/?u\s*>)", r"\\<", data, flags=re.I)      # &lt;u&gt; 로 적은 글자
            self.cell["text"] += re.sub(r"[ \t\r\n]+", " ", data)


def html_table_block(html):
    """HTML 표를 make_hwpx_blocks 표 블록으로. 행마다 칸 수가 모자라면 오른쪽을 빈 칸으로 채운다."""
    parser = _HtmlTable()
    parser.feed(html)
    parser.close()
    rows = [r for r in parser.rows if r]
    if not rows:
        return None
    occupied, width = set(), []
    for ri, r in enumerate(rows):
        ci = 0
        for c in r:
            while (ri, ci) in occupied:
                ci += 1
            c["rowspan"] = min(c["rowspan"], len(rows) - ri)
            for dr in range(c["rowspan"]):
                for dc in range(c["colspan"]):
                    occupied.add((ri + dr, ci + dc))
            ci += c["colspan"]
        width.append(max([ci] + [cc + 1 for rr, cc in occupied if rr == ri]))
    ncol = max(width)
    header = all(c["th"] for c in rows[0])
    out = []
    for ri, r in enumerate(rows):
        cells = []
        for c in r:
            text = "\n".join(line.strip() for line in c["text"].strip().split("\n"))
            cell = md_cell(text.replace("\n", "<br>"))
            cell = dict(cell) if isinstance(cell, dict) else {"text": cell}
            if c["colspan"] > 1:
                cell["colspan"] = c["colspan"]
            if c["rowspan"] > 1:
                cell["rowspan"] = c["rowspan"]
            if c["th"] and not (header and ri == 0):
                cell.update(bold=True, fill=True)
            cells.append(cell if set(cell) != {"text"} else cell["text"])
        filled = sum(1 for rr, _ in occupied if rr == ri)
        cells += [""] * (ncol - filled)
        out.append(cells)
    table = {"rows": out}
    if header:
        table["header_row"] = True
    return {"table": table}


def auto_align(body, col):
    """정렬 표시가 없는 열: 머리행 밖 글이 든 칸이 모두 숫자(금액·수량·비율)면 오른쪽, 아니면 왼쪽."""
    vals = [(c["text"] if isinstance(c, dict) else c).strip() for c in (r[col] for r in body if col < len(r))]
    vals = [v for v in vals if v and v not in ("-", "–", "—")]
    return "right" if vals and all(NUMERIC_CELL.fullmatch(v) for v in vals) else "left"


def _attach_end(blocks):
    """따로 한 줄로 쓴 '끝.' 을 바로 앞 본문 문단 끝에 두 칸 띄워 붙인다(공문 표기). 앞이 표·그림이면 그대로."""
    j = len(blocks) - 1
    while j >= 0 and blocks[j] == {"blank": 1}:
        j -= 1
    prev = blocks[j] if j >= 0 else None
    if isinstance(prev, dict) and isinstance(prev.get("text"), list) and set(prev) <= {"text", "level"}:
        prev["text"].append({"text": "  끝."})         # 굵은 글이 섞인 문단
        del blocks[j + 1:]
        return True
    if isinstance(prev, dict) and isinstance(prev.get("text"), str) and set(prev) <= {"text", "level"}:
        prev["text"] = prev["text"].rstrip() + "  끝."
    elif isinstance(prev, str):
        blocks[j] = prev.rstrip() + "  끝."
    else:
        return False
    del blocks[j + 1:]
    return True


# 글자로 찍히면 안 되는 Markdown 문법. 앞에 \\ 가 있으면(export_md.py 가 이스케이프한 글자) 문법이 아니다.
MD_FENCE = re.compile(r"^\s*(```+|~~~+)")
MD_BREAK = re.compile(r"<!-- page ?break -->")
MD_COMMENT = re.compile(r"(?<![\\`])<!--(?! page ?break -->).*?-->", re.S)
MD_QUOTE = re.compile(r"^\s*(?:>(?!>)\s?)(?:\s*>(?!>)\s?)*")           # ">>" 는 보도자료 소제목 기호라 남긴다
MD_TASK = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)\[([ xX])\]\s+(?=\S)")
MD_AUTOLINK = re.compile(r"(?<![\\(`])<((?:[a-z][a-z0-9+.-]*://|mailto:)[^\s<>]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)>", re.I)
MD_REFDEF = re.compile(r"^\s{0,3}\[(?!\^)([^\[\]]+)\]:\s*<?(\S+?)>?(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*$")
_LINK_TEXT = r"(?<![\\!`\]])\[((?:\\.|\*\*|[^\[\]\\])+)\]"
MD_LINK = re.compile(_LINK_TEXT + r"\(\s*<?((?:[^\s()<>]|\([^\s()]*\))+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
MD_REFLINK = re.compile(_LINK_TEXT + r"\[([^\[\]]*)\]")
# 주소로 볼 것만 링크다. "[추진계획](안)", "[주요 일정](25일·화)" 는 글이다
MD_TARGET = re.compile(r"[a-z][a-z0-9+.-]*://|(?:mailto|tel):|www\.|\.{0,2}/|#|[^\s]+\.(?:html?|md|pdf|hwpx?|docx?|xlsx?|pptx?|csv|txt|zip|"
                       r"png|jpe?g|gif|kr|com|org|net)(?:[/?#]|$)", re.I)


def _join_bold(lines):
    """여러 줄에 걸친 **굵게**를 줄마다 감싼다(한 줄이 한 문단이라 짝이 갈린다). 짝 없는 별은 그대로 둔다."""
    stop = re.compile(r"^\s*(?:$|#{1,6}\s|\||[-*+]\s|```|~~~|<(?!/?u\s*>)|-{3,}\s*$)")
    for k, line in enumerate(lines):
        if "**" not in line or stop.match(line) and not re.match(r"^\s*[-*+]\s", line):
            continue
        spans = _bold_spans(line)
        start = spans[-1][3] if spans else 0
        opener = re.search(r"(?<![\w\\*])\*\*(?=[^\s*])", line[start:])
        if not opener:
            continue
        for m in range(k + 1, min(k + 5, len(lines))):
            if stop.match(lines[m]):
                break
            if "**" not in lines[m]:
                continue
            if len(re.findall(r"(?<!\\)\*\*", lines[m])) % 2 == 1 and re.match(r"[^*]*[^\s*\\]\*\*(?!\*)", lines[m]):
                for n in range(k, m + 1):
                    body = lines[n].rstrip()
                    lead = len(body) - len(body.lstrip())
                    lines[n] = (body if n == k else body[:lead] + "**" + body[lead:]) + ("" if n == m else "**")
            break
    return lines


def md_prepare(lines):
    """코드 펜스 밖 줄에서 주석·인용 기호·링크·할 일 상자·여러 줄 굵게·양끝 | 없는 표를 변환기가 아는 꼴로 고친다.
    링크는 글만 남긴다. (고친 줄 목록, 글만 남기고 주소를 뺀 링크 목록)을 돌려준다."""
    chunks, fence = [[False, []]], None                  # [코드인가, 줄들]
    for line in lines:
        f = MD_FENCE.match(line)
        if f and fence is None:
            fence = f.group(1)[0]
            chunks.append([True, [line]])
        elif f and fence == f.group(1)[0]:
            fence = None
            chunks[-1][1].append(line)
            chunks.append([False, []])
        else:
            chunks[-1][1].append(line)
    refs, dropped, out = {}, [], []
    whole = "\n".join(x for code, part in chunks if not code for x in part).lower()
    for code, part in chunks:
        if not code:
            for line in part:
                d = MD_REFDEF.match(line)
                key = d.group(1).strip().lower() if d else ""
                if d and MD_TARGET.match(d.group(2)) and (f"][{key}]" in whole or f"[{key}][]" in whole):
                    refs[key] = d.group(2)               # 가리키는 링크가 없는 "[출처]: https://…" 는 글로 남는다

    def link(m):
        text, url = m.group(1), m.group(2)
        if not MD_TARGET.match(url):
            return m.group(0)
        if url.startswith(("http", "www.")) and url not in text:
            dropped.append((text, url))
        return text

    def reflink(m):
        url = refs.get((m.group(2) or m.group(1)).strip().lower())
        if not url:
            return m.group(0)
        dropped.append((m.group(1), url))
        return m.group(1)

    for code, part in chunks:
        if code:
            out += part
            continue
        # 주석만 있던 줄은 빈 줄이 아니라 없는 줄로 친다(빈 줄 두 번은 빈 문단이 된다)
        text = MD_COMMENT.sub(lambda m: "\x00", "\n".join(part))
        part = [x.replace("\x00", "") for x in text.split("\n") if "\x00" not in x or x.replace("\x00", "").strip()]
        done = []
        for line in part:
            quote = MD_QUOTE.match(line)
            if quote:
                line = line[quote.end():]
                if re.fullmatch(r"\[!\w+\]\s*", line):       # GitHub 알림 상자의 종류 표시([!NOTE])
                    continue
            d = MD_REFDEF.match(line)
            if d and d.group(1).strip().lower() in refs:
                continue
            line = MD_TASK.sub(lambda m: m.group(1) + ("□ " if m.group(2) == " " else "■ "), line)
            if "](" in line:
                line = MD_LINK.sub(link, line)
            if refs and "][" in line:
                line = MD_REFLINK.sub(reflink, line)
            done.append(MD_AUTOLINK.sub(lambda m: re.sub(r"^mailto:", "", m.group(1)), line))
        k = 0
        while k + 1 < len(done):                         # 가 | 나 / ---|--- / 1 | 2
            head, sep = done[k], done[k + 1]
            if ("|" in sep and MD_TABLE_SEP.match(sep) and not head.strip().startswith("|")
                    and len(md_cells(head)) == len(md_cells(sep)) > 1):
                while k < len(done) and re.search(r"(?<!\\)\|", done[k]):
                    if not done[k].strip().startswith("|"):
                        done[k] = "| " + done[k].strip()
                    k += 1
            else:
                k += 1
        out += _join_bold(done)
    return out, dropped


def markdown_to_spec(md, title=None):
    """Markdown 원고를 make_hwpx_blocks 명세(dict)로 바꾼다. 붙여 넣은 흔적은 먼저 지운다(clean_pasted)."""
    md, _removed = clean_pasted(md)
    lines, _links = md_prepare(md.replace("\r\n", "\n").split("\n"))
    blocks, i, blank_run, in_code = [], 0, 0, None
    parent = -1                 # 바로 위 번호 소제목(## 1. …)의 단계(기호 없는 '- 항목'을 그 아래로)
    doc_title = title
    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()
        i += 1
        f = re.match(r"^\s*(```+|~~~+)\s*(\S*)(.*)$", line)   # clean_pasted 와 같은 펜스 규칙(``` 와 ~~~)
        if f:
            mark = f.group(1)[0]
            if in_code is None and f.group(2).lower() == "mermaid":   # 흐름도·어골도: 한글 도형으로
                src = []
                while i < len(lines) and not re.match(r"^\s*" + re.escape(f.group(1)[0]) + r"{3,}\s*$", lines[i]):
                    src.append(lines[i].rstrip())
                    i += 1
                i += 1
                m = {"source": src}
                if re.search(r"\blanes\b", f.group(3)):
                    m["lanes"] = True
                k = i
                while k < len(lines) and not lines[k].strip():
                    k += 1
                if k < len(lines) and MD_CAPTION.match(lines[k].strip()):     # 바로 뒤 '그림 1. …' 줄은 캡션
                    m["caption"] = md_unmark(lines[k].strip())
                    i = k + 1
                blocks.append({"mermaid": m})
                blank_run = 0
                continue
            if in_code is None:
                in_code = mark
                continue
            if in_code == mark:
                in_code = None
                continue
        if in_code is not None:
            blocks.append(line if line else {"blank": 1})
            continue
        if not line.strip():
            blank_run += 1
            if blank_run == 2 and blocks:
                blocks.append({"blank": 1})
            continue
        blank_run = 0
        stripped = line.strip()
        if MD_BREAK.fullmatch(stripped) or stripped in ("\\newpage", "\\pagebreak"):
            blocks.append({"page_break": True})
            continue
        pic = re.fullmatch(r'!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)', stripped)
        if pic and not re.match(r"[a-z][a-z0-9+.-]*://", pic.group(2), re.I):   # 웹 주소 그림은 넣지 않는다
            img = {"path": pic.group(2)}
            if pic.group(1).strip():
                img["alt"] = pic.group(1).strip()
            blocks.append({"image": img})
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            continue
        if re.match(r"<table\b", stripped, re.I):          # HTML 표(병합 칸): </table> 까지 모은다
            chunk = [line]
            while (len(re.findall(r"<table\b", "\n".join(chunk), re.I))
                   > len(re.findall(r"</table\s*>", "\n".join(chunk), re.I))) and i < len(lines):
                chunk.append(lines[i].rstrip())
                i += 1
            html = "\n".join(chunk)
            ends = list(re.finditer(r"</table\s*>", html, re.I))
            rest = html[ends[-1].end():].strip() if ends else ""
            if rest:                                       # </table> 뒤에 붙은 글은 다음 줄로
                lines.insert(i, rest)
                html = html[:ends[-1].end()]
            table = html_table_block(html)
            if table:
                blocks.append(table)
            continue
        if stripped.startswith("|") and i < len(lines) and MD_TABLE_SEP.match(lines[i]):
            head, seps = md_cells(stripped), md_cells(lines[i])
            i += 1
            align = ["center" if s.startswith(":") and s.endswith(":") else
                     "right" if s.endswith(":") else "left" if s.startswith(":") else None for s in seps]
            rows = [head]
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(md_cells(lines[i]))
                i += 1
            n = max(len(r) for r in rows)
            rows = [[md_cell(c) for c in r] + [""] * (n - len(r)) for r in rows]
            align = (align + [None] * n)[:n]
            align = [a or auto_align(rows[1:], c) for c, a in enumerate(align)]   # ---(정렬 표시 없음)은 내용으로
            blocks.append({"table": {"header_row": True, "align": align, "rows": rows}})
            continue
        if stripped.startswith("|"):                       # 머리 구분선 없는 표
            rows = [md_cells(stripped)]
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(md_cells(lines[i]))
                i += 1
            n = max(len(r) for r in rows)
            rows = [[md_cell(c) for c in r] + [""] * (n - len(r)) for r in rows]
            blocks.append({"table": {"rows": rows}})
            continue
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", stripped)
        if heading:
            depth, text = len(heading.group(1)), heading.group(2)
            if depth == 1:
                doc_title = doc_title or md_plain(md_inline(text))
                blocks.append({"text": md_inline(text), "align": "center", "size": 16, "bold": True,
                               "font": 1, "space_after": 6})
            else:
                if depth == 2 and blocks and blocks[-1] != {"blank": 1}:
                    blocks.append({"blank": 1})
                blocks.append({"text": md_inline(text), "bold": True})
            parent = next((lv for rx, lv in LEVEL_OF if rx.match(re.sub(r"\*\*|</?u\s*>", "", text, flags=re.I))), -1)
            continue
        indent = len(line.expandtabs(2)) - len(line.expandtabs(2).lstrip(" "))
        bullet = re.match(r"^[-*+]\s+(.*)$", stripped)
        if bullet:
            item = md_unmark(bullet.group(1))
            level = _level_of(item)
            if starts_with_date(item):                      # '- 2026. 3. 2.(월) …' 의 2026. 은 항목 기호가 아니다
                blocks.append({"text": md_inline("- " + item), "level": indent // 2 + parent + 1})
            elif level is not None or item != bullet.group(1) or MARKER_RE.match(item):
                # 목록 안에 항목 기호가 이미 있으면(가. 1) ※ …, export_md.py 출력) 기호를 겹치지 않는다
                blocks.append({"text": md_inline(item), "level": indent // 2 if level is None else level})
            else:
                # '## 1. 추진 배경' 같은 번호 소제목 바로 아래 기호 없는 '- 항목'은 그 소제목의 한 단계 아래(들여쓰면 더 깊게)
                blocks.append({"text": md_inline("- " + bullet.group(1)), "level": indent // 2 + parent + 1})
            continue
        stripped = md_unmark(stripped)
        if stripped == "끝." and _attach_end(blocks):
            continue
        parent = -1                                         # 본문 문단이 오면 소제목 아래 목록이 끝난다
        level = _level_of(stripped)
        if level is not None:
            blocks.append({"text": md_inline(stripped), "level": level})
            continue
        inline = md_inline(stripped)
        if indent:
            blocks.append({"text": inline, "level": indent // 2})
        else:                                               # 굵은 글이 섞이면 run 목록이라 {"text": …}로 감싼다
            blocks.append(inline if isinstance(inline, str) else {"text": inline})
    while blocks and blocks[-1] == {"blank": 1}:
        blocks.pop()
    spec = {"blocks": blocks}
    if doc_title:
        spec["title"] = doc_title
    return spec


class _ShapeBook:
    """mermaid_hwpx 가 쓰는 gosu Book 흉내: 도형 안 글의 글자·문단 모양을 이 문서(Doc)의 목록에 올린다."""
    C = {"ink": "#222222", "accent": "#1D4E89", "accent2": "#6587AF", "muted": "#5A6577"}
    F = {"table": 1}                       # 도형 글은 제목 글꼴(font_idx 1, 기본 함초롬돋움)

    def __init__(self, doc):
        import mermaid_hwpx  # noqa: F401 - gosu 엔진 경로를 sys.path 에 올린다
        import shapes
        self.doc, self.D, self.out = doc, self, []
        self.G = shapes.Shapes(self)
        self.W = doc.body_w / MM

    def add(self, xml):
        self.out.append(xml)

    def _next_oid(self):
        self.doc.tbl_id += 1
        return self.doc.tbl_id

    def pp(self, align="JUSTIFY", line=150, prev=0.0, nxt=0.0, **_):
        return self.doc.para_pr(align.lower(), 0, 0, prev * 100 / 0.3528, nxt * 100 / 0.3528, line)

    def p(self, text="", pp=None, size=None, bold=False, color="#222222", font=None, **_):
        cid = self.doc.char_pr(size or self.doc.size, bold, 1 if font else 0, False, color)
        pid = self.pp() if pp is None else pp
        return (f'<hp:p id="0" paraPrIDRef="{pid}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="{cid}"><hp:t>{t_xml(text)}</hp:t></hp:run></hp:p>')

    def p_obj(self, xml, pp=None, **_):
        cid = self.doc.char_pr(self.doc.size, False, 0)
        pid = self.pp(align="LEFT", line=100) if pp is None else pp
        return (f'<hp:p id="0" paraPrIDRef="{pid}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="{cid}">{xml}<hp:t/></hp:run></hp:p>')


# ---------- 명세 검사 ----------
# 생성기가 읽는 키. 모르는 키(오타)는 조용히 무시되어 서식이 빠진 문서가 나오므로 만들기 전에 막는다.
# "_" 또는 "$"로 시작하는 키는 메모용으로 보고 넘어간다.
TOP_KEYS = {"title", "summary", "keywords", "요지", "키워드", "font", "title_font", "size",
            "line_spacing", "page_number", "page_number_style", "margins_mm", "blocks",
            "landscape", "header", "footer", "hide_first", "columns"}
SECTION_KEYS = {"landscape", "margins_mm", "header", "footer", "page_number", "page_number_style",
                "hide_first", "columns", "start_page"}
BORDER_SIDES = ("left", "right", "top", "bottom")
BORDER_MM = (0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0)   # 한글 선 굵기
BORDER_TYPES = ("SOLID", "DASH", "DOT", "DOUBLE_SLIM")
HIDE_FIRST = ("header", "footer", "page_number")
COLUMN_KEYS = {"count", "gap_mm", "line"}
IMAGE_KEYS = {"path", "width_mm", "height_mm", "align", "alt", "caption", "space_before", "space_after"}
MARGIN_KEYS = {"top", "bottom", "left", "right", "header", "footer"}
RUN_KEYS = {"text", "bold", "size", "font", "underline", "color"}
# 표·그림 바로 앞에서 그것을 소개하는 줄: "아래 표는 …", "… 다음과 같음", "(단위: 천원)", "<표 1> …", "…:"
INTRO_RE = re.compile(r"(?:아래|다음)\s*(?:의\s*)?(?:표|그림|도표|사진)|(?:다음과|아래와)\s*같|[:：]\s*$"
                      r"|^\s*[(（\[]\s*단위\s*[:：]|^\s*[<〈＜\[［【]\s*(?:표|그림|도표|사진)\s*\d")
INTRO_MAX = 120      # 글자. 이보다 긴 문단은 소개 줄로 보지 않는다


def keep_table_intro(blocks):
    """표·그림을 소개하는 줄이 쪽 끝에 홀로 남지 않게 keep_with_next 를 켠 사본을 돌려준다(직접 적은 값은 그대로).

    BlackBuddle/hwpx-docs RD08 의 착상(코드는 새로 썼다)."""
    out, held = list(blocks), False      # held: 바로 뒤가 표·그림이거나 그것에 붙인 소개 줄
    for i in range(len(out) - 1, -1, -1):
        b = out[i]
        if isinstance(b, dict) and ("table" in b or "image" in b or "mermaid" in b):
            held = True
            continue
        text = b if isinstance(b, str) else b.get("text") if isinstance(b, dict) else None
        if isinstance(text, list):
            text = "".join(r.get("text", "") for r in text if isinstance(r, dict))
        held = bool(held and isinstance(text, str) and len(text) <= INTRO_MAX and INTRO_RE.search(text))
        if held:
            out[i] = {"keep_with_next": True, **({"text": b} if isinstance(b, str) else b)}
            held = out[i]["keep_with_next"]
    return out


PARA_KEYS = RUN_KEYS | {"align", "level", "hang", "indent", "keep_with_next", "space_before",
                        "space_after", "line_spacing", "page_break_before"}
TABLE_KEYS = {"rows", "widths", "header_row", "size", "align", "width_mm", "position", "heights_mm",
              "lines", "space_before", "space_after"}
CELL_KEYS = RUN_KEYS | {"align", "colspan", "rowspan", "fill", "valign", "border", "hang", "line_spacing"}
MERMAID_KEYS = {"source", "layout", "lanes", "width_mm", "size", "alt", "caption"}
HF_KEYS = RUN_KEYS | {"align"}


def _check_layout(obj, where, problems):
    """문서 맨 위나 section 블록의 margins_mm·header·footer."""
    if isinstance(obj.get("margins_mm"), dict):
        _unknown(obj["margins_mm"], MARGIN_KEYS, "margins_mm" if where == "명세" else f"{where}.margins_mm",
                 problems)
    for kind in ("header", "footer"):
        v = obj.get(kind)
        if isinstance(v, dict):
            _unknown(v, HF_KEYS, f"{where}.{kind}", problems)
            _check_text(v.get("text"), f"{where}.{kind}", problems)
        elif v not in (None, False) and not isinstance(v, str):
            problems.append(f"{where}.{kind}: 문자열이나 {{\"text\": ...}} 객체여야 합니다")
    hide = obj.get("hide_first")
    if hide is not None and not isinstance(hide, bool) and not (
            isinstance(hide, list) and all(x in HIDE_FIRST for x in hide)):
        problems.append(f"{where}.hide_first: true/false 또는 {list(HIDE_FIRST)} 가운데 고른 목록이어야 합니다")
    cols = obj.get("columns")
    if isinstance(cols, dict):
        _unknown(cols, COLUMN_KEYS, f"{where}.columns", problems)
        cols = cols.get("count", 1)
    if cols is not None and (isinstance(cols, bool) or not isinstance(cols, int) or not 1 <= cols <= 6):
        problems.append(f"{where}.columns: 단 수는 1~6 정수(또는 {{\"count\": 2, \"gap_mm\": 8, \"line\": true}})입니다")


def _unknown(obj, allowed, where, problems):
    import difflib
    for k in obj:
        if not isinstance(k, str) or k.startswith(("_", "$")) or k in allowed:
            continue
        near = difflib.get_close_matches(k, sorted(allowed), n=1, cutoff=0.6)
        problems.append(f"{where}: 모르는 키 \"{k}\"" + (f" (혹시 \"{near[0]}\"?)" if near else ""))


def _check_text(text, where, problems):
    if isinstance(text, list):
        for i, r in enumerate(text):
            if not isinstance(r, dict):
                problems.append(f"{where}.text[{i}]: 글자 조각은 {{\"text\": ...}} 객체여야 합니다")
            else:
                _unknown(r, RUN_KEYS, f"{where}.text[{i}]", problems)
    elif text is not None and not isinstance(text, str):
        problems.append(f"{where}.text: 문자열이나 글자 조각 목록이어야 합니다")


def _check_border(border, where, problems):
    if not isinstance(border, dict):
        return
    _unknown(border, set(BORDER_SIDES), f"{where}.border", problems)
    for side in BORDER_SIDES:
        v = border.get(side)
        if v is None or isinstance(v, bool):
            continue
        if not isinstance(v, dict):
            problems.append(f"{where}.border.{side}: false 또는 {{\"color\", \"mm\", \"type\"}} 객체여야 합니다")
            continue
        _unknown(v, {"color", "mm", "type"}, f"{where}.border.{side}", problems)
        if v.get("mm", 0.12) not in BORDER_MM:
            problems.append(f"{where}.border.{side}.mm: 한글 선 굵기 {list(BORDER_MM)} 가운데 하나여야 합니다")
        if v.get("type", "SOLID") not in BORDER_TYPES:
            problems.append(f"{where}.border.{side}.type: {list(BORDER_TYPES)} 가운데 하나여야 합니다")


def validate_spec(spec):
    """명세의 키·모양을 검사해 문제 목록을 돌려준다(비었으면 통과). part 는 펼친 모양으로 본다."""
    spec, broken = gov_parts.expand(spec)
    if broken:
        return broken
    problems = []
    if not isinstance(spec, dict):
        return ["명세 맨 바깥은 JSON 객체({...})여야 합니다"]
    _unknown(spec, TOP_KEYS, "명세", problems)
    _check_layout(spec, "명세", problems)
    blocks = spec.get("blocks")
    if not isinstance(blocks, list):
        return problems + ["\"blocks\" 목록이 없습니다(필수)"]
    for bi, b in enumerate(blocks):
        where = f"blocks[{bi}]"
        if isinstance(b, str):
            continue
        if not isinstance(b, dict):
            problems.append(f"{where}: 문자열이나 객체여야 합니다")
            continue
        if "table" in b:
            _unknown(b, {"table"}, where, problems)
            t = b["table"]
            if not isinstance(t, dict):
                problems.append(f"{where}.table: 객체여야 합니다")
                continue
            _unknown(t, TABLE_KEYS, f"{where}.table", problems)
            rows = t.get("rows")
            if not isinstance(rows, list) or not rows:
                problems.append(f"{where}.table: 표 rows 가 비었습니다(\"rows\" 목록은 필수, 첫 행에 칸이 하나 이상)")
                continue
            for ri, row in enumerate(rows):
                if not isinstance(row, list):
                    problems.append(f"{where}.table.rows[{ri}]: 칸 목록이어야 합니다")
                    continue
                for ci, c in enumerate(row):
                    if isinstance(c, dict):
                        cw = f"{where}.table.rows[{ri}][{ci}]"
                        _unknown(c, CELL_KEYS, cw, problems)
                        _check_text(c.get("text"), cw, problems)
                        _check_border(c.get("border"), cw, problems)
        elif "section" in b:
            _unknown(b, {"section"}, where, problems)
            sec = b["section"]
            if sec is not None and not isinstance(sec, dict):
                problems.append(f"{where}.section: 객체여야 합니다")
            elif sec:
                _unknown(sec, SECTION_KEYS, f"{where}.section", problems)
                _check_layout(sec, f"{where}.section", problems)
                start = sec.get("start_page")
                if start is not None and (isinstance(start, bool) or not isinstance(start, int) or start < 1):
                    problems.append(f"{where}.section.start_page: 1 이상 정수여야 합니다")
        elif "image" in b:
            _unknown(b, {"image"}, where, problems)
            img = b["image"]
            if not isinstance(img, dict) or not isinstance(img.get("path"), str) or not img.get("path"):
                problems.append(f"{where}.image: \"path\"(그림 파일 경로)가 필요합니다")
            else:
                _unknown(img, IMAGE_KEYS, f"{where}.image", problems)
        elif "mermaid" in b:
            _unknown(b, {"mermaid"}, where, problems)
            m = b["mermaid"]
            if not isinstance(m, dict) or not (m.get("source") or m.get("layout")):
                problems.append(f"{where}.mermaid: \"source\"(Mermaid 원문 문자열이나 줄 목록)가 필요합니다")
            else:
                _unknown(m, MERMAID_KEYS, f"{where}.mermaid", problems)
        elif "blank" in b:
            _unknown(b, {"blank"}, where, problems)
        elif "page_break" in b:
            _unknown(b, {"page_break"}, where, problems)
        else:
            _unknown(b, PARA_KEYS, where, problems)
            _check_text(b.get("text"), where, problems)
    return problems


def mk_lang_attrs(val):
    return " ".join(f'{a}="{val}"' for a in LANG_ATTRS)


def char_width(ch):
    return 0.5 if ord(ch) < 0x1100 else 1.0


def _grow_out_margin(table_para, extra):
    """표 문단에서 바깥 표의 아래 바깥 여백(outMargin bottom)을 extra(HWPUNIT)만큼 늘린다."""
    def grow(m):
        return f'{m.group(1)}{int(m.group(2)) + extra}"'
    return re.sub(r'(<hp:outMargin [^>]*?bottom=")(\d+)"', grow, table_para, count=1)


def plain_text(text):
    return "".join(str(r.get("text", "")) for r in text) if isinstance(text, list) else str(text)


def cell_lines(text):
    """칸 글을 줄(문단)마다. 글자 조각 목록이면 조각 안 줄바꿈에서도 나눈다."""
    if not isinstance(text, list):
        return str(text).split("\n")
    lines = [[]]
    for r in text:
        for i, piece in enumerate(str(r.get("text", "")).split("\n")):
            if i:
                lines.append([])
            if piece:
                lines[-1].append({**r, "text": piece})
    return [line or "" for line in lines]


class Doc:
    def __init__(self, spec, base_dir="."):
        spec, broken = gov_parts.expand(spec)      # {"part": …} → 보통 블록
        if broken:
            raise SystemExit("\n".join(broken))
        self.spec = spec
        self.base_dir = base_dir          # 그림 경로의 기준(명세·원고 파일이 있는 폴더)
        self.size = float(spec.get("size", 12))
        self.fonts = [spec.get("font", "함초롬바탕"), spec.get("title_font", "함초롬돋움")]
        self.line = int(spec.get("line_spacing", 160))
        self.page_w, self.page_h = 59528, 84186  # A4 세로 크기. 가로 쪽도 이 값에 landscape="NARROWLY"
        self.images = []     # (zip 안 이름, 항목 id, MIME, 바이트)
        self.hf_id = 0
        self.shown = set()   # 앞 구역에서 켠 header·footer·page_number. 한글은 다음 구역에도 이어 쓴다
        self.set_section()
        self.char_prs = []   # (size, bold, font, underline, color)
        self.para_prs = []   # (align, left, intent, prev, next, line, keep_with_next)
        self.char_pr(self.size, False, 0)
        self.para_pr("justify", 0, 0, 0, 0)
        # 테두리·바탕 모양: 1 없음, 2 없음(바탕 none), 3 검정 실선, 4 검정 실선+회색 바탕. 그 밖은 쓰는 대로 더한다.
        solid, none = ("SOLID", "0.12 mm", "#000000"), ("NONE", "0.12 mm", "#000000")
        self.border_fills = [((none,) * 4, None), ((none,) * 4, "none"),
                             ((solid,) * 4, None), ((solid,) * 4, HEAD_FILL)]
        self.tbl_id = 1000000
        self.preview = []
        self.mermaid_notes = []   # mermaid 블록마다 그린 크기·글자 크기·경고

    # ---------- 스타일 등록 ----------
    def char_pr(self, size, bold, font, underline=False, color="#000000"):
        key = (float(size), bool(bold), int(font), bool(underline), hex_color(color, "글자색"))
        if key not in self.char_prs:
            self.char_prs.append(key)
        return self.char_prs.index(key)

    def border_fill(self, sides, fill=None):
        """sides: (왼, 오른, 위, 아래) 각 (종류, 굵기, 색). borderFill id(1부터)."""
        key = (tuple(sides), fill)
        if key not in self.border_fills:
            self.border_fills.append(key)
        return self.border_fills.index(key) + 1

    def cell_border(self, c, t, ri, ci, rs, cs, nrow, ncol, fill):
        """칸 테두리. 칸 "border": false(없음)·"bottom"(아래만), 표 "lines": "form"(별표4: 안쪽 회색,
        위아래 검정 굵게, 좌우 바깥 없음)."""
        black = ("SOLID", "0.12 mm", "#000000")
        none = ("NONE", "0.12 mm", "#000000")
        border = c.get("border", True)
        if border is False:
            sides = (none,) * 4
        elif border == "bottom":
            sides = (none, none, none, black)
        elif isinstance(border, dict):       # 변마다. 적지 않은 변은 검정 실선
            sides = []
            for name in BORDER_SIDES:
                v = border.get(name, True)
                v = {} if v is True else v
                sides.append(none if v is False else (
                    v.get("type", "SOLID"), f'{v.get("mm", 0.12):g} mm', hex_color(v.get("color", "#000000"), "선 색")))
        elif border is not True:
            raise SystemExit('칸 border 는 true, false, "bottom" 가운데 하나입니다')
        elif t.get("lines", "black") == "form":
            gray, thick = ("SOLID", "0.12 mm", FORM_GRAY), ("SOLID", "0.4 mm", "#000000")
            sides = (none if ci == 0 else gray, none if ci + cs == ncol else gray,
                     thick if ri == 0 else gray, thick if ri + rs == nrow else gray)
        elif t.get("lines", "black") == "black":
            sides = (black,) * 4
        else:
            raise SystemExit('표 lines 는 "black" 또는 "form" 입니다')
        return self.border_fill(sides, fill)

    def para_pr(self, align, left, intent, prev, nxt, line=None, keep=False):
        key = (ALIGN.get(align, "JUSTIFY"), int(left), int(intent), int(prev), int(nxt),
               int(line or self.line), bool(keep))
        if key not in self.para_prs:
            self.para_prs.append(key)
        return self.para_prs.index(key)

    # ---------- 본문 ----------
    def runs_xml(self, text, size, bold, font, underline=False, color="#000000"):
        if isinstance(text, str):
            text = [{"text": text}]
        out = []
        for r in text:
            cid = self.char_pr(r.get("size", size), r.get("bold", bold), r.get("font", font),
                               r.get("underline", underline), r.get("color", color))
            out.append(f'<hp:run charPrIDRef="{cid}"><hp:t>{t_xml(r.get("text", ""))}</hp:t></hp:run>')
        return "".join(out)

    def para(self, b, first=False, in_cell=False, width=None):
        if isinstance(b, str):
            b = {"text": b}
        text = b.get("text", "")
        plain = text if isinstance(text, str) else "".join(r.get("text", "") for r in text)
        size = float(b.get("size", self.size))
        level = int(b.get("level", 0))
        unit = size * 100
        left = level * unit
        intent = 0
        mk = MARKER_RE.match(plain) if b.get("hang", True) and not starts_with_date(plain) else None
        if mk:
            mw = sum(char_width(c) for c in mk.group(0)) * unit
            intent = -mw    # 한글: 첫 줄은 left, 다음 줄부터 left+|intent|
        hang = b.get("hang")
        if isinstance(hang, (int, float)) and not isinstance(hang, bool):   # 내어쓰기 글자 수를 직접
            left, intent = level * unit, -hang * unit    # 한글: 첫 줄은 left, 다음 줄부터 left+hang
        if "indent" in b:  # 첫 줄 들여쓰기(글자 수)
            intent = float(b["indent"]) * unit
        runs = [{"text": text}] if isinstance(text, str) else text
        all_bold = bool(plain.strip()) and all(r.get("bold", b.get("bold", False)) for r in runs
                                               if r.get("text", "").strip())
        # 제목·소제목(본문보다 큰 글자, 짧은 굵은 줄)은 다음 문단과 같은 쪽에 둔다(쪽 끝에 홀로 남지 않게)
        heading_like = not in_cell and (size > self.size * 1.15 or (all_bold and len(plain.strip()) <= 40))
        keep = b.get("keep_with_next", heading_like)
        pid = self.para_pr(b.get("align", "justify"), left, intent,
                           float(b.get("space_before", 0)) * 100,
                           float(b.get("space_after", 0)) * 100, b.get("line_spacing"), keep)
        pb = ' pageBreak="1"' if b.get("page_break_before") else ' pageBreak="0"'
        body = self.runs_xml(text, size, b.get("bold", False), b.get("font", 0),
                             b.get("underline", False), b.get("color", "#000000"))
        if first:
            # 구역 정보 run 은 첫 글 run 과 같은 글자 모양을 쓴다. 다르면 rhwp 가
            # 첫 줄 앞부분을 구역 run 의 모양(본문 크기)으로 그린다.
            m = re.match(r'<hp:run charPrIDRef="(\d+)"', body)
            body = self.sec_pr_run(m.group(1) if m else "0") + body
        if not in_cell:
            self.preview.append(plain)
        return (f'<hp:p id="0" paraPrIDRef="{pid}" styleIDRef="0"{pb} columnBreak="0" merged="0">'
                f'{body}</hp:p>')

    def table(self, t):
        rows = t["rows"]
        size = float(t.get("size", self.size))
        aligns = t.get("align", [])
        # 열 수 계산
        ncol = 0
        for r in rows[:1]:
            for c in r:
                ncol += int(c.get("colspan", 1)) if isinstance(c, dict) else 1
        if not rows or ncol == 0:
            raise SystemExit("표 rows 가 비었습니다(첫 행에 칸이 하나 이상 있어야 합니다)")
        widths = t.get("widths") or [1] * ncol
        if len(widths) != ncol:
            raise SystemExit(f"표 widths 개수({len(widths)})가 열 수({ncol})와 다릅니다")
        total = sum(widths)
        tbl_w = self.body_w
        if t.get("width_mm"):
            tbl_w = min(self.body_w, int(float(t["width_mm"]) * MM))
        colw = [int(tbl_w * w / total) for w in widths]
        colw[-1] += tbl_w - sum(colw)
        row_h = int(size * 100 * 1.6 + 282)
        heights = t.get("heights_mm") or []
        if heights and len(heights) != len(rows):
            raise SystemExit(f"표 heights_mm 개수({len(heights)})가 행 수({len(rows)})와 다릅니다")
        row_hs = [max(row_h, int(float(h) * MM)) if h else row_h for h in heights] or [row_h] * len(rows)
        horz = {"left": "LEFT", "center": "CENTER", "right": "RIGHT"}.get(t.get("position", "left"))
        if horz is None:
            raise SystemExit("표 position은 left, center, right 가운데 하나입니다")
        occupied = set()
        trs = []
        for ri, r in enumerate(rows):
            ci = 0
            tcs = []
            for c in r:
                while (ri, ci) in occupied:
                    ci += 1
                if not isinstance(c, dict):
                    c = {"text": "" if c is None else str(c)}
                cs, rs = int(c.get("colspan", 1)), int(c.get("rowspan", 1))
                for dr in range(rs):
                    for dc in range(cs):
                        occupied.add((ri + dr, ci + dc))
                is_head = t.get("header_row") and ri == 0
                fill = c.get("fill", is_head)
                fill = HEAD_FILL if fill is True else (hex_color(fill, "칸 바탕색") if fill else None)
                bold = c.get("bold", bool(is_head))
                valign = VALIGN.get(c.get("valign", "center"))
                if valign is None:
                    raise SystemExit("칸 valign 은 top, center, bottom 가운데 하나입니다")
                align = c.get("align") or ("center" if is_head else
                                           (aligns[ci] if ci < len(aligns) else "left"))
                w = sum(colw[ci:ci + cs])
                lines = cell_lines(c.get("text", ""))
                ps = "".join(self.para({"text": ln, "align": align, "bold": bold,
                                        "size": float(c.get("size", size)), "font": c.get("font", 0),
                                        "color": c.get("color", "#000000"),
                                        "underline": c.get("underline", False),
                                        "hang": c.get("hang", False),
                                        "line_spacing": c.get("line_spacing", 130)}, in_cell=True)
                             for ln in lines)
                bf = self.cell_border(c, t, ri, ci, rs, cs, len(rows), ncol, fill)
                tcs.append(
                    f'<hp:tc name="" header="{1 if is_head else 0}" hasMargin="0" protect="0" '
                    f'editable="0" dirty="0" borderFillIDRef="{bf}">'
                    f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="{valign}" '
                    f'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" '
                    f'hasTextRef="0" hasNumRef="0">{ps}</hp:subList>'
                    f'<hp:cellAddr colAddr="{ci}" rowAddr="{ri}"/>'
                    f'<hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/>'
                    f'<hp:cellSz width="{w}" height="{sum(row_hs[ri:ri + rs])}"/>'
                    f'<hp:cellMargin left="510" right="510" top="141" bottom="141"/></hp:tc>')
                ci += cs
            trs.append("<hp:tr>" + "".join(tcs) + "</hp:tr>")
            self.preview.append("\t".join(
                plain_text(c.get("text", "")) if isinstance(c, dict) else str(c or "") for c in r))
        self.tbl_id += 1
        nrow = len(rows)
        tbl = (f'<hp:tbl id="{self.tbl_id}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" '
               f'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" '
               f'rowCnt="{nrow}" colCnt="{ncol}" cellSpacing="0" '
               f'borderFillIDRef="{1 if t.get("lines") == "form" else 3}" noAdjust="0">'
               f'<hp:sz width="{tbl_w}" widthRelTo="ABSOLUTE" height="{sum(row_hs)}" '
               f'heightRelTo="ABSOLUTE" protect="0"/>'
               # 글자처럼 취급하지 않는 흐름 표라야 쪽 경계에서 칸 단위로 나뉘고 머리 행이
               # 되풀이된다(한컴이 쪽을 넘는 표를 저장하는 꼴). 글자처럼 취급 표는 나뉘지 않는다.
               f'<hp:pos treatAsChar="0" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
               f'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" '
               f'horzAlign="{horz}" vertOffset="0" horzOffset="0"/>'
               # 흐름 표는 앞뒤 글과 붙지 않게 위아래 바깥 여백(1mm)을 둔다. 표 앞뒤 간격은 문단의
               # 위 간격이 아니라 이 바깥 여백으로 준다(아래 section 의 RD13 참고)
               f'<hp:outMargin left="0" right="0" top="{283 + round(float(t.get("space_before", 0)) * 100)}" '
               f'bottom="{283 + round(float(t.get("space_after", 0)) * 100)}"/>'
               f'<hp:inMargin left="510" right="510" top="141" bottom="141"/>'
               + "".join(trs) + "</hp:tbl>")
        pid = self.para_pr("left", 0, 0, 0, 0)
        return (f'<hp:p id="0" paraPrIDRef="{pid}" styleIDRef="0" pageBreak="0" columnBreak="0" '
                f'merged="0"><hp:run charPrIDRef="0">{tbl}<hp:t/></hp:run></hp:p>')

    # ---------- 구역(용지 방향·여백·머리말·꼬리말·쪽 번호) ----------
    def set_section(self, over=None, first=True):
        """문서 설정에 section 블록의 설정(over)을 덮어 이번 구역 값을 정한다."""
        over, spec = over or {}, self.spec
        m = {"top": 20, "bottom": 15, "left": 20, "right": 20, "header": 10, "footer": 10}
        m.update(spec.get("margins_mm") or {})
        m.update(over.get("margins_mm") or {})
        self.m = {k: int(round(float(v) * MM)) for k, v in m.items()}
        self.landscape = bool(over.get("landscape", spec.get("landscape", False)))
        self.header_spec = over.get("header", spec.get("header"))
        self.footer_spec = over.get("footer", spec.get("footer"))
        self.page_number = over.get("page_number", spec.get("page_number"))
        self.start_page = over.get("start_page")
        self.page_number_style = over.get("page_number_style", spec.get("page_number_style", "plain"))
        # 문서 맨 위 hide_first 는 첫 구역(표지)에만. 뒤 구역은 그 section 블록에 적은 것만 따른다
        hide = over.get("hide_first", spec.get("hide_first", False) if first else False)
        self.hide_first = set(HIDE_FIRST) if hide is True else set(hide or ())
        cols = over.get("columns", spec.get("columns", 1))
        cols = cols if isinstance(cols, dict) else {"count": cols}
        self.col_count = int(cols.get("count", 1) or 1)
        self.col_gap = int(round(float(cols.get("gap_mm", 8)) * MM)) if self.col_count > 1 else 0
        self.col_line = bool(cols.get("line")) and self.col_count > 1
        paper_w = self.page_h if self.landscape else self.page_w
        self.text_w = paper_w - self.m["left"] - self.m["right"]          # 머리말·꼬리말 폭
        # 표·그림이 쓰는 폭: 다단이면 한 단의 폭
        self.body_w = (self.text_w - self.col_gap * (self.col_count - 1)) // self.col_count
        if self.body_w <= 0:
            raise SystemExit("좌우 여백(margins_mm left·right)이나 단 간격이 용지 너비보다 큽니다")

    def header_footer_ctrl(self):
        """머리말·꼬리말 조판 부호(모든 쪽)."""
        out = ""
        # 꼬리말 기본 자리: 쪽 번호가 아래 가운데면 겹치지 않게 왼쪽, 아니면 가운데
        foot = "left" if self.page_number in (True, "bottom_center") else "center"
        for kind, value, valign, align in (("header", self.header_spec, "TOP", "right"),
                                           ("footer", self.footer_spec, "BOTTOM", foot)):
            if not value:
                if kind not in self.shown:
                    continue
                value = {"text": ""}      # 앞 구역의 것이 이어지지 않게 빈 머리말·꼬리말로 덮는다
            self.shown.add(kind)
            b = {"text": value} if isinstance(value, str) else dict(value)
            b.setdefault("size", max(self.size - 3, 8))
            b.setdefault("align", align)
            b["hang"] = False
            p = self.para(b, in_cell=True)
            self.hf_id += 1
            out += (f'<hp:ctrl><hp:{kind} id="{self.hf_id}" applyPageType="BOTH">'
                    f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="{valign}" '
                    f'linkListIDRef="0" linkListNextIDRef="0" textWidth="{self.text_w}" '
                    f'textHeight="{max(self.m[kind], 1)}" hasTextRef="0" hasNumRef="0">{p}</hp:subList>'
                    f'</hp:{kind}></hp:ctrl>')
        return out

    # ---------- 그림 ----------
    def image(self, img):
        """그림 한 문단(글자처럼 취급, 문단 정렬로 자리)과 캡션 문단."""
        from hwpx_edit import image_kind
        path = img["path"]
        full = path if os.path.isabs(path) else os.path.join(self.base_dir, path)
        try:
            with open(full, "rb") as f:
                data = f.read()
        except OSError as e:
            raise SystemExit(f"그림 파일을 열 수 없습니다: {path} ({e.strerror})") from e
        ext, mime, px = image_kind(data)
        if ext is None:
            raise SystemExit(f"그림 형식을 알 수 없습니다(PNG·JPG·GIF·BMP만): {path}")
        ratio = (px[1] / px[0]) if px and px[0] else 0.75
        w_mm, h_mm = img.get("width_mm"), img.get("height_mm")
        if w_mm is None and h_mm is None:            # 96dpi 원래 크기, 본문 폭을 넘지 않게
            w_mm = (px[0] * 25.4 / 96) if px else 80
        if w_mm is None:
            w_mm = float(h_mm) / ratio
        if h_mm is None:
            h_mm = float(w_mm) * ratio
        w, h = int(float(w_mm) * MM), int(float(h_mm) * MM)
        if w > self.body_w:                          # 본문 폭에 맞춰 줄인다(비율 유지)
            h, w = int(h * self.body_w / w), self.body_w
        item = f"image{len(self.images) + 1}"
        self.images.append((f"BinData/{item}.{ext}", item, mime, data))
        self.tbl_id += 2
        pic_id, inst = self.tbl_id - 1, self.tbl_id
        alt = esc(img.get("alt") or img.get("caption") or "")
        pic = (f'<hp:pic id="{pic_id}" zOrder="0" numberingType="PICTURE" textWrap="TOP_AND_BOTTOM" '
               f'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" href="" groupLevel="0" instid="{inst}" '
               f'reverse="0"><hp:offset x="0" y="0"/><hp:orgSz width="{w}" height="{h}"/>'
               f'<hp:curSz width="{w}" height="{h}"/><hp:flip horizontal="0" vertical="0"/>'
               f'<hp:rotationInfo angle="0" centerX="{w // 2}" centerY="{h // 2}" rotateimage="1"/>'
               '<hp:renderingInfo><hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
               '<hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
               '<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
               f'<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{w}" y="0"/><hc:pt2 x="{w}" y="{h}"/>'
               f'<hc:pt3 x="0" y="{h}"/></hp:imgRect><hp:imgClip left="0" right="{w}" top="0" bottom="{h}"/>'
               '<hp:inMargin left="0" right="0" top="0" bottom="0"/>'
               f'<hp:imgDim dimwidth="{w}" dimheight="{h}"/>'
               f'<hc:img binaryItemIDRef="{item}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/>'
               '<hp:effects/>'
               f'<hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" heightRelTo="ABSOLUTE" protect="0"/>'
               '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
               'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" '
               'vertOffset="0" horzOffset="0"/><hp:outMargin left="0" right="0" top="0" bottom="0"/>'
               f'<hp:shapeComment>{alt}</hp:shapeComment></hp:pic>')
        align = img.get("align", "center")
        caption = img.get("caption")
        pid = self.para_pr(align, 0, 0, float(img.get("space_before", 0)) * 100,
                           float(img.get("space_after", 2 if caption else 6)) * 100, 100, bool(caption))
        cid = self.char_pr(self.size, False, 0)
        out = [f'<hp:p id="0" paraPrIDRef="{pid}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
               f'<hp:run charPrIDRef="{cid}">{pic}<hp:t/></hp:run></hp:p>']
        if caption:
            out.append(self.para({"text": caption, "align": align, "size": max(self.size - 1, 8),
                                  "space_after": 6, "hang": False, "keep_with_next": False}))
        return out

    # ---------- 흐름도·어골도(mermaid) ----------
    def mermaid(self, m):
        """Mermaid 원문을 고칠 수 있는 한글 도형 묶음 한 문단(과 캡션)으로. 그리기는 mermaid_hwpx.py."""
        import mermaid_hwpx
        book = _ShapeBook(self)
        n = len(self.mermaid_notes) + 1
        try:
            info = mermaid_hwpx.render(book, m)
        except mermaid_hwpx.MermaidError as e:
            raise SystemExit(f"mermaid {n}번째: {e}") from None
        self.mermaid_notes.append(info)
        out = book.out
        caption = m.get("caption")
        if caption:
            out.append(self.para({"text": caption, "align": "center", "size": max(self.size - 1, 8),
                                  "space_after": 6, "hang": False, "keep_with_next": False}))
        return out

    def sec_pr_run(self, char_pr="0"):
        m = self.m

        def hide(kind):
            return "1" if kind in self.hide_first else "0"
        note = ('<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>'
                '<hp:noteLine length="-1" type="SOLID" width="0.12 mm" color="#000000"/>'
                '<hp:noteSpacing betweenNotes="283" belowLine="567" aboveLine="850"/>'
                '<hp:numbering type="CONTINUOUS" newNum="1"/>')
        pbf = "".join(
            f'<hp:pageBorderFill type="{t}" borderFillIDRef="1" textBorder="PAPER" headerInside="0" '
            f'footerInside="0" fillArea="PAPER"><hp:offset left="1417" right="1417" top="1417" '
            f'bottom="1417"/></hp:pageBorderFill>' for t in ("BOTH", "EVEN", "ODD"))
        return (f'<hp:run charPrIDRef="{char_pr}">'
                '<hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" '
                'tabStopVal="4000" tabStopUnit="HWPUNIT" outlineShapeIDRef="1" memoShapeIDRef="0" '
                'textVerticalWidthHead="0" masterPageCnt="0">'
                '<hp:grid lineGrid="0" charGrid="0" wonggojiFormat="0"/>'
                '<hp:startNum pageStartsOn="BOTH" page="0" pic="0" tbl="0" equation="0"/>'
                f'<hp:visibility hideFirstHeader="{hide("header")}" hideFirstFooter="{hide("footer")}" '
                'hideFirstMasterPage="0" border="SHOW_ALL" fill="SHOW_ALL" '
                f'hideFirstPageNum="{hide("page_number")}" hideFirstEmptyLine="0" showLineNumber="0"/>'
                '<hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/>'
                f'<hp:pagePr landscape="{"NARROWLY" if self.landscape else "WIDELY"}" '
                f'width="{self.page_w}" height="{self.page_h}" '
                f'gutterType="LEFT_ONLY"><hp:margin header="{m["header"]}" footer="{m["footer"]}" '
                f'gutter="0" left="{m["left"]}" right="{m["right"]}" top="{m["top"]}" '
                f'bottom="{m["bottom"]}"/></hp:pagePr>'
                f'<hp:footNotePr>{note}<hp:placement place="EACH_COLUMN" beneathText="0"/></hp:footNotePr>'
                f'<hp:endNotePr>{note}<hp:placement place="END_OF_DOCUMENT" beneathText="0"/></hp:endNotePr>'
                f'{pbf}</hp:secPr>'
                f'<hp:ctrl>{self.col_pr()}</hp:ctrl>{self.header_footer_ctrl()}{self.page_num_ctrl()}'
                + (f'<hp:ctrl><hp:newNum num="{self.start_page}" numType="PAGE"/></hp:ctrl>' if self.start_page else "")
                + '</hp:run>')

    def col_pr(self):
        """명세 "columns": 단 수(같은 너비), gap_mm(단 간격, 기본 8), line(단 사이 구분선)."""
        head = (f'<hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="{self.col_count}" sameSz="1" '
                f'sameGap="{self.col_gap}"')
        if not self.col_line:
            return head + "/>"
        return head + '><hp:colLine type="SOLID" width="0.12 mm" color="#000000"/></hp:colPr>'

    def page_num_ctrl(self):
        """명세 "page_number": 쪽 번호 자리(true 는 아래 가운데). "page_number_style": "plain"(1, 기안문 관행) | "dash"(- 1 -, 보고서)."""
        pos = self.page_number
        if not pos:
            # 앞 구역에서 켠 쪽 번호는 이어지므로, 끄려면 자리 없음으로 덮는다
            return '<hp:ctrl><hp:pageNum pos="NONE" formatType="DIGIT" sideChar=""/></hp:ctrl>' \
                if "page_number" in self.shown else ""
        self.shown.add("page_number")
        pos = "bottom_center" if pos is True else str(pos)
        if pos not in PAGE_NUM_POS:
            raise SystemExit(f"page_number 는 true 또는 {', '.join(PAGE_NUM_POS)} 가운데 하나입니다")
        side = "-" if self.page_number_style == "dash" else ""
        return (f'<hp:ctrl><hp:pageNum pos="{PAGE_NUM_POS[pos]}" formatType="DIGIT" '
                f'sideChar="{side}"/></hp:ctrl>')

    def sections(self):
        """section 블록마다 구역을 나눠 구역 XML 목록을 만든다(구역 하나가 sectionN.xml 하나)."""
        groups = [(None, [])]
        for b in self.spec["blocks"]:
            if isinstance(b, dict) and "section" in b:
                groups.append((b["section"] or {}, []))
            else:
                groups[-1][1].append(b)
        if len(groups) > 1 and not groups[0][1]:     # 맨 앞 section 블록은 첫 구역의 설정
            groups = groups[1:]
        out = []
        for i, (over, blocks) in enumerate(groups):
            self.set_section(over, first=i == 0)
            out.append(self.section(blocks))
        return out

    def section(self, blocks):
        blocks = keep_table_intro(blocks)
        out, first, pending_break, after_table = [], True, False, False
        for b in blocks:
            if isinstance(b, dict) and b.get("page_break"):
                pending_break = True
                continue
            if isinstance(b, dict) and "blank" in b:
                items = [{"text": ""}] * int(b["blank"])
            elif isinstance(b, dict) and "table" in b:
                if first:  # 표로 시작하면 구역 정보를 담을 빈 문단을 앞에 둔다
                    out.append(self.para({"text": ""}, first=True))
                    first = False
                x = self.table(b["table"])
                if pending_break:
                    x = x.replace('pageBreak="0"', 'pageBreak="1"', 1)
                    pending_break = False
                out.append(x)
                after_table = True
                continue
            elif isinstance(b, dict) and "mermaid" in b:
                if first:
                    out.append(self.para({"text": ""}, first=True))
                    first = False
                x = self.mermaid(b["mermaid"])
                if pending_break:
                    x[0] = x[0].replace('pageBreak="0"', 'pageBreak="1"', 1)
                    pending_break = False
                out.extend(x)
                after_table = False
                continue
            elif isinstance(b, dict) and "image" in b:
                if first:
                    out.append(self.para({"text": ""}, first=True))
                    first = False
                x = self.image(b["image"])
                if pending_break:
                    x[0] = x[0].replace('pageBreak="0"', 'pageBreak="1"', 1)
                    pending_break = False
                out.extend(x)
                after_table = False
                continue
            else:
                items = [b]
            for it in items:
                it = {"text": it} if isinstance(it, str) else dict(it)
                if after_table and float(it.get("space_before") or 0) > 0 and not pending_break:
                    # RD13: 한글은 흐름 표 바로 뒤 문단의 위 간격을 버린다(BlackBuddle/hwpx-docs 규칙
                    # W05의 실측, 이 저장소에서 한컴으로 확인하지는 않음). 그 간격을 표의 아래 바깥
                    # 여백으로 옮겨 어느 프로그램에서나 같은 간격이 되게 한다.
                    out[-1] = _grow_out_margin(out[-1], round(float(it.pop("space_before")) * 100))
                after_table = False
                if pending_break:
                    it["page_break_before"] = True
                    pending_break = False
                out.append(self.para(it, first=first))
                first = False
        if first:
            out.append(self.para({"text": ""}, first=True))
        return f'{XML_DECL}<hs:sec {NS_DECL}>' + "".join(out) + "</hs:sec>"

    # ---------- 머리(header.xml) ----------
    def header(self):
        fonts = "".join(
            f'<hh:fontface lang="{lang}" fontCnt="{len(self.fonts)}">' + "".join(
                f'<hh:font id="{i}" face="{esc(f)}" type="TTF" isEmbedded="0">'
                f'<hh:typeInfo familyType="FCAT_GOTHIC" weight="6" proportion="4" contrast="0" '
                f'strokeVariation="1" armStyle="1" letterform="1" midline="1" xHeight="1"/></hh:font>'
                for i, f in enumerate(self.fonts)) + "</hh:fontface>" for lang in LANGS)

        def border(i, sides, fill):
            sides = "".join(f'<hh:{s} type="{kind}" width="{width}" color="{color}"/>'
                            for s, (kind, width, color) in
                            zip(("leftBorder", "rightBorder", "topBorder", "bottomBorder"), sides))
            fb = (f'<hc:fillBrush><hc:winBrush faceColor="{fill}" hatchColor="#999999" alpha="0"/>'
                  f'</hc:fillBrush>') if fill else ""
            return (f'<hh:borderFill id="{i}" threeD="0" shadow="0" centerLine="NONE" '
                    f'breakCellSeparateLine="0"><hh:slash type="NONE" Crooked="0" isCounter="0"/>'
                    f'<hh:backSlash type="NONE" Crooked="0" isCounter="0"/>{sides}'
                    f'<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>{fb}</hh:borderFill>')
        borders = "".join(border(i + 1, sides, fill) for i, (sides, fill) in enumerate(self.border_fills))

        cps = []
        for i, (size, bold, font, ul, color) in enumerate(self.char_prs):
            cps.append(
                f'<hh:charPr id="{i}" height="{int(size * 100)}" textColor="{color}" shadeColor="none" '
                f'useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="2">'
                f'<hh:fontRef {mk_lang_attrs(font)}/><hh:ratio {mk_lang_attrs(100)}/>'
                f'<hh:spacing {mk_lang_attrs(0)}/><hh:relSz {mk_lang_attrs(100)}/>'
                f'<hh:offset {mk_lang_attrs(0)}/>' + ("<hh:bold/>" if bold else "") +
                f'<hh:underline type="{"BOTTOM" if ul else "NONE"}" shape="SOLID" color="#000000"/>'
                f'<hh:strikeout shape="NONE" color="#000000"/><hh:outline type="NONE"/>'
                f'<hh:shadow type="NONE" color="#B2B2B2" offsetX="10" offsetY="10"/></hh:charPr>')

        pps = []
        for i, (align, left, intent, prev, nxt, line, keep) in enumerate(self.para_prs):
            pps.append(
                f'<hh:paraPr id="{i}" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="1" '
                f'suppressLineNumbers="0" checked="0"><hh:align horizontal="{align}" vertical="BASELINE"/>'
                f'<hh:heading type="NONE" idRef="0" level="0"/>'
                f'<hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="KEEP_WORD" '
                f'widowOrphan="0" keepWithNext="{int(keep)}" keepLines="0" pageBreakBefore="0" lineWrap="BREAK"/>'
                f'<hh:autoSpacing eAsianEng="0" eAsianNum="0"/>'
                f'<hh:margin><hc:intent value="{intent}" unit="HWPUNIT"/>'
                f'<hc:left value="{left}" unit="HWPUNIT"/><hc:right value="0" unit="HWPUNIT"/>'
                f'<hc:prev value="{prev}" unit="HWPUNIT"/><hc:next value="{nxt}" unit="HWPUNIT"/></hh:margin>'
                f'<hh:lineSpacing type="PERCENT" value="{line}" unit="HWPUNIT"/>'
                f'<hh:border borderFillIDRef="2" offsetLeft="0" offsetRight="0" offsetTop="0" '
                f'offsetBottom="0" connect="0" ignoreMargin="0"/></hh:paraPr>')

        fmts = ["DIGIT", "HANGUL_SYLLABLE", "DIGIT", "HANGUL_SYLLABLE", "DIGIT", "HANGUL_SYLLABLE", "CIRCLED_DIGIT"]
        texts = ["^1.", "^2.", "^3)", "^4)", "(^5)", "(^6)", "^7"]
        heads = "".join(
            f'<hh:paraHead start="1" level="{i + 1}" align="LEFT" useInstWidth="1" autoIndent="1" '
            f'widthAdjust="0" textOffsetType="PERCENT" textOffset="50" numFormat="{fmts[i]}" '
            f'charPrIDRef="4294967295" checkable="0">{esc(texts[i])}</hh:paraHead>' for i in range(7))

        return (f'{XML_DECL}<hh:head {NS_DECL} version="1.4" secCnt="{self.sec_count}">'
                '<hh:beginNum page="1" footnote="1" endnote="1" pic="1" tbl="1" equation="1"/>'
                '<hh:refList>'
                f'<hh:fontfaces itemCnt="7">{fonts}</hh:fontfaces>'
                f'<hh:borderFills itemCnt="{len(self.border_fills)}">{borders}</hh:borderFills>'
                f'<hh:charProperties itemCnt="{len(cps)}">{"".join(cps)}</hh:charProperties>'
                '<hh:tabProperties itemCnt="1"><hh:tabPr id="0" autoTabLeft="0" autoTabRight="0"/>'
                '</hh:tabProperties>'
                f'<hh:numberings itemCnt="1"><hh:numbering id="1" start="0">{heads}</hh:numbering>'
                '</hh:numberings>'
                f'<hh:paraProperties itemCnt="{len(pps)}">{"".join(pps)}</hh:paraProperties>'
                '<hh:styles itemCnt="1"><hh:style id="0" type="PARA" name="바탕글" engName="Normal" '
                'paraPrIDRef="0" charPrIDRef="0" nextStyleIDRef="0" langID="1042" lockForm="0"/>'
                '</hh:styles></hh:refList>'
                '<hh:compatibleDocument targetProgram="HWP201X"><hh:layoutCompatibility/>'
                '</hh:compatibleDocument>'
                '<hh:docOption><hh:linkinfo path="" pageInherit="0" footnoteInherit="0"/></hh:docOption>'
                '<hh:trackchageConfig flags="56"/></hh:head>')

    def build(self, out):
        sections = self.sections()        # 먼저 만들어야 스타일 목록이 채워진다
        self.sec_count = len(sections)
        header = self.header()
        title = esc(self.spec.get("title", ""))
        summary, keywords = doc_info_from(self.spec)      # 한글 키(요지·키워드)도 받는다
        summary, keywords = summary or "", keywords or ""
        if isinstance(keywords, (list, tuple)):
            keywords = ", ".join(str(k).strip() for k in keywords if str(k).strip())
        files = [
            ("version.xml", PACKAGE_STUBS["version.xml"]),
            ("Contents/header.xml", header),
            *((f"Contents/section{i}.xml", x) for i, x in enumerate(sections)),
            *((name, data) for name, _, _, data in self.images),
            ("Preview/PrvText.txt", "\r\n".join(self.preview)[:1024]),
            ("settings.xml", PACKAGE_STUBS["settings.xml"]),
            ("META-INF/container.xml", PACKAGE_STUBS["META-INF/container.xml"]),
            ("META-INF/manifest.xml", PACKAGE_STUBS["META-INF/manifest.xml"]),
            ("Contents/content.hpf",
             f'{XML_DECL}<opf:package {NS_DECL} version="" unique-identifier="" id="">'
             f'<opf:metadata><opf:title>{title}</opf:title><opf:language>ko</opf:language>'
             '<opf:meta name="creator" content="text"></opf:meta>'
             f'<opf:meta name="description" content="text">{esc(summary)}</opf:meta>'
             f'<opf:meta name="keyword" content="text">{esc(keywords)}</opf:meta></opf:metadata>'
             '<opf:manifest>'
             '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
             '' +
             "".join(f'<opf:item id="section{i}" href="Contents/section{i}.xml" media-type="application/xml"/>'
                     for i in range(len(sections))) +
             "".join(f'<opf:item id="{item}" href="{name}" media-type="{mime}" isEmbeded="1"/>'
                     for name, item, mime, _ in self.images) +
             '<opf:item id="settings" href="settings.xml" media-type="application/xml"/>'
             '</opf:manifest><opf:spine><opf:itemref idref="header" linear="yes"/>' +
             "".join(f'<opf:itemref idref="section{i}" linear="yes"/>' for i in range(len(sections))) +
             '</opf:spine></opf:package>'),
        ]
        write_package(out, files)


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    args = sys.argv[1:]
    print_spec = "--print-spec" in args
    args = [a for a in args if a != "--print-spec"]
    def option(name):
        if name not in args:
            return None
        k = args.index(name)
        if k + 1 >= len(args):
            sys.exit(f"{name} 뒤에 값이 필요합니다.")
        value = args[k + 1]
        del args[k:k + 2]
        return value
    title = option("--title")
    summary, keywords = option("--summary"), option("--keywords")
    is_md = bool(args) and args[0].lower().endswith((".md", ".markdown"))
    if len(args) != (1 if print_spec else 2) or (title and not is_md):
        sys.exit(__doc__)
    with open(args[0], encoding="utf-8-sig") as f:
        raw = f.read() if is_md else None
        spec = markdown_to_spec(raw, title) if is_md else json.load(f)
    if is_md:
        removed = clean_pasted(raw)[1]
        if removed:
            print(f"붙여 넣은 흔적·내부 식별자 {removed}곳을 지웠습니다(--print-spec 으로 결과 확인).", file=sys.stderr)
        links = md_prepare(clean_pasted(raw)[0].replace("\r\n", "\n").split("\n"))[1]
        if links:
            print(f"링크 {len(links)}곳은 글만 넣고 웹 주소를 뺐습니다: "
                  + ", ".join(f"{t} <{u}>" for t, u in links[:10]) + (" …" if len(links) > 10 else ""), file=sys.stderr)
    if summary is not None:
        spec["summary"] = summary
    if keywords is not None:
        spec["keywords"] = [k.strip() for k in keywords.split(",") if k.strip()]
    if print_spec:
        spec, problems = gov_parts.expand(spec)
        if problems:
            sys.exit("명세에 문제가 있습니다:\n  - " + "\n  - ".join(problems))
        print(json.dumps(spec, ensure_ascii=False, indent=2))
        return
    problems = validate_spec(spec)
    if problems:
        print("명세에 문제가 있어 만들지 않았습니다:", file=sys.stderr)
        for line in problems[:30]:
            print("  - " + line, file=sys.stderr)
        if len(problems) > 30:
            print(f"  … 외 {len(problems) - 30}건", file=sys.stderr)
        sys.exit(2)
    doc = Doc(spec, os.path.dirname(os.path.abspath(args[0])))
    doc.build(args[1])
    print(f"만들었습니다: {args[1]}")
    for k, info in enumerate(doc.mermaid_notes, 1):
        size = f"{info['width_mm']}×{info['height_mm']}mm, 글자 {info['font_pt']}pt"
        print(f"mermaid {k}번째({info.get('kind')}): {size}" + (f" - {info['warning']}" if info.get("warning") else ""),
              file=sys.stderr)


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    main()
