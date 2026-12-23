#!/usr/bin/env python3
"""공문서(기안문) 작성법 자동 검수기 — 2025 행정업무운영 편람 기준.

「행정업무의 운영 및 혁신에 관한 규정」 시행규칙 및 2025 행정업무운영 편람
(행정안전부, 2026. 1. 2.)의 표기법을 정규식으로 검사한다. 워크플로우 G의
'검수 모드'를 실제 실행 가능한 도구로 구현한 것.

입력:
    python3 scripts/gonmun_lint.py --hwpx 문서.hwpx
    python3 scripts/gonmun_lint.py --file 본문.txt
    echo "2025.1.6 회의" | python3 scripts/gonmun_lint.py

출력: JSON {findings:[{line, match, rule, severity, message, suggest}], summary:{...}} (--json 은 --format json 과 같다)
      --hwpx 면 지적마다 address(S0.P3 문단·S0.T1.R2.C1 표 칸, 칸을 못 정하면 S0.T1.R2 행)와 block(para·cell·row).
      주소는 para_hwpx.py --list·fill_cells_hwpx.py inspect 와 같은 꼴이라 그 주소로 바로 고칠 수 있다.
검사 규칙(고정밀 위주, 오탐 최소화):
    DATE_NO_SPACE   날짜 온점 뒤 공백 누락        2025.1.6  → 2025. 1. 6.
    DATE_NO_END_DOT 날짜 끝 마침표 누락           2025. 1. 6 → 2025. 1. 6.
    DATE_ZERO_PAD   월·일 0 패딩                  2025. 01. 06. → 2025. 1. 6.
    DATE_2DIGIT_YR  2자리 연도                    '24. 1. 6. → 2024. 1. 6. (탭·점선 뒤 일정 줄은 허용)
    DATE_KOREAN     연·월·일 글자 표기            2026년 8월 25일 → 2026. 8. 25.
    TIME_AMPM       오전/오후 + 시               오후 3시 → 15:00
    TIME_24H        24시 표기                     24시 → 익일 00:00 또는 24:00 지양
    TIME_COLON_SP   시:분 사이 공백               13 : 20 → 13:20
    MONEY_CHEONWON  '천원' 표기                   345천원 → 345,000원
    MONEY_GEUM_SP   금과 숫자 사이 공백           금 113,560원 → 금113,560원
    BUNIM_COLON     붙임 뒤 쌍점                  붙임: → 붙임  (2타)
    KKAJI_DUP       물결표 + '까지' 중복          2.20.∼2.24.까지 → 까지 삭제
    FOREIGN_FIRST   외국어 약어 먼저, 한글 괄호   MOU(업무협약) → 업무협약(MOU)
    COLON_SPACE     쌍점 앞 공백/뒤 미띄움        원장 :김갑동 → 원장: 김갑동

kordoc(MIT, chrisryugj/kordoc) src/hwpx/gongmun-lint.ts 에서 옮겨 보탠 규칙:
    DATE_HYPHEN       하이픈 날짜                  2026-07-18 → 2026. 7. 18.
    MONEY_HANGUL_MISMATCH 금액 숫자와 한글 병기가 다름  금13,500원(금일만삼천원) ✕
    MONEY_NO_HANGUL   금액 한글 병기 누락           금113,560원 → 금113,560원(금일십일만삼천오백육십원)
    RANGE_DASH        기간·시각 범위에 대시         14:00-16:00 → 14:00∼16:00
    WEEKDAY_MISMATCH  날짜와 요일이 다름            2026. 12. 10.(수) → 2026. 12. 10.(목)
    TILDE_SPACE       물결표 앞뒤 띄움              2. 20. ∼ 2. 24. → 2. 20.∼2. 24.
    DUEUM_ERROR       어두의 '년'                   년도별 → 연도별
    LOANWORD_ERROR    외래어 오기                   컨텐츠 → 콘텐츠
    PLAIN_LANGUAGE    공공언어 쉬운 말(틀린 말 아님) 금번 → 이번
    SPELLING_ERROR    맞춤법 오기                   몇일 → 며칠
    DISCRIMINATORY_TERM 차별·비하 표현              학부형 → 학부모
    END_MARK_SPACE    '끝.' 앞 2타                  바랍니다. 끝. → 바랍니다.  끝.
    BUNIM_SPACE       '붙임' 뒤 2타                 붙임 계획서 1부. → 붙임  계획서 1부.
    END_MARK_MISSING  붙임이 있는데 '끝.' 표시가 없음
    AI_EM_DASH        줄표(— – ―)                   쉼표·괄호·가운뎃점으로
    AI_BOLD_OVERUSE   한 줄에 강조(**) 3회 이상(Markdown 원고)
    OLD_LAW_NAME      옛 규정 이름                  행정 효율과 협업 촉진에 관한 규정 → 행정업무의 운영 및 혁신에 관한 규정
문서 전체를 보는 규칙:
    CONSENT_NOTICE_MISSING 개인정보 동의서에 고지 항목이 빠짐(개인정보 보호법 제15조제2항:
                      목적·수집 항목·보유 및 이용 기간·거부 권리와 거부 시 불이익)
.hwpx 를 줄 때만 보는 문서 정보 규칙(행정업무규정 제5조제2항제1호, 2026. 5. 19. 개정):
    DOC_SUMMARY_MISSING  문서 정보 '설명'(문서요지)이 비었음
    DOC_KEYWORD_MISSING  문서 정보 '키워드'가 비었음
표 줄(Markdown `|` 행, .hwpx 표 칸)은 서식 라벨이 많아 쌍점·천원·하이픈 날짜·공공언어 규칙에서 뺀다.

날짜 표기 자동 수정(--hwpx 문서.hwpx --fix 결과.hwpx): 아래 넷만 hp:t 글자 안에서 바꾼 사본을 쓴다.
    '25.12.31.  → 2025. 12. 31.     (2자리 연도, DATE_2DIGIT_YR. 탭·점선 뒤 일정 줄은 그대로)
    '23.7월     → 2023년 7월
    2014.07.10. → 2014. 7. 10.      (온점 뒤 띄움·0 패딩, DATE_NO_SPACE·DATE_ZERO_PAD. 법령 연혁 <개정 …>은 그대로)
    날짜·시각 사이 ~ → ∼ (앞뒤 띄움 없이: 2025. 3. 2.∼3. 6., 09:00∼18:00)
  2자리 연도는 올해+10년까지 20xx, 그보다 크면 19xx 로 읽는다. 한 날짜가 여러 run 에 나뉘어 있으면 못 고친다.
  바꾼 문단은 줄 배치 캐시를 지우고, 결과에 바꾼 곳(fixes: address·before·after)과 drift_check 결과(drift:
  줄이 늘어난 칸·쪽 밀림)를 함께 낸다. 날짜가 길어져 좁은 열에서 두 줄로 꺾이면 drift.grown 에 나온다.
  원본은 덮어쓰지 않는다. 다른 지적은 고치지 않으니 결과를 다시 검수한다.
"""
import argparse
import calendar
import json
import re
import sys

import doc_lines
from hwpx_common import utf8_stdio

_RULES = []


def rule(code, severity, pattern, message, suggest=None, flags=0, check=None, skip_table=False):
    """check(m, line) 가 None 이면 지적하지 않고, 문자열이면 그것을 제안으로 쓴다("" 는 기본 제안)."""
    _RULES.append((code, severity, re.compile(pattern, flags), message, suggest, check, skip_table))


# 낱말표 ---------------------------------------------------------------
# kordoc gongmun-lint.ts 의 낱말표(국립국어원 외래어 표기 용례·다듬은 말·표준국어대사전, 행안부 지침)
LOANWORD_FIXES = [
    ("컨텐츠", "콘텐츠"), ("어플리케이션", "애플리케이션"), ("메세지", "메시지"), ("리더쉽", "리더십"),
    ("워크샵", "워크숍"), ("스케쥴", "스케줄"), ("악세사리", "액세서리"), ("네비게이션", "내비게이션"),
    ("타겟", "타깃"), ("화이팅", "파이팅"), ("비지니스", "비즈니스"), ("프리젠테이션", "프레젠테이션"),
    ("라이센스", "라이선스"), ("캐비넷", "캐비닛"), ("렌트카", "렌터카"), ("플랭카드", "플래카드"),
    ("플랜카드", "플래카드"), ("컨셉", "콘셉트"), ("심볼", "심벌"), ("카달로그", "카탈로그"),
    ("팜플렛", "팸플릿"), ("팜플릿", "팸플릿"), ("리모콘", "리모컨"), ("에어콘", "에어컨"), ("알콜", "알코올"),
    ("발란스", "밸런스"), ("매니아", "마니아"), ("코메디", "코미디"), ("판넬", "패널"), ("앵콜", "앙코르"),
    ("로보트", "로봇"), ("바베큐", "바비큐"), ("부페", "뷔페"), ("초코렛", "초콜릿"), ("카페트", "카펫"),
    ("케잌", "케이크"), ("도너츠", "도넛"), ("슈퍼마켙", "슈퍼마켓"), ("써비스", "서비스"), ("센타", "센터"),
    ("데이타", "데이터"), ("비젼", "비전"), ("디지탈", "디지털"), ("심포지움", "심포지엄"), ("페스티발", "페스티벌"),
    ("레크레이션", "레크리에이션"), ("메카니즘", "메커니즘"), ("매커니즘", "메커니즘"), ("엘레베이터", "엘리베이터"),
    ("블럭", "블록"), ("멤버쉽", "멤버십"), ("마켓팅", "마케팅"), ("샷시", "새시"), ("레포트", "리포트"), ("쇼파", "소파"),
    ("카운셀러", "카운슬러"), ("스티로폴", "스티로폼"), ("악세서리", "액세서리"), ("디렉토리", "디렉터리"),
    ("컨테스트", "콘테스트"), ("로얄티", "로열티"),
]
DISCRIM_FIXES = [
    ("장애자", "장애인"), ("장애우", "장애인"), ("불구자", "장애인"), ("정신박약", "지적장애"), ("정상인", "비장애인"),
    ("편부모", "한부모"), ("결손가정", "한부모가정"), ("미망인", "고인의 배우자"), ("학부형", "학부모"),
    ("불우이웃", "어려운 이웃"), ("유모차", "유아차"), ("저출산", "저출생"), ("잡상인", "이동상인"),
    ("파출부", "가사도우미"), ("청소부", "환경미화원"), ("간호원", "간호사"), ("운전수", "운전기사"),
    ("노가다", "건설노동자"), ("조선족", "중국동포"), ("매매춘", "성매매"), ("사생아", "혼외자"),
    ("벙어리", "언어장애인"), ("절름발이", "지체장애인"), ("애꾸눈", "시각장애인"), ("귀머거리", "청각장애인"),
]
PLAIN_FIXES = [
    ("금번", "이번"), ("금일", "오늘"), ("명일", "내일"), ("작일", "어제"), ("익일", "다음 날"),
    ("금년", "올해"), ("명년", "내년"), ("익월", "다음 달"), ("익년", "다음 해"),
    ("하절기", "여름철"), ("동절기", "겨울철"), ("내방", "방문"), ("송부", "보냄"), ("차기", "다음"), ("제반", "여러"),
    ("금회", "이번"), ("금반", "이번"), ("금월", "이달"), ("금명간", "오늘내일 사이"), ("금후", "앞으로"),
    ("차후", "앞으로"), ("차년도", "다음 연도"), ("작금", "요즈음"), ("견양", "서식"), ("징구", "거두기"),
    ("상신", "올림"), ("요망", "바람"), ("회람", "돌려 보기"), ("시말서", "경위서"), ("연인원", "총인원"),
    ("수범", "모범"), ("시건", "잠금"), ("소정의", "정해진"), ("차제에", "이번 기회에"), ("여타", "그 밖의"),
]
SPELLING_FIXES = [
    ("몇일", "며칠"), ("갯수", "개수"), ("역활", "역할"), ("오랫만에", "오랜만에"), ("웬지", "왠지"),
    ("일일히", "일일이"), ("깨끗히", "깨끗이"), ("틈틈히", "틈틈이"), ("곰곰히", "곰곰이"),
    ("됬습니다", "됐습니다"), ("됬다", "됐다"), ("되요", "돼요"), ("할께요", "할게요"),
    ("인삿말", "인사말"), ("짜집기", "짜깁기"), ("비로서", "비로소"), ("일찌기", "일찍이"), ("더우기", "더욱이"),
    ("애시당초", "애당초"), ("안성마춤", "안성맞춤"), ("통채", "통째"), ("휴계실", "휴게실"), ("휴계소", "휴게소"),
    ("뇌졸증", "뇌졸중"), ("절대절명", "절체절명"), ("윗어른", "웃어른"),
    ("익숙치", "익숙지"), ("넉넉치", "넉넉지"), ("생각컨대", "생각건대"), ("윗층", "위층"), ("윗쪽", "위쪽"),
    ("있읍니다", "있습니다"), ("없읍니다", "없습니다"),
]
TRAILING_JOSA = ["으로의", "으로", "에서", "에게", "까지", "부터", "이나", "과의", "와의", "의", "은", "는", "이", "가",
                 "을", "를", "에", "로", "과", "와", "도", "만"]


def _alternation(fixes):
    return "|".join(sorted((w for w, _ in fixes), key=len, reverse=True))


def _word_re(fixes):
    """낱말 하나를 어절로: 앞에 글자가 붙거나 뒤에 조사 말고 글자가 이어지면 다른 낱말이다."""
    return (r"(?<![가-힣A-Za-z0-9])(?:" + _alternation(fixes) + r")(?=(?:" + "|".join(TRAILING_JOSA)
            + r")?(?![가-힣A-Za-z0-9]))")


def _dict_suggest(fixes):
    table = dict(fixes)
    return lambda m, line: f"{m.group(0)} → {table[m.group(0)]}" if m.group(0) in table else ""


# 계산으로 다시 보는 규칙 --------------------------------------------------
WEEKDAYS = "월화수목금토일"          # calendar.weekday: 월요일 0
DIGITS = "영일이삼사오육칠팔구"
SMALL = ["", "십", "백", "천"]
BIG = ["", "만", "억", "조", "경"]


def hangul_amount(n):
    digits = re.sub(r"\D", "", str(n)).lstrip("0")
    if not digits:
        return "영"
    groups = [digits[max(0, end - 4):end] for end in range(len(digits), 0, -4)][::-1]
    out = ""
    for i, g in enumerate(groups):
        part = "".join(DIGITS[int(d)] + SMALL[3 - k] for k, d in enumerate(g.zfill(4)) if d != "0")
        if part:
            out += part + BIG[len(groups) - 1 - i]
    return out


def hangul_to_number(s):
    nums = {c: i for i, c in enumerate(DIGITS)}
    small = {"십": 10, "백": 100, "천": 1000}
    big = {"만": 10 ** 4, "억": 10 ** 8, "조": 10 ** 12}
    total = section = digit = 0
    for ch in s:
        if ch in nums:
            digit = nums[ch]
        elif ch in small:
            section += (digit or 1) * small[ch]
            digit = 0
        elif ch in big:
            total += ((section + digit) or 1) * big[ch]
            section = digit = 0
        else:
            return None
    return total + section + digit


def _weekday(y, mo, d):
    try:
        return WEEKDAYS[calendar.weekday(y, mo, d)]
    except ValueError:
        return None


def weekday_check(m, line):
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    right = _weekday(y, mo, d)
    if right is None or right == m.group(4):
        return None
    return f"{m.group(0).strip()} → {y}. {mo}. {d}.({right})"


def weekday_range_check(m, line):
    y0, mo0 = int(m.group(1)), int(m.group(2))
    mo = int(m.group(3)) if m.group(3) else mo0
    d = int(m.group(4))
    y = y0 + 1 if mo < mo0 else y0
    right = _weekday(y, mo, d)
    if right is None or right == m.group(5):
        return None
    return f"{f'{mo}. ' if m.group(3) else ''}{d}.({m.group(5)}) → {y}. {mo}. {d}.({right})"


def money_hangul_check(m, line):
    n = int(m.group(1).replace(",", ""))
    h = hangul_to_number(re.sub(r"\s", "", m.group(2)))
    if h is None or h == n:
        return None
    return f"금{m.group(1)}원(금{hangul_amount(n)}원)"


def money_no_hangul_suggest(m, line):
    amount = m.group(0)
    return f"{amount} → {amount}(금{hangul_amount(amount)}원)"


def date_hyphen_suggest(m, line):
    y, mo, d = m.group(0).split("-")
    return f"{m.group(0)} → {y}. {int(mo)}. {int(d)}."


LAW_HISTORY = re.compile(r"(?:<(?:개정|신설|전문개정|전부개정|일부개정|제정)\s*|삭제\s*<|시행일\s*:\s*)$")
SCHEDULE_LEADER = re.compile(r"(?:\t|[.·…‥ㆍ∙]{2,}|[  ]{2,})[  ]*$")


def not_law_history(m, line):
    return None if LAW_HISTORY.search(line[:m.start()]) else ""


def not_schedule_year(m, line):
    return None if SCHEDULE_LEADER.search(line[max(0, m.start() - 40):m.start()]) else ""


def not_calc_line(m, line):
    return None if re.search(r"[×✕]|\s=\s", line) else ""


def blank_date_range(m, line):
    """'( 년 월 일 ~ 년 월 일)' 같은 빈 날짜 칸은 범위 표기가 아니다."""
    if not re.search(r"[∼~～]$", m.group(0)):
        return ""
    before, after = line[max(0, m.start() - 2):m.start()], line[m.end():m.end() + 8]
    if (re.search(r"(?:^|[^\d가-힣A-Za-z])[년월일시분]$", before)
            and re.match(r"[ \t]*[년월일시분](?![\d가-힣A-Za-z])", after)):
        return None
    return ""


def dueum_check(m, line):
    """어두의 '년도·년간…' 만: 숫자·수량 표현 뒤나 서식 기입란의 빈칸 뒤 '년'은 의존 명사다."""
    before = line[:m.start()]
    if re.search(r"[가-힣A-Za-z\d]$", before) or re.search(r"\d[ \t]{1,3}$", before):
        return None
    if re.search(r"(?:^|[^가-힣])몇[ \t]{1,3}$", before):
        return None
    if re.search(r"(?:^|[^가-힣])수[ \t]{1,3}$", before) and re.match(r"년[간차내]", m.group(0)):
        return None
    if re.search(r"[\d십백천만]여[ \t]{1,3}$", before) or re.search(r"[(（>|][ \t]*$", before):
        return None
    if re.search(r"[ \t][ \t]$", before) or re.match(r"[ \t]*(?:</t[dh]>|\|)", line[m.end():]):
        return None
    return ""


# 날짜 ----------------------------------------------------------------
rule("DATE_NO_SPACE", "error", r"\b\d{4}\.\d{1,2}\.\d{1,2}\.?",
     "날짜 온점 뒤에 한 칸씩 띄워야 함", "예) 2025. 1. 6.", check=not_law_history)
rule("DATE_ZERO_PAD", "error", r"\b\d{4}\.\s*0\d\.|\.\s*0\d\.",
     "월·일 앞의 '0'은 표기하지 않음", "예) 2025. 1. 6. (2025. 01. 06. ✕)")
rule("DATE_2DIGIT_YR", "error", r"(?<!\d)['’]\d{2}\.\s*\d",
     "연도는 네 자리로 표기('24 ✕), 탭·점선 뒤 일정 줄은 허용", "예) 2025. 1. 6.", check=not_schedule_year)
rule("DATE_KOREAN", "warning", r"\d{4}\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일",
     "연·월·일 글자 대신 온점(.)을 찍어 표기", "예) 2026. 8. 25.(화)")
rule("DATE_NO_END_DOT", "warning", r"\b\d{4}\.\s\d{1,2}\.\s\d{1,2}(?!\s*[.\d(])(?![차회번호기])",
     "날짜의 '일' 다음에 마침표(.)를 찍어야 함", "예) 2025. 1. 6.")
rule("DATE_HYPHEN", "warning", r"(?<![/=&?#%.\w-])(?:19|20)\d{2}-\d{1,2}-\d{1,2}(?![/\w-])",
     "날짜는 하이픈(-) 대신 온점으로 구분하고 온점 뒤 한 칸 띄움", "예) 2026. 7. 18.",
     check=date_hyphen_suggest, skip_table=True)
# 시간 ----------------------------------------------------------------
rule("TIME_AMPM", "error", r"(오전|오후|아침|밤|낮)\s*\d{1,2}\s*시",
     "24시각제 숫자로 표기(오전/오후 사용 안 함)", "예) 09:00, 15:30")
rule("TIME_24H", "warning", r"(?<!\d)24\s*시(?![각간])",
     "'24시'보다 익일 00:00 또는 '18:00까지' 권장", "예) 18:00")
rule("TIME_COLON_SP", "error", r"\b\d{1,2}\s+:\s*\d{2}\b|\b\d{1,2}:\s+\d{2}\b",
     "시와 분 사이 쌍점은 양쪽을 붙여 씀", "예) 13:20")
# 금액 ----------------------------------------------------------------
# 쉼표 묶음 뒤 천원(359,600천원)·표 칸·산출근거 곱셈 줄의 천원은 예산서 단위 표기다
rule("MONEY_CHEONWON", "error", r"(?<![\d,])\d+\s*천\s*원",
     "금액은 '천원'으로 줄이지 않고 아라비아 숫자로", "예) 345,000원", check=not_calc_line, skip_table=True)
# '금' 앞이 한글이면 계정·낱말 이름(정기적금·외상매출금·미수금·예수금·선급금)이다. '일금'만 금액 표기로 본다
rule("MONEY_GEUM_SP", "warning", r"(?<![가-힣])(?:일)?금\s+\d",
     "'금'과 숫자 사이는 붙여 쓰는 것이 원칙", "예) 금113,560원")
rule("MONEY_HANGUL_MISMATCH", "error",
     r"금\s?(\d[\d,]*)원\s*[(（]\s*(?:금\s*)?([일이삼사오육칠팔구십백천만억조영]+(?:\s+[일이삼사오육칠팔구십백천만억조영]+)*)"
     r"(?:\s*원)?\s*[)）]",
     "병기한 한글 금액이 숫자와 다름", check=money_hangul_check)
rule("MONEY_NO_HANGUL", "warning", r"(?<![가-힣])(?:일)?금\d[\d,]*원(?!\s*[(（])",
     "금액은 숫자 다음 괄호 안에 한글 병기", "예) 금113,560원(금일십일만삼천오백육십원)",
     check=money_no_hangul_suggest)
# 붙임/끝 -------------------------------------------------------------
rule("BUNIM_COLON", "error", r"붙\s*임\s*:",
     "'붙임' 다음에 쌍점(:)을 붙이지 않음(2타 띄움)", "예) 붙임  계획서 1부.")
# 표기 ----------------------------------------------------------------
rule("KKAJI_DUP", "error", r"[∼~～][^\n]{0,20}?까지",
     "물결표(∼)와 '까지'를 함께 쓰지 않음", "예) 2. 20.∼2. 24.")
PARTICLE_END = re.compile(r"(?:[은는이가을를의에과와도로]|및|에서|부터|까지)$")


def _foreign_first(m, line):
    """'자율주행 DRT(수요응답형 버스)'처럼 앞의 우리말 명사가 꾸미는 약어를 풀어 준 것은 병기 순서 문제가 아니다.
    '기관과 MOU(업무협약)'처럼 앞말이 조사로 끝나면 지적한다."""
    before = re.search(r"([가-힣]+) $", line[:m.start()])
    return None if before and not PARTICLE_END.search(before.group(1)) else ""


rule("FOREIGN_FIRST", "warning", r"\b[A-Z]{2,5}\s*\([가-힣]",
     "한글을 먼저 쓰고 괄호 안에 외국어를 병기", "예) 업무 협약(MOU)", check=_foreign_first)
# 'http://' 의 '://' 는 쌍점 규칙 대상이 아니다. 표 칸은 '성 명 :' 같은 서식 라벨이라 뺀다.
# '○○:○○' 은 채울 시각 자리표시다.
rule("COLON_SPACE", "warning", r"\S\s+:(?!//)|(?<!○)\S:(?!//)[^\s\d/<*_○]",
     "쌍점은 앞말에 붙이고 뒤는 한 칸 띄움", "예) 원장: 김갑동", skip_table=True)
rule("RANGE_DASH", "warning",
     r"\d{2,4}\.\s*\d{1,2}\.\s*\d{1,2}\.?\s*[-–—]\s*(?:\d{2,4}\.\s*)?\d{1,2}\.\s*\d{1,2}\.?"
     r"|(?<![\d:])\d{1,2}:\d{2}\s*[-–—]\s*\d{1,2}:\d{2}(?![\d:])",
     "기간·시각 범위는 물결표(∼)로", "예) 2026. 3. 1.∼6. 30., 14:00∼16:00")
rule("WEEKDAY_MISMATCH", "error", r"(?<![\d.])(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.?\s*\(([월화수목금토일])\)",
     "날짜와 요일이 맞지 않음", check=weekday_check)
rule("WEEKDAY_MISMATCH", "error",
     r"(?<![\d.])(\d{4})\.\s*(\d{1,2})\.\s*\d{1,2}\.?\s*\([월화수목금토일]\)\s*[∼~～\-–]\s*(?!\d{4}\.)"
     r"(?:(\d{1,2})\.\s*)?(\d{1,2})\.?\s*\(([월화수목금토일])\)",
     "기간 끝 날짜와 요일이 맞지 않음(연도는 앞 날짜)", check=weekday_range_check)
rule("TILDE_SPACE", "warning", r"(?<=[\d.)일월년시분’'])[ \t]+[∼~～]|[∼~～][ \t]+(?=[\d'’])",
     "물결표(∼) 앞뒤는 붙여 씀", "예) 2. 20.∼2. 24., 09:00∼18:00", check=blank_date_range)
rule("DUEUM_ERROR", "warning", r"년(?:도별|도|간|말|초|차|세|내)(?![가-힣])",
     "어두의 '년'은 두음법칙에 따라 '연'으로 적음", "예) 연도, 연간, 연말, 연초", check=dueum_check)
rule("LOANWORD_ERROR", "warning", _alternation(LOANWORD_FIXES),
     "외래어 표기법에 맞지 않는 표기", check=_dict_suggest(LOANWORD_FIXES))
rule("PLAIN_LANGUAGE", "warning", _word_re(PLAIN_FIXES),
     "공공언어 쉬운 말로 바꿔 쓰기 권장(틀린 말은 아님)", check=_dict_suggest(PLAIN_FIXES), skip_table=True)
rule("SPELLING_ERROR", "warning", _word_re(SPELLING_FIXES), "맞춤법 오기", check=_dict_suggest(SPELLING_FIXES))
rule("DISCRIMINATORY_TERM", "warning", _alternation(DISCRIM_FIXES),
     "차별·비하 표현은 순화어로", check=_dict_suggest(DISCRIM_FIXES))
# '끝.'·붙임 2타: 공백 개수를 보므로 공백을 접지 않은 원문에서만 맞다(.hwpx 도 문단 공백을 그대로 읽는다)
rule("END_MARK_SPACE", "warning", r"(?<=\.)(?:[ \t　]?|[ \t　]{3,})끝\.[ \t　]*$",
     "'끝.'은 앞 글 마침표에서 2타 띄움", "예) …바랍니다.  끝.")
rule("BUNIM_SPACE", "warning",
     r"^[ \t　]*붙임(?:[ \t　]|[ \t　]{3,})(?=[^ \t　:：])"
     r"(?=.*(?<!\d)\d+\s*부\.(?:[ \t　]*끝\.)?[ \t　]*$)",
     "'붙임' 뒤는 2타 띄움", "예) 붙임  계획서 1부.  끝.")


def _dash(m, line):
    """줄머리의 '– '(보도자료 부제 등)는 글머리 기호라 지적하지 않는다. 표 칸 안의 줄바꿈은 <br> 로 온다."""
    bullet = line[m.end():m.end() + 1].isspace() and re.search(r"(?:^|\||<br>)\s*$", line[:m.start()])
    return None if bullet else ""


rule("AI_EM_DASH", "warning", r"[—–―]",
     "줄표(— – ―)는 공문서 표기 관행에 맞지 않음(생성형 AI 문체 흔적)", "쉼표·괄호·가운뎃점(·)으로 풀어쓰기", check=_dash)
rule("AI_BOLD_OVERUSE", "warning", r"(?:\*\*[^*\n]+\*\*[^*\n]*){3}",
     "한 줄에 강조(**) 3회 이상: 강조 남발은 생성형 AI 문체 흔적", "리드어·핵심 수치 한 곳만 강조")
# 옛 규정 이름: 사무관리규정(~2011) → 행정업무의 효율적 운영에 관한 규정(~2016)
# → 행정 효율과 협업 촉진에 관한 규정(~2023) → 행정업무의 운영 및 혁신에 관한 규정(현행)
OLD_LAW_NEW = "행정업무의 운영 및 혁신에 관한 규정"


def _old_law_suggest(m, line):
    rest = line[m.end():m.end() + 12]
    tail = " 시행규칙" if re.match(r"\s*시행규칙", rest) else ""
    return f"「{OLD_LAW_NEW}{tail}」(현행 이름)"


rule("OLD_LAW_NAME", "warning",
     r"사무관리\s*규정|행정\s*효율과\s*협업\s*촉진에\s*관한\s*규정|행정업무의\s*효율적\s*운영에\s*관한\s*규정",
     "옛 규정 이름: 지금은 「행정업무의 운영 및 혁신에 관한 규정」", check=_old_law_suggest)


def extract_lines(hwpx_path):
    """문단마다 한 줄, 표는 `| 칸 |` 줄. 공백 개수('끝.'·붙임 2타)를 보려고 공백을 접지 않는다."""
    return doc_lines.hwpx_lines(hwpx_path, keep_spaces=True)


def extract_text(hwpx_path):
    return "\n".join(extract_lines(hwpx_path))


# 개인정보 수집·이용 동의서: 「개인정보 보호법」 제15조제2항 고지 4항목
CONSENT_DOC = re.compile(r"개인정보.{0,20}(수집|이용|제공).{0,20}동의|동의서")
CONSENT_ITEMS = [
    ("수집·이용 목적", r"목적"),
    ("수집 항목", r"(수집|제공|처리)(하는)?\s*(개인정보\s*)?항목|개인정보\s*항목"),
    ("보유 및 이용 기간", r"보유\s*(및|·|,)?\s*이용\s*기간|보유\s*기간|이용\s*기간"),
    ("동의를 거부할 권리", r"거부할\s*권리|동의하지\s*않을\s*권리|거부\s*권리"),
    ("동의 거부 시 불이익", r"불이익|제한(됩|될|됨|된다)"),
]


def consent_findings(text, nlines=0):
    """개인정보 동의서로 보이면 고지 4항목(제15조제2항제1호∼제4호)이 다 있는지 본다."""
    if "개인정보" not in text or not CONSENT_DOC.search(text):
        return []
    out = []
    for name, pat in CONSENT_ITEMS:
        if not re.search(pat, text):
            out.append({"line": nlines, "match": name, "rule": "CONSENT_NOTICE_MISSING", "severity": "warning",
                        "scope": "document",
                        "message": f"개인정보 동의서에 '{name}' 고지가 없음(「개인정보 보호법」 제15조제2항)",
                        "suggest": "목적·항목·보유 및 이용 기간·거부 권리와 거부 시 불이익을 모두 적기 "
                                   "(서식 예: examples/forms/consent.json)"})
    return out


def lint_text(text):
    findings = []
    lines = text.splitlines()
    for i, line, skip in doc_lines.fenced(lines):
        if skip:
            continue
        table_line = line.lstrip().startswith("|")
        for code, severity, rx, message, suggest, check, skip_table in _RULES:
            if skip_table and table_line:
                continue
            for m in rx.finditer(line):
                fix = suggest
                if check is not None:
                    checked = check(m, line)
                    if checked is None:
                        continue
                    fix = checked or suggest
                findings.append({
                    "line": i, "match": m.group(0).strip() or m.group(0), "rule": code,
                    "severity": severity, "message": message, "suggest": fix,
                })
    if (re.search(r"^\s*붙\s*임(?![가-힣])", text, re.M)
            and not re.search(r"끝\.[ \t　]*$", text, re.M)):
        findings.append({"line": len(lines), "match": "붙임", "rule": "END_MARK_MISSING",
                         "severity": "warning", "message": "붙임 표시 뒤에 '끝.' 표시가 없음",
                         "suggest": "예) 붙임  계획서 1부.  끝."})
    findings += consent_findings(text, len(lines))
    sev = {}
    for f in findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    return {"findings": findings,
            "summary": {"total": len(findings), **sev,
                        "ok": sev.get("error", 0) == 0}}


def doc_info_findings(hwpx_path):
    """문서요지·키워드가 문서 정보에 있는지(행정업무규정 제5조제2항제1호)."""
    from hwpx_common import read_doc_info
    try:
        info = read_doc_info(hwpx_path)
    except (OSError, KeyError, ValueError):
        return []
    out = []
    law = "「행정업무의 운영 및 혁신에 관한 규정」 제5조제2항제1호: 문서요지와 키워드를 포함하여 작성"
    if not info["summary"]:
        out.append({"line": 0, "match": "문서 정보 '설명'", "rule": "DOC_SUMMARY_MISSING", "severity": "warning", "scope": "document",
                    "message": "문서요지가 문서 정보에 없음. " + law,
                    "suggest": "make_hwpx_blocks 명세 \"summary\" 또는 --summary, build_hwpx.py --summary"})
    if not info["keywords"]:
        out.append({"line": 0, "match": "문서 정보 '키워드'", "rule": "DOC_KEYWORD_MISSING", "severity": "warning", "scope": "document",
                    "message": "키워드가 문서 정보에 없음. " + law,
                    "suggest": "명세 \"keywords\": [\"…\", \"…\"] 또는 --keywords 가,나"})
    return out


# ---- 날짜 표기 자동 수정(--fix) ----------------------------------------------------------
_YY_DATE = re.compile(r"(?<![\d\w])['’](\d{2})\.\s*(\d{1,2})\.\s*(\d{1,2})(\.?)")
_YY_MONTH = re.compile(r"(?<![\d\w])['’](\d{2})\.\s*(\d{1,2})\s*월")
_FULL_DATE = re.compile(r"(?<![\d.])((?:19|20)\d{2})\.\s*(\d{1,2})\.\s*(\d{1,2})(\.?)(?!\.?\d)")
_DATE_TILDE = re.compile(r"(\d\.|\d:\d\d|\([월화수목금토일]\))([ \t]*[~～∼][ \t]*)"
                         r"(?=\d{1,4}\.\s*\d|\d{1,2}:\d{2}|['’]\d{2}\.)")


def _century(yy):
    import datetime
    y = 2000 + int(yy)
    return y if y <= datetime.date.today().year + 10 else y - 100


def _end_dot(text, end, had_dot):
    """날짜 끝 마침표: 있던 것은 두고, 없으면 뒤가 숫자·온점·차·회·번·호·기가 아닐 때만 붙인다."""
    if had_dot:
        return "."
    return "" if re.match(r"\s*[.\d]|[차회번호기]", text[end:]) else "."


def fix_dates(text):
    """한 글 조각의 날짜 표기를 고친다. (고친 글, [(전, 후)])."""
    fixes = []

    def sub(rx, make, check=None):
        nonlocal text
        out, last = [], 0
        for m in rx.finditer(text):
            if check is not None and check(m, text) is None:
                continue
            new = make(m)
            if new != m.group(0):
                fixes.append((m.group(0), new))
                out.append(text[last:m.start()] + new)
                last = m.end()
        text = "".join(out) + text[last:]

    sub(_YY_MONTH, lambda m: f"{_century(m.group(1))}년 {int(m.group(2))}월", not_schedule_year)
    sub(_YY_DATE, lambda m: f"{_century(m.group(1))}. {int(m.group(2))}. {int(m.group(3))}"
        + _end_dot(text, m.end(), m.group(4)), not_schedule_year)
    sub(_FULL_DATE, lambda m: f"{m.group(1)}. {int(m.group(2))}. {int(m.group(3))}"
        + _end_dot(text, m.end(), m.group(4)), not_law_history)
    sub(_DATE_TILDE, lambda m: m.group(1) + "∼")
    return text, fixes


def fix_hwpx(src, out):
    """날짜 표기를 고친 사본을 out 에 쓴다. {"output", "fixes", "drift"}."""
    import os
    from fill_cells_hwpx import walk
    from hwpx_edit import Package, Q, drop_lineseg
    if os.path.realpath(src) == os.path.realpath(out):
        sys.exit("원본은 덮어쓰지 않습니다. --fix 에 다른 파일 이름을 주세요.")
    pkg = Package(src)
    fixes = []
    for si, name in enumerate(pkg.sections()):
        root = pkg.tree(name)
        entries = []
        walk(root, f"S{si}", entries)
        where = {}
        for addr, node in entries:
            for p in (node if isinstance(node, list) else [node]):
                where.setdefault(p, addr)
        parents = {c: par for par in root.iter() for c in par}
        changed_ps = set()
        for t in list(root.iter(Q("t"))):
            pieces = [(t, "text")] + [(ch, "tail") for ch in t]
            local = []
            for el, attr in pieces:
                value = getattr(el, attr)
                if not value:
                    continue
                new, found = fix_dates(value)
                if found:
                    setattr(el, attr, new)
                    local += found
            if not local:
                continue
            node = parents.get(t)
            while node is not None and node not in where:
                node = parents.get(node)
            p = parents.get(t)
            while p is not None and p.tag != Q("p"):
                p = parents.get(p)
            if p is not None:
                changed_ps.add(p)
            addr = where.get(node, f"S{si}")
            fixes += [{"address": addr, "before": a, "after": b} for a, b in local]
        if changed_ps:
            for p in changed_ps:
                drop_lineseg(p)
            pkg.touch(name)
            pkg.text_only.add(name)
    pkg.text_attrs = False
    report = {"output": os.path.abspath(out), "saved": False, "fixes": fixes}
    if fixes:
        pkg.save(out)
        report["saved"] = True
        try:
            import drift_check
            drift = drift_check.compare(src, out)
            report["drift"] = {k: drift.get(k) for k in ("ok", "grown", "total_added_mm", "page_spill")}
            if drift.get("grown"):
                report["drift_hint"] = ("날짜가 길어져 줄이 늘어난 칸·문단이 있습니다(drift.grown). 좁은 열이면 "
                                        "qa_hwpx.py 결과.hwpx --render out/ 으로 보고 열 너비를 넓히세요.")
        except Exception as e:      # 어림 도구가 못 읽는 문서여도 수정본은 그대로 낸다
            report["drift"] = {"error": f"{type(e).__name__}: {e}"}
    pkg.close()
    return report


def main():
    ap = argparse.ArgumentParser(description="공문서 작성법 자동 검수기(2025 편람)")
    ap.add_argument("--hwpx", help=".hwpx 파일에서 본문 추출 후 검수")
    ap.add_argument("--file", help="텍스트 파일 검수")
    ap.add_argument("--format", choices=["json", "text"], default="json")
    ap.add_argument("--json", action="store_true", help="--format json 과 같다(다른 검수기와 맞춤)")
    ap.add_argument("--fix", metavar="결과.hwpx",
                    help="--hwpx 와 함께: 날짜 표기('25.12.31.·'23.7월·2014.07.10.·날짜 사이 ~)를 고친 사본을 쓴다")
    args = ap.parse_args()
    if args.fix:
        if not args.hwpx:
            ap.error("--fix 는 --hwpx 와 함께 씁니다")
        report = fix_hwpx(args.hwpx, args.fix)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        sys.exit(0)
    if args.json:
        args.format = "json"

    addrs = None
    if args.hwpx:
        lines, addrs = doc_lines.hwpx_lines_with_addresses(args.hwpx, keep_spaces=True)
        text = "\n".join(lines)
    elif args.file:
        text = open(args.file, encoding="utf-8").read()
    else:
        text = sys.stdin.read()

    result = lint_text(text)
    if addrs is not None:   # .hwpx: 지적마다 문단·표 칸 주소(para_hwpx.py --list·fill_cells_hwpx.py inspect 와 같은 꼴)
        doc_lines.add_addresses([f for f in result["findings"] if f.get("scope") != "document"], addrs)
    if args.hwpx:
        extra = doc_info_findings(args.hwpx)
        result["findings"] = extra + result["findings"]
        for f in extra:
            result["summary"]["total"] += 1
            result["summary"][f["severity"]] = result["summary"].get(f["severity"], 0) + 1
    if args.format == "text":
        s = result["summary"]
        print(f"검수 결과: 위반 {s['total']}건 (error {s.get('error',0)}, warning {s.get('warning',0)})")
        for f in result["findings"]:
            print(f"  L{f['line']} [{f['severity']}] {f['rule']}: \"{f['match']}\" — {f['message']}"
                  + (f" → {f['suggest']}" if f['suggest'] else "") + doc_lines.address_suffix(f))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["summary"]["ok"] else 1)


if __name__ == "__main__":
    utf8_stdio()
    main()
