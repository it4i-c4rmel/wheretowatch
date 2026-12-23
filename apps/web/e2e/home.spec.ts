import { COUNTRIES, expect, test, TITLES } from "./fixtures";

test("sends a first visit to the browser's language, in the right direction", async ({
  app,
  page,
}) => {
  await page.goto("/");
  await expect(page).toHaveURL(new RegExp(`/${app.locale}$`));
  await expect(page.locator("html")).toHaveAttribute("lang", app.locale);
  await expect(page.locator("html")).toHaveAttribute("dir", app.locale === "he" ? "rtl" : "ltr");
  await app.expectNoSidewaysScroll();
});

test("searches with the keyboard and opens the title", async ({ app, page }) => {
  await app.open();
  const options = await app.search("Inception");
  await expect(options).toHaveCount(1);
  await expect(options.first()).toContainText(TITLES.inception[app.locale]);
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");

  await expect(page).toHaveURL(new RegExp(`/${app.locale}${TITLES.inception.path}\\?country=`));
  await expect(
    page.getByRole("heading", { level: 1, name: TITLES.inception[app.locale] }),
  ).toBeVisible();
});

test("searches for what was typed before the page finished loading", async ({ app, page }) => {
  let release = () => {};
  const loaded = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/_next/static/chunks/*.js", async (route) => {
    await loaded;
    await route.continue();
  });
  await page.goto(`/${app.locale}`, { waitUntil: "commit" });
  await app.searchBox.pressSequentially("Inception");
  await expect(page.getByRole("option")).toHaveCount(0);
  release();
  await expect(page.getByRole("option")).toContainText(TITLES.inception[app.locale]);
  await expect(app.searchBox).toHaveValue("Inception");
});

test("finds a title by its Hebrew name in either language", async ({ app }) => {
  await app.open();
  const options = await app.search("הסנדק");
  await expect(options.first()).toContainText("הסנדק");
  await expect(options.first()).toContainText("The Godfather");
});

test("says so when nothing matches", async ({ app, page }) => {
  await app.open();
  await app.searchBox.fill("zzzz");
  await expect(
    page.getByRole("listbox").getByText(app.t("Search.noResults", { query: "zzzz" })),
  ).toBeVisible();
});

test("shows what's trending in the chosen country", async ({ app, page, context, baseURL }) => {
  await context.addCookies([{ name: "WTW_COUNTRY", value: "IL", url: baseURL! }]);
  await app.open();
  const heading = app.t("Home.trending", { country: COUNTRIES.IL[app.locale] });
  const row = page.getByRole("region", { name: heading });
  await expect(row.getByRole("link")).toHaveCount(3);
  await app.expectNoSidewaysScroll();

  await app.pickCountry("IL", "GB"); // nobody there yet: no row rather than Israel's
  await expect(row).toBeHidden();
  await expect(page.getByRole("heading", { level: 2 })).toHaveCount(0);
});
