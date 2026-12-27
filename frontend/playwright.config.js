import { defineConfig } from "@playwright/test";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const frontendDirectory = dirname(fileURLToPath(import.meta.url));
const repositoryRoot = resolve(frontendDirectory, "..");
const databasePath = resolve(
  tmpdir(),
  `elevateiq-playwright-${process.pid}.db`,
).replace(/\\/g, "/");
const baseURL = "http://localhost:4173";

export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL,
    browserName: "chromium",
  },
  webServer: {
    command:
      "python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 4173",
    cwd: repositoryRoot,
    url: `${baseURL}/api/health`,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
    env: {
      ...process.env,
      DATABASE_URL: `sqlite:///${databasePath}`,
      ENVIRONMENT: "production",
      SAM_ENABLED: "false",
      SECRET_KEY: "playwright-only-secret-key-with-enough-entropy",
      VITE_DEV_ORIGIN: baseURL,
    },
  },
});
