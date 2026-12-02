// Writes protocol/golden/namen.json: inputs for a project name and what the frozen design template
// makes of them. The core and the interface both have to compute exactly these names.
//
//   node protocol/scripts/namen-tabelle.mjs           write the table
//   node protocol/scripts/namen-tabelle.mjs --check   fail if the table is not up to date
//
// The rule is not copied here: it is taken out of the template (design/vorlage.html) and run.
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const TEMPLATE = path.join(repo, "design/vorlage.html");
const TABLE = path.join(repo, "protocol/golden/namen.json");

const INPUTS = [
  "Abschirmhaube",
  "  Halter links  ",
  "a_b",
  "a  __  b",
  "Gehäuse: Deckel/Boden",
  "-Blech-",
  "_x_",
  "---",
  "",
  "   ",
  "a\tb\nc",
  'Rev*?"<>|',
  "a\\b",
  "ä ö ü ß",
  "x - y",
  "a--b",
  "Teil.1",
  "Ende.",
  "Platine (V2)",
  "a\u00a0b",
  "a\u2003b",
  "a\ufeffb",
  "\ufeffa",
  "a\u001cb",
  "a\u0085b",
  "Ａ\u3000Ｂ",
];

const rule = /^const cleanName = (.+);$/m.exec(readFileSync(TEMPLATE, "utf8"));
if (!rule) throw new Error("design/vorlage.html does not define cleanName any more");
const cleanName = new Function(`return ${rule[1]};`)();

// Only ASCII in the file, so invisible characters stay readable and no editor changes them.
const ascii = (text) => text.replace(/[^\x20-\x7e\n]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);
const table = `${ascii(JSON.stringify(INPUTS.map((input) => ({ input, name: cleanName(input) })), null, 2))}\n`;

if (process.argv.includes("--check")) {
  if (readFileSync(TABLE, "utf8") !== table) {
    console.error("protocol/golden/namen.json is not up to date: run node protocol/scripts/namen-tabelle.mjs");
    process.exitCode = 1;
  }
} else {
  writeFileSync(TABLE, table);
}
