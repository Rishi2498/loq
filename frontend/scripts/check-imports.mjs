import { readdirSync, readFileSync, existsSync, statSync } from "node:fs";
import { join, dirname, resolve } from "node:path";

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (/\.(jsx?|mjs)$/.test(name)) out.push(full);
  }
  return out;
}

let broken = 0;
for (const file of walk("src")) {
  const src = readFileSync(file, "utf8");
  for (const m of src.matchAll(/from\s+["'](\.[^"']+)["']/g)) {
    const target = resolve(dirname(file), m[1]);
    const found =
      existsSync(target) ||
      existsSync(target + ".js") ||
      existsSync(target + ".jsx") ||
      existsSync(join(target, "index.js"));
    if (!found) {
      console.log(`BROKEN  ${file}  ->  ${m[1]}`);
      broken += 1;
    }
  }
}
console.log(broken === 0 ? "All relative imports resolve." : `${broken} broken import(s).`);
