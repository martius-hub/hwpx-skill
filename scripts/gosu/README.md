# gosu (vendored)

이식 출처: https://github.com/yoorrard/hangeul-gosu (v3.8.0, MIT License, 저작권은 원저작자에게 있음).
라이선스 전문은 이 폴더의 LICENSE 파일을 따른다.

가져온 것:
- `engine/`, `presets/` — 한글 표·도형으로 된 편집 가능한 도식·그래프 엔진
- `tools/` 가운데 점검·변환 도구: lint_hwpx, lint_fit, check_numbers, check_privacy,
  check_official, dumptext, utf8io, hwp2hwpx, like

가져오지 않은 것(원저장소에만 있음): 렌더러·쪽 채움(autofit, render, flowfit 등),
그림 생성(images, preview_pdf), MCP 서버, 학교 활동지 설계서, check_all 나머지 항목.
의존성: Pillow, resvg-py(아이콘·그림을 쓸 때만), lxml, python-hwpx(hwp2hwpx 변환에만).
