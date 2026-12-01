// Colours stand in the code only as variables of tokens.css, never as fixed values (plan, section 6).
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../src");
const tokenFile = path.join(root, "shared/ui/graphite/tokens.css");
const errors = [];
function* walk(dir) {
  for (const ent of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, ent.name);
    if (ent.isDirectory()) yield* walk(p);
    else if (/\.(?:css|tsx)$/.test(ent.name)) yield p;
  }
}
for (const file of walk(root)) {
  if (file === tokenFile) continue;
  const text = readFileSync(file, "utf8");
  const rel = path.relative(root, file).replaceAll(path.sep, "/");
  if (file.endsWith(".css")) {
    if (/#[a-fA-F0-9]{3,8}\b/.test(text)) errors.push(rel + ": raw hex colour in CSS; use a token");
    if (/\b(?:rgba?|hsla?)\(\s*[\d.]/i.test(text)) errors.push(rel + ": fixed colour value in CSS; use a token");
    if (/\b(?:red|blue|green|white|black)\s*[;}]/i.test(text))
      errors.push(rel + ": named CSS colour");
  }
  if (file.endsWith(".tsx") && /["'`]#[\da-fA-F]{3,8}["'`]/.test(text))
    errors.push(rel + ": hex colour in a component; use a token");
}
if (errors.length) {
  for (const msg of errors) console.error(msg);
  process.exitCode = 1;
} else console.log("Graphite CSS token boundaries: PASS");
