import { COUNTRIES, expect, test, TITLES } from "./fixtures";

test("lists offers by tab and links only to the service's own page", async ({ app, page }) => {
  await app.open(TITLES.godfather.path, "IL");
  const link = page.getByRole("tabpanel").getByRole("link");

  await expect(app.tab("stream")).toHaveAttribute("aria-selected", "true");
  await expect(app.tab("buy")).toHaveCount(0); // empty tabs are left out
  await expect(link).toHaveAttribute("href", "https://www.freetv.tv/title/102");

  await app.tab("rent").click();
  await expect(link).toHaveAttribute("href", "https://ticket.lev.co.il/102");
  await expect(link).toContainText("19.90");
  await app.expectNoSidewaysScroll();
});

test("arrow keys move between tabs in the reading direction", async ({ app }) => {
  // Three tabs: with two, both arrows would end up in the same place.
  await app.open(TITLES.inception.path, "IL");
  await app.tab("stream").press(app.locale === "he" ? "ArrowLeft" : "ArrowRight");
  await expect(app.tab("rent")).toBeFocused();
  await expect(app.tab("rent")).toHaveAttribute("aria-selected", "true");
});

test("credits JustWatch and TMDB", async ({ app, page }) => {
  await app.open(TITLES.inception.path, "IL");
  const main = page.getByRole("main");
  await expect(main.getByRole("link", { name: "JustWatch", exact: true })).toBeVisible();
  await expect(main.getByRole("link", { name: "TMDB", exact: true })).toBeVisible();
});

test("switches country in place, keeping a link that can be shared", async ({ app, page }) => {
  await app.open(TITLES.inception.path, "IL");
  await expect(page.getByRole("tabpanel")).toContainText("Netflix");

  await app.pickCountry("IL", "US");
  await expect(page).toHaveURL(/\?country=US$/);
  await expect(page.getByRole("tabpanel")).toContainText("Disney Plus");
  await expect(page.getByRole("tabpanel")).not.toContainText("Netflix");

  await app.open(); // the choice is remembered
  await expect(app.countryPill("US")).toBeVisible();
});

test("is honest when nothing was found, and says where it is", async ({ app, page }) => {
  await app.open(TITLES.shtisel.path, "GB");
  const none = app.t("Offers.noneTitle", { country: COUNTRIES.GB[app.locale] });
  await expect(page.getByText(none)).toBeVisible();
  await expect(page.getByText(app.t("Offers.coverageChecked"), { exact: true })).toBeVisible();

  await page.getByRole("main").getByRole("link", { name: COUNTRIES.US[app.locale] }).click();
  await expect(page).toHaveURL(/\?country=US$/);
  await expect(page.getByRole("tabpanel")).toContainText("Netflix");
});

test("replaces a country we don't support", async ({ app, page }) => {
  await page.goto(`/${app.locale}${TITLES.inception.path}?country=FR`);
  await expect(page).toHaveURL(/\?country=(IL|US)$/);
});

test("changes language and stays on the title and country", async ({ app, page }) => {
  const other = app.locale === "he" ? "en" : "he";
  await app.open(TITLES.inception.path, "GB");
  await page.getByRole("banner").getByRole("navigation").locator(`a[lang=${other}]`).click();
  await expect(
    page.getByRole("heading", { level: 1, name: TITLES.inception[other] }),
  ).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/${other}${TITLES.inception.path}\\?country=GB$`));
});

test("shows a friendly page when the movie data is down or the title doesn't exist", async ({
  app,
  page,
}) => {
  app.allowedErrors.push(/status of 404/);
  await app.open(TITLES.broken.path, "IL");
  await expect(page.getByText(app.t("Errors.provider_unavailable"))).toBeVisible();
  await expect(page.getByRole("button", { name: app.t("Errors.retry") })).toBeVisible();

  const missing = await app.open("/title/movie/999", "IL");
  expect(missing?.status()).toBe(404);
  await expect(page.getByText(app.t("NotFound.title"))).toBeVisible();
});
