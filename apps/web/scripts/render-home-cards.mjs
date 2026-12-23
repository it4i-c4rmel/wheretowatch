/**
 * Draws the home page's preview cards (public/og/home-<locale>.jpg) by photographing the
 * running site without its controls. Re-run after changing the headline or the look:
 *   docker compose up -d ; pnpm og:home
 */
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const SITE = process.env.SITE_URL ?? "http://localhost:3000";
const LOCALES = ["en", "he"];

const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
for (const locale of LOCALES) {
  await page.goto(`${SITE}/${locale}`);
  await page.addStyleTag({
    content: `
      header nav, footer, main > :not(h1, h1 ~ p) { display: none !important; }
      header, main { max-width: none !important; padding-inline: 5rem !important; }
      header { padding-block-start: 3.5rem !important; }
      header a { font-size: 2.25rem !important; }
      main { padding-block: 0 3rem !important; }
      main h1 { font-size: 8rem !important; }
      main h1 ~ p { font-size: 1.75rem !important; max-width: 52rem !important; }
      html { scrollbar-width: none; }
    `,
  });
  await page.evaluate(() => document.fonts.ready);
  const path = fileURLToPath(new URL(`../public/og/home-${locale}.jpg`, import.meta.url));
  await page.screenshot({ path, type: "jpeg", quality: 86 });
  console.log(path);
}
await browser.close();
