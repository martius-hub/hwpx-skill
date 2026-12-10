# rhwp 렌더·변환 엔진 호환성

기본 번들은 **0.7.12**다. Node로 렌더했을 때 `render.json`의 `rhwp_version`에서 확인할 수 있다. 기존 보정은 0.7.12의 반복 헤더가 있는 긴 흐름 표에만 맞춘 것이다. `rhwp`는 페이지 확인을 돕는 근사 렌더러이며, 최종 판정은 한컴에서 한다.

## 0.9.2 교체 시험 (2026-12-10)

공식 npm `@rhwp/core@0.9.2`에서 JS와 WASM 두 파일을 함께 임시 교체하고 아래 입력을 비교했다. `rhwp_render.mjs`를 직접 사용한 경우와, 기존 표 보정을 거치는 `render_hwpx.py`를 구분한다.

| 입력 | Node SVG 직접 (0.7.12 → 0.9.2) | 현재 Python 렌더 경로 (0.7.12 → 0.9.2) |
|---|---|---|
| 보도자료 참조본 | 5 → 5쪽 | 5 → 6쪽 |
| 문제지/답안지 참조본 | 3 → 3쪽 | 3 → 6쪽 |
| 활동지·형성평가지 예제 | 별도 측정 안 함 | 각각 1 → 1쪽 |
| 95개 본문 행의 합성 긴 표 | 별도 측정 안 함 | 4 → 3쪽, 0.9.2 첫 쪽의 본문 채움 지표 0% |

직접 HWP 변환은 양쪽 모두 표준근로계약서 샘플을 열고 HWPX 패키지 검사를 통과했다. XML 텍스트 runs는 123→282로 달라져, 구조·편집 결과의 동등성을 뜻하지 않는다. WASM 자체도 4,536,690→29,232,856바이트(약 4.3→27.9 MiB, 6.4배)로 커졌다.

따라서 0.9.2를 기본 번들에 넣지 않았다. 다음 교체 시험에서는 0.7.x 표 보정을 버전별로 분리하고, 긴 표와 문제지/답안지의 쪽 나눔을 한컴에서 대조한다.

## 선택 네이티브 CLI

[공식 v0.9.2 릴리스](https://github.com/edwardkim/rhwp/releases/tag/v0.9.2)의 Linux x86-64 배포 바이너리는 `GLIBC_2.39`가 필요하다. 릴리스 SHA-256과 대조한 바이너리도 glibc 2.35에서는 `--version`부터 실행되지 않았다. 호환 환경에서만 별도로 설치해 `rhwp --version`과 PDF 샘플을 확인한다. 이 저장소는 네이티브 CLI를 설치하거나 호출하지 않는다. `export-pdf`의 사용법은 [업스트림 PDF 안내](https://github.com/edwardkim/rhwp/blob/v0.9.2/mydocs/manual/pdf_developer_onboarding.md)를 본다.

재현 자료: [공식 npm 0.9.2](https://registry.npmjs.org/@rhwp/core/-/core-0.9.2.tgz), [변환용 근로계약서 샘플](https://github.com/jkf87/hwpx-skill/blob/cb0caeab45465193dd374b54c565c9bcf065ec7e/tests/fixtures/labor_template.hwp).
