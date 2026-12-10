import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, proxy API + media to the backend so `npm run dev` + `uvicorn` just work.
// Backend dev port is 8001 here because :8000 had a stuck listener; override with VITE_API_PROXY_TARGET.
const API = process.env.VITE_API_PROXY_TARGET || "http://localhost:8001";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "dist", sourcemap: false },
  server: {
    host: true,
    allowedHosts: true, // permit public tunnel hosts (ngrok/cloudflared); fine for dev
    port: 5173,
    proxy: {
      "/api": { target: API, changeOrigin: true },
      "/media": { target: API, changeOrigin: true },
      "/seed-assets": { target: API, changeOrigin: true },
      "/health": { target: API, changeOrigin: true },
      "/telegram": { target: API, changeOrigin: true },
    },
  },
});

