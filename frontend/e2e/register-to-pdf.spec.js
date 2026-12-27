import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

let projectId;

test.afterEach(async ({ page }) => {
  if (projectId) {
    await page.evaluate(async (id) => {
      const response = await fetch(`/api/projects/${id}`, {
        method: "DELETE",
      });
      if (!response.ok) {
        throw new Error(`Project cleanup failed with status ${response.status}`);
      }
    }, projectId);
    projectId = undefined;
  }
});

test("registers, creates a design, and downloads its PDF report", async ({
  page,
}) => {
  test.setTimeout(60_000);

  await page.goto("/register");
  await page.getByLabel("Email").fill(
    `playwright-${Date.now()}@example.com`,
  );
  await page.getByLabel("Password").fill("secure-playwright-password");
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(
    page.getByRole("heading", { name: "Your projects" }),
  ).toBeVisible();
  await page.getByLabel("New project name").fill("Playwright exterior");
  await page.getByRole("button", { name: "Create project" }).click();
  await page.getByRole("link", { name: "Open Playwright exterior" }).click();
  projectId = new URL(page.url()).pathname.split("/")[2];

  const imageDataUrl = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 480;
    const context = canvas.getContext("2d");
    context.fillStyle = "#a0a0a0";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = "#ffffff";
    context.fillRect(120, 80, 400, 320);
    return canvas.toDataURL("image/png");
  });
  await page.getByLabel("Choose a house photo").setInputFiles({
    name: "house.png",
    mimeType: "image/png",
    buffer: Buffer.from(imageDataUrl.split(",")[1], "base64"),
  });
  await page.getByRole("button", { name: "Continue" }).click();

  const canvas = page.locator("canvas").first();
  await expect(canvas).toBeVisible();
  const bounds = await canvas.boundingBox();
  if (!bounds) {
    throw new Error("The region editor canvas is not available.");
  }
  for (const position of [
    { x: bounds.width * 0.2, y: bounds.height * 0.2 },
    { x: bounds.width * 0.8, y: bounds.height * 0.2 },
    { x: bounds.width * 0.8, y: bounds.height * 0.8 },
    { x: bounds.width * 0.2, y: bounds.height * 0.8 },
  ]) {
    await canvas.click({ position });
  }
  await page.getByRole("button", { name: "Close polygon" }).click();
  await page.getByRole("button", { name: "Save region" }).click();
  await expect(page.getByRole("button", { name: /Main wall/ })).toBeVisible();
  await page.getByRole("link", { name: "Choose materials" }).click();

  await page.getByLabel("New design version name").fill("Initial design");
  await page.getByRole("button", { name: "Create version" }).click();
  await expect(page.getByLabel("Current design version")).toHaveValue(/.+/);
  await page.getByLabel("Select a region").selectOption({ label: "Main wall" });
  await page
    .getByRole("button", { name: "Assign Exterior Paint - White" })
    .click();
  const previewResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/preview") &&
      response.request().method() === "POST" &&
      response.status() === 200,
  );
  await page.getByRole("button", { name: "Generate preview" }).click();
  await previewResponse;
  await page.getByRole("link", { name: "Estimate this design" }).click();

  await page.getByLabel("Width (ft)").fill("20");
  await page.getByLabel("Height (ft)").fill("10");
  await page.getByRole("button", { name: "Recalculate estimate" }).click();
  await expect(
    page.getByRole("heading", { name: "Detailed estimate" }),
  ).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF report" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("elevateiq-report.pdf");
  const pdf = await readFile(await download.path());
  expect(pdf.subarray(0, 4).toString()).toBe("%PDF");
});
