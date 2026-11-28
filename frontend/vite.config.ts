import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({
  // Served under /console/ behind the root gateway (set VITE_BASE_PATH at build time).
  base: process.env.VITE_BASE_PATH || "/",
  plugins: [react(), tailwindcss()],
  server: {
    port: 3000,
    strictPort: true,
    proxy: {"/api/auth": {target: process.env.DEV_AUTH_UPSTREAM || "http://localhost:3001", changeOrigin: false}},
  },
});
