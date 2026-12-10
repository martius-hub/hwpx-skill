# 새 HWPX 문서만 자동 조판하기 (선택)

```sh
python3 scripts/typeset.py 새로만든.hwpx -o 조판본.hwpx --new-document
python3 scripts/verify_hwpx.py 조판본.hwpx
python3 scripts/render_hwpx.py 조판본.hwpx --output-dir 조판미리보기
```

본문·목록의 줄바꿈과 들여쓰기, 표 너비·높이, 긴 표의 줄 나눔 등을 조정할 수 있다. 결과에서 공백을 제외한 글자와 이미지 참조가 유지되었는지 점검한다. 시작·저장 직전 원본 SHA-256을 대조하며, 원본이나 기존 출력 경로를 덮지 않는다. 결과는 입력과 다른 새 `.hwpx` 파일이어야 한다. 기본 생성 과정에는 자동으로 적용하지 않는다. `--new-document`는 새로 만든 문서라는 확인 표시라서 빼면 실행되지 않는다. `--keep-long-tables-inline`으로 긴 표 나눔을 원래 설정대로, `--plain-cells`로 표 칸 안 특수 공백 추가 없이 실행할 수 있다.

**수정 지시를 받은 양식과 편집 제한이 있는 문서는 이 스크립트에 넣지 않는다.** 상대 위치·서식을 조정하는 기능이라 양식 구조 보존 검사에 실패하는 것이 정상이다. 배포 전 한컴에서 표 셀의 잘린 글, 쪽 나눔, 반복 헤더를 직접 확인한다.

## 보도자료 입력 스키마 검토

[jkf87의 `bodojaryo.py`](https://github.com/jkf87/hwpx-skill/blob/cb0caeab45465193dd374b54c565c9bcf065ec7e/scripts/bodojaryo.py)는 보도시점·배포, 제목·보조 제목·부제 목록, 본문 `[깊이, 문구]`(0~2), 부서·책임자·담당자·연락처 객체를 별도로 받는다. 특정 레퍼런스의 표 위치와 스타일을 전제로 하므로 현재 `templates/press-release.hwpx`에 그대로 연결하지 않는다. 반복 제작이 필요해질 때 먼저 우리 템플릿의 입력 주소와 필수 항목을 매핑하고, 기존 `fill`과 구조 점검으로 확인한다.
