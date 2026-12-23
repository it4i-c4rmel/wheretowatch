import type { Page } from "@playwright/test";

import { COUNTRIES, expect, test, TITLES } from "./fixtures";

/** Reads the page's preview tags and loads its card, as WhatsApp or Facebook would. */
async function preview(page: Page) {
  const tag = (name: string) =>
    page.locator(`meta[property="${name}"], meta[name="${name}"]`).first().getAttribute("content");
  const image = new URL((await tag("og:image"))!);
  const response = await page.request.get(image.pathname + image.search);
  return {
    title: await tag("og:title"),
    description: await tag("og:description"),
    locale: await tag("og:locale"),
    url: await tag("og:url"),
    twitter: await tag("twitter:card"),
    image,
    type: response.headers()["content-type"],
    bytes: (await response.body()).length,
  };
}

test("a shared title has a card with its name in the page's language", async ({ app, page }) => {
  await app.open(TITLES.inception.path, "IL");
  const shared = await preview(page);

  expect(shared.title).toContain(TITLES.inception[app.locale]);
  expect(shared.description).toContain(COUNTRIES.IL[app.locale]);
  expect(shared.url).toMatch(new RegExp(`/${app.locale}/title/movie/101\\?country=IL$`));
  expect(shared.locale).toBe(app.locale === "he" ? "he_IL" : "en_US");
  expect(shared.twitter).toBe("summary_large_image");
  expect(shared.image.searchParams.get("lang")).toBe(app.locale);
  expect(shared.type).toBe("image/jpeg");
  expect(shared.bytes).toBeGreaterThan(5_000);
});

test("the home page has its own card in each language", async ({ app, page }) => {
  await app.open();
  const shared = await preview(page);
  expect(shared.title).toBe(app.t("Metadata.title"));
  expect(shared.image.pathname).toBe(`/og/home-${app.locale}.jpg`);
  expect(shared.type).toBe("image/jpeg");
  expect(shared.bytes).toBeLessThan(300_000);
});
