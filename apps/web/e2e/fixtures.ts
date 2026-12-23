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

  /** Colors are only final once things have arrived (loading spinners never finish). */
  async settled() {
    await this.page.waitForFunction(() =>
      document
        .getAnimations()
        .every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity),
    );
  }

  async expectAccessible() {
    await this.settled();
    const { violations } = await new AxeBuilder({ page: this.page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
      .analyze();
    expect(
      violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`),
    ).toEqual([]);
  }

  /** Tabs through the page: each stop needs a focus ring that isn't cut off by a scroll area. */
  async expectFocusVisible(stops: number) {
    const problems: string[] = [];
    for (let i = 0; i < stops; i++) {
      await this.page.keyboard.press("Tab");
      const problem = await this.page.evaluate(async () => {
        await new Promise((done) => setTimeout(done, 100)); // scrolling to the stop
        const el = document.activeElement;
        if (!el || el === document.body) return null;
        const label = el.getAttribute("aria-label") ?? el.textContent ?? "";
        const name = `${el.tagName.toLowerCase()} "${label.slice(0, 30)}"`;
        // The search field shows its ring on the box around it.
        const ringed = [el, el.parentElement, el.parentElement?.parentElement].find(
          (e) => e && getComputedStyle(e).outlineStyle !== "none",
        );
        if (!ringed) return `${name}: no focus ring`;
        const style = getComputedStyle(ringed);
        const reach = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
        const ring = ringed.getBoundingClientRect();
        for (let up = ringed.parentElement; up; up = up.parentElement) {
          if (getComputedStyle(up).overflowX === "visible" || up === document.documentElement)
            continue;
          const area = up.getBoundingClientRect();
          const cut = Math.max(
            area.left - (ring.left - reach),
            ring.right + reach - area.right,
            area.top - (ring.top - reach),
            ring.bottom + reach - area.bottom,
          );
          if (cut > 0.5) return `${name}: focus ring cut off by ${cut.toFixed(1)}px`;
        }
        return null;
      });
      if (problem) problems.push(problem);
    }
    expect(problems).toEqual([]);
  }

  /**
   * Text contrast against the pixels really behind it (pictures, colored light, glass),
   * which axe can't judge: WCAG AA, 4.5:1, or 3:1 for large text.
   */
  async expectReadable() {
    const texts = await this.page.evaluate(() => {
      const found: { text: string; color: string; large: boolean; box: number[] }[] = [];
      const add = (el: Element, style: CSSStyleDeclaration, text: string, r: DOMRect) => {
        if (r.width < 2 || r.height < 2 || !el.checkVisibility()) return;
        const size = parseFloat(style.fontSize);
        const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
        const box = [r.x + scrollX, r.y + scrollY, r.width, r.height];
        found.push({ text: text.trim().slice(0, 40), color: style.color, large, box });
      };
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const el = walker.currentNode.parentElement!;
        const text = walker.currentNode.textContent ?? "";
        if (!text.trim() || el.closest("script, style, .sr-only")) continue;
        const range = document.createRange();
        range.selectNodeContents(walker.currentNode);
        for (const r of range.getClientRects()) add(el, getComputedStyle(el), text, r);
      }
      for (const input of document.querySelectorAll("input[placeholder]")) {
        const style = getComputedStyle(input, "::placeholder");
        add(input, style, input.getAttribute("placeholder")!, input.getBoundingClientRect());
      }
      return found;
    });
    const hide = "*, ::placeholder { color: transparent !important; transition: none !important }";
    const style = await this.page.addStyleTag({ content: hide });
    const png = (await this.page.screenshot({ fullPage: true, scale: "css" })).toString("base64");
    await style.evaluate((el) => (el as Element).remove());

    const unreadable = await this.page.evaluate(
      async ({ texts, png }) => {
        const image = new Image();
        image.src = `data:image/png;base64,${png}`;
        await image.decode();
        const context = (width: number, height: number) => {
          const canvas = Object.assign(document.createElement("canvas"), { width, height });
          return canvas.getContext("2d", { willReadFrequently: true })!;
        };
        const ctx = context(image.width, image.height);
        ctx.drawImage(image, 0, 0);
        const luminance = (rgb: ArrayLike<number>) => {
          const [r, g, b] = [0, 1, 2].map((i) => {
            const c = rgb[i]! / 255;
            return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
          }) as [number, number, number];
          return 0.2126 * r + 0.7152 * g + 0.0722 * b;
        };
        const swatch = context(1, 1);
        const rgba = (color: string) => {
          swatch.clearRect(0, 0, 1, 1);
          swatch.fillStyle = color;
          swatch.fillRect(0, 0, 1, 1);
          return swatch.getImageData(0, 0, 1, 1).data;
        };
        const problems: string[] = [];
        for (const { text, color, large, box } of texts) {
          const [x, y, w, h] = box.map(Math.round) as [number, number, number, number];
          const { data } = ctx.getImageData(x, y, Math.max(w, 1), Math.max(h, 1));
          const ink = rgba(color);
          const a = ink[3]! / 255;
          const contrasts: number[] = [];
          for (let i = 0; i < data.length; i += 4) {
            const behind = data.subarray(i, i + 3);
            const back = luminance(behind);
            // Semi-transparent text mixes with what's behind it.
            const front = luminance([0, 1, 2].map((k) => ink[k]! * a + behind[k]! * (1 - a)));
            contrasts.push((Math.max(front, back) + 0.05) / (Math.min(front, back) + 0.05));
          }
          contrasts.sort((a, b) => a - b);
          // The film grain has stray bright dots: skip the worst 2% of pixels.
          const worst = contrasts[Math.floor(contrasts.length * 0.02)] ?? 21;
          if (worst < (large ? 3 : 4.5)) problems.push(`${worst.toFixed(2)} ${color} "${text}"`);
        }
        return problems;
      },
      { texts, png },
    );
    expect(unreadable).toEqual([]);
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
