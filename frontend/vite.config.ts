import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 3000,
    strictPort: true,
    proxy: {"/api/auth": {target: process.env.DEV_AUTH_UPSTREAM || "http://localhost:3001", changeOrigin: false}},
  },
});
