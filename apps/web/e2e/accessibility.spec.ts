import { expect, test, TITLES } from "./fixtures";

/** Automatic WCAG 2.1 A/AA checks (axe). They find common mistakes, not every barrier. */
test.beforeEach(async ({ context, baseURL }) => {
  await context.addCookies([
    { name: "WTW_COUNTRY", value: "IL", url: baseURL! },
    { name: "WTW_SERVICES", value: "tmdb%3A8", url: baseURL! },
  ]);
});

test("home page, with search results open", async ({ app }) => {
  await app.open();
  await app.expectAccessible();
  const options = await app.search("inception");
  await expect(options.first()).toContainText("Netflix");
  await app.expectAccessible();
});

test("title page", async ({ app }) => {
  await app.open(TITLES.inception.path, "IL");
  await app.expectAccessible();
});

test("empty title page", async ({ app }) => {
  await app.open(TITLES.shtisel.path, "GB");
  await app.expectAccessible();
});

test("country and services sheets", async ({ app, page }) => {
  await app.open();
  await app.countryPill("IL").click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await app.expectAccessible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: app.t("MyServices.buttonCount", { count: 1 }) }).click();
  await expect(page.getByRole("checkbox", { name: "Netflix" })).toBeChecked();
  await app.expectAccessible();
});
