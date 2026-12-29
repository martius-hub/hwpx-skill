# Third-Party Notices

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.
This product was developed with reference to Hancom's public documentation of the Hangul document file format (.hwp).

## jkf87/hwpx-skill

- Source: https://github.com/jkf87/hwpx-skill
- License: MIT
- Copyright notice: Copyright (c) 2026 jkf87
- Retained license text: [`licenses/jkf87-hwpx-skill-LICENSE.txt`](licenses/jkf87-hwpx-skill-LICENSE.txt)

The following files are copies or adaptations of that project's files:

**Copied unmodified** (kept byte-identical with upstream):

- `scripts/atomic_io.py`
- `scripts/document_model.py`
- `scripts/hancom_worker.py` — Windows 한컴 COM 워커
- `scripts/convert_hwp_hancom.ps1` — HWP → HWPX 변환
- `templates/base/Preview/PrvImage.png` — restored from upstream (commit cb0caea)
- `templates/base`, `templates/geomto`, `templates/gonmun`, `templates/yoyak` (gonmun2025·minutes·proposal·report는 아래 Adapted)
- `assets/problem-answer-reference.hwpx` — 문제지/답안지 생성기의 복제 원본
- `tests/fixtures/labor_template.hwp` — HWP 변환 회귀 테스트용 표준근로계약서 샘플 (upstream `tests/fixtures/labor_template.hwp`, commit cb0caea)

**Adapted** (changed from upstream):

- `scripts/gonmun_lint.py` — 공문서 작성법 검수 (2025 행정업무운영 편람). Local changes: a
  `utf8_stdio()` call, `.hwpx` text is read per paragraph (tables as `| cell |` rows, spaces kept)
  through `scripts/doc_lines.py` with a block address on each finding and a `--json` alias, and rules/word
  lists adapted from chrisryugj/kordoc (MIT, below).

- `scripts/render_hwpx.py`, `scripts/page_review.py`, `scripts/rhwp_render.mjs`
  include local changes to page rendering, diagnostics, or version guidance.
- `scripts/fix_namespaces.py` and `scripts/rhwp_convert.mjs` include local CLI help.
- `scripts/validate.py` (구조 검사), `scripts/package_inspection.py` (패키지 점검) and `scripts/hwpx_helpers.py` open packages
  through `scripts/zip_gate.py`; `validate.py` also adds the `utf8_stdio()` call, and `hwpx_helpers.py` replaces
  files through `atomic_io.replace_file`.
- `scripts/typeset_checks.py` (조판 점검) adds a check for cell background images stretched to the cell and a contrast check for text
  inside drawn shapes, and points the photo-location finding at `redact_hwpx.py --exif-only`.
- `scripts/finalize_hwpx.py` and `scripts/munche_lint.py` add a `utf8_stdio()` call at the start of the
  `__main__` block, so Korean output does not stop with UnicodeEncodeError under a Windows code page.
  `scripts/munche_lint.py` also reads `.hwpx` input through `scripts/doc_lines.py` and adds block addresses
  (`S0.P3`, `S0.T1.R2.C1`) to its findings, and takes line kinds, quote stripping, code fences and the
  summary-box exemption from chrisryugj/kordoc (MIT, below). The rest of each file is unchanged from upstream.
- `scripts/build_hwpx.py`, `scripts/gonmun.py`, `scripts/yoyak.py` and `scripts/geomto.py` add the same
  `utf8_stdio()` call, plus local changes: 문서요지·키워드 (`--summary`, `--keywords`, and the `요지`·`키워드`
  input keys) written to the document information, sample values for them, and in `build_hwpx.py` the
  refusal of overlay folders without a body.
- `templates/proposal`, `templates/report`, `templates/minutes` and `templates/gonmun2025`: placeholders
  rewritten as `{{…}}` keys and date slots as `YYYY. MM. DD.`; the `charPr` items of `report` were put in id order; `proposal` and `report` carry a page-number
  control (bottom centre, `- 1 -`) instead of the fixed `- 1 -` text paragraph; the `gonmun2025` paragraph
  line spacing was adjusted.

- `scripts/typeset.py` from `cb0caea` is opt-in for new documents and writes only to a new path. It includes the upstream glyph-width and table rules adapted from hangeul-gosu (MIT notice below). The glyph-width table and line estimate now live in `scripts/glyph_width.py` (moved unchanged, plus a character-break `char_lines`), shared with `scripts/drift_check.py`.

- `scripts/build_problem_answer_sheet.py` — the first paragraph and page break
  now use charPr/paraPr 0; upstream used helper defaults (25/40/41) that the
  problem-answer reference header does not define.
- `scripts/hwpx_common.py` — the confusable-character fold table (`fold`, `is_pua`)
  shared by `fill_hwpx.py`, `fill_cells_hwpx.py` and `map_preflight.py` is from
  `scripts/map_preflight.py`.
- `scripts/hwpx_export_patch.py` — 변환 결과 정규화. Local change: the upstream step that deleted
  whitespace-only `<hp:t>` runs placed right before an `<hp:tbl>` was removed. That whitespace belongs to
  the source paragraph; deleting it moved tables and dropped pages from converted documents.
- `scripts/fill_cells_hwpx.py` — the near-match hint for unmatched keys are adapted from `scripts/map_preflight.py`.
  The address-based inspect/fill logic is original to this repository.
- `scripts/fill_hwpx.py` — the preflight/unmatched-key gate and residue check are
  adapted from `scripts/map_preflight.py` and `scripts/fill_hwpx.py` of
  jkf87/hwpx-skill; the confusable-character fold table it uses (now in
  `hwpx_common.py`) is from `map_preflight.py`. Full MIT notice embedded in the file.
- `scripts/map_preflight.py` — 치환 맵 사전검증. `check` also accepts the
  `[[key, value]]` map format that this repo's `fill_hwpx.py` uses and writes
  `--fix` output in the same format it was given.
- `scripts/convert_hwp.py` — upstream ran its own `fill_hwpx.py check --strict`
  as the post-conversion check; this repo's fill_hwpx.py has a different CLI,
  so the check calls our `verify_hwpx.py` instead. Everything else unchanged.

`scripts/page_review.py` additionally contains logic that upstream adapted from
yoorrard/hangeul-gosu (MIT), the same project vendored under `scripts/gosu/`.

## 행정안전부 보도자료 샘플

- File: `templates/press-release.hwpx`
- Source: 행정안전부 보도자료 「“복잡한 민원은 한 번에, 국민 편의는 더 크게” 행안부, 원스톱 행정서비스 우수 지방정부 선정」 (2026. 12. 10.)
- Terms: the document carries the 공공누리 제1유형(출처표시) mark: reuse, including modification and commercial use, with attribution to 행정안전부.
- Local changes: only the layout is kept. Every headline, body paragraph, note, department name and table entry was replaced with `{{…}}` placeholders, the case table was cut from 10 rows to 3, and the contact officials' names and numbers are separate `{{책임자 성명}}`, `{{책임자 전화}}`, `{{담당자 성명}}`, `{{담당자 전화}}` keys. The 행정안전부 symbol, the government slogan logo and the two footer marks (`BinData/image1`–`image4`), which 공공누리 does not license, were replaced with blank grey images, and the picture captions naming the original files were replaced with generic alt text (기관 로고, 정부 슬로건, 대한민국 정책브리핑 바로가기, 공공누리 제1유형 표시).

## mermaid-js/mermaid

- Source: https://github.com/mermaid-js/mermaid
- Version: 13.0.0 (npm `@mermaid-js/mermaid-base`, `@mermaid-js/diagram-flowchart`, `@mermaid-js/core`, `@mermaid-js/shared`, all 13.0.0)
- License: MIT
- Copyright notice: Copyright (c) 2014 - 2026 Knut Sveidqvist
- Retained license text: [`scripts/vendor/mermaid/LICENSE`](scripts/vendor/mermaid/LICENSE)

`scripts/vendor/mermaid/mermaid-flowchart.mjs` bundles the four packages unchanged
with esbuild (one minified ESM file, legal comments kept at the end). It lays out
flowcharts for `scripts/mermaid_layout.mjs` (`hwpx_diagrams.py`'s `mermaid` block);
the drawing itself is done in `scripts/mermaid_hwpx.py` with Hangul shapes. The
third-party notices shipped in `@mermaid-js/core` (for example the port of
@braintree/sanitize-url, MIT) are kept unchanged in
`scripts/vendor/mermaid/THIRD_PARTY_NOTICES-core`. Build steps:
`scripts/vendor/mermaid/README.md`.

## edwardkim/rhwp

- Source: https://github.com/edwardkim/rhwp
- Version: 0.9.3 (vendored from the official npm package `@rhwp/core@0.9.3`)
- License: MIT
- Copyright notice: Copyright (c) 2025-2026 Edward Kim
- Retained license text: [`scripts/vendor/rhwp/LICENSE`](scripts/vendor/rhwp/LICENSE)

`scripts/vendor/rhwp/` (rhwp.js, rhwp_bg.wasm) is the vendored rhwp WASM
runtime used by `scripts/convert_hwp.py` and `scripts/render_hwpx.py` as the
cross-platform fallback when Hancom Office is unavailable. First vendored
(0.7.12) via jkf87/hwpx-skill; replaced with 0.9.2, then
0.9.3, from npm. The package's
`notices/` folder (third-party code and font licenses for what is built into
the WASM, starting at `notices/THIRD_PARTY_LICENSES.md`) is kept unchanged at
`scripts/vendor/rhwp/notices/`.

`templates/standard-forms/gian.hwpx` and `gian-simple.hwpx` (일반기안문·간이기안문, 「행정업무의
운영 및 혁신에 관한 규정 시행규칙」, formerly 「행정 효율과 협업 촉진에 관한 규정 시행규칙」, 별지 제1·2호서식 with click-here fields) and their example values
`examples/forms/gian-fields.json` and `gian-simple-fields.json` are rhwp's standard form assets
(Copyright 2025-2026 Edward Kim, MIT), taken from chrisryugj/kordoc `templates/` (v4.25.79), where they
are redistributed under `THIRD_PARTY/rhwp-forms.txt`. In both files the `paraPr` items of `header.xml` were put in id order (values
unchanged). In `gian.hwpx`
the fixed text `  1부.  끝.` after the 붙임 field was removed and the field's guide text changed to
`예: 계획서 1부.  끝.`, so the field value carries the whole attachment line (none, one, or several
attachments). The example values are copied with the date range written as `∼` without spaces, the
contact details replaced by `○○` placeholders, and the 붙임 value in `gian-fields.json` written as
`시범사업 계획서 1부.  끝.`. Retained license text: [`licenses/rhwp-forms-LICENSE.txt`](licenses/rhwp-forms-LICENSE.txt)

## RHWP Public Batang (googlefonts/batang)

- Name: RHWP Public Batang (Regular) — 바탕(Batang) 메트릭 호환 대체 글꼴
- License: OFL-1.1
- Copyright notice: Copyright 2024 The Batang and Gungsuh Project Authors (https://github.com/googlefonts/batang)
- Source: https://github.com/googlefonts/batang (Google Fonts `ofl/batang/Batang-Regular.ttf`), as renamed and
  compressed by edwardkim/rhwp: https://github.com/edwardkim/rhwp/blob/c200afa55c4a8f27ba8ea7530d95bb05f072fd68/assets/fonts/RHWPPublicBatang-Regular.woff2
- Retained license text: [`scripts/vendor/fonts/RHWPPublicBatang-OFL.txt`](scripts/vendor/fonts/RHWPPublicBatang-OFL.txt)

**Copied unmodified**:

- `scripts/vendor/fonts/RHWPPublicBatang-Regular.woff2` — byte-identical with rhwp's
  `assets/fonts/RHWPPublicBatang-Regular.woff2` (sha256
  `20d454f45cdf29cc4619e769f1f59f3b8920941b6b274a530e82d3b75e24dbfb`, the value listed for it in
  `scripts/vendor/rhwp/notices/assets/fonts/licenses/font-notices.json`). rhwp made it from the official OFL
  original by renaming the family, full and PostScript names to `RHWP Public Batang` and compressing the whole
  TTF to WOFF2; no glyphs, mappings, advances or features were removed.
- `scripts/vendor/fonts/RHWPPublicBatang-OFL.txt` — rhwp's `assets/fonts/licenses/RHWPPublicBatang-OFL.txt`
  (identical to the copy under `scripts/vendor/rhwp/notices/`).

`scripts/rhwp_render.mjs` loads this font in `pages.html` with `@font-face` and adds `RHWP Public Batang` to the
serif font lists of rhwp's page SVGs, right after the Batang names, so pages are drawn with a Batang-compatible
face where Batang is not installed. It also adds it at the end of the sans-serif lists, before the emoji fonts,
for symbols Pretendard lacks. Only the Regular face is bundled; the Gungsuh faces are not. rhwp's own font lists
for 궁서 also name Batang, so 궁서 text gets the same face (Batang shapes at rhwp's 궁서 positions).

`Batang` is a Reserved Font Name of the original; the renamed `RHWP Public Batang` is kept as rhwp distributes it and
must not be renamed back.

## RHWP Old Hangul (Adobe Source Han Serif K subset)

- Name: RHWP Old Hangul (Regular) — 옛한글 자모·합자 대체 글꼴
- License: OFL-1.1, with Reserved Font Name 'Source'
- Copyright notice: © 2017-2024 Adobe (http://www.adobe.com/), with Reserved Font Name 'Source'. (the font's name
  table); the retained license text reads "Copyright 2017-2022 Adobe"
- Source: Adobe Source Han Serif K (https://github.com/adobe-fonts/source-han-serif), subset and renamed by
  edwardkim/rhwp: https://github.com/edwardkim/rhwp/blob/c200afa55c4a8f27ba8ea7530d95bb05f072fd68/assets/fonts/RHWPOldHangul-Regular.woff2
- Retained license text: [`scripts/vendor/fonts/SourceHanSerifK-OFL.txt`](scripts/vendor/fonts/SourceHanSerifK-OFL.txt)

**Copied unmodified**:

- `scripts/vendor/fonts/RHWPOldHangul-Regular.woff2` — byte-identical with rhwp's
  `assets/fonts/RHWPOldHangul-Regular.woff2` (sha256
  `1a45a61e9a320c1bc62ca1401f7b23ceffffe8133dc2a9650ad4e12524f8dcab`, the value listed for it in
  `scripts/vendor/rhwp/notices/assets/fonts/licenses/font-notices.json`, which records it as "Subset renamed; source
  copyright and OFL retained"). rhwp renamed the family, full, PostScript and CFF face names to `RHWP Old Hangul`
  because `Source` is reserved; that name is kept. CFF outlines, 2,215 glyphs: conjoining jamo U+1100–11FF,
  U+A960–A97F and U+D7B0–D7FF with the GSUB/GPOS that compose them, no modern precomposed syllables.
- `scripts/vendor/fonts/SourceHanSerifK-OFL.txt` — rhwp's `assets/fonts/licenses/SourceHanSerifK-OFL.txt`
  (identical to the copy under `scripts/vendor/rhwp/notices/`).

rhwp's page SVGs already put `RHWP Old Hangul` first in the font list of every glyph that holds old Hangul jamo;
`scripts/rhwp_render.mjs` loads this file for that name in `pages.html` with `@font-face`, and `scripts/render_hwpx.py`
unpacks it to an OTF for the resvg route. Without it those glyphs fell back to whatever font had the jamo
(Unifont on the test machine) and were drawn as loose letters instead of composed syllables.

## Pretendard (orioncactus/pretendard)

- Name: Pretendard (Regular, Bold) — 고딕 계열 대체 글꼴
- License: OFL-1.1, with Reserved Font Name 'Pretendard'
- Copyright notice: Copyright (c) 2021, Kil Hyung-jin (https://github.com/orioncactus/pretendard); the font's name
  table reads "Copyright © 2023 Kil Hyung-jin"
- Source: https://github.com/orioncactus/pretendard (`packages/pretendard/dist/web/static/woff2/Pretendard-Regular.woff2`,
  `Pretendard-Bold.woff2`), taken from edwardkim/rhwp `assets/fonts/` at
  https://github.com/edwardkim/rhwp/tree/c200afa55c4a8f27ba8ea7530d95bb05f072fd68/assets/fonts
- Retained license text: [`scripts/vendor/fonts/Pretendard-OFL.txt`](scripts/vendor/fonts/Pretendard-OFL.txt)

**Copied unmodified**:

- `scripts/vendor/fonts/Pretendard-Regular.woff2` — byte-identical with the official distribution file and rhwp's
  copy (sha256 `fad853f7f47c6c8b103171e7193fa095708cdcd70850a71d93aa5379e8a61d63`, the value listed for it in
  `scripts/vendor/rhwp/notices/assets/fonts/licenses/font-notices.json`). Not modified, so it keeps its own name.
- `scripts/vendor/fonts/Pretendard-Bold.woff2` — the same, sha256
  `4609c3356e536fafe38f4add0daeceb3d8595d3057bce13c428c33ddbd43d362` (also listed in `font-notices.json`).
- `scripts/vendor/fonts/Pretendard-OFL.txt` — rhwp's `assets/fonts/licenses/Pretendard-OFL.txt`
  (identical to the copy under `scripts/vendor/rhwp/notices/`).

rhwp's sans-serif font lists already name `Pretendard`; `scripts/rhwp_render.mjs` loads these files for that name in
`pages.html` with `@font-face` (weights 400 and 700), so 고딕 text is drawn with them where 맑은 고딕 and Noto Sans CJK KR
are not installed. Only the Regular and Bold weights are bundled.

## Nanum Myeongjo Bold (NHN)

- Name: NanumMyeongjo Bold (나눔명조 Bold) — 굵은 바탕 글자용 명조 대체 글꼴
- License: OFL-1.1, with Reserved Font Names Nanum, Naver Nanum, NanumGothic, Naver NanumGothic, NanumMyeongjo,
  Naver NanumMyeongjo, NanumBrush, Naver NanumBrush, NanumPen, Naver NanumPen
- Copyright notice: Copyright (c) 2010, NHN Corporation (http://www.nhncorp.com); the font's name table reads
  "Copyright © 2010 NHN Corporation. All rights reserved. Font designed by FONTRIX."
- Source: Google Fonts `ofl/nanummyeongjo/NanumMyeongjo-Bold.ttf`, compressed to WOFF2 by edwardkim/rhwp:
  https://github.com/edwardkim/rhwp/blob/c200afa55c4a8f27ba8ea7530d95bb05f072fd68/assets/fonts/NanumMyeongjo-Bold.woff2
- Retained license text: [`scripts/vendor/fonts/NanumMyeongjo-OFL.txt`](scripts/vendor/fonts/NanumMyeongjo-OFL.txt)

**Copied unmodified**:

- `scripts/vendor/fonts/NanumMyeongjo-Bold.woff2` — byte-identical with rhwp's `assets/fonts/NanumMyeongjo-Bold.woff2`
  (sha256 `65c47ec072dd91cbaac538f4482be3185fb0896b5f3909aa8a9834604b1eec08`, the value listed for it in
  `scripts/vendor/rhwp/notices/assets/fonts/licenses/font-notices.json`, which records it as the full original with
  WOFF2 compression only and the original metadata retained). Not modified, so it keeps its own name.
- `scripts/vendor/fonts/NanumMyeongjo-OFL.txt` — rhwp's `assets/fonts/licenses/NanumMyeongjo-OFL.txt`
  (identical to the copy under `scripts/vendor/rhwp/notices/`).

No openly licensed Bold of the Batang-compatible face exists, so `scripts/rhwp_render.mjs` adds `NanumMyeongjo`
just before `RHWP Public Batang` in the serif font lists of bold text only, and loads this file for that name in
`pages.html` with `@font-face` (weight 700). Only the Bold weight is bundled.

## chrisryugj/kordoc

- Source: https://github.com/chrisryugj/kordoc (v4.25.79, commit b3ec2973e5c2; the redaction ports below
  were updated against v4.26.30, commit fe941f9e; `fill_cells_hwpx.py` bracket checkboxes and `label_base`
  were updated against v4.25.97, commit 10b36b95)
- License: MIT
- Copyright notice: Copyright (c) 2026 chrisryugj
- Retained license text: [`licenses/kordoc-LICENSE.txt`](licenses/kordoc-LICENSE.txt)

kordoc is TypeScript; nothing is copied byte for byte. The following are Python ports of its rules,
thresholds and word lists:

- `scripts/slop_lint.py` — from `src/hwpx/slop-lint.ts` (윤문 검수).
- `scripts/logic_lint.py` — from `src/hwpx/logic-lint.ts` (구성 검수).
- `scripts/budget_lint.py` — from `src/hwpx/budget-lint.ts` (산출근거·표 합계). The total-row
  position rule is reported as `info` here, since quotes and invoices put the total at the bottom.
- `scripts/number_lint.py` — from `src/hwpx/number-lint.ts` (본문 ↔ 표 수치 대조).
- `scripts/gonmun_lint.py` — rules DATE_HYPHEN, MONEY_HANGUL_MISMATCH, MONEY_NO_HANGUL, RANGE_DASH,
  WEEKDAY_MISMATCH, TILDE_SPACE, DUEUM_ERROR, LOANWORD_ERROR, PLAIN_LANGUAGE, SPELLING_ERROR,
  DISCRIMINATORY_TERM, END_MARK_SPACE, BUNIM_SPACE, END_MARK_MISSING, AI_EM_DASH, AI_BOLD_OVERUSE,
  their word lists, and the law-history / schedule-line / budget-unit exceptions of existing rules,
  from `src/hwpx/gongmun-lint.ts`; `hangul_amount` from `src/shared/numbering.ts`.
- `scripts/hwpx_common.py` `bind_spaces` — the date/time-range/amount rules of
  `src/hwpx/gongmun-typo.ts` (묶음 빈칸), used by `make_hwpx.py` and `make_hwpx_blocks.py`.
- `scripts/fill_cells_hwpx.py` `label_key`/`label_base`/`cell_notes`/`check_boxes` — label normalization,
  trailing parenthetical note stripping (`labelBase`), `[ ]` bracket choice matching, and the seal,
  gender and unit tail patterns of `src/form/match.ts`.
- `scripts/munche_lint.py` — line kinds by 개조식 symbol (□ 소제목 outside the ending and length rules,
  ○ ❍ ◦ ㅇ items, ➡ → conclusions), quote and parenthesis stripping before the ending, contrast and
  question-mark rules, code-fence skipping, the bulleted `>` summary-box exemption and the
  `~보고드림/보고함` lead endings, after `docs/gaejosik-munche.md` and `src/hwpx/munche-lint.ts`.
  The existing rule codes, thresholds and the EM_DASH rule stay as upstream jkf87/hwpx-skill has them.
- `references/gongmun.md` 「보고서·계획서 구성」 — summarized from `docs/gongmun-logic.md`.
- `scripts/fill_fields_hwpx.py` — click-here (누름틀) field reading and filling from `src/form/click-here.ts`;
  the older "guide;memo;" command form from `src/shared/field-command.ts` (v4.26.8).
- `scripts/redact_hwpx.py`, `scripts/pii_rules.py` — format-preserving masking of number-type PII with a
  re-scan, simplified from `src/redact-hwpx.ts` and `src/redact-rules.ts` (v4.25.88: spaced hyphens,
  single-separator and label-attached phones, dropped leading zeros, foreign passports, preview images;
  v4.26.30: phones without an area code, number ranges, `82-2-…` and `O2-…` phones, Hangul mail domains,
  unseparated 16-digit cards).
- `scripts/pii_names.py` — opt-in name and address rules (region, surname and title dictionaries, stop
  words, context gates, signature lines, address columns; v4.26.30: unit numbers after a comma or a
  reference bracket, counted phrases that are not addresses) from `src/redact-name-address.ts`;
  table-cell context adapted to HWPX cells.
- `scripts/pii_table.py` — table column headings (`headingTracker`) from `src/redact-table.ts`, and
  cross-cell / line-broken number detection (`crossCellPii`, `brokenPii`) from `src/redact-cells.ts`.
- `scripts/integrity.py` — post-save package integrity check from `src/roundtrip/integrity.ts`.
- `scripts/para_hwpx.py` — paragraph insertion by cloning a same-marker donor and removable-paragraph
  deletion from `src/roundtrip/structure-edit.ts` (`markerClass`, donor choice, object rule).
- `references/gongmun-typography.md` — legal vs. customary values and the measured corpus figures,
  summarized from `docs/gongmunseo-reference.md`.
- `references/form-preflight.md` 「양식을 읽을 때 틀리기 쉬운 자리」 — cases C01–C10 adapted from
  `docs/government-form-parsing-cases.md`.
- `scripts/memo_hwpx.py` — Hancom memo field XML (fieldBegin type MEMO, memoPr defaults) from `src/form/memo.ts`.
- `scripts/seal_hwpx.py` — floating seal placement from `src/form/seal.ts`. kordoc ported the floating
  picture attributes from claw-hwp (MIT, Copyright (c) 2026 DoHyun468);
  its license text is retained in kordoc `THIRD_PARTY/claw-hwp.LICENSE` and here in
  [`licenses/claw-hwp-LICENSE.txt`](licenses/claw-hwp-LICENSE.txt).
- `scripts/image_hwpx.py` — picture swap rules (imgDim/imgClip, manifest href) from
  `src/roundtrip/image-swap-hwpx.ts`.
- `scripts/fill_cells_hwpx.py` `rows` — table row insertion and its safety gates from
  `src/roundtrip/table-rows.ts`.
- `scripts/make_hwpx_blocks.py` `clean_pasted` — from `src/hwpx/paste-clean.ts`; `_is_mask`·`_bold_spans` —
  masked-number and masked-name asterisks, simplified from `src/hwpx/md-emphasis.ts` (v4.26.8).
- `scripts/pua.py` — Hancom PUA symbol table from `src/shared/pua.ts` and `src/shared/symbol-fonts.ts`;
  kordoc took the verified table from rhwp (MIT, Edward Kim) `map_pua_bullet_char`.
- `scripts/gosu/tools/check_privacy.py` — the resident-number birthdate check, partly masked and
  unseparated resident numbers, card (Luhn), account, passport, driver's license, business-number
  checksum and +82 phone patterns, simplified from `src/redact-rules.ts`.

### kordoc CLI as an optional dependency (not bundled)

Some tools also call the kordoc command-line program (npm package `kordoc`, MIT, same copyright) when it is
already installed. No kordoc code or file is copied into this repository and the package is not added to any
requirements list: `scripts/kordoc_bridge.py` looks for `KORDOC_BIN`, a `kordoc` on `PATH`, or a local/global
install through `npx --no -- kordoc` (with `npm_config_offline=true`, so npx never downloads it), and the tools
skip kordoc with a reason when it is missing. Without kordoc or Node.js every tool works as before.

- `scripts/convert_hwp.py` — engine `kordoc`: `kordoc to-hwpx INPUT.hwp -o OUTPUT.hwpx --engine kordoc`, run with
  `KORDOC_OFFLINE=1` unless the user sets that variable, tried after python-hwpx and before rhwp in `--engine auto`. Checked against kordoc
  4.25.103.
- `scripts/source_to_hwpx.py` — `kordoc SOURCE --format json --image-refs --no-script-tags -o FILE.json`
  (optionally `--ocr-mode`) to turn a PDF, DOCX, XLSX or scanned image into a Markdown draft, then this
  repository's `make_hwpx_blocks.py` builds the `.hwpx`. The OCR flag in its report is read from kordoc's
  result (`fileType`, warning codes `OCR_APPLIED`·`OCR_LOW_CONF`·`OCR_FALLBACK`·`NEEDS_OCR`). The HTML table
  reader in `make_hwpx_blocks.py` (colspan·rowspan) is original to this repository.

## yoorrard/hangeul-gosu

- Source: https://github.com/yoorrard/hangeul-gosu
- License: MIT
- Retained license text: [`scripts/gosu/LICENSE`](scripts/gosu/LICENSE)

`scripts/gosu/` is the hangeul-gosu engine, vendored from v3.8.0 before this notice file
existed and identical to v3.9.0 (which changed only renderer setup, not vendored here) apart
from the local changes listed in `scripts/gosu/README.md`.

`scripts/check_locked.py`, `scripts/difftext.py`, and `scripts/check_refs.py`
are adapted from that project's `tools/` at commit `58ba120` (MIT).

Adapted from v3.9.0 (`658db25`, MIT):
- `scripts/photo_meta.py` — `_jpeg_drop_meta`, `_png_drop_meta` and `drop_meta` from `engine/hwpx.py`,
  rewritten to read and keep the JPEG orientation value without Pillow; used by
  `scripts/redact_hwpx.py --strip-exif` (the role of upstream `tools/strip_exif.py`).
- `scripts/check_terms.py` — the term-group check (`terms.json`) of `tools/lint_style.py`. Longest-match
  counting of overlapping terms and the spacing-variant check are local additions.
- `scripts/toc_pages.py` — `walk` and `toc_span` from `tools/pagetext.py` and the flow of `tools/toc.py`;
  page text is read with `scripts/page_review.py` instead of `tools/svgtext.py`.
- `scripts/hwpx_diagrams.py` — the generic block call (`parts`, `_mark`, `_conv`) follows `tools/build.py`.
- `scripts/typeset_checks.py` — the cell-background image proportion rule (4%) is from
  `tools/check_design.py`.
- `examples/diagram-report-box.json`, `diagram-report-band.json`, `diagram-letter.json`,
  `school-formative-passage.json`, `school-worksheet-organizers.json`, `school-worksheet-routines.json` — the
  `samples/spec_*.json` designs with an `output` key added (unused `kind`/`art_direction` keys removed).
- `examples/diagram-news.json`, `diagram-guide.json`, `diagram-memo.json` — `samples/make_news.py`,
  `make_guide.py`, `make_memo.py` recorded as the same engine calls in JSON. The sample photographs
  (`samples/images/`, generated with Canva AI under Canva's terms) were not copied; picture slots fall back
  to icons and placeholders.
- `examples/workflow/` — `templates/handoff.md`, `criteria-map.md`, `asset-ledger.md`, `terms-table.md`
  and `locked.txt`, with tool paths changed to this repository's.
- `tests/fixtures/seeded/` — `samples/seeded_*` unchanged.
- `scripts/slop_lint.py` — `SLOP_DOUBLE_PASSIVE` and `SLOP_METAPHOR` follow the '이중 피동' and '문학적 비유'
  rules of `tools/style_rules.json` (patterns written here).

## Lucide icons

- Files: `scripts/gosu/assets/lucide.json` (icon data, copied from hangeul-gosu v3.9.0)
- Source: https://lucide.dev (https://github.com/lucide-icons/lucide)
- License: ISC
- Retained license text: [`scripts/gosu/assets/LUCIDE-LICENSE.txt`](scripts/gosu/assets/LUCIDE-LICENSE.txt)

## airmang/python-hwpx

- Source: https://github.com/airmang/python-hwpx (PyPI `python-hwpx` 7.4.0)
- License: Apache-2.0
- Copyright notice: Copyright 2025-2026 airmang
- Retained license text: [`licenses/python-hwpx-LICENSE.txt`](licenses/python-hwpx-LICENSE.txt), NOTICE: [`licenses/python-hwpx-NOTICE.txt`](licenses/python-hwpx-NOTICE.txt)

**Copied unmodified**:

- `assets/Skeleton.hwpx` — `hwpx/data/Skeleton.hwpx` from python-hwpx 7.4.0 (unchanged since 7.3.1; byte-identical with
  commit `302e91e6` `src/hwpx/data/Skeleton.hwpx`, sha256
  `c91fb77a9933a3e5645a25778e2d2b99e98137ed99572a5d1dd29ef0c0fd4c98`). `scripts/make_hwpx.py`
  uses it as the document skeleton so that no network access is needed.

## pblsketch/ieumoffice

- Source: https://github.com/pblsketch/ieumoffice

Except for the short patterns named at the end of this section, no code or text was copied. The following features were written from scratch after the
corresponding features of that project: the in-place checkbox toggle, the overwrite guard and
guide-text style reset in `scripts/fill_cells_hwpx.py`; the metered ZIP gate in
`scripts/zip_gate.py`; the forbidden-word and leftover-example scan in
`scripts/residue_check.py`; the table-merge, blank-run, Hancom-only-font and
repeat-header hints in `scripts/layout_lint.py`; and the contact sheet of
`scripts/render_hwpx.py --grid`. The press-release header-table exemption and the blank-run
threshold in `scripts/layout_lint.py --ai-friendly` follow the measurements published in that
project's `docs/plans/ai-friendly-docs.md` (sections 8.1 and 8.2); only the findings are cited.
`scripts/replace_font.py`, the ambiguous-anchor refusal in `scripts/seal_hwpx.py` and
`scripts/memo_hwpx.py`, and the lost-object check in `scripts/integrity.py` were likewise written from
scratch after that project's `replace_font` operation and the safety rules of its `hwp apply` command.
`scripts/form_review.py` (required cells marked by a `*` legend, signature/seal cells left for the
signer) was written from scratch after the form review of v0.14.2
(`apps/hwp/studio-plugin/form-review.mjs`, PR #891).
`deleted_parts` in `scripts/hwpx_common.py` (text removed under change tracking) was written from scratch after
the rules described in that project's `packages/hwp5-wasm/src/hwpx_track.rs` (commit 24ca71d85).
The date-line exception for Markdown lists (`starts_with_date` in `scripts/hwpx_common.py`), the
`double_mark` rule in `scripts/layout_lint.py`, and the bank-name and other-number handling in
`scripts/pii_rules.py` were written after fixes in v0.14.3 and v0.14.4; the date and number patterns there
follow that project's `korean-markdown.ts` and `detectors-ko.ts` (Apache-2.0, GenOffice,
Copyright 2026 Mainfunc, Inc.; retained license text:
[`licenses/ieumoffice-LICENSE.txt`](licenses/ieumoffice-LICENSE.txt)).

## BlackBuddle/hwpx-docs (ideas only)

- Source: https://github.com/BlackBuddle/hwpx-docs (AGPL-3.0)

No code or text was copied; that project is AGPL-3.0 and this repository is MIT. The following were
written from scratch after the ideas of that project: the line-count budget after a form fill
(`scripts/drift_check.py`, after `hd guard` BUDGET); the measure-and-overlay tool for rebuilding a form
from an image (`scripts/image_form.py`, after `hd measure` and `hd img overlay`) and its procedure
(`references/image-form.md`, after the hwpx-from-image skill); the short-last-line 자간 pass in
`scripts/typeset.py` (after rule RD14) and moving the space before a paragraph that follows a block table
into the table's outer margin in `scripts/make_hwpx_blocks.py` (after rule W05/RD13), and keeping a line that
introduces a table or picture on the same page as it in the same file (after rule RD08). The heading-at-page-bottom,
table-pushed-whole (35 mm) and missing-page-number findings of `scripts/page_review.py` follow the gongmun
profile of its pagefit. `scripts/source_check.py` (REF-n sources and D-n decisions checked between a
plan and its source record) follows the idea of its `examples/plan-workflow`; the example files under
`examples/plan/` are new text. The first-page preview per example (`examples/previews/`, made by
`examples/make_previews.py` from this repository's own examples) follows the page1.png of its examples. Only the thresholds
named in those rules (30 %, 60 %, -8 %, +4 %, a 2 pt narrower test line) are taken over.
