import type { Page } from "@playwright/test";

import { expect, test, TITLES } from "./fixtures";

type Manifest = {
  id: string;
  lang: string;
  dir: string;
  start_url: string;
  display: string;
  icons: { src: string; sizes: string; purpose?: string }[];
};

/** Loads a PNG and reads its real size from the file's header. */
async function pngSize(page: Page, src: string) {
  const response = await page.request.get(src);
  expect(response.status(), src).toBe(200);
  const body = await response.body();
  expect(body.subarray(1, 4).toString(), src).toBe("PNG");
  return `${body.readUInt32BE(16)}x${body.readUInt32BE(20)}`;
}

test("can be installed as an app that opens in the page's language", async ({
  app,
  page,
  browserName,
}) => {
  await app.open(TITLES.inception.path, "IL");
  const href = await page.locator('link[rel="manifest"]').getAttribute("href");
  const response = await page.request.get(href!);
  expect(response.headers()["content-type"]).toContain("application/manifest+json");
  const manifest = (await response.json()) as Manifest;

  expect(manifest).toMatchObject({
    id: "/",
    lang: app.locale,
    dir: app.locale === "he" ? "rtl" : "ltr",
    start_url: `/${app.locale}`,
    display: "standalone",
  });
  for (const icon of manifest.icons) expect(await pngSize(page, icon.src)).toBe(icon.sizes);
  expect(manifest.icons.some((i) => i.purpose === "maskable")).toBe(true);

  // iPhones have no such check: they install any page from the share menu.
  if (browserName !== "chromium") return;
  // Chrome's own verdict. Test windows are private ones, which never offer to install.
  const chrome = await page.context().newCDPSession(page);
  const { installabilityErrors } = await chrome.send("Page.getInstallabilityErrors");
  expect(installabilityErrors.map((e) => e.errorId).filter((id) => id !== "in-incognito")).toEqual(
    [],
  );
});

test("has an icon for iPhone home screens and browser tabs", async ({ app, page }) => {
  await app.open();
  const apple = await page.locator('link[rel="apple-touch-icon"]').getAttribute("href");
  expect(await pngSize(page, apple!)).toBe("180x180");
  await expect(page.locator('meta[name="apple-mobile-web-app-title"]')).toHaveAttribute(
    "content",
    "WhereToWatch",
  );
  expect((await page.request.get("/favicon.ico")).status()).toBe(200);
});
