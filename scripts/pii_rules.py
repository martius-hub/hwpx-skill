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


def _birth_ok(m, header=None):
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


def _bare_rrn(m, header=None):
    """붙여 쓴 13자리: 생년월일이 맞고, 바로 앞에 다른 번호 이름표가 없을 때만. 빈칸·기호로 나눈 꼴은 주민 이름표가 있을 때만."""
    if not _birth_ok(m) or _same(m.group(0)):
        return False
    before = m.string[max(0, m.start() - 20):m.start()]
    if "주민" in before or "생년" in before or (header and ("주민" in header or "생년" in header)):
        return True
    if m.groupdict().get("sep"):
        return False        # 빈칸·기호로 나눈 꼴("900101 1234568")은 주민번호 이름표가 있을 때만
    return not _OTHER_NO.search(before) and not (header and _OTHER_NO.search(header))


def _masked_rrn(m, header=None):
    return bool(re.search(r"\d", m.group("m"))) and _birth_ok(m)


def _luhn(m, header=None):
    d = _digits(m.group(0))
    total = 0
    for i, ch in enumerate(reversed(d)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0 and not _same(d)


def _brn(m, header=None):
    d = [int(c) for c in _digits(m.group(0))]
    if _same(d):
        return False
    w = [1, 3, 7, 1, 3, 7, 1, 3, 5]
    total = sum(a * b for a, b in zip(w, d)) + d[8] * 5 // 10
    return (10 - total % 10) % 10 == d[9]


def _crn(m, header=None):
    """법인등록번호 13자리 검증 숫자: 앞 12자리에 1,2를 번갈아 곱한 합으로 끝자리를 맞춘다."""
    d = [int(c) for c in _digits(m.group("v"))]
    if len(d) != 13 or _same(d):
        return False
    total = sum(a * (1 if i % 2 == 0 else 2) for i, a in enumerate(d[:12]))
    return (10 - total % 10) % 10 == d[12]


def _account(m, header=None):
    d = _digits(m.group("v"))
    lead = m.string[m.start():m.start("v")]
    if _DOC_NO.search(lead) and not _ACCOUNT_WORD.search(m.string[max(0, m.start() - 10):m.start("v")]):
        return False                     # "국민은행 접수번호 123-45-67890"
    return 10 <= len(d) <= 16 and not _same(d) and not re.fullmatch(r"\d+(?:[ -]+0+)+", m.group("v")) \
        and not _SPACED_DATE.search(m.group("v")) \
        and not (len([g for g in re.split(r"[ -]+", m.group("v")) if re.fullmatch(r"(?:19|20)\d\d", g)]) >= 2
                 and not _ACCOUNT_WORD.search(m.string[max(0, m.start("v") - 40):m.start("v")] + " " + (header or "")))       # 연도 나열 "국민은행 2023 - 2024 - 2025"


def _before(m, n):
    return m.string[max(0, m.start() - n):m.start()]


def _named_by(m, rx, header=None):
    """번호 이름표가 값 바로 앞(칸 경계·괄호 설명 건너)이나 열 머리 끝에 있나 (kordoc namedBy)."""
    for t in (_before(m, 80), header or ""):
        if rx.search(t) or rx.search(re.sub(r"\s*[(（][^()（）]*[)）][\s:：|]*$", "", t)):
            return True
    return False


def _labelled(m, rx, header=None, n=30):
    """앞 글(n자) 또는 열 머리에 그 번호 종류 낱말이 있나."""
    return bool(rx.search(_before(m, n)) or (header and rx.search(header)))


_PHONE_WORD = re.compile(r"전\s*화|연\s*락\s*처|휴\s*대\s*(?:폰|전\s*화|번\s*호)|핸\s*드\s*폰|팩\s*스|☎|☏|"
                         r"(?<![A-Za-z])(?:tel|fax|h\.?p|mobile|phone)", re.I)
_PHONE_NO = re.compile(r"(?:전\s*화(?:\s*번\s*호)?|연\s*락\s*처|(?:휴\s*대|핸\s*드)\s*폰(?:\s*번\s*호)?|휴\s*대\s*번\s*호|"
                       r"(?<![A-Za-z])(?:h\.?p|tel|mobile|phone))[^0-9A-Za-z가-힣]{0,8}$", re.I)
_RRN_NO = re.compile(r"(?:주\s*민(?:\s*등\s*록)?(?:\s*번\s*호)?|외\s*국\s*인(?:\s*등\s*록)?\s*번\s*호|거\s*소\s*신\s*고\s*번\s*호|"
                     r"생\s*년\s*월\s*일)[^0-9A-Za-z가-힣]{0,8}$")
_PASSPORT_NO = re.compile(r"(?:여\s*권\s*번\s*호|passport\s*(?:no|number))[^0-9가-힣]{0,8}$", re.I)
# 여권을 말하는 글. 부서 이름("민원여권과 관리번호 AB1234567"·"여권팀")은 아니다
_PASSPORT_WORD = re.compile(r"여\s*권(?!\s*(?:과|팀|계|민\s*원|업\s*무)(?![가-힣]))|passport", re.I)
_ACCOUNT_WORD = re.compile(r"계\s*좌|account", re.I)
# 은행 이름 뒤라도 계좌가 아닌 번호의 이름표(이음오피스 0.14.4 사례)
_DOC_NO = re.compile(r"(?:문서|접수|관리|계약|주문|승인|사건|고객|제품|등록|일련|법인)\s*번\s*호[^0-9A-Za-z가-힣]*$")
_CARD_WORD = re.compile(r"카\s*드|card", re.I)
_BRN_WORD = re.compile(r"사\s*업\s*자")
_DRIVER_WORD = re.compile(r"면\s*허|driver", re.I)
_SPACED_DATE = re.compile(r"(?<!\d)(?:19|20)\d\d *- *(?:0?[1-9]|1[0-2]) *- *(?:0?[1-9]|[12]\d|3[01])(?!\d)")


def _phone_seps(m, mobile, header=None):
    """두 구분자: 둘 다 없거나 둘 다 있고, 기호(온점·가운뎃점)는 같은 기호끼리. 하나만 친 것("010-34567891",
    "02-4501299")은 하이픈으로 나눈 휴대전화이거나 전화 이름표가 있을 때. 지역번호를 붙여 쓴 번호도 이름표가 있을 때만."""
    s1, s2 = m.group("s1"), m.group("s2")
    if (s1 == "") != (s2 == ""):
        return _labelled(m, _PHONE_WORD, header) or (mobile and (s1 + s2).strip() == "-")
    if s1 == "" and not mobile:
        return _labelled(m, _PHONE_WORD, header)
    sym = lambda s: s in (".", "·")                     # noqa: E731
    if (sym(s1) or sym(s2)) and s1 != s2:
        return False
    return not (sym(s1) and m.string[m.end():m.end() + 2][:1] == s1 and m.string[m.end() + 1:m.end() + 2].isdigit())


def _phone(m, header=None, mobile=True):
    return _phone_seps(m, mobile, header) and not re.fullmatch(r"0+", _digits(m.group("m")) + _digits(m.group("last")))


def _landline(m, header=None):
    return _phone(m, header, mobile=False) and _tail_ok(m, header)


_BANK_BEFORE = re.compile(r"(?:계\s*좌(?:\s*번\s*호)?|입\s*금|은\s*행|뱅\s*크|신한|국민|우리|하나|기업|농협|수협|신협|새마을(?:\s*금고)?|"
                          r"우체국|SC\s*제일|씨티|산업|부산|대구|경남|광주|전북|제주|카카오|케이|토스)(?:\s*은\s*행)?\s*[:：]?\s*$")


def _tail_ok(m, header=None):
    """끝 번호 범위("02-2345-7521-3"은 7521~7523번)를 받을지. 꼬리는 끝자리보다 커야 하고, 은행 이름·계좌·다른 번호
    이름표 뒤거나 붙여 쓴 번호면 아니다. 이름표가 없으면 열 번호를 넘는 꼬리는 계좌 모양이라 받지 않는다."""
    t = re.match(r"-(\d{1,2})", m.string[m.end():m.end() + 3])
    if not t:
        return True
    phone = _labelled(m, _PHONE_WORD, header)
    if (not m.group("s2") or _BANK_BEFORE.search(_before(m, 24)) or _labelled(m, _ACCOUNT_WORD, header)
            or (_OTHER_NO.search(_before(m, 20)) and not phone)):
        return False
    run = int(t.group(1)) - int(m.group("last")[-len(t.group(1)):])
    return run > 0 and (run <= 10 or phone)


# 다른 번호가 오는 자리: "제82-2-949-2318", "품번 O2-7863-1310"
_PART_NO = re.compile(r"(?:(?<![가-힣])제|품\s?번|규\s?격|도\s?면|문\s?서|형\s?식)[\s:：(]{0,3}$")


def _odd_phone(m, header=None):
    """+ 없이 적은 국제 번호(82-2-…)와 0 을 영문 O 로 친 번호(O2-…). 다른 번호의 이름표가 있으면 아니다."""
    if re.fullmatch(r"0+", m.group("m") + m.group("last")):
        return False
    return _labelled(m, _PHONE_WORD, header) or not (
        _PART_NO.search(_before(m, 8)) or _OTHER_NO.search(_before(m, 20)) or (header and _OTHER_NO.search(header)))


_LOCAL_LABEL = re.compile(r"(?:전\s*화(?:\s*번\s*호)?|전\s*송|팩\s*스|연\s*락\s*처|내\s*선|☎|☏|"
                          r"(?<![A-Za-z])(?:tel|fax|phone))[^0-9A-Za-z가-힣]{0,6}$", re.I)
_LOCAL_TITLE = re.compile(r"(?:과장|팀장|계장|국장|실장|부장|차장|소장|센터장|주무관|사무관|서기관|담당자?|주임|대리|직원|교사|[가-힣]과|[가-힣]팀)"
                          r"\s?[(（]\s?(?:☎|☏)?\s?$")


def _local_phone(m, header=None):
    """지역번호 없는 전화("☎2345-6789", "총무과장(2345-1450)"). 이름표나 직위·부서 괄호 바로 뒤, 전화 열의 칸 첫머리,
    그런 번호에 쉼표·빗금으로 이어 적은 자리일 때만."""
    before = _before(m, 40)
    if _LOCAL_LABEL.search(before):
        return True
    if re.fullmatch(r"(?:19|20)\d\d", m.group("m")) and re.fullmatch(r"(?:19|20)\d\d", m.group("last")):
        return False                                    # "담당(2024-2026)" 은 기간
    if _LOCAL_TITLE.search(before):
        return True
    listed = re.search(r"\d{3,4}-(\d{4})\s?[,/·]\s?$", before)
    if header and _PHONE_WORD.search(header):
        return bool(re.search(r"(?:^|\|)\s*$", before) or listed)
    return bool(listed and _LOCAL_LABEL.search(re.sub(r"(?:\d{3,4}-\d{4}\s?[,/·]\s?)+$", "", before)))


_LONG_ID = re.compile(r"(?:번\s?호|코\s?드|주\s?문|송\s?장|거\s?래|승\s?인|접\s?수|납\s?부|등\s?기|증|값|키|해\s?시|"
                      r"(?<![A-Za-z])(?:ID|No|S/N|key|hash|value))[^0-9A-Za-z가-힣\n]{0,6}$", re.I)
_IN_URL = re.compile(r"(?:(?://|www\.)[^\s|<>\"']*|[?&]\w+=)$", re.I)


def _card_bare(m, header=None):
    """붙여 쓴 15~16자리. 카드 이름표가 있거나, 16자리이고 카드 발급 머리(3·4·5·6·9)로 시작하며 앞에 다른 번호
    이름표가 없고 누리집 주소나 표 칸 하나를 다 차지한 값(번호 열)이 아닐 때만."""
    if not _luhn(m):
        return False
    if _labelled(m, _CARD_WORD, header):
        return True
    near = _before(m, 40)
    return (len(m.group(0)) == 16 and m.group(0)[0] in "34569" and not (header or "").strip()
            and not _LONG_ID.search(near) and not _OTHER_NO.search(near) and not re.search(r"\|\s*$", near)
            and not _IN_URL.search(_before(m, 200))
            and not re.match(r"\s?(?:건|원|개|번|[A-Za-z])", m.string[m.end():m.end() + 2]))


def _bare_mobile(m, header=None):
    """엑셀 숫자 칸에서 앞 0 이 빠진 휴대전화(1023456789). 전화 이름표가 값 바로 앞이나 열 머리 끝에 있을 때만."""
    return _named_by(m, _PHONE_NO, header) and not _same(m.group("m") + m.group("last"))


def _bare_rrn_dropped(m, header=None):
    """앞 0 이 빠진 2000년대생 주민번호(0101013234567 → 101013234567). 주민번호 이름표가 있을 때만."""
    front = m.group("front").zfill(6)
    fake = re.match(r"(?P<front>\d{6})(?P<back>\d{7})", front + m.group("back"))
    return _birth_ok(fake) and _named_by(m, _RRN_NO, header)


def _email(m, header=None):
    return not _FILE_TLD.search(m.group("tld"))


def _card_spaced(m, header=None):
    return _luhn(m) and _labelled(m, _CARD_WORD, header)


def _brn_spaced(m, header=None):
    return not _same(_digits(m.group(0))) and _labelled(m, _BRN_WORD, header)


def _driver_spaced(m, header=None):
    return _labelled(m, _DRIVER_WORD, header)


def _account_short(m, header=None):
    """줄임 은행 이름 뒤 번호: 연도로 시작하는 문서번호, 사업자등록번호·전화번호 꼴은 뺀다."""
    return _account(m) and not re.match(r"(?:19|20)\d\d-|\d{3}-\d{2}-\d{5}$|0(?:2|[1-7]\d|80|50\d)-\d{3,4}-\d{4}$",
                                       m.group("v"))


def _account_head(m, header=None):
    """이름표 없이 열 머리만 계좌인 칸의 값("계좌번호" 열 아래 "1101234567890")."""
    return bool(header and _ACCOUNT_WORD.search(header)) and _account(m)


def _passport_foreign(m, header=None):
    if _named_by(m, _PASSPORT_NO, header):
        return True
    before = _before(m, 60)
    return not _OTHER_NO.search(before[-12:]) and bool(_PASSPORT_WORD.search(before + " " + (header or "")))


def _passport_digits(m, header=None):
    return not _same(m.group(0)) and _named_by(m, _PASSPORT_NO, header)


_HY = r" {0,2}- {0,2}"                       # 손으로 친 하이픈 (앞뒤 빈칸 0~2칸)
_PSEP = r"(?: {0,2}- {0,2}| {1,3}|[.·])"     # 전화 구분자
_AREA = r"0(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|80|50[2-8])"
_PEND = r"(?![0-9A-Za-z@-])"
_PEND_TAIL = rf"(?:{_PEND}|(?=-\d{{1,2}}(?![0-9A-Za-z@-])))"     # 끝 번호 범위("…-7521-3")까지. 꼬리는 가리지 않는다
# 영문 전화 이름표에 바로 붙은 번호의 앞 경계 ("TEL02-450-1234", "H.P010-…")
_PHONE_LABEL_BEFORE = "|".join(rf"(?<=(?<![A-Za-z]){w})" for w in
                               ("Tel", "tel", "TEL", "Fax", "fax", "FAX", "HP", "hp", "Hp", "H.P", "h.p", "Mobile",
                                "mobile", "Phone", "phone", "Tel.", "TEL.", "tel.", "Fax.", "FAX."))

# 전자우편 도메인 한 마디: 영문이거나 한글("hong@가온시.kr"). 섞어 받으면 "…kr입니다.pdf" 의 "kr입니다" 가 한 마디가 된다
_MAIL_LABEL = r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?|[가-힣0-9](?:[가-힣0-9-]*[가-힣0-9])?)"

# 경계는 영숫자만 본다(파이썬 \w 는 한글·밑줄도 담아 "연락처010-…"·"동의서_010-….pdf" 를 놓쳤다).
# (규칙 id, 이름, 정규식, 검증 함수 또는 None). 검증 함수는 (매치, 열 머리 글)을 받는다.
RULES = [
    # 법인등록번호는 주민번호와 꼴(6-7)이 같아 이름표가 있을 때만, 주민번호 규칙보다 먼저 본다(opt-in).
    ("crn", "법인등록번호",
     re.compile(r"법\s*인\s*(?:등\s*록\s*)?번\s*호[^\n\d]{0,6}(?P<v>\d{6}\s{0,2}-?\s{0,2}(?P<m>\d{7}))(?![0-9A-Za-z-])"), _crn),
    ("rrn", "주민·외국인등록번호",
     re.compile(r"(?<![0-9A-Za-z-])(?P<front>\d{6})\s{0,2}-\s{0,2}(?P<back>(?P<m>[1-8]\d{6}))(?![0-9A-Za-z])(?!-\d)"),
     _birth_ok),
    ("rrn", "주민·외국인등록번호(일부 가림)",
     re.compile(r"(?<![0-9A-Za-z-])(?P<front>\d{6})\s{0,2}-\s{0,2}(?P<back>(?P<m>[1-8](?=[0-9]*[*●○◯×xX#])[0-9*●○◯×xX#]{6}))"
                r"(?![0-9A-Za-z*●○◯×#])"), _masked_rrn),
    ("rrn", "주민·외국인등록번호(붙여 씀)",
     re.compile(r"(?<![0-9A-Za-z@.-])(?P<front>\d{6})(?P<sep>[ .·/~]?)(?P<back>(?P<m>[1-8]\d{6}))(?![0-9A-Za-z@-])"), _bare_rrn),
    ("rrn", "주민등록번호(앞 0 빠짐)",
     re.compile(r"(?<![0-9A-Za-z@.-])(?P<front>\d{3,5})(?P<back>(?P<m>[3478]\d{6}))(?![0-9A-Za-z@-])"), _bare_rrn_dropped),
    ("email", "전자우편",
     re.compile(r"(?=[A-Za-z0-9])(?<![0-9A-Za-z%+])(?<![0-9A-Za-z][._\-])[A-Za-z0-9](?P<m>[A-Za-z0-9._%+-]{1,100}) ?@ ?"
                rf"(?P<domain>{_MAIL_LABEL}(?:\.{_MAIL_LABEL})*\.(?P<tld>[A-Za-z]{{2,24}}|한국))(?![0-9A-Za-z-])"), _email),
    ("card", "카드번호",
     re.compile(r"(?<![0-9A-Za-z-])\d{4}(?P<sep>[- ])(?P<m>\d{4}(?P=sep)\d{4})(?P=sep)\d{4}(?![0-9A-Za-z-])(?![- ]\d)"), _luhn),
    ("card", "카드번호(AMEX)",
     re.compile(r"(?<![0-9A-Za-z-])3[47]\d{2}(?P<sep>[- ])(?P<m>\d{6}(?P=sep)\d)\d{4}(?![0-9A-Za-z-])(?![- ]\d)"), _luhn),
    ("card", "카드번호(붙여 씀)",
     re.compile(r"(?<![0-9A-Za-z@.-])(?<!\d,)\d{4}(?P<m>\d{7,8})\d{4}(?![0-9A-Za-z@-])(?![.,]\d)"), _card_bare),
    # 하이픈 앞뒤를 띄운 번호("5312 - 9275 - …")는 범위·빼기 표기와 모양이 같아 그 번호의 이름표가 있을 때만
    ("card", "카드번호(띄운 하이픈)",
     re.compile(rf"(?<![0-9A-Za-z-])\d{{4}}{_HY}(?P<m>\d{{4}}{_HY}\d{{4}}|\d{{6}}{_HY}\d){_HY}\d{{4}}(?![0-9A-Za-z-])"
                rf"(?! {{0,2}}- {{0,2}}\d)"), _card_spaced),
    ("brn", "사업자등록번호",
     re.compile(r"(?<![0-9A-Za-z-])\d{3}-\d{2}-(?P<m>\d{5})(?![0-9A-Za-z-])"), _brn),
    ("brn", "사업자등록번호(띄운 하이픈)",
     re.compile(rf"(?<![0-9A-Za-z-])\d{{3}}{_HY}\d{{2}}{_HY}(?P<m>\d{{5}})(?![0-9A-Za-z-])"), _brn_spaced),
    ("phone", "휴대전화",
     re.compile(rf"(?:(?<![0-9A-Za-z@+-])|{_PHONE_LABEL_BEFORE})01[016789](?P<s1>{_PSEP}?)(?P<m>\d{{3,4}})"
                rf"(?P<s2>{_PSEP}?)(?P<last>\d{{4}}){_PEND}"), _phone),
    ("phone", "전화번호",
     re.compile(rf"(?:(?<![0-9A-Za-z@+(-])|{_PHONE_LABEL_BEFORE}){_AREA}(?P<s1>{_PSEP}?)(?P<m>\d{{3,4}})"
                rf"(?P<s2>{_PSEP}?)(?P<last>\d{{4}}){_PEND_TAIL}"), _landline),
    ("phone", "전화번호(괄호 지역번호)",
     re.compile(rf"(?<![0-9A-Za-z@])\(?{_AREA}\)(?P<s1> ?)(?P<m>\d{{3,4}})(?P<s2>{_PSEP}?)(?P<last>\d{{4}}){_PEND_TAIL}"),
     lambda m, header=None: not re.fullmatch(r"0+", m.group("m") + m.group("last")) and _tail_ok(m, header)),
    ("phone", "국제 표기 전화번호(+ 없음)",
     re.compile(rf"(?<![0-9A-Za-z@+.-])82-(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|80)-(?P<m>\d{{3,4}})-(?P<last>\d{{4}}){_PEND}"),
     _odd_phone),
    ("phone", "전화번호(0 을 O 로 씀)",
     re.compile(rf"(?<![0-9A-Za-z@+.-])(?:[Oo](?:1[Oo016789]|2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|80)|01[Oo])"
                rf"-(?P<m>\d{{3,4}})-(?P<last>\d{{4}}){_PEND}"), _odd_phone),
    ("phone", "국제 표기 전화번호",
     re.compile(rf"(?<![0-9A-Za-z@+])(?:\+82|\(\+82\))[-. ]?(?:\(0\) ?)?\(?(?P<pre>1[016789]|2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|80)\)?"
                rf"(?P<s1>{_PSEP}?)(?P<m>\d{{3,4}})(?P<s2>{_PSEP}?)(?P<last>\d{{4}}){_PEND}"),
     lambda m, header=None: _phone(m, header, mobile=True)),
    ("phone", "휴대전화(앞 0 빠짐)",
     re.compile(r"(?<![0-9A-Za-z@+.-])(?<!\d,)1[016789](?P<m>\d{3,4})(?P<last>\d{4})(?![0-9A-Za-z@-])(?![.,]\d|\s*원)"),
     _bare_mobile),
    ("driver", "운전면허번호",
     re.compile(r"(?<![0-9A-Za-z-])(?:1[1-9]|2[0-8]|서울|부산|경기|강원|충북|충남|전북|전남|경북|경남|제주|대구|인천|광주|대전|울산)"
                r" ?-?\d{2}-(?P<m>\d{6}-\d{2})(?![0-9A-Za-z-])"), None),
    ("driver", "운전면허번호(띄운 하이픈)",
     re.compile(rf"(?<![0-9A-Za-z-])(?:1[1-9]|2[0-8]|서울|부산|경기|강원|충북|충남|전북|전남|경북|경남|제주|대구|인천|광주|대전|울산)"
                rf" ?(?:{_HY})?\d{{2}}{_HY}(?P<m>\d{{6}}{_HY}\d{{2}})(?![0-9A-Za-z-])"), _driver_spaced),
    ("passport", "여권번호",
     re.compile(r"(?<![A-Za-z0-9])M(?P<m>\d{3}[A-Z]\d{4})(?![A-Za-z0-9])"), None),
    ("passport", "여권번호(이름표 옆)",
     re.compile(r"(?:여\s*권|passport)[^\n]{0,12}?(?<![A-Za-z0-9])[MSRODGmsrodg](?P<m>\d{8}|\d{3}[A-Za-z]\d{4})"
                r"(?![A-Za-z0-9])", re.I), None),
    # 외국 여권: 중국 E12345678·EA1234567, 일본 TR1234567, 필리핀 P1234567A 등. 여권 이름표가 있을 때만
    ("passport", "여권번호(외국)",
     re.compile(r"(?<![A-Za-z0-9-])[A-Za-z](?P<m>[A-Za-z]\d{6,7}|\d{7,8}[A-Za-z]?)(?![A-Za-z0-9]|-\d)"), _passport_foreign),
    # 숫자 아홉 자리뿐인 여권. 흔한 숫자 모양이라 "여권번호" 가 바로 앞이나 열 머리에 있을 때만
    ("passport", "여권번호(숫자)",
     re.compile(r"(?<![0-9A-Za-z@.,-])\d(?P<m>\d{8})(?![0-9A-Za-z@-])(?![.,]\d)"), _passport_digits),
    ("account", "계좌번호",
     re.compile(r"(?:계\s*좌(?:\s*번\s*호)?|입\s*금|예\s*금\s*주|은\s*행|농협|신협|수협|우체국|새마을금고|"
                r"(?:카카오|토스|케이|아이엠|(?<![A-Za-z])(?:K|iM))\s?뱅크)"
                rf"[^\n\d]{{0,12}}(?P<v>(?P<m>\d{{2,6}}(?:(?:{_HY}| )\d{{1,8}}){{0,2}})(?:{_HY}| )\d{{1,8}})"
                r"(?![0-9A-Za-z-])(?! {0,2}- {0,2}\d)"), _account),
    # "신한 110-234-567890": 은행 이름을 줄여 쓴 것. 흔한 낱말이라 번호가 바로 붙고 붙임표로 이은 것만
    ("account", "계좌번호(은행 줄임 이름)",
     re.compile(r"(?<![가-힣])(?:국민|신한|우리|하나|기업)[\s:：|/,·()\[\]]{0,4}"
                r"(?P<v>(?P<m>\d{2,6}-\d{2,6})-\d{2,9}(?:-\d{1,6})?)(?![0-9A-Za-z-])"), _account_short),
    ("account", "계좌번호(열 머리)",
     re.compile(r"(?<![0-9A-Za-z@.-])(?P<v>(?P<m>\d{2,6}(?:-\d{2,6}){1,2})-\d{1,8})(?![0-9A-Za-z@-])(?!\.\d)"), _account_head),
    ("account", "계좌번호(열 머리, 붙여 씀)",
     re.compile(r"(?<![0-9A-Za-z@.-])(?<!\d,)(?P<v>(?P<m>\d{6,12})\d{4})(?![0-9A-Za-z@-])(?!,\d)"), _account_head),
]
# 지역번호 없는 전화. 주소의 동-호("연락처 … 자양로 117, 302-1502")와 모양이 같아 주소 규칙 뒤에 본다
LOCAL_PHONE = ("phone", "전화번호(지역번호 없음)",
               re.compile(rf"(?:(?<![0-9A-Za-z@+-])(?<!\d\.)(?<!\d,)|{_PHONE_LABEL_BEFORE})(?P<m>[2-9]\d{{2,3}})-(?P<last>\d{{4}})"
                          rf"{_PEND_TAIL}"), _local_phone)
OPT_IN_IDS = ["crn"]                 # rules에 직접 넣었을 때만 찾는 번호 규칙
NUMBER_IDS = sorted({r[0] for r in RULES} - set(OPT_IN_IDS))
NAME_IDS = ["address", "name"]
RULE_IDS = NUMBER_IDS + OPT_IN_IDS + NAME_IDS


def find(text, rules=None, header=None):
    """글에서 찾은 개인정보: [(시작, 끝, 규칙 id, 이름, [가릴 (시작, 끝)])]. 겹치면 앞 규칙이 이긴다.
    rules가 None이면 기본 번호 규칙만(crn 같은 opt-in 규칙은 빼고). header는 표 칸 글일 때 그 열의 머리칸 글이다
    (이름 규칙과 열 머리로만 걸리는 번호가 쓴다). 칸을 이어 붙인 글이면 글 자리 → 머리 글 함수도 된다(번호 규칙만)."""
    taken, out = [], []

    def scan(rid, label, rx, check):
        if (rid not in rules) if rules is not None else rid in OPT_IN_IDS:
            return
        for m in rx.finditer(text):
            if check is not None and not check(m, header(m.start("m")) if callable(header) else header):
                continue
            span = m.span("m")
            if any(s < span[1] and span[0] < e for s, e in taken):
                continue
            taken.append(span)
            out.append((m.start(), m.end(), rid, label, [span]))

    for rule in RULES:
        scan(*rule)
    if rules is not None and set(rules) & set(NAME_IDS):
        import pii_names
        out += pii_names.find(text, rules, taken, None if callable(header) else header)
    scan(*LOCAL_PHONE)
    return sorted(out)


def positions(text, hit):
    """찾은 것 하나에서 가릴 글자 자리들: 가릴 범위 안의 글자·숫자(전자우편은 로컬 부분 통째로)."""
    return [i for ms, me in hit[4] for i in range(ms, me) if hit[2] == "email" or text[i].isalnum()]


def mask_text(text, rules=None, mask="●", header=None, limit=None):
    """글의 개인정보를 가린 글과 찾은 목록. 글자 수는 그대로다. limit=(시작, 끝)이면 그 안만 가린다
    (옆 칸 글을 문맥으로 이어 붙였을 때)."""
    chars = list(text)
    found = find(text, rules, header)
    if limit is not None:
        found = [h for h in found if all(limit[0] <= s and e <= limit[1] for s, e in h[4])]
    for hit in found:
        for i in positions(text, hit):
            chars[i] = mask
    return "".join(chars), found
