// Generates the TypeScript protobuf code of the frontend from protocol/schemas, with buf and the
// template protocol/buf.gen.yaml.
//
//   node scripts/gen-proto.mjs           write src/core/generated
//   node scripts/gen-proto.mjs --check   fail when the committed code is not up to date
//
// The generated files are committed and never edited by hand.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const protocol = path.resolve(frontend, "../protocol");
// The template writes to this path, relative to the folder buf generates from.
const OUT = "../frontend/src/core/generated";
const bufPackage = createRequire(import.meta.url).resolve("@bufbuild/buf/package.json");
const buf = path.join(path.dirname(bufPackage), "bin", "buf");

/** Runs buf in protocol/. `base` replaces protocol/ as the folder the template's out path starts from. */
function generate(base) {
  const args = [buf, "generate", "--template", "buf.gen.yaml", "--output", base];
  const run = spawnSync(process.execPath, args, { cwd: protocol, stdio: "inherit" });
  if (run.status !== 0) {
    console.error("buf generate failed");
    process.exit(1);
  }
}

function filesOf(root) {
  return readdirSync(root, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => path.relative(root, path.join(entry.parentPath, entry.name)).split(path.sep).join("/"))
    .sort();
}

/** The paths that differ between two trees: missing on one side or different bytes. */
function differences(left, right) {
  const names = new Set([...filesOf(left), ...filesOf(right)]);
  const read = (root, name) => {
    try {
      return readFileSync(path.join(root, name));
    } catch {
      return null;
    }
  };
  return [...names].sort().filter((name) => {
    const a = read(left, name);
    const b = read(right, name);
    return a === null || b === null || !a.equals(b);
  });
}

if (process.argv.includes("--check")) {
  const scratch = mkdtempSync(path.join(tmpdir(), "gen-proto-"));
  try {
    generate(path.join(scratch, "protocol"));
    const changed = differences(path.join(frontend, "src/core/generated"), path.resolve(scratch, "protocol", OUT));
    if (changed.length > 0) {
      for (const name of changed) console.error(`src/core/generated/${name}: not up to date`);
      console.error("Run `npm run gen` and commit the result.");
      process.exitCode = 1;
    } else {
      console.log("Generated protobuf code: up to date");
    }
  } finally {
    rmSync(scratch, { recursive: true, force: true });
  }
} else {
  generate(".");
  console.log(`Generated protobuf code: ${filesOf(path.resolve(protocol, OUT)).length} files`);
}
