#!/usr/bin/env node
// Page SVGs from the vendored rhwp runtime. Approximate evidence, never Hancom.
//
//   node rhwp_render.mjs <input.hwpx|input.hwp> <output-dir>
//
// Writes page-001.svg ... and pages.html (all pages, one per printed sheet) and
// prints one JSON object. Every glyph carries its own coordinates, so line and
// page breaks can be read from the SVG whatever font later draws the glyph.

import fs from "node:fs";
import path from "node:path";
import url from "node:url";


const scriptDir = path.dirname(url.fileURLToPath(import.meta.url));

// Bundled OFL fonts (scripts/vendor/fonts, THIRD_PARTY_NOTICES.md): a 바탕
// substitute for serif stacks (Regular only; no open 바탕 Bold exists, so bold
// serif text gets 나눔명조 Bold) and Pretendard (Regular and Bold), already named
// in rhwp's sans stacks, plus RHWP Old Hangul (옛한글 자모, a renamed Source Han
// Serif K subset) that rhwp already puts first in the list of every glyph with
// old Hangul jamo. rhwp lays out and positions every glyph itself, so these
// change only how glyphs look, never line or page breaks.
const PUBLIC_BATANG = "RHWP Public Batang";
const PRETENDARD = "Pretendard";
const SERIF_BOLD = "NanumMyeongjo";
const OLD_HANGUL = "RHWP Old Hangul";
const BUNDLED_FONTS = [
  [PUBLIC_BATANG, path.join(scriptDir, "vendor", "fonts", "RHWPPublicBatang-Regular.woff2")],
  [PRETENDARD, path.join(scriptDir, "vendor", "fonts", "Pretendard-Regular.woff2")],
  [PRETENDARD, path.join(scriptDir, "vendor", "fonts", "Pretendard-Bold.woff2"), 700],
  [SERIF_BOLD, path.join(scriptDir, "vendor", "fonts", "NanumMyeongjo-Bold.woff2"), 700],
  [OLD_HANGUL, path.join(scriptDir, "vendor", "fonts", "RHWPOldHangul-Regular.woff2")],
];
const BATANG_NAMES = new Set(["Batang", "바탕", "Haansoft Batang", "BatangChe", "바탕체"]);
const quoted = (family) => `&apos;${family}&apos;`;


function addBundledFonts(svg, families) {
  // Serif stacks: the 바탕 substitute right after the Batang names, so an
  // installed Batang still wins and Nanum/Noto/emoji fonts come after it.
  // Sans stacks: Pretendard before rhwp's serif and emoji fallbacks, and the
  // 바탕 substitute last for symbols Pretendard lacks (∼, ◎), not emoji fonts.
  // Bold serif text: 나눔명조 Bold just before the 바탕 substitute.
  return svg.replace(/<[A-Za-z]+\b[^>]*\bfont-family="[^"]*"[^>]*>/g, (tag) => {
    const bold = /\bfont-weight="(bold|bolder|[6-9]00)"/.test(tag);
    return tag.replace(/font-family="([^"]*)"/, (whole, stack) => addToStack(whole, stack, families, bold));
  });
}

function addToStack(whole, stack, families, bold) {
  const names = stack.split(",");
  const bare = () => names.map((name) => name.trim().replace(/^(&apos;|'|&quot;)|(&apos;|'|&quot;)$/g, ""));
  const generic = bare()[names.length - 1];
  const before = (pattern) => {
    const first = bare()[0] === OLD_HANGUL ? 1 : 0;
    const index = bare().findIndex((name, at) => at > first && pattern.test(name));
    return index < 0 ? names.length - 1 : index;
  };
  if (generic === "serif" && families.has(PUBLIC_BATANG) && !bare().includes(PUBLIC_BATANG)) {
    // The requested face itself (바탕, 함초롬바탕, ...) is first, or second after
    // the RHWP Old Hangul that rhwp puts before it for old Hangul glyphs.
    const first = bare()[0] === OLD_HANGUL ? 1 : 0;
    let at = -1;
    for (const [index, name] of bare().entries()) {
      if (index <= first) continue;
      if (/^(Nanum|Apple|Noto|HCR |함초롬|RHWP|Segoe UI Emoji)/.test(name)) break;
      if (BATANG_NAMES.has(name)) at = index;
    }
    const index = at < 0 ? before(/^(Noto|HCR |RHWP|Segoe UI Emoji)/) : at + 1;
    names.splice(index, 0, quoted(PUBLIC_BATANG));
    if (bold && families.has(SERIF_BOLD)) names.splice(index, 0, quoted(SERIF_BOLD));
  } else if (generic === "sans-serif") {
    if (families.has(PRETENDARD) && !bare().includes(PRETENDARD)) {
      names.splice(before(/^(HCR Batang|함초롬바탕|RHWP|Segoe UI Emoji)/), 0, quoted(PRETENDARD));
    }
    if (families.has(PUBLIC_BATANG) && !bare().includes(PUBLIC_BATANG)) {
      names.splice(before(/^(Segoe UI Emoji|Noto Emoji|Noto Color Emoji)$/), 0, quoted(PUBLIC_BATANG));
    }
  } else {
    return whole;
  }
  return `font-family="${names.join(",")}"`;
}


function estimateTextWidth(font, text) {
  const match = String(font ?? "").match(/([0-9.]+)px/);
  const size = match ? Number.parseFloat(match[1]) : 12;
  let width = 0;
  for (const character of String(text ?? "")) {
    const codepoint = character.codePointAt(0) ?? 0;
    width += codepoint >= 0x1100 && codepoint <= 0xffdc ? size : size * 0.55;
  }
  return width;
}


function scopeIds(svg, page) {
  // Pages reuse clipPath ids; unscoped ids hide later pages in one HTML file.
  return svg
    .replace(/\bid="([^"]+)"/g, `id="p${page}-$1"`)
    .replace(/url\(#([^)]+)\)/g, `url(#p${page}-$1)`)
    .replace(/href="#([^"]+)"/g, `href="#p${page}-$1"`);
}


function svgSize(svg) {
  const root = svg.match(/<svg\b[^>]*>/)?.[0] ?? "";
  const width = Number.parseFloat(root.match(/\swidth="([\d.]+)"/)?.[1]);
  const height = Number.parseFloat(root.match(/\sheight="([\d.]+)"/)?.[1]);
  return Number.isFinite(width) && Number.isFinite(height) ? { width, height } : null;
}


function pageInfo(document, page) {
  try {
    const info = JSON.parse(document.getPageInfo(page));
    return { section: info.sectionIndex, page_number: info.pageNumber };
  } catch {
    return {};
  }
}


async function main() {
  if (["-h", "--help"].includes(process.argv[2]) && process.argv.length === 3) {
    console.log("usage: rhwp_render.mjs <input.hwpx|input.hwp> <output-dir>");
    return;
  }
  const [inputPath, outputDir] = process.argv.slice(2);
  if (!inputPath || !outputDir) {
    throw new Error("usage: rhwp_render.mjs <input.hwpx|input.hwp> <output-dir>");
  }
  globalThis.measureTextWidth = estimateTextWidth;
  const rhwp = await import("./vendor/rhwp/rhwp.js");
  const wasm = fs.readFileSync(
    path.join(scriptDir, "vendor", "rhwp", "rhwp_bg.wasm"),
  );
  await rhwp.default({ module_or_path: wasm });

  const document = new rhwp.HwpDocument(
    new Uint8Array(fs.readFileSync(inputPath)),
  );
  try {
    const pages = typeof document.pageCount === "function"
      ? document.pageCount()
      : JSON.parse(document.getDocumentInfo()).pageCount;
    fs.mkdirSync(outputDir, { recursive: true });
    const bundled = BUNDLED_FONTS.filter(([, file]) => fs.existsSync(file));
    const families = new Set(bundled.map(([family]) => family));
    const pageDetails = [];
    const scoped = [];
    const sizeNames = new Map();
    const pageRules = [];
    let width = 793.7;
    let height = 1122.5;
    for (let page = 0; page < pages; page += 1) {
      const svg = addBundledFonts(document.renderPageSvg(page), families);
      const size = svgSize(svg);
      if (size && page === 0) {
        width = size.width;
        height = size.height;
      }
      const name = `page-${String(page + 1).padStart(3, "0")}.svg`;
      fs.writeFileSync(path.join(outputDir, name), svg);
      // 구역마다 여백이 다를 수 있다: page_review.py 가 쪽마다 그 구역의 본문 영역으로 잰다.
      const info = pageInfo(document, page);
      pageDetails.push({ page: page + 1, svg: name, size_px: size, ...info });
      // 쪽마다 용지 크기가 다를 수 있다(가로 구역). 크기별 이름 붙은 @page 로 PDF 쪽 크기를 맞춘다.
      const key = size ? `${size.width}x${size.height}` : `${width}x${height}`;
      if (!sizeNames.has(key)) {
        sizeNames.set(key, `p${sizeNames.size}`);
        pageRules.push(`@page ${sizeNames.get(key)}{size:${size ? size.width : width}px `
          + `${size ? size.height : height}px;margin:0}`);
      }
      scoped.push(`<div style="page:${sizeNames.get(key)}">${scopeIds(svg, page)}</div>`);
    }
    const css = `@page{size:${width}px ${height}px;margin:0}` + pageRules.join("")
      + "html,body{margin:0;padding:0;background:#fff}"
      + "div{break-after:page}svg{display:block}"
      + bundled.map(([family, file, weight = 400]) => `@font-face{font-family:'${family}';font-weight:${weight};`
        + `src:url(${JSON.stringify(url.pathToFileURL(file).href)}) format('woff2')}`).join("");
    fs.writeFileSync(
      path.join(outputDir, "pages.html"),
      `<!doctype html><meta charset="utf-8"><style>${css}</style>${scoped.join("\n")}`,
    );
    const warnings = JSON.parse(document.getValidationWarnings());
    const entries = warnings.warnings ?? [];
    const kinds = Object.create(null);
    for (const warning of entries) {
      kinds[warning.kind] = (kinds[warning.kind] ?? 0) + 1;
    }
    process.stdout.write(JSON.stringify({
      ok: true,
      engine: "rhwp",
      pages,
      width,
      height,
      svgs: pageDetails.map((detail) => detail.svg),
      html: "pages.html",
      page_details: pageDetails,
      rhwp_version: rhwp.version(),
      bundled_fonts: [...families],
      source_format: document.getSourceFormat(),
      validation_warnings: { count: warnings.count ?? entries.length, kinds },
    }));
  } finally {
    document.free();
  }
}


main().catch((error) => {
  process.stdout.write(JSON.stringify({ ok: false, message: String(error?.message ?? error) }));
  process.exitCode = 1;
});
