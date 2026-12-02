// Import boundaries of the frontend (plan 4.7: B1, B2, B7), as one ESLint rule. `npm run lint`
// applies it together with the other rules, `npm run lint:boundaries` runs it alone.
import path from "node:path";
import tseslint from "typescript-eslint";

const SRC = path.resolve(import.meta.dirname, "src");
const posix = (file) => file.split(path.sep).join("/");

/** Where an import leads, relative to src/. Null for a package. */
function targetOf(file, source) {
  if (source.startsWith("@/")) return path.posix.normalize(source.slice(2));
  if (source.startsWith(".")) return posix(path.relative(SRC, path.resolve(path.dirname(file), source)));
  return null;
}

const featureOf = (location) => /^features\/([^/]+)\//.exec(location)?.[1];
const isGeneric = (location) => location.startsWith("core/") || location.startsWith("shared/");
const isTest = (location) => /\.test\.tsx?$/.test(location);
const mayImportGenerated = (location) =>
  location.startsWith("core/realtime/") ||
  location.startsWith("core/generated/") ||
  /^features\/[^/]+\/api\/[^/]+Adapter\.ts$/.test(location);

// Each boundary: its message and when an import from `origin` to `target` breaks it.
const BOUNDARIES = {
  generated: {
    message: "Generated protobuf types may only be imported in core/realtime/** and features/*/api/*Adapter.ts.",
    broken: (origin, target) => target.startsWith("core/generated/") && !mayImportGenerated(origin),
  },
  otherFeature: {
    message: "A feature imports nothing from another feature.",
    broken: (origin, target) => {
      const from = featureOf(origin);
      const to = featureOf(target);
      return Boolean(from && to && from !== to);
    },
  },
  featureFromGeneric: {
    message: "core/ and shared/ import nothing from a feature.",
    broken: (origin, target) => isGeneric(origin) && Boolean(featureOf(target)),
  },
  testSupport: {
    message: "Test support is imported by tests only.",
    broken: (origin, target) => target.startsWith("core/realtime/testHarness") && !isTest(origin),
  },
};

const imports = {
  meta: {
    type: "problem",
    schema: [],
    messages: Object.fromEntries(Object.entries(BOUNDARIES).map(([id, boundary]) => [id, boundary.message])),
  },
  create(context) {
    const origin = posix(path.relative(SRC, context.filename));
    const check = (node) => {
      const source = node.source;
      if (source?.type !== "Literal" || typeof source.value !== "string") return;
      const target = targetOf(context.filename, source.value);
      if (target === null) return;
      for (const [messageId, boundary] of Object.entries(BOUNDARIES)) {
        if (boundary.broken(origin, target)) context.report({ node: source, messageId });
      }
    };
    return { ImportDeclaration: check, ExportNamedDeclaration: check, ExportAllDeclaration: check, ImportExpression: check };
  },
};

export default [
  { ignores: ["src/core/generated/**"] },
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: { parser: tseslint.parser },
    plugins: { boundaries: { rules: { imports } } },
    rules: { "boundaries/imports": "error" },
  },
];
