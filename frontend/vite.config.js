import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { configDefaults, defineConfig } from "vitest/config";

const frontendCsp =
  "default-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'; " +
  "script-src 'self'; style-src 'self' 'unsafe-inline'; " +
  "img-src 'self' blob: data:; connect-src 'self'";
const developmentCsp = frontendCsp.replace(
  "connect-src 'self'",
  "connect-src 'self' ws://localhost:5173",
);
const securityHeaders = {
  "Content-Security-Policy": frontendCsp,
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
};
const developmentCspPlugin = {
  name: "elevateiq-development-csp",
  transformIndexHtml(html, context) {
    return context.server ? html.replace(frontendCsp, developmentCsp) : html;
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss(), developmentCspPlugin],
  server: {
    headers: {
      ...securityHeaders,
      "Content-Security-Policy": developmentCsp,
    },
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
  preview: {
    headers: securityHeaders,
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test-setup.js",
    exclude: [...configDefaults.exclude, "e2e/**"],
  },
});
