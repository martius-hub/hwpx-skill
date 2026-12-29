"""사람 이름·주소를 찾는 규칙 (표준 라이브러리만 사용). pii_rules.py가 rules에 name·address가 있을 때 쓴다.

kordoc(MIT) src/redact-name-address.ts를 옮겼다. 번호와 달리 모양만으로는 가려낼 수 없어서 문맥이 없으면
잡지 않는다(정밀도 먼저).
- 주소: 시·도·시·군·구 사전으로 시작해 도로명+건물번호, 동·리+번지, 동+건물 이름+N동 N호로 끝나야 한다.
  "창녕군 길곡면 전역"처럼 행정구역만 있는 글은 주소가 아니다. 시·도·시·군·구는 남기고 읍·면·동·도로명부터
  가린다. "주소:"·"소재지" 같은 이름표 뒤면 행정구역 없이도 잡는다.
- 이름: 성씨 사전 + 문맥. 문맥은 이름표("성명:"·표 머리칸 "성명"), 당사자 역할어(신청인·보호자 …), 호칭(씨·님),
  직함(앞·뒤), 연락처 괄호, 나이·성별 괄호, 나열("A, B, C 등"), 회의록 화자 표지다. 성은 남기고 이름 글자만
  가린다(홍●●). "이수아는 거래처 대표에게 …"처럼 문맥 없는 맨 이름은 잡지 않는다.

정규식은 kordoc 원본을 거의 그대로 옮겼다. 파이썬 re는 길이가 바뀌는 뒤보기를 못 해서 그 부분만 검사
함수로 옮겼고, 원본의 HTML·마크다운 표 칸 문맥은 redact_hwpx.py가 주는 '왼쪽 칸 | 이 칸 | 오른쪽 칸'
글과 머리칸(header)으로 대신한다.
"""
import re


def _alt(words):
    return "|".join(sorted(words, key=len, reverse=True))


def _spaced(words):
    """균등 배분으로 띄어 쓴 이름표("성 명") — 글자 사이 빈칸 하나 허용."""
    return _alt([r"\s?".join(w) for w in words])


def _py(rx):
    """kordoc 정규식의 (?<이름>...)을 파이썬 (?P<이름>...)으로."""
    return re.sub(r"\(\?<(?![=!])", "(?P<", rx)


# ─── 주소: 행정구역 사전 (2026-08 행정구역 + 옛 이름) ─────────────────────────

SIDO = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "강원도", "충청북도", "충청남도", "전북특별자치도", "전라북도", "전라남도", "경상북도",
    "경상남도", "제주특별자치도", "제주도", "전남광주통합특별시",
    "서울시", "부산시", "대구시", "인천시", "광주시", "대전시", "울산시", "세종시",
    "서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북",
    "경남", "제주",
]
SIGUNGU = [
    "종로구", "중구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구", "도봉구", "노원구", "은평구",
    "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구", "영등포구", "동작구", "관악구", "서초구", "강남구", "송파구",
    "강동구",
    "서구", "동구", "남구", "북구", "영도구", "부산진구", "동래구", "해운대구", "사하구", "금정구", "연제구", "수영구", "사상구",
    "기장군", "수성구", "달서구", "달성군", "군위군",
    "제물포구", "영종구", "미추홀구", "연수구", "남동구", "부평구", "계양구", "서해구", "검단구", "강화군", "옹진군",
    "광산구", "유성구", "대덕구", "울주군",
    "수원시", "성남시", "의정부시", "안양시", "광명시", "평택시", "동두천시", "안산시", "고양시", "과천시", "구리시", "남양주시",
    "오산시", "시흥시", "군포시", "의왕시", "하남시", "용인시", "파주시", "이천시", "안성시", "김포시", "화성시", "광주시", "양주시",
    "포천시", "여주시", "부천시", "연천군", "가평군", "양평군", "여주군",
    "장안구", "권선구", "팔달구", "영통구", "수정구", "중원구", "분당구", "만안구", "동안구", "상록구", "단원구", "덕양구",
    "일산동구", "일산서구", "처인구", "기흥구", "수지구", "효행구", "만세구", "동탄구", "병점구", "원미구", "소사구", "오정구",
    "춘천시", "원주시", "강릉시", "동해시", "태백시", "속초시", "삼척시", "홍천군", "횡성군", "영월군", "평창군", "정선군",
    "철원군", "화천군", "양구군", "인제군", "고성군", "양양군",
    "충주시", "제천시", "청주시", "보은군", "옥천군", "영동군", "진천군", "괴산군", "음성군", "단양군", "증평군", "청원군",
    "상당구", "서원구", "흥덕구", "청원구",
    "천안시", "공주시", "보령시", "아산시", "서산시", "논산시", "계룡시", "당진시", "금산군", "부여군", "서천군", "청양군",
    "홍성군", "예산군", "태안군", "당진군", "연기군", "동남구", "서북구",
    "전주시", "군산시", "익산시", "정읍시", "남원시", "김제시", "완주군", "진안군", "무주군", "장수군", "임실군", "순창군",
    "고창군", "부안군", "완산구", "덕진구",
    "목포시", "여수시", "순천시", "나주시", "광양시", "담양군", "곡성군", "구례군", "고흥군", "보성군", "화순군", "장흥군",
    "강진군", "해남군", "영암군", "무안군", "함평군", "영광군", "장성군", "완도군", "진도군", "신안군",
    "포항시", "경주시", "김천시", "안동시", "구미시", "영주시", "영천시", "상주시", "문경시", "경산시", "의성군", "청송군",
    "영양군", "영덕군", "청도군", "고령군", "성주군", "칠곡군", "예천군", "봉화군", "울진군", "울릉군",
    "창원시", "진주시", "통영시", "사천시", "김해시", "밀양시", "거제시", "양산시", "의령군", "함안군", "창녕군", "남해군",
    "하동군", "산청군", "함양군", "거창군", "합천군", "의창구", "성산구", "마산합포구", "마산회원구", "진해구", "마산시", "진해시",
    "제주시", "서귀포시", "세종시",
]

REGION = (rf"(?:(?:{_alt(SIDO)})(?:\s{{0,2}}(?:{_alt(SIGUNGU)})){{0,2}}"
          rf"|(?:{_alt(SIGUNGU)})(?:\s{{0,2}}(?:{_alt(SIGUNGU)}))?)")
EUPMYEON = r"[가-힣]{1,4}(?:읍|면)"
DONGRI = r"[가-힣]{1,6}(?:\d{0,2}(?:동|리)|\d{1,2}가|(?:동|로)\s[1-9]가)"
ROAD = (r"(?:\d{1,2}[·.]\d{1,2}[가-힣]{0,6}|[가-힣]{1,10}\s\d{1,3}|[가-힣0-9]{1,15})(?<!으)(?:로|길)"
        r"(?:\s\d{1,4}(?:번[가-힣]?|[가-힣])?길)?")
# 쉼표 뒤 "동-호" 줄임: "자양로 117, 101-1004". 둘째 수가 서너 자리이고 줄·칸 끝이나 문장부호 앞일 때만
SHORT_NO = r"(?!(?:19|20)\d\d-)\d{1,4}-\d{3,4}(?!\d)(?!-\d)(?![.,]\d)"
UNIT_SHORT = rf"\s?,\s?{SHORT_NO}(?=\s*(?:$|[\n|<.,;)\]☎☏]|\([가-힣]))"
# "동성로2가 12-3" 의 가는 조사가 아니라 법정동 이름, "2가지" 는 세는 말
ADDR_END = (rf"(?![0-9])(?!-\d)(?:(?![.,]\d)|(?<=\d\d)(?!,\d+-\d*00(?!\d))(?={UNIT_SHORT}))(?!가(?:지|구|량|닥|\s\d))"
            r"(?![%％㎡㎞㎝㎜㏊℃°])(?=$|[^가-힣A-Za-z]|(?:에서|에게|에|의|은|는|이|가|을|를|"
            r"와|과|로|으로|까지|부터|번지|입니다|이다|이며|이고|외|일대|일원|부근|인근|소재|주변|내|앞|옆|쪽))")
# 홀로 적힌 호·층 뒤에 오면 주소가 아닌 말: "2호 서식", "300호 규모"
NOT_UNIT = (r"(?!\s{0,2}(?:안건|서식|의안|법안|별지|별표|양식|공고|사건|처분|문서|증거|규모|건물|높이|이상|이하|미만|초과|내외|정도|가량)"
            r"(?:의|을|를|은|는|이|가|에|와|과|로|으로)?(?![가-힣]))")
UNIT_HO = r"(?:제\s?)?\d{1,5}(?:-\d{1,4})?호"
UNIT_FLOOR = r"(?:지하\s?|B)?\d{1,3}층"
UNIT_DONG = r"(?:제\s?)?(?:\d{1,4}|[가나다라마바사아자차카타파하A-Z])동"
TAIL_END = r"(?![.,]\d)(?=\s*(?:$|[\n|<.,;)\]☎☏]))"
# 참고항목 괄호 뒤 상세주소: "(자양동, 광진아파트) 101동 1004호", "(자양동) 5층", "(자양동) 101-1004"
REF_DETAIL = (rf"(?:\s{{0,2}}(?:,\s?)?(?:(?:{UNIT_DONG}\s?(?:{UNIT_FLOOR}\s?)?|{UNIT_FLOOR}\s?){UNIT_HO}{ADDR_END}"
              rf"|(?:{UNIT_DONG}\s?{UNIT_FLOOR}|{UNIT_FLOOR}|{UNIT_HO}){ADDR_END}{NOT_UNIT}|\d{{1,4}}동{TAIL_END})"
              rf"|{UNIT_SHORT}|\s{{1,2}}{SHORT_NO}{TAIL_END})?")
DETAIL = (r"(?:(?:\s?,\s?|\s)(?:[가-힣A-Za-z0-9]{1,20}\s){0,2}(?:제|지하|B)?\s?\d{1,5}(?:-\d{1,4})?(?:호|층)"
          + ADDR_END + "|" + UNIT_SHORT + ")?")
BLDG = r"(?:지하\s?)?\d{1,5}(?:-\d{1,5})?"
LOT = r"(?:산\s?)?\d{1,5}(?:-\d{1,5})?(?:\s?번지)?"
ADDR_LABEL = _spaced(["주소", "주소지", "현주소", "거주지", "소재지", "본점", "사업장", "영업소", "위치"])
REF_NOUN = _alt(["이동", "활동", "운동", "행동", "변동", "협동", "공동", "자동", "작동", "연동", "가동", "출동", "발동",
                 "노동", "감동", "소동", "파동", "진동", "기동", "유동", "부동", "합동", "관리", "처리", "정리", "수리", "원리",
                 "논리", "거리", "무리", "요리", "자리", "경리", "심리", "윤리", "진리", "권리", "편리", "합리", "대리", "총리"])
REF = rf"\s?\((?!(?:{REF_NOUN})[),])[가-힣]{{1,6}}(?:\d{{0,2}}(?:동|리)|\d{{1,2}}가)(?:,\s?[^)]{{1,30}})?\)"
REF_OPT = rf"(?:{REF}{REF_DETAIL})?"
CELL = r"\s*\|\s*"       # 왼쪽 칸 | 이 칸 (redact_hwpx.py가 이어 붙인다)

# 열 머리글이 이것이면 칸이 주소인 자리 ("주소", "주 소", "사업장 소재지", "주소(도로명)")
ADDR_HEADER_RE = re.compile(rf"^\s*(?:(?:자택|사업장|본점|시설|도로명|지번|현)\s?)?(?:{_spaced(['주소', '주소지', '거주지', '소재지'])})"
                            r"(?:\s*[(（][^)）]*[)）])?\s*$")
PLACEHOLDER_NO = re.compile(r"(?<![\d-])0+(?![\d])")


# 「로」 로 끝나지만 도로명이 아닌 낱말과, 수 뒤에 띄어 쓴 세는 말: "광진구 새로 3 개 사업을", "광진구 능동로 4 곳 정비"
NOT_ROAD = set("새로 별도로 따로 바로 주로 도로 대로 통로 경로 선로 항로 진로 가로 세로 위로 아래로 실제로 대체로 절대로 스스로 "
               "등산로 산책로 진입로 보행로 골목길 그대로 계획대로 예정대로 순서대로 차례대로 원안대로 규정대로 절차대로 종전대로 "
               "원래대로 기존대로 월별로 연도별로 분기별로 부서별로 기관별로 동별로 구별로 지역별로 구간별로 개별로".split())
COUNTED_AFTER = re.compile(
    r"[ \t]{1,2}(?:(?:개소|개월|개년|개|명|건|회|곳|차|가지|종|권|편)(?:씩|을|를|은|는|에|으로|이상|이하|이내|정도|가량|내외|미만|초과|"
    r"까지|부터)?(?![가-힣])(?![ \t]{1,4}[가-힣](?![가-힣]))|(?:km|cm|mm|m|ha|㎞|㎝|㎜|㎡|㏊|%)(?![A-Za-z]))")
ROAD_NO = re.compile(r"(?:^|\s)([가-힣]+(?:로|길))\s{0,2}(\d{1,5}(?:-\d{1,5})?)$")
FULL_REGION = re.compile(rf"(?:{_alt(SIDO)})\s{{0,2}}(?:{_alt(SIGUNGU)})")


def _counted(m):
    """행정구역 뒤 "낱말 + 수" 가 도로명 주소가 아니라 세는 글인가. 시·도와 시·군·구를 다 적었고 번호에서 줄이 끝나면 주소로 둔다."""
    road = ROAD_NO.search(m.group("rest"))
    if not road:
        return False
    full, after = FULL_REGION.match(m.group("region")), m.string[m.end():m.end() + 24]
    if road.group(1) in NOT_ROAD:
        return not full or not re.match(r"\s*(?:$|[\n|<,(])", after)
    return not full and len(road.group(2)) <= 2 and bool(COUNTED_AFTER.match(after))


def _real_number(m, _ctx):
    return not PLACEHOLDER_NO.search(m.group("rest") or "") and not ("region" in m.re.groupindex and _counted(m))


# (정규식, 스팬 그룹, 가릴 그룹들, 검사)
ADDRESS_VARIANTS = [
    # 도로명 주소 — 읍·면, 동·리 뒤도, 참고항목까지
    (rf"(?<![가-힣])(?<region>{REGION})\s{{1,2}}(?<rest>(?:{EUPMYEON}\s{{1,2}})?(?:{DONGRI}\s{{1,2}})?{ROAD}\s{{0,2}}"
     rf"{BLDG}{ADDR_END}{DETAIL}{REF_OPT})", None, ["rest"], _real_number),
    # 읍 뒤 도로명 (시·군 없이) — "청양읍 칠갑산로 1200"
    (rf"(?<![가-힣])(?<rest>[가-힣]{{1,4}}읍\s{{1,2}}{ROAD}\s{{0,2}}{BLDG}{ADDR_END}{DETAIL}{REF_OPT})",
     "rest", ["rest"], _real_number),
    # 도로명 + 건물번호 + 참고항목 — "도봉로 1234(쌍문동)"
    (rf"(?<![가-힣0-9·.])(?<rest>{ROAD}\s{{0,2}}{BLDG}{ADDR_END}{DETAIL}{REF}{REF_DETAIL})", "rest", ["rest"], _real_number),
    # 지번 주소 (동·리 + 번지)
    (rf"(?<![가-힣])(?<region>{REGION})\s{{1,2}}(?<rest>(?:{EUPMYEON}\s{{1,2}})?{DONGRI}\s{{1,2}}{LOT}{ADDR_END}{DETAIL})",
     None, ["rest"], _real_number),
    # 동 + 건물 이름 + N동 N호
    (rf"(?<![가-힣])(?<region>{REGION})\s{{1,2}}(?<rest>(?:{EUPMYEON}\s{{1,2}})?{DONGRI}\s{{1,2}}"
     rf"(?:[가-힣A-Za-z0-9]{{2,20}}\s)?\d{{1,4}}동\s?\d{{1,5}}호{ADDR_END})", None, ["rest"], _real_number),
    # 주소 열의 칸 — 명단은 관할이 뻔해 시·군·구 없이 "아차산로 400, 101동 202호"·"구월동 1138" 로 적는다
    (rf"(?:^|\|)\s*(?:[(（\[]?\d{{5}}[)）\]]?\s{{1,2}})?(?<rest>(?:{EUPMYEON}\s{{1,2}})?(?:{ROAD}\s{{0,2}}{BLDG}|"
     rf"{DONGRI}\s{{1,2}}{LOT}){ADDR_END}{DETAIL}{REF_OPT})", "rest", ["rest"],
     lambda m, c: bool(ADDR_HEADER_RE.match(c.get("header") or "")) and _real_number(m, c)),
    # 이름표 뒤 — "주소: 자양로 117", "소재지 구월동 1138", 표 칸 "위 치 | 해변길 77(서정동)"
    (rf"(?:{ADDR_LABEL})(?:\s{{0,2}}[:：]?\s{{0,2}}|{CELL})(?<rest>(?:{EUPMYEON}\s{{1,2}})?(?:{ROAD}\s{{0,2}}{BLDG}|"
     rf"{DONGRI}\s{{1,2}}{LOT}){ADDR_END}{DETAIL}{REF_OPT})", "rest", ["rest"], _real_number),
]

# ─── 이름: 성씨·조사·역할어·직함 사전 ─────────────────────────

DOUBLE_SURNAMES = ["남궁", "황보", "제갈", "선우", "독고", "사공", "서문", "동방"]
COMMON_SURNAMES = "김이박최정강조윤장임한오서신권황안송전홍유고문양손배백허남심노하곽성차주우구민류나진지엄채원천방공현함변염여추도소석선설마길연위표명"
RARE_SURNAMES = "기반라왕금옥육인맹제모탁국어은편용예경봉복태목형피두감음빈동온호범좌팽승간갈단견당화창옹평빙리"
ALL_SURNAMES = COMMON_SURNAMES + RARE_SURNAMES

PARTICLE_ALWAYS = [
    "에게서", "께서는", "께서도", "께서", "에게는", "에게도", "에게", "한테", "으로서", "으로써", "으로", "로서", "로써",
    "이라고", "이라는", "이라며", "이랑", "이며", "이고", "이다", "이었", "였다", "입니다", "라고", "라는",
    "에서", "부터", "까지", "처럼", "보다", "조차", "마저", "밖에", "에는", "에도", "와는", "과는", "와의", "과의", "의",
    "을", "를", "는", "와", "과", "께", "에", "로", "만", "가", "도", "랑",
]
PARTICLE_COND = ["은", "이", "나"]
P_ALL = _alt(PARTICLE_ALWAYS + PARTICLE_COND)
P_ALWAYS = _alt(PARTICLE_ALWAYS)
NOT_NAME_FINAL = "의을를는와과에께로으된다받들했면해없있며"


def hangul_name(surnames, tail):
    return (rf"(?:(?<dsur>{_alt(DOUBLE_SURNAMES)})(?<dgiven>[가-힣]{{1,2}}?)(?={tail(P_ALL)})"
            rf"|(?<sur>[{surnames}])(?:(?<given>[가-힣]{{2}})(?<![{NOT_NAME_FINAL}])(?={tail(P_ALL)})"
            rf"|(?<given1>(?![{NOT_NAME_FINAL}])[가-힣])(?={tail(P_ALWAYS)})))")


SURNAME_HANJA = {
    "金": "김", "李": "이리", "朴": "박", "崔": "최", "鄭": "정", "丁": "정", "程": "정", "姜": "강", "康": "강", "江": "강",
    "趙": "조", "曺": "조", "曹": "조", "尹": "윤", "張": "장", "蔣": "장", "章": "장", "林": "임", "任": "임", "韓": "한",
    "吳": "오", "徐": "서", "申": "신", "辛": "신", "愼": "신", "權": "권", "黃": "황", "安": "안", "宋": "송", "全": "전",
    "田": "전", "錢": "전", "洪": "홍", "柳": "유류", "劉": "유류", "兪": "유", "庾": "유", "高": "고", "文": "문", "梁": "양",
    "楊": "양", "孫": "손", "裵": "배", "裴": "배", "白": "백", "許": "허", "南": "남", "沈": "심", "盧": "노로", "魯": "노",
    "河": "하", "郭": "곽", "成": "성", "車": "차", "朱": "주", "周": "주", "禹": "우", "具": "구", "丘": "구", "閔": "민",
    "羅": "나라", "陳": "진", "秦": "진", "晋": "진", "池": "지", "嚴": "엄", "蔡": "채", "元": "원", "千": "천", "方": "방",
    "房": "방", "孔": "공", "玄": "현", "咸": "함", "卞": "변", "邊": "변", "廉": "염", "呂": "여", "余": "여", "秋": "추",
    "都": "도", "蘇": "소", "石": "석", "宣": "선", "薛": "설", "馬": "마", "吉": "길", "延": "연", "魏": "위", "韋": "위",
    "表": "표", "明": "명", "奇": "기", "潘": "반", "王": "왕", "琴": "금", "玉": "옥", "陸": "육", "印": "인", "孟": "맹",
    "諸": "제", "牟": "모", "毛": "모", "卓": "탁", "鞠": "국", "國": "국", "魚": "어", "殷": "은", "片": "편", "龍": "용",
    "芮": "예", "慶": "경", "景": "경", "奉": "봉", "卜": "복", "太": "태", "睦": "목", "邢": "형", "皮": "피", "杜": "두",
    "甘": "감", "陰": "음", "賓": "빈", "董": "동", "溫": "온", "扈": "호", "范": "범", "左": "좌", "彭": "팽", "承": "승",
    "簡": "간", "葛": "갈", "段": "단", "甄": "견", "唐": "당", "昌": "창", "邕": "옹", "平": "평", "氷": "빙",
}
DOUBLE_SURNAME_HANJA = {"南宮": "남궁", "皇甫": "황보", "諸葛": "제갈", "鮮于": "선우", "獨孤": "독고", "司空": "사공",
                        "西門": "서문", "東方": "동방"}

LATIN_NAME = r"(?<latin>(?<l1>[A-Z])(?<lrest>[a-z]{1,15}(?:[ -][A-Z][a-z]{1,15}){1,2}))"
CJK_NAME = r"(?<cjk>(?<c1>[一-鿿])(?<crest>[一-鿿]{1,3}))"
FOREIGN_FOLLOW = rf"(?![A-Za-z一-鿿])(?![ -][A-Z])(?=(?:{P_ALL})(?![가-힣])|(?![가-힣])(?![ \t]+[가-힣]))"

PARTY_ROLES = [
    "피고인", "피의자", "피해자", "가해자", "원고", "피고", "참고인", "증인", "고소인", "피고소인", "고발인", "피고발인",
    "진정인", "피진정인", "신고인", "신고자", "제보자", "민원인", "신청인", "피신청인", "청구인", "피청구인", "청원인",
    "항고인", "항소인", "상고인", "채권자", "채무자", "임차인", "임대인", "매도인", "매수인", "상속인", "피상속인",
    "후견인", "피후견인", "법정대리인", "소송대리인", "대리인", "변호인", "변호사", "법무사", "감정인", "감정의", "담당의",
    "주치의", "환자", "보호자", "피보험자", "보험계약자", "보험수익자", "수익자", "사고자", "운전자", "목격자", "세대주",
    "예금주", "수령인", "수취인", "작성자", "대표자", "대표이사", "소유자", "보증인", "연대보증인", "입회인", "담당자",
    # 서명란 (동의서·위임장·서약서)
    "동의자", "동의인", "위임인", "위임자", "수임인", "수임자", "확인자", "확인인", "서약자", "서약인", "입회자", "제출인",
]
TITLES = [
    "회장", "부회장", "사장", "부사장", "이사장", "이사", "감사", "의장", "부의장", "공동의장", "위원장", "부위원장", "위원",
    "대표", "대표이사", "장관", "차관", "청장", "처장", "실장", "국장", "과장", "팀장", "계장", "부장", "차장", "대리", "주임",
    "주무관", "사무관", "서기관", "연구관", "연구사", "연구원", "지도사", "담당", "담당자", "교수", "부교수", "조교수", "강사",
    "교사", "교장", "교감", "원장", "소장", "센터장", "관장", "총장", "학장", "의원", "군수", "구청장", "도지사", "면장", "읍장",
    "동장", "이장", "기자", "특파원", "박사", "선생", "선생님", "간호사", "약사", "판사", "수사관", "조사관", "비서관", "보좌관",
    "상무", "전무", "대변인", "사무국장", "사무총장", "본부장", "조합장", "지점장", "정책관", "심의관", "기획관", "담당관",
    "조정관", "협력관",
]
RANKS = [
    "전문위원", "지도관", "전문관", "행정관", "조정관", "협력관", "소방위", "소방경", "소방장", "소방교", "소방사", "소방령",
    "소방정", "경정", "경감", "경위", "경사", "경장", "순경", "총경", "검사", "의사", "시장", "지사", "통장", "반장", "고문",
    "수석", "단장", "노무사", "세무사", "회계사", "변리사", "간사", "목사", "신부", "기사", "주사", "서기", "주무", "선임",
    "권사", "장로", "집사", "장학관", "장학사", "심사관", "감독관", "감사관",
]
STOP_WORDS = set("""
성명 성함 성별 주소 주소지 소재지 연락처 전화 전송 휴대폰 이메일 이름 주민 생년 서명 날인 소속 직위 직급 직책 명의 명칭 상호 도장
기타 기관 부서 국적 나이 연령 학년 학교 학과 번호 본인 귀하 여러분 일동 전원 모두 각각 명단 정보 현황 관계 한글 영문 국문 한자 구분
전공 주거 현물 현금 설정 문자열 리스트 하나 강제 최초 여러 조합명 은행명 기재란 신분증 지정서 제출인 위임인 정규직 정년 성년자 유선
예제 지출원 이사회 연구직 공무직 임기제 전문직
고객 회원 국민 시민 구민 도민 군민 학생 학부모 부모 선생 교사 공무원 직원 관리자 이용자 사용자 신청자 신고자 소유자 보호자 전문가
지원자 제출자 조합원 임원 장애인 노인 노약자 고령자 배우자 유족 유가족 가족 자녀 아동 여성 남성 청년 주주 하느 하나님 도련 마음 형수
제수 주인 공주 왕자 도령 장군 조상 방장 선배 기사 간호사 목사
국회 지방 지역 정부 정책 기획 홍보 인사 민원 총무 문화 도시 주택 교통 안전 소방 경제 국제 조사 조직 지원 공원 공보 예산 계약 진흥
정보화 전산 통계 법무 감찰 평가 운영 관리 시설 자치 행정 재무 회계 세무 복지 보건 환경 위생 산림 녹지 건설 건축 도로 하천 농업 축산
해양 수산 관광 체육 교육 기술 연구 개발 기업 산업 투자 노동 고용 인권 기록 정원 장학 전통 주식 금융 국내 국외 해외 공설 신규 정기
임시 특별 일반 전체 공공 민간 공익 공동 명예 전임 상임 공모 공모제 임용 임용제 주재 전체회 조사결 안전성 전문성 편의성 유사도 위하여
하는데
사이 본점 지점 회사 법인 단체 전결 선출 선거 선정 승인 지정 변경 교체 임명 위촉 해촉 해임 사임 사퇴 취임 퇴임 결과 보고 의견 진술
동의 확인 제출 신청 신고 청구 접수 처리 조치 검토 통보 안내 연락 문의 문의처 상담 면담 방문 출석 참석 소환 조서 진단 치료 입원 퇴원
수술 진료 상태 부담 책임 의무 권리 권한 자격 요건 여부 대상 해당 경우 관련 내용 사항 목록 서류 증명 증빙 원본 사본 주장 청구서
신청서 신고서 동의서 확인서 위임장 고소장 소장 정도 이상 이하 이내 이후 이전 이외 공고 공문 공개 공유 공지 공급 공사 공단 주관 주최
주요 주의 소관 소통 소개 석사 박사 학사 성과 성적 연수 연장 연간 연도 전년 전월 전일 전입 전출 기간 기준 기한 정산 정리 정지 정비
조정 조회 조례 조항 지급 지출 지침 지시 지도 진행 진정 차량 차원 강화 강조 강의 장소 장기 장비 장부 장애 임대 임금 임기 임무 한도
한계 한국 허가 허위 심사 심의 심리 방법 방안 방침 공무 공간 현장 현재 현행 함께 변동 변동이 여건 추진 추가 추천 도입 도움 도서
도서관 소득 소유 소재 선택 선발 설명 설치 설계 설립 마련 마을 마감 연계 위반 위험 위치 위탁 위임 표시 표준 표창 표현 명시 반영 반납
금액 금지 인가 인원 인정 인증 인구 인근 인수 인재 제공 제도 제한 제외 제시 제안 모집 국가 은행 편의 용도 용역 예정 예외 예방 경찰
경찰서 소방서 복지관 체육관 문화원 유치원 연구소 진료소 우체국 봉사 피해 감독 동안 동일 범위 범죄 간담회 간부 단계 단위 단속 당시
당해 당사자 평일 구제 이송 배치 배석 간의 주식회사 유한회사 이용 이익 연구자 방식 유형 지표 분야 현지 전문 이동 연결 문학 이미지
공무직 원어민 서명서 길이 채용 여기서 하반기 상반기 설명회 심의회 협의회 공청회 토론회 박람회 연찬회 추모식 방과후 진입도 기재 기안
지자체 고문서 선거권 이식술 노숙 신선 구의회 도의회 시의회 위원회 조절 현직 소지 어머 예수 황제 우주 현수막 박물관 미술관 기념관
전시관 회관 성공회 연구진 남해안 당연직 연합 송달 최종 도청
문자 공석 전경련 한자리 이업종 현보직 전보직 신보직 연설문 위촉식 원우 연례 선박 기계
주요국 주체 고위직 위촉직 임명직 선출직 정무직 오늘날 우리 이사국 조사국 정보통
구속 석방 선고 신문 신원 신분 신체 지위 방향
남편 장남 장녀 차남 차녀 손자 손녀 조모 조부 조카 모친 오빠 동생 지인 이웃 동료 형제 고모 이모
주거지 승인증 연도말 연평균 도로국 동의란
오른쪽 인계자 인수자 인계인 인수인 심판관 서명란 도장란 날인란
""".split())
PARTICLE_GIVEN = {"에서", "에게", "부터", "까지", "라도", "처럼", "보다", "께서", "한테", "으로", "이다", "에는", "에도",
                  "이나", "이랑"}
SUFFIX_FINAL = "은는이가을를의와과도만에로나랑께하한될할별적화률율층계력법형제대인자시군구성권일본후서료숲속회명전학장"
ORG_FINAL = re.compile(r"(?:과|팀|실|계|처|청|단|반|부|장|시|군|위|점|센터|협회|조합|공단|공사|재단|법인|병원|학교|대학|회사|"
                       r"은행|위원회|사무소|지청|본부)$")
REGION_WORDS = set(SIDO) | set(SIGUNGU) | {w[:-1] for w in SIGUNGU if len(w) >= 3}
NON_NAME_END = re.compile(r"(?:적|하여|하는|하고|하며|하게|하기|하면|하다|한다|했다|는데|니다|습니|다고|해야|해서|되는|되어|"
                          r"된다|지만|니까|와서|워서)$")
FOREIGN_SYLLABLE = re.compile(r"[스트크드브프즈츠끄뜨쁘쓰쯔플클블러케퍼커터텔톤튼픈핀펜헨앤엔엠켓렛쇼핑]")
TITLE_SET = set(TITLES) | set(RANKS) | set(PARTY_ROLES)


def _g(m, name):
    try:
        return m.group(name) or ""
    except IndexError:
        return ""


def name_of(m):
    return "".join(_g(m, k) for k in ("dsur", "dgiven", "sur", "given", "given1", "s2", "s3"))


def _after(m, k=2):
    return m.string[m.end("n"):m.end("n") + k]


def _closed_after(m):
    return bool(re.match(r"(?:[은는이가의도와과,，)）(（]|께|에게|한테)", _after(m)))


def _paren_after(m):
    return bool(re.match(r"[(（]", _after(m, 1)))


def _dative_after(m):
    return bool(re.match(r"(?:에게|께|한테)", _after(m)))


CELL_HEAD_RE = re.compile(r"(?:\||<br>)\s*(?:[(（][^)）]{1,10}[)）]\s*)?(?:[가-힣]{2,4}\s*[,.·、]\s*)*$")


def _phone_cell_ok(m):
    """연락처가 옆 칸에 있으면 이름이 칸 글의 머리여야 한다(시설 주소 칸 꼬리의 시설 이름은 아니다)."""
    s, n0, n1 = m.string, m.start("n"), m.end("n")
    if not re.match(r"\s*\|", s[n1:n1 + 8]):
        return True
    before = s[max(0, n0 - 200):n0]
    return bool(CELL_HEAD_RE.search("|" + before if n0 <= 200 else before))


def _university_abbr(m, t):
    return name_of(m).endswith("대") and bool(re.search(r"교\s?수|총\s?장|학\s?장", t))


def name_ok(m, level, two=False, titled=False):
    """이름 후보 검증. level 2 강함(이름표 쌍점·호칭·나이·연락처), 1 중간(역할어·표 머리칸), 0 약함(직함·나열)."""
    if _g(m, "latin") or _g(m, "cjk"):
        return level == 2
    n = name_of(m)
    given = _g(m, "dgiven") + _g(m, "given") + _g(m, "given1") + _g(m, "s2") + _g(m, "s3")
    if (n in STOP_WORDS or n in TITLE_SET or n in REGION_WORDS or (ORG_FINAL.search(n) and not (titled and n.endswith("장")))
            or NON_NAME_END.search(n) or FOREIGN_SYLLABLE.search(given) or given in PARTICLE_GIVEN):
        return False
    if len(n) == 3 and n[2] in SUFFIX_FINAL and (n[:2] in STOP_WORDS or n[:2] in TITLE_SET or n[:2] in REGION_WORDS):
        return False
    if _g(m, "dsur"):
        return True
    if _g(m, "given1"):
        return level == 2 or (two and _g(m, "sur") in COMMON_SURNAMES)
    return level > 0 or _g(m, "sur") in COMMON_SURNAMES


# 이름 앞 경계 — 낱말 한가운데·회사 이름 안("(주)피앤씨")에서 시작하지 않는다
NB = r"(?<![가-힣A-Za-z0-9])(?<!\(주\))(?<!\(주\)\s)(?<!㈜)(?<!㈜\s)"
NOT_ORG_AFTER = r"(?!\s?(?:주식회사|유한회사|\(주\)|㈜|\(유\)|법인|재단|협회|조합|공사|공단|은행|병원))"
NO_SPACING = {"이장", "동장", "면장", "읍장"}


def _title_alt(ts):
    return _alt([t if t in NO_SPACING else r"\s?".join(t) for t in ts])


ORG_TITLES = [
    "장관", "차관", "청장", "처장", "실장", "국장", "과장", "팀장", "계장", "부장", "원장", "소장", "센터장", "관장", "총장",
    "학장", "단장", "본부장", "위원장", "위원", "정책관", "심의관", "기획관", "담당관", "조정관", "협력관", "비서관", "대변인",
    "주무관", "사무관", "서기관", "연구관", "연구사", "조사관", "수사관", "감독관", "심사관", "담당", "담당자",
]
ORG_TITLE = rf"[가-힣]{{1,12}}(?:{_alt(ORG_TITLES)})"
NEXT_OK = (rf"{_title_alt(TITLES)}|{ORG_TITLE}|"
           rf"{_alt(PARTY_ROLES + ['씨', '님', '사이', '등', '외', '본인', '명의', '측', '귀하'])}")


def tail_plain(p):
    return rf"(?:{p})?(?![가-힣]){NOT_ORG_AFTER}"


def tail_role(_p=None):
    return (rf"(?:(?:{P_ALL})(?![가-힣])|(?![가-힣])(?![ \t]+[가-힣])|[ \t]+(?:{NEXT_OK})(?:{P_ALL})?(?![가-힣]))"
            rf"{NOT_ORG_AFTER}")


PHONE_NEXT = (r"(?:\s{0,3}|" + CELL + r")[(（]?\s?(?:☎|☏|TEL|Tel|tel|전화|연락처|H\.?P|휴대폰|핸드폰)?\s?[:.]?\s?"
              r"(?:0\d{1,2}[-)．. ]\s?\d{3,4}[-．. ]\d{4}|\+82|1[568]\d\d-\d{4})")
SEP = r"(?<sep>\s{0,2}[:：]\s{0,2}|\s{1,3})"
CELL_SEP = rf"(?<sep>\s{{0,2}}[:：]\s{{0,2}}|\s{{1,3}}|{CELL})"
NOT_PERSON_OF = re.compile("(?:" + _alt(["그림의", "프로그램", "파일", "모델", "글꼴", "필드", "개체", "카메라", "제조사", "장치",
                                         "기기", "폴더", "문서", "양식", "서식", "항목", "제품", "상품", "회사", "업체", "기관",
                                         "단체", "시트", "변수", "함수", "도메인", "서버", "계정"]) + r")\s?$")
NAME_LABEL = (rf"(?:(?:{_spaced(['성명', '성함', '한글성명', '대표자성명'])})(?:\s?\(\s?한\s?글\s?\))?{CELL_SEP}"
              rf"|(?<lname>{_spaced(['이름'])})(?<sep2>\s{{0,2}}[:：]\s{{0,2}}|{CELL}))")
TITLES_AFTER = [t for t in TITLES if t not in ("교장", "교감", "교사", "강사", "담당", "담당자", "위원", "이사", "감사", "선생",
                                               "선생님", "간호사", "약사", "연구원", "주임")]
NAME_MASK = ["dgiven", "given", "given1", "lrest", "crest", "s2", "s3"]
# 서명 표지 — "(인)"·"(서명)"·"(서명 또는 인)"·"(날인)"·"㊞"
SIGN = r"(?:서\s?명|날\s?인|인|印)"
SIGN_MARK = rf"[ \t]{{0,10}}(?:[(（]\s?{SIGN}(?:\s?(?:또는|및|[·,/])?\s?{SIGN})?\s?[)）]|㊞)"
# 한 글자씩 같은 너비로 띄운 세 글자 이름("홍 길 동"). 같은 너비로 한 글자가 더 이어지면("법 정 대 리 인") 낱말이다.
# 이름표·역할어 뒤나 서명 표지 앞에서만 쓴다
SPACED_NAME = (rf"(?<sur>[{ALL_SURNAMES}])(?<gap>[ \t]{{1,4}})(?<s2>[가-힣])(?P=gap)(?<s3>[가-힣])(?![가-힣])"
               r"(?!(?P=gap)[가-힣](?![가-힣]))")
ROLE_RE = _alt(PARTY_ROLES)
TITLE_RE = _title_alt(TITLES)
TITLE_AFTER_RE = rf"(?:제\d{{1,2}}\s?)?(?:{_title_alt(TITLES_AFTER)})"
NAME_ORG_TITLE = (rf"[가-힣]{{1,12}}(?:{_alt([t for t in ORG_TITLES if t not in ('위원', '담당', '담당자')])})"
                  rf"|[가-힣]{{2,12}}(?:부|처|청|원|위원회|공사|공단|재단|협회|본부|센터|은행)\s{TITLE_AFTER_RE}")
SPEAKER_MARK = r"(?<![○◯])[○◯]"
SPEAKER_TITLE = rf"[가-힣]{{0,12}}?(?:{_alt(TITLES)})(?:직무대리|직무대행|권한대행)?"
SPEAKER_TITLE_AFTER = _alt(["위원장", "부위원장", "소위원장", "위원", "의원", "의장", "부의장", "간사"])
NAME_HEADER_RE = re.compile(rf"^\s*(?:{_spaced(['성명', '이름', '성함', '담당자', '대표자', '예금주', '작성자', '신청인', '청구인', '민원인', '소유자', '수령인', '대리인', '보호자', '세대주', '참석자'])})"
                            r"(?:\s*\([^)]*\))?\s*$")
# 열 머리글이 기관 붙은 직함인 결재란 ("진압2팀장 | 안전센터장" 아래 이름): 약한 문맥
TITLE_HEADER_RE = re.compile(rf"^\s*[가-힣0-9]{{1,12}}(?:{_alt([t for t in ORG_TITLES if t not in ('위원', '담당', '담당자')])})\s*$")
LIST_GAP_RE = re.compile(r"^(?:와|과|이나|나|이랑|랑)?\s{0,2}[,、·]?\s{0,2}$")
NOT_TITLE_TAIL = re.compile(r"(?:세면장|운동장|주차장|수영장|경기장|공연장|시험장|작업장|사업장|회의장|행사장|전시장|선착장|정류장|"
                            r"야영장|초청장)$")


def _hanja_matches(m):
    han = _g(m, "h1") + _g(m, "hrest")
    if len(han) != len(name_of(m)):
        return False
    if _g(m, "dsur"):
        return DOUBLE_SURNAME_HANJA.get(han[:2]) == _g(m, "dsur")
    return _g(m, "sur") in SURNAME_HANJA.get(han[0], "") if _g(m, "sur") else False


def _clan_name(m):
    n = name_of(m)
    return (len(n) == 3 and n[2] in ALL_SURNAMES and n[:2] in REGION_WORDS
            and bool(re.match(r"\s?씨", m.string[m.end("n"):])))


def _colon_after(m):
    return bool(re.match(rf"(?:{P_ALL})?\s?[:：]", m.string[m.end("n"):m.end("n") + 6]))


def _label_ok(m, ctx):
    if _g(m, "lname") and NOT_PERSON_OF.search(m.string[:m.start()]):
        return False          # "그림의 이름: …"·"파일 이름 : …"은 사람 이름표가 아니다
    return name_ok(m, 2 if re.search("[:：]", _g(m, "sep") + _g(m, "sep2")) else 1)


def _title_before_ok(m, ctx):
    s, i = m.string, m.start()
    if NOT_TITLE_TAIL.search(s[max(0, i - 3):i + len(_g(m, "t"))]):
        return False
    return name_ok(m, 1 if re.search("[:：]", _g(m, "sep")) or _colon_after(m) else 0, _dative_after(m))


def _cell_ok(m, ctx):
    header = ctx.get("header") or ""
    if NAME_HEADER_RE.match(header):
        return name_ok(m, 1)
    return bool(TITLE_HEADER_RE.match(header)) and name_ok(m, 0)


def _not_spaced_word(m):
    """띄어 쓴 이름 바로 앞이 같은 꼴의 한 글자("법 정 대 리 인"의 앞 글자)가 아니다."""
    return not re.search(r"(?<![가-힣])[가-힣][ \t]{1,4}$", m.string[max(0, m.start("n") - 6):m.start("n")])


def _list_ok(m, ctx):
    p = ctx.get("prev")
    return (p is not None and p[2] == "name" and bool(LIST_GAP_RE.match(m.string[p[1]:m.start("n")]))
            and name_ok(m, 0))


_HN_PLAIN = lambda: hangul_name(ALL_SURNAMES, tail_plain)       # noqa: E731
_HN_ROLE = lambda: hangul_name(ALL_SURNAMES, tail_role)         # noqa: E731
_CELL_END = r"\s*(?:\||$)"

NAME_VARIANTS = [
    # 직함·역할어 뒤 한자 병기 — "검찰연구관 박서진(朴瑞辰)"
    (rf"(?:{TITLE_RE}|{ROLE_RE}|{_spaced(RANKS)}){SEP}(?<n>"
     + hangul_name(ALL_SURNAMES, lambda p: r"\s?[(（][一-鿿]{2,4}[)）]")
     + r"\s?[(（](?<h1>[一-鿿])(?<hrest>[一-鿿]{1,3})[)）])",
     NAME_MASK + ["hrest"], lambda m, c: _hanja_matches(m) and name_ok(m, 2)),
    # 이름표 뒤 — "성명: 홍길동", "성명 | 홍길동", "이름: 남궁현"
    (rf"{NAME_LABEL}(?<n>{_HN_PLAIN()}|{LATIN_NAME}{FOREIGN_FOLLOW}|{CJK_NAME}{FOREIGN_FOLLOW})", NAME_MASK, _label_ok),
    # 당사자 역할어 뒤 — "피고인 최지훈은", "작성자 한서율,"
    (rf"(?:{ROLE_RE}){SEP}(?<n>{_HN_ROLE()}|{LATIN_NAME}{FOREIGN_FOLLOW}|{CJK_NAME}{FOREIGN_FOLLOW})", NAME_MASK,
     lambda m, c: name_ok(m, 2 if (_g(m, "latin") or _g(m, "cjk")) else 1, _closed_after(m))),
    # 서명 표지 앞 — "홍길동 (인)", "홍길동(서명 또는 인)", "홍 길 동 ㊞". 역할어 없이 이름만 적는 서명란
    (rf"{NB}(?<n>{SPACED_NAME})(?={SIGN_MARK})", NAME_MASK, lambda m, c: _not_spaced_word(m) and name_ok(m, 1)),
    (rf"{NB}(?<n>{hangul_name(ALL_SURNAMES, lambda p: SIGN_MARK)})", NAME_MASK,
     lambda m, c: name_ok(m, 1) and not re.search("[함됨]$", name_of(m))),
    # 이름표·역할어 뒤 띄어 쓴 이름 — "성명: 홍 길 동", "신청인 홍 길 동"
    (rf"(?:{NAME_LABEL}|(?:{ROLE_RE})[ \t]{{0,2}}[:：]?[ \t]{{1,4}})(?<n>{SPACED_NAME})", NAME_MASK,
     lambda m, c: name_ok(m, 1)),
    # "서명: 홍길동" — 쌍점이 있을 때만("서명 이후"·"날인 여부"는 본문)
    (rf"(?:서\s?명|날\s?인|서명자|서명인)\s{{0,2}}[:：]\s{{0,2}}(?<n>{_HN_ROLE()})", NAME_MASK, lambda m, c: name_ok(m, 1)),
    # 직함 뒤 — "과장 홍길동", "회장 : 도서연", 두 글자는 여격 조사가 붙을 때만 ("주무관 한솔에게")
    (rf"(?<t>{TITLE_RE})(?<sep>\s{{0,2}}[:：]\s{{0,2}}|\s{{1,3}}|(?<=장)\s?/\s?)(?<n>{_HN_ROLE()})", NAME_MASK,
     _title_before_ok),
    # 호칭 앞 — "홍길동 씨", "홍길동님께"
    (rf"{NB}(?<n>"
     + hangul_name(ALL_SURNAMES, lambda p: rf"(?:(?<![날솜말글불맘])\s?씨|\s?님)(?:{P_ALL})?(?![가-힣])"
                                            r"(?!\s?(?:㈜|\(주\)|주식회사|유한회사))")
     + rf"|{LATIN_NAME}(?=\s?(?:씨|님)(?:{P_ALL})?(?![가-힣]))|{CJK_NAME}(?=\s?(?:씨|님)(?:{P_ALL})?(?![가-힣])))",
     NAME_MASK, lambda m, c: name_ok(m, 2) and not _clan_name(m)),
    # 연락처 앞 — "유다온(010-…)", "홍길동 ☎ 02-…", "김지유 | 051-…"
    (rf"{NB}(?<n>{hangul_name(ALL_SURNAMES, lambda p: PHONE_NEXT)})", NAME_MASK,
     lambda m, c: name_ok(m, 1, _paren_after(m)) and _phone_cell_ok(m)),
    # 나이·성별 괄호 앞 — "박도현(만 52세)", "서하(여, 31세)"
    (rf"{NB}(?<n>"
     + hangul_name(ALL_SURNAMES, lambda p: r"\s?[(（]\s?(?:만\s?\d{1,3}\s?세|\d{1,3}\s?세|여|남|女|男)\s?[,，)）]") + ")",
     NAME_MASK, lambda m, c: name_ok(m, 2)),
    # 직함 앞 — "홍길동 과장", "김민수 국장에게", 직함 뒤 연락처면 강한 문맥
    (rf"{NB}(?<n>"
     + hangul_name(ALL_SURNAMES, lambda p: rf"\s(?:제\d{{1,2}}\s?)?(?:{TITLE_RE})(?:님)?(?:{P_ALL})?(?![가-힣])")
     + rf")(?:(?<after>\s(?:{TITLE_RE}){PHONE_NEXT})|(?<weak>\s(?:{TITLE_AFTER_RE})(?:님)?(?:{P_ALL})?(?![가-힣])))",
     NAME_MASK, lambda m, c: name_ok(m, 1 if _g(m, "after") else 0)
     and not _university_abbr(m, _g(m, "after") + _g(m, "weak"))),
    # 이름 뒤 기관 붙은 직함 — "한도윤 농촌진흥청장은", "서지안 기후에너지환경부 장관은"
    (rf"{NB}(?<n>{hangul_name(ALL_SURNAMES, lambda p: chr(92) + 's')})(?<ot>\s(?:{NAME_ORG_TITLE}))"
     rf"(?:\s?직무(?:대행|대리))?(?:님)?(?:{P_ALL})?(?![가-힣])", NAME_MASK,
     lambda m, c: name_ok(m, 0) and not NOT_TITLE_TAIL.search(_g(m, "ot")) and not _university_abbr(m, _g(m, "ot"))),
    # 당사자 번호 나열 — "피고 1. ○○은행(대표자 오세진) 2. 윤지호는"
    (rf"(?:{ROLE_RE})\s{{1,2}}(?:1[.)]\s?[^\n]{{1,60}}?\s)?\d{{1,2}}[.)]\s?(?<n>{_HN_ROLE()}|{LATIN_NAME}{FOREIGN_FOLLOW}"
     rf"|{CJK_NAME}{FOREIGN_FOLLOW})", NAME_MASK,
     lambda m, c: name_ok(m, 2 if (_g(m, "latin") or _g(m, "cjk")) else 1)),
    # 표 칸 전체가 이름 — 열 머리칸이 성명·담당자·대표자 …
    (rf"(?:^|\|)\s*(?<n>{hangul_name(ALL_SURNAMES, lambda p: _CELL_END)})", NAME_MASK, _cell_ok),
    # 직함 칸 바로 옆 칸이 이름 하나 — 결재란 "주무관 | 김서준" (머리 행은 아니다)
    (rf"(?:^|\|)\s*(?:{TITLE_RE}|{ORG_TITLE})\s*\|\s*(?<n>{hangul_name(ALL_SURNAMES, lambda p: _CELL_END)})", NAME_MASK,
     lambda m, c: c.get("header") is not None and name_ok(m, 0, True)),
    # 결재란 대결 표지 — 칸 글이 "代" + 이름뿐
    (rf"(?:^|\|)\s*代\s?(?<n>{hangul_name(ALL_SURNAMES, lambda p: _CELL_END)})", NAME_MASK,
     lambda m, c: name_ok(m, 0, True)),
    # 회의록 화자 표지(직함 먼저) — "○위원장 한도윤 의석을 …"
    (rf"{SPEAKER_MARK}(?:{SPEAKER_TITLE})\s(?<n>{hangul_name(ALL_SURNAMES, lambda p: '(?![가-힣])')})", NAME_MASK,
     lambda m, c: name_ok(m, 0, False, True) and not NOT_TITLE_TAIL.search(name_of(m))),
    # 회의록 화자 표지(이름 먼저) — "○오하람 위원 그런데 …"
    (rf"{SPEAKER_MARK}(?<n>" + hangul_name(ALL_SURNAMES, lambda p: rf"\s(?:{SPEAKER_TITLE_AFTER})(?![가-힣])") + ")",
     NAME_MASK, lambda m, c: name_ok(m, 0)),
    # 속기록·회의록 이름표 바로 뒤 발언자 + 의회 직함
    (r"(?<![가-힣])(?:속기록|회의록)[ \t]{0,2}[:：][ \t]{0,2}(?<n>"
     + hangul_name(ALL_SURNAMES, lambda p: rf"[ \t](?:{SPEAKER_TITLE_AFTER})(?:{P_ALL})?(?![가-힣])") + ")",
     NAME_MASK, lambda m, c: name_ok(m, 2)),
    # 나열 — 앞에서 찾은 이름에 쉼표·와/과로 이어진 이름 ("문가윤, 방시우, 엄다인 등")
    (rf"(?:[,、·]|(?<=[가-힣])(?:와|과))\s{{0,2}}(?<n>{_HN_ROLE()})", NAME_MASK, _list_ok),
]

_COMPILED = None


def _compiled():
    global _COMPILED
    if _COMPILED is None:
        _COMPILED = {
            "address": [(re.compile(_py(rx)), span, masks, ok) for rx, span, masks, ok in ADDRESS_VARIANTS],
            "name": [(re.compile(_py(rx)), "n", masks, ok) for rx, masks, ok in NAME_VARIANTS],
        }
    return _COMPILED


def find(text, rules, taken, header=None):
    """이름·주소: [(시작, 끝, 규칙 id, 이름, [가릴 (시작, 끝)])]. taken(이미 잡은 가릴 자리)과 겹치면 버린다."""
    out = []
    labels = {"address": "주소", "name": "이름"}
    for rid in ("address", "name"):
        if rid not in rules:
            continue
        for rx, span_group, masks, ok in _compiled()[rid]:
            for m in rx.finditer(text):
                spans = [m.span(g) for g in masks if g in rx.groupindex and m.group(g)]
                if not spans:
                    continue
                prev = max((h for h in out if h[2] == "name" and h[1] <= m.start()), key=lambda h: h[1],
                           default=None)
                if not ok(m, {"header": header, "prev": prev}):
                    continue
                if any(s < e2 and s2 < e for s, e in spans for s2, e2 in taken):
                    continue
                s0, e0 = m.span(span_group) if span_group else m.span()
                taken.extend(spans)
                out.append((s0, e0, rid, labels[rid], spans))
    return out
