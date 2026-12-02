import path from "node:path";
import { defineConfig } from "vitest/config";

const root = import.meta.dirname;

export default defineConfig({
  resolve: { alias: { "@": path.resolve(root, "src") } },
  // core/realtime/schemaId.ts reads protocol/schema_id.txt, and the golden tests read protocol/golden.
  server: { fs: { allow: [root, path.resolve(root, "../protocol")] } },
  test: { include: ["src/**/*.test.ts", "src/**/*.test.tsx"] },
});
