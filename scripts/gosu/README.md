# gosu (vendored)

이식 출처: https://github.com/yoorrard/hangeul-gosu (MIT License, 저작권은 원저작자에게 있음).
v3.8.0에서 가져왔고 v3.9.0(2026-12-11)과 대조했다: v3.9.0은 Windows 렌더러 준비(setup_renderer.py,
render.py, install.py)만 바뀌어, 아래 가져온 파일은 v3.9.0과 같다(로컬 수정 제외).
라이선스 전문은 이 폴더의 LICENSE 파일을 따른다.

가져온 것:
- `engine/`, `presets/` — 한글 표·도형으로 된 편집 가능한 도식·그래프 엔진
- `tools/` 가운데 점검·변환 도구: lint_hwpx, lint_fit, check_numbers, check_privacy,
  check_official, dumptext, utf8io, hwp2hwpx, like

로컬 수정(원저장소와 다른 곳):
- `tools/lint_hwpx.py`, `tools/lint_fit.py` — 주석·처리 명령 노드(태그가 문자열이 아닌 것)를 건너뛴다
- `tools/hwp2hwpx.py` — 출력 .hwpx가 이미 있으면 덮어쓰지 않고 멈춘다(`--force`로 덮어씀)

가져오지 않은 것(원저장소에만 있음): 렌더러·쪽 채움과 준비 도구(autofit, render, flowfit, setup_renderer 등),
그림 생성(images, preview_pdf), MCP 서버, 학교 활동지 설계서, check_all 나머지 항목.
의존성: Pillow, resvg-py(아이콘·그림을 쓸 때만), lxml, python-hwpx(hwp2hwpx 변환에만).
