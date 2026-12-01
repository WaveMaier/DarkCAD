// Import boundaries of the frontend (plan 4.7: B1, B2, B7), as one ESLint rule. `npm run lint`
// applies it together with the other rules, `npm run lint:boundaries` runs it alone.
//
//   - Generated protobuf types are imported only in src/core/realtime/** and in
//     src/features/*/api/*Adapter.ts. Everything else goes through @/core/realtime.
//   - A feature imports nothing from another feature.
//   - core/ and shared/ import nothing from a feature.
//   - Test support (core/realtime/testHarness) is imported by tests only.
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
const isTest = (location) => /\.test\.tsx?$/.test(location);
const mayImportGenerated = (location) =>
  location.startsWith("core/realtime/") ||
  location.startsWith("core/generated/") ||
  /^features\/[^/]+\/api\/[^/]+Adapter\.ts$/.test(location);

function violationOf(origin, target) {
  if (target.startsWith("core/generated/") && !mayImportGenerated(origin)) return "generated";
  const from = featureOf(origin);
  const to = featureOf(target);
  if (from && to && from !== to) return "otherFeature";
  if (to && (origin.startsWith("core/") || origin.startsWith("shared/"))) return "featureFromGeneric";
  if (target.startsWith("core/realtime/testHarness") && !isTest(origin)) return "testSupport";
  return null;
}

const imports = {
  meta: {
    type: "problem",
    schema: [],
    messages: {
      generated: "Generated protobuf types may only be imported in core/realtime/** and features/*/api/*Adapter.ts.",
      otherFeature: "A feature imports nothing from another feature.",
      featureFromGeneric: "core/ and shared/ import nothing from a feature.",
      testSupport: "Test support is imported by tests only.",
    },
  },
  create(context) {
    const origin = posix(path.relative(SRC, context.filename));
    const check = (node) => {
      const source = node.source;
      if (!source || source.type !== "Literal" || typeof source.value !== "string") return;
      const target = targetOf(context.filename, source.value);
      const messageId = target === null ? null : violationOf(origin, target);
      if (messageId) context.report({ node: source, messageId });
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
