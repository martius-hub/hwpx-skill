#!/usr/bin/env node
// 테스트용 가짜 kordoc CLI. KORDOC_BIN 으로 가리켜 kordoc 없이도 다리(kordoc_bridge.py)를 시험한다.
//   --version            9.9.9
//   to-hwpx IN -o OUT    FAKE_KORDOC_HWPX 파일을 OUT 으로 복사
//   IN -o OUT.md         FAKE_KORDOC_MD 파일을 OUT 으로 복사(--format json 이면 FAKE_KORDOC_JSON 을 OUT·없으면 stdout 으로)
// 부를 때마다 인자와 KORDOC_OFFLINE·npm_config_offline 값을 FAKE_KORDOC_LOG 에 한 줄 JSON 으로 남긴다.
const fs = require("node:fs");
const args = process.argv.slice(2);
if (args[0] === "--version") {
  console.log("9.9.9");
  process.exit(0);
}
if (process.env.FAKE_KORDOC_LOG) {
  fs.appendFileSync(process.env.FAKE_KORDOC_LOG, JSON.stringify({
    args, offline: process.env.KORDOC_OFFLINE ?? null, npm_offline: process.env.npm_config_offline ?? null,
  }) + "\n");
}
if (process.env.FAKE_KORDOC_FAIL) {
  console.error(process.env.FAKE_KORDOC_FAIL);
  process.exit(1);
}
const out = args.includes("-o") ? args[args.indexOf("-o") + 1] : null;
if (args[0] === "to-hwpx") {
  fs.copyFileSync(process.env.FAKE_KORDOC_HWPX, out);
  process.exit(0);
}
if (args.includes("--format") && args[args.indexOf("--format") + 1] === "json") {
  const json = fs.readFileSync(process.env.FAKE_KORDOC_JSON, "utf8");
  if (out) fs.writeFileSync(out, json);
  else process.stdout.write(json);
  process.exit(0);
}
fs.copyFileSync(process.env.FAKE_KORDOC_MD, out);
process.exit(0);
