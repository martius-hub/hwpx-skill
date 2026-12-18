#!/usr/bin/env python3
"""예산 문서 검수: 본문·표에 적힌 산출근거 식과 표 합계를 다시 계산한다.

kordoc(MIT, chrisryugj/kordoc) src/hwpx/budget-lint.ts 를 옮겼다. budget_basis.py 가 JSON 으로
정리한 항목을 검산한다면, 이 도구는 완성 원고(.md/.txt)나 .hwpx 를 그대로 읽어 식을 찾는다.

    python3 scripts/budget_lint.py 원고.md|문서.hwpx [--json]
    .hwpx 면 지적마다 address(S0.P3 문단·S0.T1.R2.C1 표 칸)와 block(para·cell·row)을 싣는다
    (para_hwpx.py --list·fill_cells_hwpx.py inspect 와 같은 주소, 사람용 출력은 줄 끝 @주소).

규칙:
  BUDGET_CALC_MISMATCH   error    "21,400원 × 12명 × 3월 = 770,400원" 곱이 적은 금액과 다름
                                  (금액 인자가 하나도 없는 식은 단위를 몰라 판정하지 않음)
  BUDGET_TOTAL_MISMATCH  error    표의 합계 행이 항목(또는 소계) 행의 합과 다름
                                  (비율·단가·평균 열과 글이 섞인 열은 더하지 않음)
  BUDGET_TOTAL_POSITION  info     합계 행이 머리행 바로 아래가 아님(공문 예산표 관행, 견적서는 아래가 보통)
  BUDGET_CURRENCY_SYMBOL warning  $·USD 표기: '달러'로 쓰고 원화를 먼저
  BUDGET_WON_FIRST       warning  외화 금액만 있고 원화가 앞에 없음
  BUDGET_RATE_MISSING    warning  달러 금액이 있는데 환율 기준이 없음
  BUDGET_BASIS_UNCLEAR   warning  "전년 대비 증"의 기준(본예산·최종예산)이 없음
종료 코드: error 가 있으면 1, 없으면 0.
"""
import argparse
from decimal import Decimal, InvalidOperation
import re
import sys

import doc_lines

MONEY_UNIT = {"원": Decimal(1), "천원": Decimal(10) ** 3, "만원": Decimal(10) ** 4,
              "백만원": Decimal(10) ** 6, "억원": Decimal(10) ** 8}
NUM = r"\d[\d,]*(?:\.\d+)?"
MUL = r"[×xX*✕]"
FACTOR = NUM + r"\s{0,2}(?:%|[가-힣]{1,3})?"
CALC_RE = re.compile(r"(?<![\d,.])(" + FACTOR + r"(?:\s{0,3}" + MUL + r"\s{0,3}" + FACTOR + r"){1,8})"
                     r"\s{0,3}=\s{0,3}(" + NUM + r")\s{0,2}(원|천원|만원|백만원|억원)")
FACTOR_RE = re.compile(r"(" + NUM + r")\s{0,2}(%|[가-힣]{1,3})?")
CALC_MAX_LINE = 2000
TABLE_MAX_ROWS, TABLE_MAX_COLS = 500, 64
MAX_FINDINGS = 1000

TOTAL_LABEL = re.compile(r"^(?:합\s*계|총\s*계|계|총\s*합\s*계)$")
SUBTOTAL = re.compile(r"^소\s*계\s*(?:\([^)]{1,10}\))?$")
NON_ADDITIVE_HEAD = re.compile(r"률|율|비율|%|단가|평균")
NON_ADDITIVE_ROW = re.compile(r"^(?:구성비|비중|평균|단가|환율|[가-힣]{0,4}(?:비율|증감률|증감율|집행률|집행율|달성률|달성율))"
                              r"(?:\(%\))?$")
SYMBOL_RE = re.compile(r"\$\s?\d|(?<![A-Za-z])USD(?![A-Za-z])")
DOLLAR_RE = re.compile(r"(?<![\d,.])(\d[\d,]*(?:\.\d+)?)\s*달러")
WON_RE = re.compile(r"(?<![\d,.])\d[\d,]*(?:\.\d+)?\s*(?:천\s*|만\s*|백만\s*|억\s*)?원")
BASIS_RE = re.compile(r"(?:대비|비해)[^\n]{0,40}?(?<![가-힣])(?:증|감|증가|감소)(?![가-힣])")
BASIS_NAMED = re.compile(r"본예산|최종\s*예산|추경|추가경정|당초\s*예산|결산")


def dec(s):
    return Decimal(s.replace(",", ""))


def fmt(n):
    r = n.quantize(Decimal("0.01"))
    if r == r.to_integral_value():
        return f"{int(r):,}"
    return f"{r:,.2f}".rstrip("0").rstrip(".")


def continues_expression(line, start):
    """앞이 연산자면 더 긴 식의 뒷부분이다. '-'·'*' 는 앞에 글자가 없으면 목록 부호다."""
    before = line[:start]
    if re.search(r"[+−×xX✕]\s{0,8}$", before):
        return True
    return bool(re.search(r"\S\s{0,8}[-*]\s{0,8}$", before))


def check_calc(line, no, out):
    if len(line) > CALC_MAX_LINE:
        return
    for m in CALC_RE.finditer(line):
        if continues_expression(line, m.start()):
            continue
        product, money = Decimal(1), False
        try:
            for f in FACTOR_RE.finditer(m.group(1)):
                unit, v = f.group(2) or "", dec(f.group(1))
                if unit == "%":
                    v /= 100
                elif unit in MONEY_UNIT:
                    v *= MONEY_UNIT[unit]
                    money = True
                product *= v
            got = dec(m.group(2))
        except InvalidOperation:
            continue
        if not money:
            continue
        expected = product / MONEY_UNIT[m.group(3)]
        frac = m.group(2).split(".")[1] if "." in m.group(2) else ""
        if abs(expected - got) < Decimal(10) ** -len(frac):
            continue
        out.append({"line": no, "match": m.group(0), "rule": "BUDGET_CALC_MISMATCH", "severity": "error",
                    "message": "산출근거 곱셈 결과가 적은 금액과 다름",
                    "suggest": f"{m.group(0)} → {m.group(1).strip()} = {fmt(expected)}{m.group(3)}"})


def plain(c):
    return re.sub(r"[*_`]", "", c or "").strip()


def cell_num(c):
    t = plain(c)
    if t in ("", "-", "–"):
        return Decimal(0)
    m = re.fullmatch(r"([△▲-])?\s*(\d[\d,]*(?:\.\d+)?)", t)
    if not m:
        return None
    v = dec(m.group(2))
    return -v if m.group(1) in ("△", "-") else v


def check_table(rows, out):
    """rows: [(줄 번호, 칸 목록)] — 첫 행은 머리행."""
    if len(rows) < 3 or len(rows) > TABLE_MAX_ROWS:
        return
    cols = max(len(c) for _, c in rows)
    if cols > TABLE_MAX_COLS:
        return
    body = rows[1:]

    def label(r):
        return next((plain(c) for c in r[1] if plain(c)), "")

    totals = [r for r in body if TOTAL_LABEL.match(label(r))]
    if len(totals) != 1:
        return
    total = totals[0]
    if rows.index(total) != 1:
        out.append({"line": total[0], "match": label(total), "rule": "BUDGET_TOTAL_POSITION", "severity": "info",
                    "message": "공문 예산표는 합계 행을 머리행 바로 아래에 두는 것이 관행(견적서·청구서는 아래가 보통)",
                    "suggest": "공문이면 합계 행을 머리행 다음 줄로"})
    subs = [r for r in body if SUBTOTAL.match(label(r))]
    parts = subs or [r for r in body if r is not total and not NON_ADDITIVE_ROW.match(re.sub(r"\s+", "", label(r)))]
    if not parts:
        return
    head = rows[0][1]
    for c in range(cols):
        cell = plain(total[1][c] if c < len(total[1]) else "")
        if cell in ("", "-", "–") or NON_ADDITIVE_HEAD.search(plain(head[c] if c < len(head) else "")):
            continue
        t = cell_num(cell)
        if t is None:
            continue
        vals = [cell_num(r[1][c] if c < len(r[1]) else "") for r in parts]
        if any(v is None for v in vals):
            continue
        s = sum(vals, Decimal(0))
        if abs(s - t) < Decimal("0.005"):
            continue
        out.append({"line": total[0], "match": cell, "rule": "BUDGET_TOTAL_MISMATCH", "severity": "error",
                    "message": f"합계가 {'소계' if subs else '항목'}의 합과 다름({c + 1}번째 열)",
                    "suggest": f"{cell} → {fmt(s)}"})


def lint(text_lines):
    out, table = [], []
    dollar_line, has_rate = 0, False

    def flush():
        if table:
            check_table(list(table), out)
            table.clear()

    for no, line, skip in doc_lines.fenced(text_lines):
        if len(out) >= MAX_FINDINGS:
            break
        if skip:
            continue
        if "환율" in line:
            has_rate = True
        if line.lstrip().startswith("|"):
            if not doc_lines.SEPARATOR.match(line):
                table.append((no, doc_lines.split_row(line)))
            check_calc(line, no, out)
            continue
        flush()
        check_calc(line, no, out)
        for m in SYMBOL_RE.finditer(line):
            out.append({"line": no, "match": m.group(0).strip(), "rule": "BUDGET_CURRENCY_SYMBOL",
                        "severity": "warning", "message": "공문서는 $·USD 대신 '달러'로 쓰고 원화를 먼저",
                        "suggest": "예) 약 4,200원(약 3.1달러)"})
        for m in DOLLAR_RE.finditer(line):
            dollar_line = dollar_line or no
            before = line[:m.start()]
            depth = max(0, before.count("(") + before.count("（") - before.count(")") - before.count("）"))
            if depth > 0 or WON_RE.search(line):
                continue
            out.append({"line": no, "match": m.group(0), "rule": "BUDGET_WON_FIRST", "severity": "warning",
                        "message": "외화 금액은 원화를 앞에 쓰고 외화는 괄호로", "suggest": f"약 ○○원({m.group(0)})"})
        b = BASIS_RE.search(line)
        if b and WON_RE.search(line) and not BASIS_NAMED.search(line):
            out.append({"line": no, "match": b.group(0), "rule": "BUDGET_BASIS_UNCLEAR", "severity": "warning",
                        "message": "증감 기준이 본예산인지 최종예산(추경 포함)인지 밝히기",
                        "suggest": "예) 2026년 본예산 대비 1,200천원 증"})
    flush()
    if dollar_line and not has_rate:
        out.append({"line": dollar_line, "match": "달러", "rule": "BUDGET_RATE_MISSING", "severity": "warning",
                    "message": "달러 금액이 있는데 원화 환산 환율 기준이 없음",
                    "suggest": "예) ※ 환율 1,330원/달러(2026. 10. 20. 기준)"})
    out = sorted(out, key=lambda f: f["line"])[:MAX_FINDINGS]
    return {"findings": out, "summary": doc_lines.summary(out)}


def main():
    ap = argparse.ArgumentParser(description="예산 문서 검수: 산출근거 식·표 합계 재계산(kordoc budget-lint 이식)")
    ap.add_argument("input", help=".md/.txt 원고 또는 .hwpx")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text_lines, addrs = doc_lines.lines_with_addresses(a.input)
    r = lint(text_lines)
    doc_lines.add_addresses(r["findings"], addrs)     # .hwpx: 문단·표 칸 주소(para_hwpx·fill_cells_hwpx 와 같은 꼴)
    doc_lines.print_report("예산 검수", r, a.json)
    return 0 if r["summary"]["ok"] else 1


if __name__ == "__main__":
    from hwpx_common import utf8_stdio
    utf8_stdio()
    sys.exit(main())
