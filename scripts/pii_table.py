"""가리기의 표 문맥과 문단·칸을 넘는 번호 찾기 (표준 라이브러리만 사용). redact_hwpx.py가 쓴다.

kordoc(MIT) src/redact-table.ts(headingTracker)와 src/redact-cells.ts(crossCellPii·brokenPii)를 옮겼다.
- heading_tracker: 칸마다 "그 열 위쪽의 머리 글"을 정한다. 표 첫 행만 머리로 보면 맨 위에 제목 행이 있거나
  머리가 두 줄이거나 부서 칸을 세로로 병합한 명단에서 열 머리로만 걸리는 값(붙여 쓴 주민등록번호·계좌·여권·
  이름)이 남았다. 병합을 센 실제 열 번호로 머리를 정하고, 이름·번호 열 아래의 자료 행은 머리 행으로 보지 않는다.
- cross_cell_hits: 표 한 행의 칸 글을 이어 칸을 넘는 번호("| 주민등록번호 | 900101 | 1234568 |",
  "주민등록번호(앞) | 주민등록번호(뒤)", 한 칸에 한 글자씩 적은 별지 서식)를 찾는다.
- broken_hits: 한 칸(또는 한 문단) 안에서 줄이 바뀐 번호("900101-⏎1234568", "010-23⏎45-6789",
  "gildong@⏎example.kr")를 찾는다.
찾은 것은 (규칙 id, 이름, [가릴 글자 자리]) 꼴이다. 자리는 넘겨준 글 기준이다.
"""
import re

import pii_rules
from pii_names import NAME_HEADER_RE

# 번호 종류 이름표. 칸을 넘는 번호를 받으려면 그 행이나 열 머리에 있어야 한다(이름·주소·전자우편은 칸을 잇지 않는다)
ROW_LABELS = {
    "rrn": re.compile(r"주민|외국인|등록\s*번호"),
    "phone": re.compile(r"전화|휴대\s*(?:폰|번호)|핸드폰|연락처|팩스|tel|phone|mobile|fax", re.I),
    "account": re.compile(r"계좌|은행|입금|account", re.I),
    "card": re.compile(r"카드|card", re.I),
    "brn": re.compile(r"사업자"),
    "crn": re.compile(r"법인"),
    "passport": re.compile(r"여권|passport", re.I),
    "driver": re.compile(r"면허|driver", re.I),
}
_ACCOUNT_STRICT = re.compile(r"계\s*좌|account", re.I)

# 번호 종류 이름으로 끝나는 짧은 글: 어느 행에 있든 그 열의 머리로 본다 ("주민등록번호(앞)", "환급계좌")
ID_NOUN_RE = re.compile(r"(?:주민(?:등록)?(?:번호)?|외국인(?:등록)?번호|거소신고번호|계좌(?:번호)?|여권(?:번호)?|면허(?:번호)?|"
                        r"카드(?:번호)?|전화(?:번호)?|연락처|휴대(?:전화|폰)(?:번호)?|핸드폰(?:번호)?|팩스(?:번호)?|"
                        r"사업자(?:등록)?번호|고유번호|법인(?:등록)?번호|fax|tel|phone|mobile|h\.?p|passport(?:no)?)\.?$", re.I)
# 번호가 아닌 열 머리에 흔한 꼬리. 이런 칸이 반을 넘는 행은 새 열 머리 행이다
HEAD_NOUN_RE = re.compile(r"(?:번호|코드|금액|액|수량|개수|건수|일자|일시|날짜|기간|시간|부서|소속|기관|직위|직급|직책|[성명]명|이름|"
                          r"성함|주소|소재지|비고|구분|분류|내용|항목|단위|합계|소계|계|연번|순번|순위|no\.?|여부|사유|목적|"
                          r"제목|은행|예금주|담당자|서명|나이|연령|성별|금리|비율|율|과목|전자우편|이메일|e-?mail)$", re.I)
HEAD_MAX = 30
LETTER_RE = re.compile(r"[A-Za-z가-힣]")
VALUE_RE = re.compile(r"\d[\d\-.\s]{3,}\d|@")
BOX_RUN = 5          # 한 글자 칸이 이만큼 이어지면 번호를 한 칸에 한 글자씩 적는 서식으로 본다
MAIL_JOINT_RE = re.compile(r"[._%+\-@]$")
MAIL_LABEL_RE = re.compile(r"(?:tel|fax|mail|mobile|hp)\.$", re.I)


def _head_parts(text):
    return [p for p in re.split(r"[()（）\[\]/·,ㆍ]+", re.sub(r"\s+", "", text)) if p]


def is_id_head(text):
    """번호 종류를 이름으로 가리키는 머리 칸인가."""
    return (len(text) <= HEAD_MAX and bool(LETTER_RE.search(text)) and not VALUE_RE.search(text)
            and any(ID_NOUN_RE.search(p) for p in _head_parts(text)))


def _is_plain_head(text):
    return (len(text) <= HEAD_MAX and bool(LETTER_RE.search(text)) and not VALUE_RE.search(text)
            and (bool(NAME_HEADER_RE.search(text)) or any(HEAD_NOUN_RE.search(p) for p in _head_parts(text))))


def _labels_in(text):
    return {r for r, rx in ROW_LABELS.items() if rx.search(text)}


def heading_tracker():
    """표를 위에서부터 한 행씩 넣으면 칸마다 머리 글(없으면 None)을 낸다. 행은 [(열, 열 수, 행 수, 글)].
    - 머리 행: 제목 행(글이 한 칸에만 있고 머리 낱말이 아님)을 건너뛴 첫 행, 그 아래에서는 칸의 반 넘게 머리 낱말인 행
    - 이름·번호 종류를 말하는 머리 아래에 머리 낱말이 아닌 글이 있으면 자료 행이다
    - 번호 종류 이름만 적힌 칸은 머리 행이 아니어도 그 열의 머리가 된다
    - 두 줄 머리에서 아래 줄이 종류를 말하지 않으면("계좌" 아래 "번호") 윗줄 글과 잇는다
    - 열 머리가 종류를 말하지 않으면 같은 행 왼쪽에서 가장 가까운 머리 칸(세로 병합으로 내려온 칸 포함)을 쓴다"""
    heads, known, named = {}, {}, {}
    state = {"started": False, "prev_head": False, "carried": []}

    def track(row):
        texts = [re.sub(r"\s+", " ", t).strip() if LETTER_RE.search(t) else t for _c, _s, _d, t in row]
        filled = [t for t in texts if t.strip()]
        ids = [is_id_head(t) for t in texts]
        plain = [ids[i] or _is_plain_head(t) for i, t in enumerate(texts)]
        started = state["started"]
        out, last = [], -1
        for i, (col, _span, _down, _t) in enumerate(row):
            near = last
            if plain[i]:
                last = i
            if not started:
                out.append(None)
                continue
            if known.get(col):
                out.append(heads.get(col))
                continue
            label = (row[near][0], texts[near]) if near >= 0 else None
            for hcol, _left, htext in state["carried"]:
                if hcol < col and (label is None or hcol > label[0]):
                    label = (hcol, htext)
            out.append(label[1] if label and is_id_head(label[1]) else heads.get(col))
        state["carried"] = [[c, n - 1, t] for c, n, t in state["carried"] if n - 1 > 0]
        for i, (col, _span, down, _t) in enumerate(row):
            if plain[i] and down > 1:
                state["carried"].append([col, down - 1, texts[i]])
        width = max((c + s for c, s, _d, _t in row), default=0)
        if started:
            heading = (len(filled) > 1 and sum(plain) * 2 > len(filled) and not any(VALUE_RE.search(t) for t in texts)
                       and not any(named.get(c) and texts[i].strip() and (not plain[i] or texts[i].endswith("율"))
                                   for i, (c, _s, _d, _t) in enumerate(row)))
        else:
            heading = len(filled) > 1 or (len(filled) == 1 and (
                width == 1 or any(ids[i] or (plain[i] and s == 1) for i, (_c, s, _d, _t) in enumerate(row))))
        for i, (col, span, _down, _t) in enumerate(row):
            t = texts[i]
            if started and not ids[i] and not (heading and t.strip()):
                continue
            if not heading and not ids[i]:
                continue
            for c in range(col, col + min(span, 1000)):
                if not heading and named.get(c) and NAME_HEADER_RE.search(heads.get(c, "")):
                    continue
                above = heads.get(c) if started and state["prev_head"] else None
                join = bool(above and not NAME_HEADER_RE.search(t) and not _labels_in(t) and _labels_in(above)
                            and (t.endswith("번호") or not plain[i]))
                heads[c] = f"{above} {t}" if join else t
                known[c] = join or plain[i] or bool(_labels_in(t))
                named[c] = bool(NAME_HEADER_RE.search(heads[c])) or is_id_head(heads[c])
        if heading:
            state["started"] = True
        state["prev_head"] = heading
        return out

    return track


def _hits(text, rules, header=None):
    """pii_rules.find 결과를 (시작, 끝, 규칙 id, 이름, [가릴 자리])로."""
    return [(h[0], h[1], h[2], h[3], pii_rules.positions(text, h)) for h in pii_rules.find(text, rules, header)]


def cross_cell_hits(cells, headers, rules):
    """표 한 행의 칸 글을 빈칸 하나로 이어(" ".join(cells)) 칸 경계를 넘는 번호만 찾는다. 자리는 이은 글 기준.
    숫자 칸이 이어진 표(예산서) 오탐을 막으려고 번호 종류 이름표가 번호 밖의 짧은 칸이거나 번호 첫 칸의 앞 글일 때,
    또는 번호가 걸친 열의 머리가 그 종류일 때만 받는다. 한 글자 칸이 다섯 넘게 이어진 구간은 빈칸 없이 잇는다."""
    if len(cells) < 2:
        return []
    numeric = [r for r in rules if r in ROW_LABELS
               and (any(ROW_LABELS[r].search(c) for c in cells) or any(h and ROW_LABELS[r].search(h) for h in headers))]
    if not numeric:
        return []
    starts, text = [], ""
    for c in cells:
        if starts:
            text += " "
        starts.append(len(text))
        text += c

    def cell_of(i):
        k = len(starts) - 1
        while starts[k] > i:
            k -= 1
        return k

    box = [len(c.strip()) <= 1 for c in cells]
    keep = [True] * len(text)
    i = 0
    while i < len(cells):
        j = i
        while j < len(cells) and box[j]:
            j += 1
        if j - i >= BOX_RUN:
            for k in range(starts[i], starts[j - 1] + len(cells[j - 1])):
                if text[k] == " ":
                    keep[k] = False
        i = j + 1 if j > i else i + 1
    at = [k for k in range(len(text)) if keep[k]]
    view = "".join(text[k] for k in at)
    out = []
    head_of = (lambda k: headers[cell_of(at[k])]) if any(headers) else None
    for s, e, rid, label, pos in _hits(view, numeric, head_of):
        start, end = at[s], at[e - 1] + 1
        first, last = cell_of(start), cell_of(end - 1)
        if first == last:
            continue
        boxed = end - start > e - s and rid != "rrn"
        dashed = rid in ("account", "card", "driver") and "-" in text[start:end]

        def label_ok(t, rid=rid, boxed=boxed, dashed=dashed):
            return bool(ROW_LABELS[rid].search(t)) and (not (boxed or dashed) or (
                is_id_head(t) and (not boxed or rid == "phone" or bool(re.search(r"번\s*호|no\.?$", t, re.I)))))

        heads = [h for h in headers[first:last + 1] if h]
        if not (label_ok(re.sub(r"[\s:：]+$", "", text[starts[first]:start]))
                or any(label_ok(c) for k, c in enumerate(cells) if (k < first or k > last) and len(c.strip()) <= 15)
                or (heads and all(len(t) <= 40 and label_ok(t) for t in heads))):
            continue
        out.append((rid, label, sorted({at[k] for k in pos})))
    return out


def broken_hits(text, gaps, left, header, rules):
    """한 칸(또는 한 문단) 안에서 줄이 바뀐 번호. gaps는 text 안의 가상 구분자(문단 사이·강제 줄 나눔, 빈칸 한 글자) 자리.
    1) 구분자를 빈칸으로 본 글에서 구분자를 넘는 것. 하이픈 없이 줄만 바뀐 주민번호·카드 모양은 이름표가 있을 때만
    2) 구분자를 뺀 글("010-23⏎45-6789"): 이름표가 있거나 하이픈·@ 가 든 값일 때만
    3) 열 머리가 번호 종류를 말하는 칸은 줄이 바뀌지 않았어도 머리 문맥으로 다시 본다
    left는 왼쪽 칸 글(이름표)."""
    headed = header is not None and is_id_head(header)
    if (not gaps and not headed) or not re.search(r"\d|@", text):
        return []
    rules = [r for r in rules if r in ROW_LABELS or r == "email"]
    if not rules:
        return []
    head = f"{left[-40:]} | " if left else ""

    def look(t, at=None):
        out = []
        for s, e, rid, label, pos in _hits(head + t, rules, header):
            if s < len(head):
                continue
            s, e, pos = s - len(head), e - len(head), [p - len(head) for p in pos]
            if at is not None:
                s, e, pos = at[s], at[e - 1] + 1, [at[p] for p in pos]
            out.append((s, e, rid, label, pos))
        return out

    def crossing(h):
        return next((g for g in gaps if h[0] <= g < h[1]), None)

    def labelled(h):
        rx = _ACCOUNT_STRICT if h[2] == "account" else ROW_LABELS.get(h[2])
        if rx is None:
            return False
        return (any(rx.search(t) and (h[2] == "rrn" or is_id_head(t)) for t in (header or "", left))
                or bool(rx.search(text[:h[0]])))

    spaced = [h for h in look(text) if h[2] not in ("card", "rrn") or crossing(h) is None
              or "-" in text[h[0]:h[1]] or labelled(h)]
    out = [h for h in spaced if headed or crossing(h) is not None]
    if gaps:
        drop = set(gaps)
        at = [i for i in range(len(text)) if i not in drop]
        for h in look("".join(text[i] for i in at), at):
            g = crossing(h)
            if g is None:
                continue
            overlap = [o for o in spaced if h[0] < o[1] and o[0] < h[1]]
            if overlap:
                before = text[max(0, g - 8):g]
                if (h[2] != "email" or any(crossing(o) is not None for o in overlap)
                        or not MAIL_JOINT_RE.search(before) or MAIL_LABEL_RE.search(before)):
                    continue
            elif not (h[2] != "account" and re.search(r"[-@]", text[h[0]:h[1]])) and not labelled(h):
                continue
            out.append(h)
    return [(rid, label, pos) for _s, _e, rid, label, pos in sorted(out)]
