import { expect, test, TITLES } from "./fixtures";

test.beforeEach(async ({ context, baseURL }) => {
  await context.addCookies([{ name: "WTW_COUNTRY", value: "IL", url: baseURL! }]);
});

test("ticked services lead in search results and on title pages", async ({ app, page }) => {
  const requests: string[] = [];
  page.on("request", (r) => requests.push(r.url() + (r.postData() ?? "")));

  await app.open();
  const lev = app.locale === "he" ? "לב בבית" : "Lev VOD";
  await app.tickServices("Netflix", lev);

  let options = await app.search("inception");
  await expect(options.first()).toContainText(app.t("Search.mineOn", { names: "Netflix" }));
  options = await app.search("godfather");
  await expect(options.first()).toContainText(app.t("Search.mineRent", { names: lev }));
  await options.first().click();

  // Lev only rents it, so the page opens on Rent although Stream comes first.
  await expect(app.tab("rent")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText(app.t("MyServices.onYours", { names: lev }))).toBeVisible();
  await expect(page.getByRole("tabpanel")).toContainText(app.t("MyServices.yours"));

  // The choice stays on the device: no request spells out what the visitor has.
  expect(requests.filter((r) => /tmdb(:|%3A)8|catalog(:|%3A)lev_vod/.test(r))).toEqual([]);
});

test("stays after a reload and can be removed from a card", async ({ app, page }) => {
  await app.open(TITLES.inception.path, "IL");
  const add = app.t("MyServices.add", { name: "Netflix" });
  const remove = app.t("MyServices.remove", { name: "Netflix" });
  await page.getByRole("button", { name: add }).click();
  await expect(page.getByRole("button", { name: remove })).toBeVisible();

  await page.reload();
  await page.getByRole("button", { name: remove }).click();
  await page.reload();
  await expect(page.getByRole("button", { name: add })).toBeVisible();
});

test("a Disney+ choice saved under the old id still counts", async ({
  app,
  page,
  context,
  baseURL,
}) => {
  await context.addCookies([
    { name: "WTW_SERVICES", value: "catalog%3Adisney_plus", url: baseURL! },
  ]);
  await app.open(TITLES.skyHigh.path, "IL");
  const card = page.getByRole("tabpanel");
  await expect(card).toContainText(app.t("Offers.estimated"));
  await expect(card).toContainText(app.t("MyServices.yours"));
});
