# 확정 문구, 수정 전후, 참고문헌 점검

```sh
python3 scripts/check_locked.py 수정본.hwpx locked.txt
python3 scripts/difftext.py 원본.hwpx 수정본.hwpx -o 변경표.md
python3 scripts/check_refs.py 수정본.hwpx
```

- `locked.txt`는 UTF-8로 저장하고 고정 문구를 한 줄에 하나씩 적는다. 띄어쓰기를 무시하고 본문에서 문구의 존재와 반복 횟수를 확인한다. 누락·변경은 종료 코드 1, 입력 오류는 2. 문구의 서식·위치·동일한 복제본의 위치는 보증하지 않는다.
- `difftext.py`는 추가·삭제·수정된 **글자**를 Markdown으로 보여 준다. `--full`은 변경 주변을 줄이지 않는다. 서식 불변 점검에는 `check_hwpx.py 수정본.hwpx 원본.hwpx`를 사용한다.
- `check_refs.py`는 저자-연도형 인용과 '참고문헌' 절을 간단히 대조한다. 경고만 내며 인용 누락이나 서지 정확성을 보증하지 않는다. 세 도구 모두 `.txt`도 받는다. 기초 HWPX 추출 범위는 `scripts/gosu/tools/dumptext.py`와 같다(머리말·꼬리말 제외).
- HWP↔HWPX 비교나 표·셀 단위 신구 대조는 외부 도구 [kordoc의 `compare --json`](https://github.com/chrisryugj/kordoc/blob/main/docs/usage.md)을 선택적으로 검토한다. 이 저장소의 의존성은 아니다.
