# Mermaid 13.0.0 (흐름도 배치용 번들)

`scripts/mermaid_layout.mjs`가 Mermaid 흐름도를 배치할 때 쓰는 번들이다. 브라우저 없이 Node.js 20+에서 돈다.

- 출처: https://github.com/mermaid-js/mermaid (npm `@mermaid-js/mermaid-base@13.0.0`, `@mermaid-js/diagram-flowchart@13.0.0`과 그 의존 `@mermaid-js/core@13.0.0`, `@mermaid-js/shared@13.0.0`)
- 라이선스: MIT, Copyright (c) 2014 - 2026 Knut Sveidqvist. 전문은 `LICENSE`(네 패키지 모두 같은 글)
- `@mermaid-js/core`에 들어 있는 다른 코드의 고지는 `THIRD_PARTY_NOTICES-core`(패키지의 `THIRD_PARTY_NOTICES` 그대로)
- 바꾼 것: 없음. 두 패키지를 esbuild로 한 파일(ESM, 압축)로 묶기만 했다. 각 소스의 라이선스 주석은 파일 끝에 남는다

다시 만들기(버전을 올릴 때는 네 패키지를 같은 버전으로 맞춘다):

```bash
mkdir build && cd build && npm init -y
npm install --ignore-scripts --save-exact @mermaid-js/mermaid-base@13.0.0 @mermaid-js/diagram-flowchart@13.0.0 esbuild@0.25.0
printf "export { default as mermaid } from '@mermaid-js/mermaid-base';\nexport { flowchart } from '@mermaid-js/diagram-flowchart';\n" > entry.mjs
npx esbuild entry.mjs --bundle --format=esm --platform=neutral --main-fields=module,main --minify --legal-comments=eof --outfile=mermaid-flowchart.mjs
```

Mermaid core의 README는 "빌드 사이에 API가 바뀔 수 있으니 버전을 정확히 고정하라"고 한다. `mermaid_layout.mjs`는 공개된 확장 훅(`postParse`·`postLayout`)만 쓰지만, 버전을 올리면 `tests/test_mermaid.py`를 꼭 돌린다.
