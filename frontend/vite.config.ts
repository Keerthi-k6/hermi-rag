import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  // Set API_PROXY_TARGET to point the dev server at another backend.
  const target = loadEnv(mode, ".", "API_").API_PROXY_TARGET || "http://localhost:8000";

  return {
    // React Fast Refresh needs @vitejs/plugin-react; without it, edits reload the page.
    esbuild: { jsx: "automatic" },
    server: {
      port: 5173,
      strictPort: true,
      proxy: { "/api": { target, changeOrigin: true } },
    },
  };
});
