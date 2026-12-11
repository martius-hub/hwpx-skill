# -*- coding: utf-8 -*-
"""개인정보 흔적 찾기. 무늬로 찾는 것이라 놓치는 것도, 잘못 잡는 것도 있다. 마지막 판단은 사람이 한다.
python3 tools/check_privacy.py file.hwpx|file.txt

찾는 것: 주민·외국인등록번호 꼴(생년월일 자리 검증, 뒷자리 일부를 가린 꼴 포함), 휴대전화·전화번호(+82 표기 포함), 전자우편,
카드번호(Luhn 검증), 계좌번호(계좌·은행 이름표가 있을 때), 여권번호, 운전면허번호, 사업자등록번호(검증 숫자),
학년·반(번호)과 함께 적힌 이름, 생년월일, 도로명 주소 꼴.
번호 무늬 가운데 주민번호 검증·카드·계좌·여권·운전면허·사업자·+82는 kordoc(MIT) src/redact-rules.ts를 옮겼다.
HWPX이면 문서에 든 그림 파일 수와 찍은 곳(GPS) 정보가 남은 사진도 알려 준다(사진 속 얼굴·이름표, 촬영·게시 동의, 삽화·아이콘의 라이선스는 templates/asset-ledger.md에 적어 확인한다)."""
import sys, re, os, zipfile
import utf8io; utf8io.stdio()      # 윈도 기본 코드 페이지(cp949)에서도 한글 출력이 깨지지 않게
src = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(src): sys.exit(f'파일이 없습니다: {src}')
text = utf8io.run([sys.executable, os.path.join(here, 'dumptext.py'), src]).stdout if src.endswith('.hwpx') \
    else open(src, encoding='utf8').read()
import datetime
DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _birth_ok(m):
    """주민·외국인등록번호 앞 6자리가 날짜인지. 성별 자리 1·2·5·6은 1900년대, 3·4·7·8은 2000년대."""
    front, g = m.group('front'), m.group('back')[0]
    yy, mm, dd = int(front[:2]), int(front[2:4]), int(front[4:6])
    year = (2000 if g in '3478' else 1900) + yy
    if not 1 <= mm <= 12 or dd < 1 or year > datetime.date.today().year:
        return False
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    return dd <= (29 if leap else 28) if mm == 2 else dd <= DAYS[mm - 1]


def _digits(s):
    return re.sub(r'\D', '', s)


def _same(d):
    return len(set(d)) <= 1


def _luhn(m):
    d = _digits(m.group(0))
    total = 0
    for i, ch in enumerate(reversed(d)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0 and not _same(d)


def _brn(m):
    """사업자등록번호 검증 숫자(국세청 가중치 1,3,7,1,3,7,1,3,5)."""
    d = [int(c) for c in _digits(m.group(0))]
    if _same(d):
        return False
    w = [1, 3, 7, 1, 3, 7, 1, 3, 5]
    total = sum(a * b for a, b in zip(w, d)) + d[8] * 5 // 10
    return (10 - total % 10) % 10 == d[9]


def _account(m):
    d = _digits(m.group(0))
    s = m.group(0)
    return 10 <= len(d) <= 16 and not _same(d) and not re.fullmatch(r'\d+(?:-0+)+', s)


PAT = [
    ('주민·외국인등록번호 꼴', r'(?<![\w-])(?P<front>\d{6})\s{0,2}-\s{0,2}(?P<back>[1-8]\d{6})(?![\w])(?!-\d)', True, _birth_ok),
    ('주민·외국인등록번호 꼴(붙여 씀)', r'(?<![\w@.-])(?P<front>\d{6})(?P<back>[1-8]\d{6})(?![\w@-])', False, _birth_ok),
    ('뒷자리를 일부만 가린 주민번호', r'(?<![\w-])(?P<front>\d{6})\s{0,2}-\s{0,2}(?P<back>[1-8](?=[0-9]*[*●○◯×xX#])[0-9*●○◯×xX#]{6})(?![\w*●○◯×#])', False, _birth_ok),
    ('휴대전화', r'(?<!\d)01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}(?!\d)', False),
    ('전화번호', r'(?<!\d)0(?:2|[3-6]\d)[-\s.)]\s?\d{3,4}[-\s.]\d{4}(?!\d)', False),
    ('전자우편', r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', False),
    ('국제 표기 전화번호', r'(?<![\w@+])\+82[-. ]?(?:\(0\)\s?)?(?:1[016789]|2|[3-6]\d|70)[-. ]?\d{3,4}[-. ]?\d{4}(?![\w@-])', False),
    ('카드번호 꼴', r'(?<![\w-])\d{4}([- ])\d{4}\1\d{4}\1\d{4}(?![\w-])(?![- ]\d)|(?<![\w-])3[47]\d{2}([- ])\d{6}\2\d{5}(?![\w-])', True, _luhn),
    ('계좌번호 꼴', r'(?:계\s*좌(?:\s*번\s*호)?|입\s*금|예\s*금\s*주|은\s*행|농협|신협|수협|우체국|새마을금고|카카오뱅크|토스뱅크)[^\n\d]{0,12}\d{2,6}(?:[- ]\d{1,8}){1,3}(?![\w-])', False, _account),
    ('여권번호 꼴', r'(?<![A-Za-z0-9])M\d{3}[A-Z]\d{4}(?![A-Za-z0-9])|(?:여\s*권|passport)[^\n]{0,12}?(?<![A-Za-z0-9])[MSRODG](?:\d{8}|\d{3}[A-Z]\d{4})(?![A-Za-z0-9])', False),
    ('운전면허번호 꼴', r'(?<![\w-])(?:1[1-9]|2[0-8])-\d{2}-\d{6}-\d{2}(?![\w-])|(?:서울|부산|경기|강원|충북|충남|전북|전남|경북|경남|제주|대구|인천|광주|대전|울산) ?\d{2}-\d{6}-\d{2}(?![\w-])', False),
    ('사업자등록번호', r'(?<![\w-])\d{3}-\d{2}-\d{5}(?![\w-])', False, _brn),
    ('학년·반과 함께 적힌 이름', r'\d\s?학년\s?\d{1,2}\s?반\s?(?:\d{1,2}\s?번\s?)?[가-힣]{2,4}(?=[\s,)(]|$)|(?<![가-힣])[김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하곽성차주우구민진지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용][가-힣]{2}\s?\(\s?\d\s?-\s?\d{1,2}\s?\)', False),
    ('생년월일', r'(?:19|20)\d{2}\.\s?\d{1,2}\.\s?\d{1,2}\.?\s?생|(?:19|20)\d{2}년\s?\d{1,2}월\s?\d{1,2}일\s?생', False),
    ('도로명 주소 꼴', r'[가-힣]{1,8}(?:로|길)\s?\d{1,4}(?:-\d{1,4})?(?:번길\s?\d{1,4})?\s?(?:,\s?)?\d{0,4}\s?(?:동|호)', False),
]
NOT_NAME = re.compile(r'학생|담임|교사|학급|전체|대상|모두|이상|이하|까지|부터|운영|수업')
nfix = nwarn = 0
for name, p, must, *check in PAT:
    hits = []
    for l in text.split('\n'):
        for m in re.finditer(p, l):
            if name.startswith('학년') and NOT_NAME.search(m.group(0)): continue
            if check and not check[0](m): continue
            hits.append(f'{m.group(0)} | …{l.strip()[max(0, m.start() - 14):m.end() + 10]}…')
    if hits:
        print(f'== {name} {len(hits)}곳 ' + ('(반드시 지움)' if must else '(살펴봄)') + ' ==')
        for h in hits[:12]: print('  ' + h)
        if len(hits) > 12: print(f'  … 그 밖에 {len(hits) - 12}곳')
        if must: nfix += len(hits)
        else: nwarn += len(hits)
def gps_images(path):
    """HWPX 안의 사진 가운데 위치 정보(EXIF GPS)가 남은 것의 이름."""
    try:
        from PIL import Image
    except ImportError:
        return []
    import io
    out = []
    z = zipfile.ZipFile(path)
    for n in z.namelist():
        if not n.startswith('BinData/') or not n.lower().endswith(('.jpg', '.jpeg', '.png', '.tif', '.tiff', '.webp')):
            continue
        try:
            ex = Image.open(io.BytesIO(z.read(n))).getexif()
            g = ex.get_ifd(0x8825) if ex else {}
            if g and any(k in g for k in (1, 2, 3, 4)):
                out.append(n.split('/')[-1])
        except Exception:
            pass
    return out


npic = 0
if src.endswith('.hwpx'):
    def _is_picture(z, n):      # 작은 아이콘·도형 그림은 세지 않고 사진·삽화로 보이는 것만 센다
        try:
            from PIL import Image
            import io
            im = Image.open(io.BytesIO(z.read(n)))
            return im.format == 'JPEG' or im.width * im.height >= 300 * 300
        except Exception:
            return True
    _z = zipfile.ZipFile(src)
    npic = len([n for n in _z.namelist() if n.startswith('BinData/') and not n.endswith('/') and _is_picture(_z, n)])
    if npic: print(f'== 문서에 든 사진·삽화 {npic}개: 얼굴·이름표가 보이는 사진, 동의 여부, 삽화·아이콘의 출처와 라이선스를 확인 ==')
    gps = gps_images(src)
    if gps:
        print(f'== 찍은 곳(GPS) 정보가 남은 사진 {len(gps)}개 (살펴봄): {", ".join(gps[:8])} ==')
        print(f'  문서에는 보이지 않지만 파일을 받은 사람이 찍은 곳을 알 수 있다. 지우려면: python3 tools/strip_exif.py {src} 사본.hwpx')
        nwarn += len(gps)
print(f'\n반드시 지움 {nfix} · 살펴봄 {nwarn} · 그림 {npic}')
sys.exit(1 if nfix else 0)
