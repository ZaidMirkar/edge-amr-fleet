import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const gateway = process.env.GATEWAY ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // For `npm run dev`. The production build is served by the gateway itself.
  server: { proxy: { "/api": { target: gateway, changeOrigin: false }, "/ws": { target: gateway, ws: true } } },
  build: { chunkSizeWarningLimit: 900 },
});
