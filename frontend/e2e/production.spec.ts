import { test, expect } from "@playwright/test";
test("production container serves app routes and enforces session protection without mock bypass", async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/api/auth/get-session", (route) =>
    route.fulfill({ json: null }),
  );
  await page.goto("/app/chat/direct-route");
  await expect(page.getByText("Sign in to continue.")).toBeVisible();
  await page.getByRole("button", { name: "Go to sign in" }).click();
  await expect(
    page.getByRole("button", { name: "Continue with Google" }),
  ).toBeVisible();
  await expect(
    page.getByText("DEVELOPMENT DEMO", { exact: false }),
  ).toHaveCount(0);
  expect((await request.get("/healthz")).status()).toBe(200);
  expect((await request.get("/mockServiceWorker.js")).status()).toBe(404);
  expect(errors).toEqual([]);
  await page.screenshot({
    path: "test-results/production-login.png",
    fullPage: true,
  });
});
