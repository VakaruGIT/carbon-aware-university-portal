/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `npm run dev` proxies /api/auth to an auth-service reached with
//   kubectl -n carbon-portal port-forward svc/auth-service 8003:8000
// In the cluster the same path is proxied by nginx (nginx.conf).
export default defineConfig({
  plugins: [react()],
  server: {
    // Only the four routes nginx forwards, so dev cannot reach what the image blocks.
    proxy: Object.fromEntries(
      ["login", "refresh", "logout", "me"].map((name) => [
        `/api/auth/${name}`,
        { target: "http://localhost:8003", rewrite: () => `/${name}` },
      ]),
    ),
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./tests/setup.ts"],
  },
});
