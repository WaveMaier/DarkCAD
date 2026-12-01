// B7: the generic parts of the frontend stay free of the product. Nothing under src/core/realtime
// and src/shared may name DarkCAD. Two documented exceptions:
//   - the HTTP header of the session request, X-DarkCAD-App-Secret, in core/realtime/session.ts
//     and in its test;
//   - core/realtime/topicTable.ts: by contract it is the frontend's copy of the topic table and
//     lists the product's topics (the same table as topics.proto and the gateway's topics.rs).
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const src = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../src");
const GENERIC = ["core/realtime", "shared"];
const PRODUCT = /darkcad/i;
const SESSION_HEADER = "X-DarkCAD-App-Secret";
const SESSION_FILES = new Set(["core/realtime/session.ts", "core/realtime/session.test.ts"]);
const TOPIC_TABLE = "core/realtime/topicTable.ts";

const errors = [];
for (const folder of GENERIC) {
  for (const entry of readdirSync(path.join(src, folder), { recursive: true, withFileTypes: true })) {
    if (!entry.isFile()) continue;
    const file = path.join(entry.parentPath, entry.name);
    const rel = path.relative(src, file).split(path.sep).join("/");
    if (rel === TOPIC_TABLE) continue;
    readFileSync(file, "utf8").split("\n").forEach((line, index) => {
      const checked = SESSION_FILES.has(rel) ? line.replaceAll(SESSION_HEADER, "") : line;
      if (PRODUCT.test(checked)) errors.push(`${rel}:${index + 1}: names the product in a generic part`);
    });
  }
}
if (errors.length) {
  for (const msg of errors) console.error(msg);
  process.exitCode = 1;
} else console.log("Generic parts free of the product: PASS");
