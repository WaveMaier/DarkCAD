import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig, type ProxyOptions } from "vite";

const root = import.meta.dirname;

// The built app is served by the gateway itself, so every request is same-origin. In development
// this server stands in for the gateway's origin and proxies the gateway's routes to the gateway
// named by DARKCAD_GATEWAY_URL (for example http://127.0.0.1:8787). The gateway has to allow the
// origin of this server, http://127.0.0.1:5173.
function gatewayProxy(): Record<string, ProxyOptions> {
  const target = process.env.DARKCAD_GATEWAY_URL;
  if (!target) {
    throw new Error("DARKCAD_GATEWAY_URL is not set. Set it to the gateway's address, for example http://127.0.0.1:8787.");
  }
  return {
    "/api/v1/session": { target, changeOrigin: true },
    "/ws/v1/gateway": { target, ws: true, changeOrigin: true },
    "/healthz": { target, changeOrigin: true },
  };
}

export default defineConfig(({ command }) => ({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // core/realtime/schemaId.ts reads protocol/schema_id.txt.
    fs: { allow: [root, path.resolve(root, "../protocol")] },
    proxy: command === "serve" ? gatewayProxy() : undefined,
  },
  resolve: { alias: { "@": path.resolve(root, "src") } },
}));
