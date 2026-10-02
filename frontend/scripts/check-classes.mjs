import { readFileSync, existsSync } from "node:fs";
import { dirname, resolve, relative } from "node:path";

const seen = new Set();
const queue = ["src/App.jsx"];

function add(spec, from) {
  const base = resolve(dirname(from), spec);
  for (const cand of [base, base + ".js", base + ".jsx", base + ".css"]) {
    if (existsSync(cand)) { queue.push(relative(".", cand).replace(/\\/g, "/")); return true; }
  }
  console.log(`UNRESOLVED  ${from}  ->  ${spec}`);
  return false;
}

while (queue.length) {
  const file = queue.pop();
  if (seen.has(file)) continue;
  seen.add(file);
  if (!existsSync(file)) continue;
  const src = readFileSync(file, "utf8");
  for (const m of src.matchAll(/import\s+["'](\.[^"']+\.css)["']/g)) add(m[1], file);
  for (const m of src.matchAll(/from\s+["'](\.[^"']+)["']/g)) add(m[1], file);
}

const cssFiles = [...seen].filter((f) => f.endsWith(".css"));
const jsxFiles = [...seen].filter((f) => f.endsWith(".jsx"));

// Only static className literals are checked. Dynamic names built with
// template literals are listed separately so false positives stay visible
// instead of being silently dropped.
const css = cssFiles.map((f) => readFileSync(f, "utf8")).join("\n");
const defined = new Set();
for (const m of css.matchAll(/\.([a-zA-Z][\w-]*)/g)) defined.add(m[1]);

const used = new Map();
const dynamic = [];

for (const f of jsxFiles) {
  const src = readFileSync(f, "utf8");
  for (const m of src.matchAll(/className=\{?[`"]([^`"]+)[`"]\}?/g)) {
    for (const token of m[1].split(/\s+/)) {
      const c = token.trim();
      if (!c) continue;
      if (c.includes("$")) { dynamic.push(`${f}: ${m[1].trim()}`); continue; }
      if (!/^[a-zA-Z][\w-]*$/.test(c)) continue;
      if (!used.has(c)) used.set(c, f);
    }
  }
}

const missing = [...used.entries()].filter(([c]) => !defined.has(c));
console.log(`reachable: ${seen.size} modules (${jsxFiles.length} jsx, ${cssFiles.length} css)`);
console.log(`static classes used: ${used.size}, missing: ${missing.length}`);
for (const [c, f] of missing) console.log(`  MISSING .${c}  (${f})`);
console.log(`\ndynamic className sites (not checked): ${dynamic.length}`);
for (const d of [...new Set(dynamic)]) console.log("  " + d);
