#!/usr/bin/env node
// Mermaid 흐름도(flowchart/graph)를 배치해 도형·연결선 좌표를 JSON으로 낸다(브라우저 없이 Node 20+).
//
//   node mermaid_layout.mjs 흐름도.mmd      # 파일
//   node mermaid_layout.mjs -              # 표준 입력
//
// 출력(px, 노드·묶음 좌표는 중심): {"direction", "width", "height",
//   "nodes":  [{"id", "shape", "label", "group", "x", "y", "w", "h"}],   group: 처음 적힌 묶음(없으면 null)
//   "edges":  [{"id", "from", "to", "label", "points": [[x, y], ...], "label_at": [x, y] | null,
//               "start": "arrow"|"circle"|"cross"|null, "end": ..., "pattern": "solid"|"dotted", "thick": bool}],
//   "groups": [{"id", "title", "x", "y", "w", "h", "title_at": [x, y], "parent"}], "warnings": [...]}
// 배치는 Mermaid 13.0.0(MIT, scripts/vendor/mermaid)이 하고, 이 스크립트는 그 결과(postLayout)와
// 문법 트리(postParse)를 모아 옮기기만 한다. 흐름도가 아니면 exit 2.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const bundle = join(here, 'vendor', 'mermaid', 'mermaid-flowchart.mjs');

function fail(msg, code = 2) {
  process.stdout.write(JSON.stringify({ ok: false, error: msg }) + '\n');
  process.exit(code);
}

const arg = process.argv[2];
if (!arg || arg === '-h' || arg === '--help') {
  process.stdout.write('사용: node mermaid_layout.mjs 흐름도.mmd | -\n');
  process.exit(arg ? 0 : 2);
}
const src = (arg === '-' ? readFileSync(0, 'utf8') : readFileSync(arg, 'utf8')).replace(/^\uFEFF/, '');
const head = src.split('\n').map((l) => l.trim()).find((l) => l && !l.startsWith('%%')) || '';
if (!/^(flowchart|graph)\b/.test(head)) {
  fail(`흐름도(flowchart·graph)만 그립니다. 첫 줄: "${head.slice(0, 40)}"`);
}

const { mermaid, flowchart } = await import(pathToFileURL(bundle).href);
let ast = null;
let laid = null;
await mermaid.registerPlugins([flowchart, {
  kind: 'extension', id: 'hwpx-capture',
  postParse(a) { ast = a; return a; },
  postLayout(l) { laid = l; return l; },
}]);

let result;
try {
  result = await mermaid.render('hwpx', src);
} catch (e) {
  fail(`Mermaid 문법 오류: ${e && e.message ? e.message : e}`);
}
if (!ast || !laid || laid.kind !== 'graph') fail('배치 결과를 받지 못했습니다(지원하지 않는 흐름도 형식)');

// 문법 트리에서 노드(첫 정의의 모양·글), 연결선(원문의 연결 기호), 묶음(subgraph 제목)을 모은다.
const nodes = new Map();
const edges = new Map();
const groups = new Map();
const member = new Map();      // 노드 -> 처음 적힌 묶음(subgraph) 안쪽
const parentOf = new Map();    // 묶음 -> 바깥 묶음
const labelText = (l) => (l && typeof l.text === 'string' ? l.text : null);
const see = (name, sg) => { if (sg && name && !member.has(name)) member.set(name, sg); };
(function walk(n, sg) {
  if (n.type === 'Node') {
    const prev = nodes.get(n.name);
    if (!prev || (!prev.shape && n.shape)) {
      nodes.set(n.name, { shape: n.shape || (prev && prev.shape) || null, label: labelText(n.label) ?? (prev && prev.label) ?? null });
    }
    see(n.name, sg);
  } else if (n.type === 'Edge' && n.edgeId) {
    const link = n.linkRange ? src.slice(n.linkRange.start, n.linkRange.end) : '-->';
    edges.set(n.edgeId, { from: n.from, to: n.to, label: labelText(n.label), link });
    see(n.from, sg);
    see(n.to, sg);
  } else if (n.type === 'Subgraph') {
    groups.set(n.name, labelText(n.title) ?? n.name);
    if (sg) parentOf.set(n.name, sg);
    for (const c of n.children || []) walk(c, n.name);
    return;
  }
  for (const c of n.children || []) walk(c, sg);
})(ast, null);

// 연결 기호: <-- 앞쪽 화살표, --> 뒤쪽, o·x 는 원·가위표 끝, . 은 점선, = 는 굵은 선. |글| 과 -- 글 -- 은 뺀다.
function linkStyle(link) {
  const bare = link.replace(/\|[^|]*\|/g, '').replace(/\s+/g, ' ').trim();
  const parts = bare.split(' ');
  const first = parts[0] || '';
  const last = parts[parts.length - 1] || '';
  const tip = (ch) => (ch === '>' || ch === '<' ? 'arrow' : ch === 'o' ? 'circle' : ch === 'x' ? 'cross' : null);
  const s = /^[<ox][-=.]/.test(first) ? tip(first[0]) : null;
  const e = /[-=.][>ox]$/.test(last) ? tip(last[last.length - 1]) : null;
  return { start: s, end: e, pattern: bare.includes('.') ? 'dotted' : 'solid', thick: bare.includes('=') };
}

const L = laid.layout;
const r2 = (v) => Math.round(v * 100) / 100;
const out = { ok: true, direction: L.direction, width: r2(L.width), height: r2(L.height), nodes: [], edges: [], groups: [],
  warnings: (result.warnings || []).map((w) => (w && w.message) || String(w)) };
for (const [id, g] of L.groups) {
  out.groups.push({ id, title: groups.get(id) ?? id, x: r2(g.x), y: r2(g.y), w: r2(g.width), h: r2(g.height),
    title_at: g.title ? [r2(g.title.x), r2(g.title.y)] : null, parent: parentOf.get(id) ?? null });
}
for (const [id, v] of L.nodes) {
  const info = nodes.get(id) || {};
  out.nodes.push({ id, shape: info.shape || 'square', label: info.label ?? id, group: member.get(id) ?? null, x: r2(v.x), y: r2(v.y), w: r2(v.width), h: r2(v.height) });
}
for (const [id, v] of L.edges) {
  const info = edges.get(id) || { link: '-->' };
  out.edges.push({ id, from: info.from ?? null, to: info.to ?? null, label: info.label ?? null,
    points: v.points.map((p) => [r2(p.x), r2(p.y)]), label_at: v.label ? [r2(v.label.x), r2(v.label.y)] : null,
    ...linkStyle(info.link) });
}
process.stdout.write(JSON.stringify(out) + '\n');
