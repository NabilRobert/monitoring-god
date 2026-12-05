import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite";

// The build lands in ../static, which the Python server serves (dashboard/server.py).
// `npm run dev` proxies the API to a dashboard running locally on 8099.
export default defineConfig({
  plugins: [vue(), tailwindcss()],
  build: {
    // Never inline assets as data: URLs: the CSP allows fonts and images
    // from the page's own origin only (dashboard/server.py).
    assetsInlineLimit: 0,
    outDir: fileURLToPath(new URL("../static", import.meta.url)),
    emptyOutDir: true,
  },
  server: {
    proxy: { "/api": "http://127.0.0.1:8099", "/_gate": "http://127.0.0.1:8099" },
  },
});
