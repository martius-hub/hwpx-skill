"""그림 파일(bytes)에서 사진 정보(EXIF: 찍은 곳·기기·날짜, XMP, IPTC)를 떼어 낸다 (표준 라이브러리만 사용).

- 그림 자료는 다시 압축하지 않는다(화질 그대로). 정보 덩이만 뺀다.
- JPEG의 방향(Orientation) 값은 남긴다: 휴대전화 세로 사진이 문서에서 눕지 않게, 방향 하나만 든
  작은 EXIF로 바꿔 넣는다.
- 짜임이 낯선 파일은 건드리지 않는다(None).

yoorrard/hangeul-gosu(MIT) engine/hwpx.py의 _jpeg_drop_meta·_png_drop_meta·drop_meta를 옮기고,
방향 값 읽기·쓰기를 Pillow 없이 하도록 바꿨다.
"""
import struct

JPEG = b"\xff\xd8"
PNG = b"\x89PNG\r\n\x1a\n"


def _orientation(tiff):
    """EXIF(TIFF) 덩이에서 방향 값(1~8). 없거나 읽지 못하면 None."""
    order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
    if order is None or len(tiff) < 8:
        return None
    try:
        first = struct.unpack(order + "I", tiff[4:8])[0]
        count = struct.unpack(order + "H", tiff[first:first + 2])[0]
        for k in range(count):
            at = first + 2 + 12 * k
            tag, kind = struct.unpack(order + "HH", tiff[at:at + 4])
            if tag == 0x0112 and kind == 3:
                value = struct.unpack(order + "H", tiff[at + 8:at + 10])[0]
                return value if 1 <= value <= 8 else None
    except struct.error:
        return None
    return None


def _orientation_app1(value):
    """방향 값 하나만 든 APP1 내용(Exif 머리 + TIFF)."""
    tiff = b"MM\x00\x2a" + struct.pack(">I", 8) + struct.pack(">H", 1)
    tiff += struct.pack(">HHIHH", 0x0112, 3, 1, value, 0) + struct.pack(">I", 0)
    return b"Exif\x00\x00" + tiff


def _is_meta(marker, body):
    if marker == 0xED:                                   # APP13: IPTC(포토샵)
        return True
    return marker == 0xE1 and (body.startswith(b"Exif") or body.startswith(b"http://ns.adobe.com/xap"))


def _jpeg(data, keep_orientation):
    out, i, n = [JPEG], 2, len(data)
    orientation = None
    while i + 4 <= n:
        if data[i] != 0xFF:
            return None
        m = data[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0xDA, 0xD9):                            # 그림 자료 시작: 나머지는 그대로
            if keep_orientation and orientation not in (None, 1):
                body = _orientation_app1(orientation)
                out.append(b"\xff\xe1" + (len(body) + 2).to_bytes(2, "big") + body)
            out.append(data[i:])
            return b"".join(out)
        if 0xD0 <= m <= 0xD7 or m == 0x01:
            out.append(data[i:i + 2])
            i += 2
            continue
        size = int.from_bytes(data[i + 2:i + 4], "big")
        if size < 2 or i + 2 + size > n:
            return None
        seg = data[i:i + 2 + size]
        body = seg[4:]
        if _is_meta(m, body):
            if m == 0xE1 and body.startswith(b"Exif\x00\x00") and orientation is None:
                orientation = _orientation(body[6:])
        else:
            out.append(seg)
        i += 2 + size
    return None


def _png(data):
    out, i = [data[:8]], 8
    while i + 8 <= len(data):
        ln = int.from_bytes(data[i:i + 4], "big")
        typ = data[i + 4:i + 8]
        if i + 12 + ln > len(data):
            return None
        chunk = data[i:i + 12 + ln]
        body = data[i + 8:i + 8 + ln]
        drop = typ == b"eXIf" or (typ in (b"tEXt", b"zTXt", b"iTXt") and (
            body.startswith(b"Raw profile type exif") or body.startswith(b"XML:com.adobe.xmp")))
        if not drop:
            out.append(chunk)
        i += 12 + ln
        if typ == b"IEND":
            return b"".join(out)
    return None


def strip(data, keep_orientation=True):
    """사진 정보를 뗀 bytes. 뗄 것이 없거나 JPEG·PNG가 아니거나 짜임이 낯설면 None."""
    if data[:2] == JPEG:
        out = _jpeg(data, keep_orientation)
    elif data[:8] == PNG:
        out = _png(data)
    else:
        return None
    return out if out is not None and out != data else None


def has_meta(data):
    """사진 정보 덩이(방향만 든 작은 EXIF는 빼고)가 남아 있으면 True."""
    if data[:2] == JPEG:
        i, n = 2, len(data)
        while i + 4 <= n and data[i] == 0xFF:
            m = data[i + 1]
            if m in (0xDA, 0xD9):
                return False
            if 0xD0 <= m <= 0xD7 or m in (0x01, 0xFF):
                i += 1 if m == 0xFF else 2
                continue
            size = int.from_bytes(data[i + 2:i + 4], "big")
            body = data[i + 4:i + 2 + size]
            if _is_meta(m, body):
                orientation = _orientation(body[6:]) if body.startswith(b"Exif\x00\x00") else None
                if not (orientation and body == _orientation_app1(orientation)):
                    return True
            i += 2 + size
        return False
    if data[:8] == PNG:
        return _png(data) not in (None, data)
    return False
