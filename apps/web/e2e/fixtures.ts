import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Locator, type Page } from "@playwright/test";
import { createTranslator } from "next-intl";

import en from "../messages/en.json" with { type: "json" };
import he from "../messages/he.json" with { type: "json" };

export type AppLocale = "en" | "he";
export type AppOptions = { appLocale: AppLocale };

const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
  "base64",
);

/** Titles in apps/api/tests/e2e_server.py. */
export const TITLES = {
  inception: { path: "/title/movie/101", en: "Inception", he: "התחלה" },
  godfather: { path: "/title/movie/102", en: "The Godfather", he: "הסנדק" },
  shtisel: { path: "/title/tv/103", en: "Shtisel", he: "שטיסל" },
  skyHigh: { path: "/title/movie/104", en: "Sky High", he: "בית ספר לגיבורים" },
  broken: { path: "/title/movie/105", en: "Broken Reel", he: "סליל שבור" },
} as const;
export const COUNTRIES = {
  IL: { en: "Israel", he: "ישראל" },
  US: { en: "United States", he: "ארצות הברית" },
  GB: { en: "United Kingdom", he: "בריטניה" },
} as const;

function translator(locale: AppLocale) {
  return createTranslator({ locale, messages: locale === "he" ? (he as typeof en) : en });
}

/** What a visitor does, in words. Text comes from the app's own messages files. */
export class App {
  readonly t: ReturnType<typeof translator>;
  /** Errors a test expects (e.g. the 404 page logs its own 404). */
  readonly allowedErrors: RegExp[] = [];

  constructor(
    readonly page: Page,
    readonly locale: AppLocale,
  ) {
    this.t = translator(locale);
  }

  async open(path = "", country?: keyof typeof COUNTRIES) {
    return this.page.goto(`/${this.locale}${path}${country ? `?country=${country}` : ""}`);
  }

  get searchBox(): Locator {
    return this.page.getByRole("combobox");
  }

  async search(query: string): Promise<Locator> {
    await this.searchBox.fill(query);
    const options = this.page.getByRole("option");
    await expect(options.first()).toBeVisible();
    return options;
  }

  countryPill(code: keyof typeof COUNTRIES): Locator {
    const country = COUNTRIES[code][this.locale];
    return this.page.getByRole("button", { name: this.t("Country.change", { country }) });
  }

  async pickCountry(from: keyof typeof COUNTRIES, to: keyof typeof COUNTRIES) {
    await this.countryPill(from).click();
    const dialog = this.page.getByRole("dialog", { name: this.t("Country.dialogTitle") });
    await dialog.getByRole("button", { name: COUNTRIES[to][this.locale] }).click();
    await expect(dialog).toBeHidden();
  }

  async tickServices(...names: string[]) {
    await this.page.getByRole("button", { name: this.t("MyServices.button") }).click();
    const dialog = this.page.getByRole("dialog", { name: this.t("MyServices.dialogTitle") });
    for (const name of names) await dialog.getByRole("checkbox", { name }).check();
    await dialog.getByRole("button", { name: this.t("MyServices.done") }).click();
    await expect(dialog).toBeHidden();
  }

  tab(kind: "stream" | "rent" | "buy" | "free"): Locator {
    return this.page.getByRole("tab", { name: this.t(`Offers.${kind}`) });
  }

  async expectNoSidewaysScroll() {
    const extra = await this.page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(extra, "the page is wider than the screen").toBeLessThanOrEqual(0);
  }

  async expectAccessible() {
    // Colors are only final once things have arrived (loading spinners never finish).
    await this.page.waitForFunction(() =>
      document
        .getAnimations()
        .every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity),
    );
    const { violations } = await new AxeBuilder({ page: this.page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(
      violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`),
    ).toEqual([]);
  }
}

/**
 * `app` drives the site in the project's language. Every test also fails on a console
 * error, an uncaught exception or a request to any outside site (posters are faked).
 */
export const test = base.extend<AppOptions & { app: App }>({
  appLocale: ["en", { option: true }],
  app: async ({ page, appLocale }, provide) => {
    const app = new App(page, appLocale);
    const problems: string[] = [];
    page.on(
      "console",
      (m) => m.type() === "error" && problems.push(`${m.text()} ${m.location().url}`),
    );
    page.on("pageerror", (e) => problems.push(`uncaught: ${e.message}`));
    await page.route(/^https?:\/\/(?!localhost)/, async (route) => {
      const url = route.request().url();
      if (url.startsWith("https://image.tmdb.org/")) {
        return route.fulfill({ contentType: "image/png", body: PIXEL });
      }
      problems.push(`outside request: ${url}`);
      return route.abort();
    });

    await provide(app);

    expect(problems.filter((p) => !app.allowedErrors.some((ok) => ok.test(p)))).toEqual([]);
  },
});

export { expect };
