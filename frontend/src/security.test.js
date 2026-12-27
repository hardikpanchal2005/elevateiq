import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

const frontendDocument = readFileSync(
  "index.html",
  "utf8",
);

test("frontend document applies a restrictive policy compatible with local assets", () => {
  const policy = frontendDocument.match(
    /http-equiv="Content-Security-Policy"\s+content="([^"]+)"/,
  )?.[1];

  expect(policy).toBeDefined();
  expect(policy).toContain("default-src 'self'");
  expect(policy).toContain("script-src 'self'");
  expect(policy).toContain("img-src 'self' blob: data:");
  expect(policy).toContain("connect-src 'self'");
  expect(policy).toContain("object-src 'none'");
});
