/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `npm run dev` proxies /api/auth to an auth-service reached with
//   kubectl -n carbon-portal port-forward svc/auth-service 8003:8000
// In the cluster the gateway routes the same paths (decision 025).
export default defineConfig({
  // Tailwind v4 and the `@/` import path of the shadcn components (decision 034).
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": "/src" }, // relative to the project root; no Node types needed
  },
  server: {
    // Only the four auth routes the gateway makes public (exact paths), so dev cannot reach
    // what the cluster hides.
    proxy: {
      "^/api/auth/(login|refresh|logout|me)$": {
        target: "http://localhost:8003",
        rewrite: (path) => path.replace(/^\/api\/auth/, ""),
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./tests/setup.ts"],
  },
});
