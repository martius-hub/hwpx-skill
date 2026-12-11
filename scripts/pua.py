"""한컴 PUA(사용자 정의 영역) 글자 → 표준 유니코드 (표준 라이브러리만 사용).

한글은 글머리표·문자표 기호를 Symbol/Wingdings 계열 PUA(U+F020~U+F0FF)와 한컴 자체
보조 PUA-A(U+F0000대)에 저장한다. 그대로 읽으면 빈 네모로 깨지고 "(인)" 같은 글을 찾지 못한다.
표는 kordoc(MIT) src/shared/pua.ts·symbol-fonts.ts를 옮긴 것이며, 그 매핑의 출처는
rhwp(MIT) paragraph_layout.rs map_pua_bullet_char(한컴 PDF 대조 표)다.
매핑이 없는 PUA 글자는 그대로 둔다(옛한글 한양 PUA일 수 있다).
"""

_BMP = {
    0x6c: "●", 0x6d: "●", 0x6e: "■", 0x6f: "□", 0x70: "□", 0x71: "□", 0x72: "□",
    0x73: "⬧", 0x74: "⧫", 0x75: "◆", 0x76: "❖", 0x77: "⬥",
    0x9e: "·", 0x9f: "•", 0xa0: "·", 0xa1: "⚪", 0xa2: "○", 0xa3: "○", 0xa4: "◉", 0xa5: "◎",
    0xa7: "▪", 0xa8: "◻", 0xaa: "✦", 0xab: "★", 0xac: "✶", 0xad: "✴", 0xae: "✹",
    0x45: "☜", 0x46: "☞", 0x47: "☝", 0x48: "☟",
    0xfb: "✗", 0xfc: "✔", 0xfd: "☒", 0xfe: "☑",
    0xe8: "➔", 0xef: "⇦", 0xf0: "⇨", 0xf1: "⇧", 0xf2: "⇩",
    0x22: "✂", 0x36: "⌛", 0x4a: "☺", 0x4e: "☠", 0x52: "☼", 0x54: "❄", 0x58: "✠", 0x59: "✡",
}

# Wingdings 0x21~0xFF (빈 글자 = 정의 없음)
_WINGDINGS = (
    "🖉✂✁👓🕭🕮🕯🕿✆🖂🖃📪📫📬📭📁📂📄🗏🗐🗄⌛🖮🖰🖲🖳🖴🖫🖬✇✍🖎"
    "✌👌👍👎☜☞☝☟🖐☺😐☹💣☠🏳🏱✈☼💧❄🕆✞🕈✠✡☪☯ॐ☸♈♉♊"
    "♋♌♍♎♏♐♑♒♓🙰🙵●○■□□❑❒⬧⧫◆❖⬥⌧⮹⌘🏵🏶🙶🙷\0⓪"
    "①②③④⑤⑥⑦⑧⑨⑩⓿❶❷❸❹❺❻❼❽❾❿🙢🙠🙡🙣🙞🙜🙝🙟·•▪"
    "⚪○◯◉◎🔿▪◻🟂✦★✶✴✹✵⯐⌖⟡⌑⯑✪✰🕐🕑🕒🕓🕔🕕🕖🕗🕘🕙"
    "🕚🕛⮰⮱⮲⮳⮴⮵⮶⮷🙪🙫🙕🙔🙗🙖🙐🙑🙒🙓⌫⌦⮘⮚⮙⮛⮈⮊⮉⮋←→"
    "↑↓↖↗↙↘⬅➔⬆⬇⬉⬈⬋⬊⇦⇨⇧⇩⬄⇳⬀⬁⬃⬂🢬🢭✗✔☒☑\0"
)

_SUPPLEMENTARY = {
    0xf003b: "↓", 0xf02ef: "·", 0xf0854: "《", 0xf0855: "》", 0xf00da: "[예]",
    0xf080f: "━", 0xf0827: "■", 0xf03c5: "□", 0xf012b: "(인)", 0xf00e1: "(인)",
    0xf02fc: "►", 0xf031c: "■", 0xf03a0: "↵",
    0xf03ef: "한", 0xf03f0: "글", 0xf03f1: "과", 0xf03f2: "컴", 0xf03f3: "퓨", 0xf03f4: "터",
    0xf0090: "✺", 0xf02ec: "◇", 0xf02fb: "▸", 0xf03a7: "⊟", 0xf03a8: "⊞", 0xf03da: "□",
    0xf03ff: "□", 0xf0806: "┌", 0xf0807: "┬", 0xf0808: "┐", 0xf080c: "└", 0xf080e: "┘",
    0xf0810: "│", 0xf081c: "┈", 0xf0832: "═", 0xf0848: "━",
}


def _circled(n):
    """0 → ⓪, 1~20 → ①~⑳, 21~35 → ㉑~㉟, 36~50 → ㊱~㊿, 그 위는 (n)."""
    if n == 0:
        return "⓪"
    if n <= 20:
        return chr(0x2460 + n - 1)
    if n <= 35:
        return chr(0x3251 + n - 21)
    if n <= 50:
        return chr(0x32b1 + n - 36)
    return f"({n})"


def _tens(code):
    if 0xf0288 <= code <= 0xf0291:
        return code - 0xf0288
    if 0xf02ba <= code <= 0xf02c2:
        return code - 0xf02b9
    return None


def _units(code):
    if 0xf0292 <= code <= 0xf029b:
        return code - 0xf0292
    if 0xf02c3 <= code <= 0xf02cc:
        return code - 0xf02c3
    return None


def pua_char(ch):
    """글자 하나의 표시값(매핑이 없으면 None)."""
    code = ord(ch)
    if 0xf020 <= code <= 0xf0ff:
        low = code - 0xf000
        if low in _BMP:
            return _BMP[low]
        if 0x21 <= low <= 0xff:
            w = _WINGDINGS[low - 0x21]
            return None if w == "\0" else w
        return None
    if 0xf0000 <= code <= 0xf09ff:
        t = _tens(code)
        if t is not None:
            return _circled(t)
        if 0xf02b0 <= code <= 0xf02b9:
            return _circled(code - 0xf02b0)
        u = _units(code)
        if u is not None:
            return str(u)
        return _SUPPLEMENTARY.get(code)
    return None


def display_chars(text):
    """글자마다 표시값 목록(길이는 text와 같다). 두 자리 번호 조각(십의 자리 + 일의 자리)은
    앞 글자가 원 숫자 하나를, 뒤 글자가 빈 글을 맡는다."""
    out = []
    i = 0
    while i < len(text):
        if i + 1 < len(text):
            t, u = _tens(ord(text[i])), _units(ord(text[i + 1]))
            if t is not None and u is not None:
                out += [_circled(t * 10 + u), ""]
                i += 2
                continue
        out.append(pua_char(text[i]) or text[i])
        i += 1
    return out


def map_pua(text):
    """문자열의 한컴 PUA 글자를 표준 유니코드로."""
    return "".join(display_chars(text))
