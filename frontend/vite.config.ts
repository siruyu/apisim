import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies API calls to the APISIM gateway on :9000 so the
// browser is never blocked by CORS during development.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/v1": "http://127.0.0.1:9000",
      "/health": "http://127.0.0.1:9000",
    },
  },
  build: {
    outDir: "dist",
  },
});
