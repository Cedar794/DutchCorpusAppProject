import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";
const proxy = Object.fromEntries(
  ["/lookup", "/suggest", "/semantic-search", "/entries", "/senses"].map(
    (path) => [
      path,
      {
        target: process.env.API_PROXY || "https://nederlands.com.cn",
        changeOrigin: true,
      },
    ],
  ),
);
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: { outDir: "dist", assetsDir: "assets/app" },
  server: { proxy },
  preview: { proxy },
});
