import js from "@eslint/js";
import globals from "globals";
import tseslint from "typescript-eslint";
import boundaries from "./eslint.boundaries.js";

// B4: state arrives by push. No timer fetches or refreshes data in a feature or in the app frame.
const NO_TIMER = "No timers for data: state arrives by push, a query runs on an operation or on a new version.";
const TIMERS = ["setInterval", "setTimeout"];

// B11: the same limit as in the core (ruff, max-complexity).
const MAX_COMPLEXITY = 10;
// Taken from the reference kit as they are; several of their methods exceed the limit.
const KIT_FILES = ["GatewayConnection", "TopicState", "TopicSubscriptions"].map((name) => `src/core/realtime/${name}.ts`);

export default [
  { ignores: ["dist/**"] },
  { linterOptions: { reportUnusedDisableDirectives: "error" } },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  { rules: { complexity: ["error", MAX_COMPLEXITY] } },
  { files: KIT_FILES, rules: { complexity: "off" } },
  {
    files: ["**/*.{js,mjs}", "tests/**", "playwright.config.ts"],
    languageOptions: { globals: globals.node },
  },
  {
    files: ["src/features/**", "src/app/**", "src/main.tsx"],
    rules: {
      "no-restricted-globals": ["error", ...TIMERS.map((name) => ({ name, message: NO_TIMER }))],
      "no-restricted-properties": ["error", ...TIMERS.map((property) => ({ property, message: NO_TIMER }))],
    },
  },
  ...boundaries,
];
