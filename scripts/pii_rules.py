"""개인정보 번호 무늬와 가릴 자리 (표준 라이브러리만 사용).

redact_hwpx.py가 쓴다. kordoc(MIT) src/redact-rules.ts의 규칙을 간추려 옮겼다: 주민·외국인등록번호
(생년월일 자리 검증), 전화(+82 포함), 전자우편, 카드(Luhn), 계좌(이름표 옆), 여권, 운전면허,
사업자등록번호(검증 숫자). 이름·주소(name·address)는 pii_names.py에 있고, 무늬만으로는 잘못 가리는
일이 많아 rules에 직접 넣었을 때만 찾는다. 법인등록번호(crn)도 등기로 공개되는 번호라 기본에서 빼고,
rules에 넣었을 때만 "법인(등록)번호" 이름표 옆의 검증 숫자가 맞는 번호를 찾는다.

각 규칙의 정규식에서 이름 그룹 `m`이 가릴 부분이다. 가릴 때는 그 안의 글자·숫자만 바꾸고
붙임표·빈칸은 남긴다(전자우편은 로컬 부분을 통째로).
"""
import datetime
import re

_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
_OTHER_NO = re.compile(r"법\s*인|사\s*업\s*자|계\s*좌|예\s*금|은\s*행|카\s*드|문\s*서|접\s*수|관\s*리|일\s*련|고\s*유|"
                       r"코\s*드|주\s*문|송\s*장|운\s*송|등\s*기|과\s*제|사\s*건|자\s*산|물\s*품|발\s*간|ISBN|ISSN", re.I)
_FILE_TLD = re.compile(r"(?:png|jpe?g|gif|bmp|svg|webp|tiff?|hwpx?|pdf|docx?|xlsx?|pptx?|txt|zip|csv|json|xml|html?|"
                       r"js|css|mp[34]|wav|avi|exe)$", re.I)


def _birth_ok(m):
    front, g = m.group("front"), m.group("back")[0]
    yy, mm, dd = int(front[:2]), int(front[2:4]), int(front[4:6])
    year = (2000 if g in "3478" else 1900) + yy
    if not 1 <= mm <= 12 or dd < 1 or year > datetime.date.today().year:
        return False
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    return dd <= (29 if leap else 28) if mm == 2 else dd <= _DAYS[mm - 1]


def _digits(s):
    return re.sub(r"\D", "", s)


def _same(d):
    return len(set(d)) <= 1


def _bare_rrn(m):
    """붙여 쓴 13자리: 생년월일이 맞고, 바로 앞에 다른 번호 이름표가 없을 때만."""
    if not _birth_ok(m) or _same(m.group(0)):
        return False
    before = m.string[max(0, m.start() - 20):m.start()]
    return "주민" in before or "생년" in before or not _OTHER_NO.search(before)


def _masked_rrn(m):
    return bool(re.search(r"\d", m.group("m"))) and _birth_ok(m)


def _luhn(m):
    d = _digits(m.group(0))
    total = 0
    for i, ch in enumerate(reversed(d)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0 and not _same(d)


def _brn(m):
    d = [int(c) for c in _digits(m.group(0))]
    if _same(d):
        return False
    w = [1, 3, 7, 1, 3, 7, 1, 3, 5]
    total = sum(a * b for a, b in zip(w, d)) + d[8] * 5 // 10
    return (10 - total % 10) % 10 == d[9]


def _crn(m):
    """법인등록번호 13자리 검증 숫자: 앞 12자리에 1,2를 번갈아 곱한 합으로 끝자리를 맞춘다."""
    d = [int(c) for c in _digits(m.group("v"))]
    if len(d) != 13 or _same(d):
        return False
    total = sum(a * (1 if i % 2 == 0 else 2) for i, a in enumerate(d[:12]))
    return (10 - total % 10) % 10 == d[12]


def _account(m):
    d = _digits(m.group("v"))
    return 10 <= len(d) <= 16 and not _same(d) and not re.fullmatch(r"\d+(?:-0+)+", m.group("v"))


def _phone(m):
    return not re.fullmatch(r"0+", _digits(m.group("m")) + _digits(m.group("last")))


def _email(m):
    return not _FILE_TLD.search(m.group("tld"))


# (규칙 id, 이름, 정규식, 검증 함수 또는 None)
RULES = [
    # 법인등록번호는 주민번호와 꼴(6-7)이 같아 이름표가 있을 때만, 주민번호 규칙보다 먼저 본다(opt-in).
    ("crn", "법인등록번호",
     re.compile(r"법\s*인\s*(?:등\s*록\s*)?번\s*호[^\n\d]{0,6}(?P<v>\d{6}\s{0,2}-?\s{0,2}(?P<m>\d{7}))(?![\w-])"), _crn),
    ("rrn", "주민·외국인등록번호",
     re.compile(r"(?<![\w-])(?P<front>\d{6})\s{0,2}-\s{0,2}(?P<back>(?P<m>[1-8]\d{6}))(?![\w])(?!-\d)"), _birth_ok),
    ("rrn", "주민·외국인등록번호(일부 가림)",
     re.compile(r"(?<![\w-])(?P<front>\d{6})\s{0,2}-\s{0,2}(?P<back>(?P<m>[1-8](?=[0-9]*[*●○◯×xX#])[0-9*●○◯×xX#]{6}))"
                r"(?![\w*●○◯×#])"), _masked_rrn),
    ("rrn", "주민·외국인등록번호(붙여 씀)",
     re.compile(r"(?<![\w@.-])(?P<front>\d{6})(?P<back>(?P<m>[1-8]\d{6}))(?![\w@-])"), _bare_rrn),
    ("email", "전자우편",
     re.compile(r"(?<![\w%+])(?<!\w[.\-])[A-Za-z0-9](?P<m>[A-Za-z0-9._%+-]+) ?@ ?"
                r"(?P<domain>[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*"
                r"\.(?P<tld>[A-Za-z]{2,24}))(?![\w-])"), _email),
    ("card", "카드번호",
     re.compile(r"(?<![\w-])\d{4}(?P<sep>[- ])(?P<m>\d{4}(?P=sep)\d{4})(?P=sep)\d{4}(?![\w-])(?![- ]\d)"), _luhn),
    ("card", "카드번호(AMEX)",
     re.compile(r"(?<![\w-])3[47]\d{2}(?P<sep>[- ])(?P<m>\d{6}(?P=sep)\d)\d{4}(?![\w-])(?![- ]\d)"), _luhn),
    ("brn", "사업자등록번호",
     re.compile(r"(?<![\w-])\d{3}-\d{2}-(?P<m>\d{5})(?![\w-])"), _brn),
    ("phone", "휴대전화",
     re.compile(r"(?<![\w@+-])01[016789](?P<s>[-. ]?)(?P<m>\d{3,4})(?P=s)(?P<last>\d{4})(?![\w@-])"), _phone),
    ("phone", "전화번호",
     re.compile(r"(?<![\w@+(-])\(?0(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|80|50[2-8])\)?[-. )]{1,2}"
                r"(?P<m>\d{3,4})[-. ](?P<last>\d{4})(?![\w@-])"), _phone),
    ("phone", "국제 표기 전화번호",
     re.compile(r"(?<![\w@+])\+82[-. ]?(?:\(0\) ?)?(?:1[016789]|2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|80)[-. ]?"
                r"(?P<m>\d{3,4})[-. ]?(?P<last>\d{4})(?![\w@-])"), _phone),
    ("driver", "운전면허번호",
     re.compile(r"(?<![\w-])(?:1[1-9]|2[0-8]|서울|부산|경기|강원|충북|충남|전북|전남|경북|경남|제주|대구|인천|광주|대전|울산)"
                r" ?-?\d{2}-(?P<m>\d{6}-\d{2})(?![\w-])"), None),
    ("passport", "여권번호",
     re.compile(r"(?<![A-Za-z0-9])M(?P<m>\d{3}[A-Z]\d{4})(?![A-Za-z0-9])"), None),
    ("passport", "여권번호(이름표 옆)",
     re.compile(r"(?:여\s*권|passport)[^\n]{0,12}?(?<![A-Za-z0-9])[MSRODGmsrodg](?P<m>\d{8}|\d{3}[A-Za-z]\d{4})"
                r"(?![A-Za-z0-9])", re.I), None),
    ("account", "계좌번호",
     re.compile(r"(?:계\s*좌(?:\s*번\s*호)?|입\s*금|예\s*금\s*주|은\s*행|농협|신협|수협|우체국|새마을금고|카카오뱅크|토스뱅크)"
                r"[^\n\d]{0,12}(?P<v>(?P<m>\d{2,6}(?:[- ]\d{1,8}){0,2})[- ]\d{1,8})(?![\w-])"), _account),
]
OPT_IN_IDS = ["crn"]                 # rules에 직접 넣었을 때만 찾는 번호 규칙
NUMBER_IDS = sorted({r[0] for r in RULES} - set(OPT_IN_IDS))
NAME_IDS = ["address", "name"]
RULE_IDS = NUMBER_IDS + OPT_IN_IDS + NAME_IDS


def find(text, rules=None, header=None):
    """글에서 찾은 개인정보: [(시작, 끝, 규칙 id, 이름, [가릴 (시작, 끝)])]. 겹치면 앞 규칙이 이긴다.
    rules가 None이면 기본 번호 규칙만(crn 같은 opt-in 규칙은 빼고). header는 표 칸 글일 때 그 열의 머리칸 글(이름 규칙이 쓴다)."""
    taken, out = [], []
    for rid, label, rx, check in RULES:
        if (rid not in rules) if rules is not None else rid in OPT_IN_IDS:
            continue
        for m in rx.finditer(text):
            if check is not None and not check(m):
                continue
            span = m.span("m")
            if any(s < span[1] and span[0] < e for s, e in taken):
                continue
            taken.append(span)
            out.append((m.start(), m.end(), rid, label, [span]))
    if rules is not None and set(rules) & set(NAME_IDS):
        import pii_names
        out += pii_names.find(text, rules, taken, header)
    return sorted(out)


def mask_text(text, rules=None, mask="●", header=None, limit=None):
    """글의 개인정보를 가린 글과 찾은 목록. 글자 수는 그대로다. limit=(시작, 끝)이면 그 안만 가린다
    (옆 칸 글을 문맥으로 이어 붙였을 때)."""
    chars = list(text)
    found = find(text, rules, header)
    if limit is not None:
        found = [h for h in found if all(limit[0] <= s and e <= limit[1] for s, e in h[4])]
    for _s, _e, rid, _label, spans in found:
        for ms, me in spans:
            for i in range(ms, me):
                if rid == "email" or chars[i].isalnum():
                    chars[i] = mask
    return "".join(chars), found
