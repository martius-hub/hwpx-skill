# 활동지와 형성평가지 만들기

편집 가능한 HWPX 활동지와 형성평가지. `scripts/gosu/`에 이미 들어 있는 `school`·`thinking` 엔진을 `hwpx_diagrams.py`로 실행한다. 별도 gosu 설치는 필요 없다.

```sh
python3 -m pip install lxml Pillow resvg-py
python3 scripts/hwpx_diagrams.py examples/school-worksheet.json
python3 scripts/hwpx_diagrams.py examples/school-formative.json
python3 scripts/verify_hwpx.py school-worksheet.hwpx
python3 scripts/verify_hwpx.py school-formative.hwpx
python3 scripts/render_hwpx.py school-worksheet.hwpx --output-dir worksheet-preview --expected-pages 1
```

예제는 현재 폴더에 각각 `school-worksheet.hwpx`, `school-formative.hwpx`를 만든다. 파일 이름 또는 내용을 바꾸려면 먼저 JSON을 복사하고 `output`과 필요한 `blocks`를 편집한다. 블록은 `{ "type": "…", … }` 꼴과 upstream의 `["부품", 위치 인자…, {이름 인자}]` 꼴을 모두 받는다.

더 긴 예시: `examples/school-formative-passage.json`(2단 국어 형성평가지: 지문 (가)·(나), `<보기>`·`<조건>`, 빠른 정답표, 해설), `examples/school-worksheet-organizers.json`(사고 도식 활동지), `examples/school-worksheet-routines.json`(생각 틀 활동지).

- `sheet_head`(`kind`, `title`, 선택 `subtitle`/`fields`)로 학년·반·번호·이름 칸까지 만들고, `goal`이나 `step_head`로 안내한다.
- `thinking_frame`은 `kind: "observe"` 같은 기본 틀 또는 `heads`와 `prompts`로 꾸민 틀을 만든다. `h`는 쓰는 칸 높이(mm).
- `work_table`은 `header`와 빈 줄 수 `n` 또는 셀 배열 `rows`를 받고, `row_h`로 높이(mm)를 정한다.
- `passage`는 지문을 넣는다. `question`은 `choices` 목록이나 `lines`/`ruled` 답란을 받는다. 정답은 학생 배포본 예제에 들어 있지 않다.

엔진 전체 부품·매개변수는 [hangeul-gosu 3.9.0 사양](https://github.com/yoorrard/hangeul-gosu/blob/v3.9.0/docs/spec.md)을 참고한다. 이 어댑터는 화면별 자동 맞춤(`autofit`/`flowfit`)을 연결하지 않는다. 배포 전 한컴에서 페이지 수, 쓰는 칸 높이, 잘린 줄이 없는지 확인한다(`rhwp` 미리보기는 참고).
