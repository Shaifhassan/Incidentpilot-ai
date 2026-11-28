import { test, expect } from "@playwright/test";
test("real FastAPI contract: JWT, key, upload, SSE, result, KB and webhook", async ({
  page,
}) => {
  await page.goto("/app/settings/api");
  await page
    .getByLabel("OpenRouter API key")
    .fill("sk-or-v1-validtestkey1234567890");
  await page.getByRole("button", { name: "Validate and save" }).click();
  await expect(page.getByText("Key validated and saved.")).toBeVisible();
  await page.getByRole("link", { name: "AI models", exact: true }).click();
  await page
    .getByLabel("Default model", { exact: true })
    .selectOption("openai/gpt-4o-mini");
  await expect(page.getByText("Model settings saved.")).toBeVisible();
  await page.getByRole("link", { name: "New investigation" }).click();
  await page.getByLabel("Attach incident files").setInputFiles({
    name: "oracle.log",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "2026-11-28T06:10:00Z ERROR ORA-12541 TNS:no listener host db-prod port 1521",
    ),
  });
  await expect(page.getByText(/KB · uploaded/)).toBeVisible();
  await page
    .getByLabel("Describe the incident")
    .fill(
      "Oracle connection fails with ORA-12541 after restart. Diagnose and propose recovery.",
    );
  await page
    .getByRole("button", { name: "Send incident", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Copy report", exact: true }),
  ).toBeVisible({ timeout: 60000 });
  await expect(
    page.getByText("Evidence:", { exact: false }).first(),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Copy report", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Knowledge base", exact: true }).click();
  await page.getByRole("button", { name: "Add documents" }).click();
  await page.getByLabel("Files", { exact: true }).setInputFiles({
    name: "listener.md",
    mimeType: "text/markdown",
    buffer: Buffer.from(
      "# Oracle listener\nORA-12541 means the listener is unavailable. Use lsnrctl status to inspect the Oracle listener. Verify host and port connectivity before approved recovery.",
    ),
  });
  await page.getByLabel("Title (optional)").fill("Oracle listener runbook");
  await page.getByRole("button", { name: "Upload documents" }).click();
  await expect(
    page.getByText("listener.md: Queued for indexing"),
  ).toBeVisible();
  await page.getByLabel("Close dialog").click();
  await expect(
    page.getByRole("cell", { name: "indexed", exact: true }),
  ).toBeVisible({ timeout: 30000 });
  await page.getByLabel("Knowledge search query").fill("ORA-12541 listener");
  await page.getByRole("button", { name: "Search knowledge" }).click();
  await expect(
    page.getByRole("heading", { name: "Oracle listener runbook", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.getByRole("link", { name: "Integrations", exact: true }).click();
  await page.getByRole("button", { name: "Add webhook" }).click();
  await page
    .getByLabel("Name", { exact: true })
    .fill("Isolated integration webhook");
  await page
    .getByLabel("Destination URL")
    .fill("https://hooks.example.com/incident");
  await page.getByRole("button", { name: "Save webhook" }).click();
  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByText("Delivery: success")).toBeVisible();
  await page
    .getByRole("link", { name: /Oracle connection fails with ORA-12541/ })
    .click();
  await page.getByRole("button", { name: "Send webhook", exact: true }).click();
  await page
    .getByLabel("Integration", { exact: true })
    .selectOption({
      label:
        "Isolated integration webhook — https://hooks.example.com/incident",
    });
  await page
    .getByLabel("I approve sending this report to this destination.")
    .check();
  await page.getByRole("button", { name: "Confirm and send report" }).click();
  await expect(
    page.getByText("Delivery success · 1 attempts · HTTP 200"),
  ).toBeVisible();
  await page.getByLabel("Close dialog").click();
  await page.screenshot({
    path: "test-results/real-api-integration.png",
    fullPage: true,
  });
});
