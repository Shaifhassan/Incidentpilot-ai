import { test, expect } from "@playwright/test";
test("complete incident, attachment, evidence and approved webhook workflow", async ({
  page,
}) => {
  await page.goto("/app");
  await expect(
    page.getByRole("heading", { name: "What are we investigating today?" }),
  ).toBeVisible();
  await page.getByLabel("Attach incident files").setInputFiles({
    name: "incident.log",
    mimeType: "text/plain",
    buffer: Buffer.from("ORA-12541 listener unavailable"),
  });
  await expect(page.getByText(/KB · uploaded/)).toBeVisible();
  await page
    .getByLabel("Describe the incident")
    .fill("Oracle connection failure after reboot");
  await page
    .getByRole("button", { name: "Send incident", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Oracle listener unavailable",
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sources (2)" }).click();
  await expect(
    page.getByRole("dialog", { name: "Sources and evidence" }),
  ).toBeVisible();
  await expect(
    page.getByText("Synthetic incident log", { exact: false }).first(),
  ).toBeVisible();
  await page.getByLabel("Close dialog").click();

  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.getByRole("link", { name: "Integrations", exact: true }).click();
  await page.getByRole("button", { name: "Add webhook" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Demo operations");
  await page.getByLabel("Destination URL").fill("https://example.com/hooks");
  await page.getByRole("button", { name: "Save webhook" }).click();
  await expect(
    page.getByRole("heading", { name: "Demo operations" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByText("Delivery: success")).toBeVisible();
  await page
    .getByRole("link", {
      name: "Oracle connection failure after reboot",
      exact: true,
    })
    .click();
  await page.getByRole("button", { name: "Send webhook", exact: true }).click();
  await page
    .getByLabel("Integration", { exact: true })
    .selectOption({ label: "Demo operations — https://example.com/hooks" });
  await expect(
    page.getByRole("button", { name: "Confirm and send report" }),
  ).toBeDisabled();
  await page
    .getByLabel("I approve sending this report to this destination.")
    .check();
  await page.getByRole("button", { name: "Confirm and send report" }).click();
  await expect(
    page.getByText("Delivery success · 1 attempts · HTTP 200"),
  ).toBeVisible();
  await page.getByLabel("Close dialog").click();
  await page.screenshot({
    path: "test-results/desktop-report.png",
    fullPage: true,
  });
});
test("create, edit and test a Slack webhook without displaying its URL", async ({
  page,
}) => {
  const url = "https://hooks.slack.com/services/TTEST/BTEST/fake-token";
  await page.goto("/app");
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.getByRole("link", { name: "Integrations", exact: true }).click();
  await page.getByRole("button", { name: "Add webhook" }).click();
  await page.getByLabel("Webhook type").selectOption("slack");
  await page.getByLabel("Name", { exact: true }).fill("On-call Slack");
  const credential = page.getByLabel("Slack incoming webhook URL");
  await expect(credential).toHaveAttribute("type", "password");
  await credential.fill(url);
  await page.getByRole("button", { name: "Save webhook" }).click();
  await expect(
    page.getByRole("heading", { name: "On-call Slack" }),
  ).toBeVisible();
  await expect(page.getByText(url)).toHaveCount(0);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await expect(credential).toHaveValue("");
  await page.getByRole("button", { name: "Save webhook" }).click();
  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByText("Delivery: success")).toBeVisible();
});
test("key setup, dynamic models, knowledge indexing and search", async ({
  page,
}) => {
  await page.goto("/app/settings/api");
  await page.getByLabel("OpenRouter API key").fill("synthetic-test-key");
  const openrouter = page.getByRole("region", {
    name: "OpenRouter connection",
  });
  await openrouter.getByRole("button", { name: "Validate and save" }).click();
  await expect(openrouter.getByText("Key validated and saved.")).toBeVisible();
  await expect(page.getByLabel("OpenRouter API key")).toHaveValue("");
  await page.getByRole("link", { name: "AI models", exact: true }).click();
  await page
    .getByLabel("Default model", { exact: true })
    .selectOption("demo/strong");
  await expect(page.getByText("Model settings saved.")).toBeVisible();
  await page
    .getByLabel("Model override")
    .first()
    .selectOption("demo/structured");
  await expect(
    page.getByText("Resolved: demo/structured · custom"),
  ).toBeVisible();
  await page.getByRole("link", { name: "Knowledge base", exact: true }).click();
  await page.getByRole("button", { name: "Add documents" }).click();
  await page.getByLabel("Files", { exact: true }).setInputFiles({
    name: "runbook.md",
    mimeType: "text/markdown",
    buffer: Buffer.from("# Database runbook\nCheck listener status."),
  });
  await page.getByLabel("Title (optional)").fill("Database runbook");
  await page.getByRole("button", { name: "Upload documents" }).click();
  // The dialog closes by itself once every file is uploaded.
  await expect(page.getByLabel("Close dialog")).toBeHidden();
  await expect(
    page.getByRole("button", { name: "Database runbook" }),
  ).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "indexed", exact: true }),
  ).toBeVisible({ timeout: 10000 });
  await page.getByLabel("Knowledge search query").fill("listener");
  await page.getByRole("button", { name: "Search knowledge" }).click();
  await expect(
    page.getByText("Synthetic evidence excerpt matching: listener"),
  ).toBeVisible();
});
test("mobile navigation and theme remain usable", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/app");
  await expect(page.getByLabel("Describe the incident")).toBeVisible();
  await page.getByRole("button", { name: "Toggle sidebar" }).click();
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.getByRole("link", { name: "Appearance", exact: true }).click();
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await expect(page.locator("html")).toHaveCSS("color-scheme", "dark");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "test-results/mobile-dark.png",
    fullPage: true,
  });
});

test("restores a completed report on reload and supports conversation management", async ({
  page,
}) => {
  await page.goto("/app");
  await page
    .getByLabel("Describe the incident")
    .fill("Docker OOM after deployment");
  await page
    .getByRole("button", { name: "Send incident", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Container exceeded its memory limit",
      exact: true,
    }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", {
      name: "Container exceeded its memory limit",
      exact: true,
    }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Manage Docker OOM after deployment" })
    .click();
  await page.getByLabel("Conversation title").fill("Container memory incident");
  await page.getByRole("button", { name: "Save title" }).click();
  await expect(
    page.getByRole("link", { name: "Container memory incident", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "New investigation" }).click();
  await expect(page.getByLabel("Describe the incident")).toHaveValue("");
  await page.screenshot({
    path: "test-results/desktop-workspace.png",
    fullPage: true,
  });
});

test("rejects unsupported attachments and keeps IME composition from submitting", async ({
  page,
}) => {
  await page.goto("/app");
  await page.getByLabel("Attach incident files").setInputFiles({
    name: "payload.exe",
    mimeType: "application/octet-stream",
    buffer: Buffer.from("test"),
  });
  await expect(page.getByRole("alert")).toContainText("Unsupported file type");
  const input = page.getByLabel("Describe the incident");
  await input.fill("Unfinished incident");
  await input.dispatchEvent("keydown", { key: "Enter", isComposing: true });
  await expect(page).toHaveURL(/\/app$/);
  await expect(input).toHaveValue("Unfinished incident");
  await input.press("Shift+Enter");
  await expect(input).toHaveValue("Unfinished incident\n");
});

test("cancellation invokes the backend and shows terminal cancelled status", async ({
  page,
}) => {
  await page.goto("/app");
  await page
    .getByLabel("Describe the incident")
    .fill("Please cancel this synthetic incident");
  await page
    .getByRole("button", { name: "Send incident", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Stop investigation", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "cancelled" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Copy report", exact: true }),
  ).toHaveCount(0);
});
