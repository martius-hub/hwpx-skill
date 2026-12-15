"""HWPX를 고쳐 새 파일로 저장하는 도구들이 함께 쓰는 도우미 (표준 라이브러리만 사용).

redact_hwpx.py·memo_hwpx.py·seal_hwpx.py·image_hwpx.py가 쓴다. 원본은 고치지 않고, 바꾼 XML만
다시 쓰며, 본문이 바뀌면 미리보기(PrvText.txt·PrvImage.png)를 새로 만든다.
"""
import io
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zip_gate

from hwpx_common import (PREVIEW_CONTROL_TEXT, XML_DECL, blank_preview_image, png_size, preview_text,
                         section_names, write_package)
from pua import display_chars

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HC = "http://www.hancom.co.kr/hwpml/2011/core"
HH = "http://www.hancom.co.kr/hwpml/2011/head"
OPF = "http://www.idpf.org/2007/opf/"


def Q(tag, ns=HP):
    return f"{{{ns}}}{tag}"


def local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


class Package:
    """HWPX 묶음 하나. tree()로 XML을 읽어 고치고 save()로 새 파일에 쓴다."""

    def __init__(self, path):
        with open(path, "rb") as f:
            head = f.read(8)
        if head.startswith(b"\xd0\xcf\x11\xe0"):
            sys.exit("이 파일은 옛 .hwp(바이너리) 형식입니다. convert_hwp.py 또는 hwp2hwpx.py로 "
                     "HWPX로 바꾼 뒤 다시 실행하세요.")
        self.path = path
        self.zip = zip_gate.open_zip(path)
        self.names = [i.filename for i in self.zip.infolist()]
        self._trees = {}
        self.data = {}            # 이름 → 바꾼 bytes(또는 새로 넣은 파일)
        self.dirty = set()        # 다시 써야 할 XML 트리
        self.text_only = set()    # 글만 고치는 파일(저장 뒤 태그 순서가 원본과 같은지 본다)
        self.text_attrs = True    # text_only 검사에서 속성까지 볼지

    def close(self):
        self.zip.close()

    def read(self, name):
        return self.data[name] if name in self.data else self.zip.read(name)

    def sections(self):
        return section_names(self.names)

    def find(self, pattern):
        return next((n for n in self.names if re.search(pattern, n, re.I)), None)

    def tree(self, name):
        if name not in self._trees:
            raw = self.read(name)
            nsmap = {}
            for _ev, (prefix, uri) in ET.iterparse(io.BytesIO(raw), events=["start-ns"]):
                nsmap.setdefault(prefix, uri)
            for prefix, uri in nsmap.items():
                ET.register_namespace(prefix, uri)
            self._trees[name] = (ET.fromstring(raw), nsmap)
        return self._trees[name][0]

    def touch(self, name):
        self.dirty.add(name)

    def put(self, name, data):
        """파일을 바꾸거나 새로 넣는다(bytes 또는 str)."""
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.data[name] = data
        self._trees.pop(name, None)
        self.dirty.discard(name)
        if name not in self.names:
            self.names.append(name)

    def remove(self, name):
        self.names = [n for n in self.names if n != name]
        self.data.pop(name, None)

    def serialize(self, name):
        root, nsmap = self._trees[name]
        s = ET.tostring(root, encoding="unicode")
        m = re.match(r"<[^\s>]+", s)
        start = s[:s.index(">")]
        extra = "".join(f' xmlns:{p}="{u}"' for p, u in nsmap.items()
                        if p and f"xmlns:{p}=" not in start)
        return (XML_DECL + s[:m.end()] + extra + s[m.end():]).encode("utf-8")

    def save(self, out, refresh_preview=True, may_drop=()):
        if os.path.exists(out) and os.path.samefile(out, self.path) \
                or os.path.realpath(out) == os.path.realpath(self.path):
            sys.exit("원본과 다른 파일 이름으로 저장해 주세요.")
        for name in list(self.dirty):
            data = self.serialize(name)
            ET.fromstring(data)                       # 다시 읽히지 않으면 저장하지 않는다
            self.data[name] = data
        body_changed = any(n in self.data for n in self.sections())
        files = []
        for name in self.names:
            data = self.read(name)
            if refresh_preview and body_changed:
                if name == "Preview/PrvText.txt":
                    data = preview_text([self.read(n) for n in self.sections()])
                elif name.startswith("Preview/PrvImage"):
                    data = blank_preview_image(data) or data      # PNG만이 아니라 JPEG·GIF·BMP 미리보기도
            files.append((name, data))
        write_package(out, files)
        import integrity
        orig = [i.filename for i in self.zip.infolist()]
        integrity.guard(self.path, out, changed=set(self.data), text_only=self.text_only, attrs=self.text_attrs,
                        added=[n for n in self.names if n not in orig],
                        removed=[n for n in orig if n not in self.names], may_drop=may_drop)


def parents_of(root):
    return {child: parent for parent in root.iter() for child in parent}


def ancestors(el, parents):
    node = parents.get(el)
    while node is not None:
        yield node
        node = parents.get(node)


def own_ts(p):
    """문단 p 자신의 hp:t(표·글상자·메모·각주 안 문단의 글은 뺀다)."""
    inner = set()
    for sub in p.iter(Q("subList")):
        inner.update(sub.iter(Q("t")))
    return [t for t in p.iter(Q("t")) if t not in inner]


def body_paragraphs(root, parents):
    """본문·표 칸·글상자 문단(메모·각주·미주·머리말·꼬리말 안 문단은 뺀다), 문서 순서."""
    skip = {"fieldBegin", "footNote", "endNote", "header", "footer"}
    return [p for p in root.iter(Q("p"))
            if not any(local(a.tag) in skip for a in ancestors(p, parents))]


def text_map(p, display=True):
    """문단 글과 글자마다의 자리 (t, 'text'|('tail', child), 위치). 인라인 컨트롤(탭·줄 나눔·
    빈칸)은 그 글자(줄 나눔은 빈칸)로 넣고 자리는 None. display면 한컴 PUA 기호를 표시값으로
    펴서(한 글자가 여러 글자가 될 수 있다) 같은 자리를 준다."""
    text, locs = [], []

    def add(s, owner, kind):
        shown = display_chars(s) if display else list(s)
        for i, piece in enumerate(shown):
            for ch in piece:
                text.append(ch)
                locs.append((owner, kind, i))

    for t in own_ts(p):
        add(t.text or "", t, "text")
        for child in t:
            ch = PREVIEW_CONTROL_TEXT.get(local(child.tag), "")
            for c in ch:
                text.append(c)
                locs.append(None)
            add(child.tail or "", t, ("tail", child))
    return "".join(text), locs


def drop_lineseg(p):
    """바꾼 문단 p의 줄 배치 캐시를 지운다. 표·글상자를 품은 문단은 캐시가 개체 높이도
    담고 있어 그대로 둔다(fill_hwpx.py와 같은 규칙)."""
    if any(q is not p for q in p.iter(Q("p"))):
        return 0
    segs = p.findall(Q("linesegarray"))
    for ls in segs:
        p.remove(ls)
    return len(segs)


def split_t(t, kind, index, parents):
    """hp:t를 글 위치에서 둘로 나눈다. 뒤쪽 글과 인라인 컨트롤을 담은 새 hp:t를 run 안
    바로 뒤에 넣고 돌려준다(속성은 그대로)."""
    run = parents[t]
    t2 = ET.Element(t.tag, dict(t.attrib))
    children = list(t)
    if kind == "text":
        t2.text, t.text = (t.text or "")[index:], (t.text or "")[:index]
        moved = children
    else:
        child = kind[1]
        t2.text, child.tail = (child.tail or "")[index:], (child.tail or "")[:index]
        moved = children[children.index(child) + 1:]
    for c in moved:
        t.remove(c)
        t2.append(c)
    run.insert(list(run).index(t) + 1, t2)
    parents[t2] = run
    for c in moved:
        parents[c] = t2
    return t2


def cut_point(locs, at, text_len):
    """글자 위치 at 앞을 가르는 자리 (t, kind, index). at이 글 끝이면 마지막 글자 뒤."""
    if at < text_len and locs[at] is not None:
        return locs[at]
    for j in range(at - 1, -1, -1):
        if locs[j] is not None:
            t, kind, i = locs[j]
            return t, kind, i + 1
    for j in range(at, text_len):
        if locs[j] is not None:
            return locs[j]
    return None


def fragment(xml):
    """hp:·hc: 접두어를 쓴 XML 조각 하나를 요소로."""
    wrapped = re.sub(r"^<([\w:]+)", rf'<\1 xmlns:hp="{HP}" xmlns:hc="{HC}"', xml.strip(), count=1)
    return ET.fromstring(wrapped)


def max_numeric_id(pkg, attrs=("id", "instid"), limit=2 ** 31 - 1):
    best = 0
    rx = re.compile(r'\b(?:%s)="(\d{1,10})"' % "|".join(attrs))
    for name in pkg.sections():
        for m in rx.finditer(pkg.read(name).decode("utf-8", "replace")):
            v = int(m.group(1))
            if v < limit:
                best = max(best, v)
    return best


def image_kind(data):
    """그림 바이트 → (확장자, MIME, (너비, 높이) 또는 None)."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", "image/png", png_size(data)
    if data[:3] == b"\xff\xd8\xff":
        return "jpg", "image/jpeg", _jpeg_size(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif", "image/gif", (int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little"))
    if data[:2] == b"BM":
        return "bmp", "image/bmp", (int.from_bytes(data[18:22], "little"),
                                    abs(int.from_bytes(data[22:26], "little", signed=True)))
    return None, None, None


def _jpeg_size(data):
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker == 0xFF:                   # 표준이 허용하는 채움 바이트(FF FF …)
            i += 1
            continue
        if marker in (0xD9, 0xDA):           # 그림 끝·스캔 시작 전에 SOF가 없으면 크기를 모른다
            break
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None
