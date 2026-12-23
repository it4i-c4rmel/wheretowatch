import { expect, test, TITLES } from "./fixtures";

/** Automatic WCAG 2.2 A/AA and best-practice checks (axe). They find common mistakes, not every barrier. */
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

test("text stays readable over the brightest pictures", async ({ app, page }) => {
  // Inception's poster colors are bright in the fake data; here its backdrop is pure white.
  const white = await page.evaluate(async () => {
    const canvas = new OffscreenCanvas(16, 9);
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, 16, 9);
    const bytes = new Uint8Array(await (await canvas.convertToBlob()).arrayBuffer());
    return [...bytes];
  });
  await page.route("https://image.tmdb.org/**/backdrop.jpg", (route) =>
    route.fulfill({ contentType: "image/png", body: Buffer.from(white) }),
  );
  await app.open(TITLES.inception.path, "IL");
  await app.settled();
  await app.expectReadable();
  await app.open();
  await app.settled();
  await app.expectReadable();
});

test("the keyboard focus is always visible", async ({ app, page }) => {
  await app.open();
  await app.expectFocusVisible(12);
  await app.open(TITLES.inception.path, "IL");
  await app.expectFocusVisible(12);
  // The sheets scroll, which must not cut the focus ring off.
  await app.countryPill("IL").click();
  await app.expectFocusVisible(4);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: app.t("MyServices.buttonCount", { count: 1 }) }).click();
  await expect(page.getByRole("checkbox", { name: "Netflix" })).toBeVisible();
  await app.expectFocusVisible(6);
});

test("everything fits a very narrow screen (400% zoom)", async ({ app, page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  for (const [path, country] of [
    ["", undefined],
    [TITLES.inception.path, "IL"],
    [TITLES.shtisel.path, "GB"],
  ] as const) {
    await app.open(path, country);
    await app.expectNoSidewaysScroll();
  }
});
