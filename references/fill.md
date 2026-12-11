# 양식 채우기 상세: fill_hwpx.py, fill_cells_hwpx.py

SKILL.md의 요약을 넘는 동작·옵션을 정리한다.

## 양식 빈칸 채우기: scripts/fill_hwpx.py

`python3 scripts/fill_hwpx.py INPUT.hwpx replacements.json OUTPUT.hwpx [--allow-unmatched]`

replacements.json: `[["○○기관", "oo초등학교"], ...]`

- 원본은 절대 덮어쓰지 않는다(INPUT ≠ OUTPUT).
- 문단 전체 텍스트를 이어 붙여 치환하므로 한/글이 텍스트를 여러 run으로 쪼개 둔 경우에도 동작한다. `<hp:fwSpace/>`(고정폭 빈칸)·`<hp:tab/>`·`<hp:lineBreak/>` 같은 인라인 컨트롤 뒤의 글도 찾는다. 컨트롤은 글자 수 0으로 치므로 키는 `map_preflight.py dump`에 보이는 그대로 쓴다.
- 바뀐 부분만 고친다. 새 글은 일치가 시작된 run의 서식을 따르고, 다른 run의 글·서식과 일치 밖의 컨트롤은 그대로 남는다(일치 안에 낀 컨트롤은 바뀐 글과 함께 빠진다).
- 바꾼 문단의 줄 배치 캐시(`hp:linesegarray`)를 지운다. 바꾸지 않은 문단과 표를 담은 문단의 캐시는 그대로 두고, 칸 안 문단은 그 문단만 지운다. 지운 개수는 결과 JSON의 `lineseg_removed`로 알려 준다. 그래서 `fill_hwpx.py` 결과에는 `finalize_hwpx.py --strip-linesegarray`를 따로 돌릴 필요가 없다.
- 무언가 바뀌면 미리보기도 새로 만든다. `Preview/PrvText.txt`는 채운 본문으로(한컴과 같은 꼴, 앞 1024자), `Preview/PrvImage.png`는 같은 크기의 흰 쪽으로 바꿔 원래 글·그림이 남지 않게 한다. 실제 미리보기 그림은 한글에서 한 번 저장하면 다시 그려진다.
- **치환 게이트**: 키가 하나라도 문서에 없으면 아무것도 쓰지 않고 exit 2로 실패한다. `·/‧`, 따옴표, 대시처럼 눈에 띄지 않는 문자 차이가 원인이면 실제 원문을 제안해 준다. 무시하고 진행하려면 `--allow-unmatched`. 쓰기 뒤에는 출력에 원본 문구 잔재가 없는지도 검사한다(잔재가 있으면 exit 2).
- 키를 뽑을 때는 `python3 scripts/map_preflight.py dump 양식.hwpx`로 문단 텍스트를 그대로 본다. 키가 맞는지 미리 검증하려면 `map_preflight.py check 양식.hwpx --map map.json`.
- 양식의 표·서식·기호는 그대로 유지된다.

## 표 칸·문단을 주소로 채우기: scripts/fill_cells_hwpx.py

자리 표시 글자가 없는 빈 표 칸(예: "성명" 옆 빈칸)을 채울 때 쓴다.

```bash
python3 scripts/fill_cells_hwpx.py inspect 양식.hwpx                       # 문단 S0.P3, 표 칸 S0.T1.R2.C1 같은 주소와 글자
python3 scripts/fill_cells_hwpx.py preview 양식.hwpx labels.json           # 라벨("성명" 등) 옆·아래 칸 주소 후보(읽기 전용)
python3 scripts/fill_cells_hwpx.py fill 양식.hwpx 양식_작성.hwpx map.json
```

labels.json 형식과 후보를 자동으로 고르지 않는 경우는 [양식 사전점검](form-preflight.md)을 본다.

map.json: `{"cells": {"S0.T0.R1.C1": "3학년 2반", "S0.P5": "문단 전체를 이 글로"}, "replace": {"○○○": "홍길동"}}`. 라벨 칸이 아니라 그 옆 빈칸 주소에 넣는다. 자리 표시 글자 치환만 할 때는 위의 `fill_hwpx.py`(치환 게이트·잔재 검사)를 먼저 쓴다.

- 줄바꿈은 `\n`. 칸 문단에 한 줄씩 넣고, 문단보다 줄이 많으면 남는 줄은 마지막 문단 안에 줄 나눔(`hp:lineBreak`)으로 넣는다. 문단을 새로 만들지 않으므로 `check_hwpx.py 결과 원본` 구조 비교를 통과한다.
- **게이트**: 없는 주소나 찾지 못한 `replace` 키가 하나라도 있으면 아무것도 저장하지 않고 exit 2(혼동 문자 때문이면 실제 글자를 알려 준다). 그래도 저장하려면 맨 뒤에 `--allow-unmatched`.
- 미리보기를 채운 글로 다시 만든다(`PrvText.txt`는 새 글, `PrvImage.png`는 같은 크기 흰 쪽). 원본 양식의 썸네일이 결과에 남지 않는다.
- 바꾼 문단의 줄 배치 캐시만 지우고, 표·글상자를 품은 문단의 캐시는 둔다.
