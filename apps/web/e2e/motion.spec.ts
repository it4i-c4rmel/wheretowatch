import type { Page } from "@playwright/test";

import { COUNTRIES, expect, test, TITLES } from "./fixtures";

type Move = { name: string; ms: number };
type Recorder = { moves: Move[]; transitions: Move[][]; pending: number };
declare global {
  interface Window {
    motion: Recorder;
  }
}

/** Notes every animation the page plays, and what each page-to-page transition moves. */
async function record(page: Page) {
  await page.addInitScript(() => {
    const motion: Recorder = { moves: [], transitions: [], pending: 0 };
    window.motion = motion;
    const total = (a: Animation) => Number(a.effect?.getComputedTiming().endTime);
    const longest = (times: string) =>
      Math.max(
        ...times.split(",").map((t) => parseFloat(t) * (t.trim().endsWith("ms") ? 1 : 1000)),
      );
    // Reads the style, not the animation: a quick one is over before its event arrives.
    const note = (e: AnimationEvent | TransitionEvent) => {
      const css = getComputedStyle(e.target as Element, e.pseudoElement || null);
      motion.moves.push(
        "propertyName" in e
          ? { name: e.propertyName, ms: longest(css.transitionDuration) }
          : {
              name: e.animationName,
              ms: longest(css.animationDuration) + longest(css.animationDelay),
            },
      );
    };
    document.addEventListener("animationstart", note);
    document.addEventListener("transitionrun", note);

    const start = document.startViewTransition;
    document.startViewTransition = function (this: Document, ...args) {
      const transition = start.apply(this, args);
      motion.pending++;
      void transition.ready
        .then(() => {
          const parts = document.getAnimations().flatMap((a) => {
            const pseudo = (a.effect as KeyframeEffect).pseudoElement;
            return pseudo?.startsWith("::view-transition") ? [{ name: pseudo, ms: total(a) }] : [];
          });
          motion.transitions.push(parts);
        })
        .catch(() => {})
        .finally(() => motion.pending--);
      return transition;
    };
  });
}

const moves = (page: Page, name: string) =>
  page.evaluate((n) => window.motion.moves.filter((m) => m.name === n), name);

/** Opens Inception from the trending row and returns what moved between the pages. */
async function openFromTrending(page: Page, title: string) {
  await page.getByRole("region").getByRole("link", { name: title }).click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await page.waitForFunction(() => window.motion.transitions.length > 0);
  return page.evaluate(() => window.motion.transitions.flat());
}

test.beforeEach(async ({ context, baseURL, page }) => {
  await context.addCookies([{ name: "WTW_COUNTRY", value: "IL", url: baseURL! }]);
  await record(page);
});

test("offers arrive when switching tabs, not when picking services", async ({ app, page }) => {
  await app.open(TITLES.inception.path, "IL");
  await expect.poll(() => moves(page, "rise")).not.toHaveLength(0);

  // The same service rents and sells it: its card still arrives again.
  await app.tab("rent").click();
  await page.waitForTimeout(400);
  await page.evaluate(() => void (window.motion.moves = []));
  await app.tab("buy").click();
  await expect.poll(() => moves(page, "rise")).not.toHaveLength(0);
  for (const { ms } of await moves(page, "rise")) expect(ms).toBeLessThan(500);

  await page.evaluate(() => void (window.motion.moves = []));
  const card = page.getByRole("tabpanel").getByRole("button").first();
  await card.click();
  await expect(card).toHaveAttribute("aria-pressed", "true");
  expect(await moves(page, "rise")).toEqual([]);
});

test("the country sheet slides in and out", async ({ app, page }) => {
  await app.open();
  await app.countryPill("IL").click();
  await expect.poll(() => moves(page, "translate")).toHaveLength(1);
  const dialog = page.getByRole("dialog", { name: app.t("Country.dialogTitle") });
  await expect(dialog.getByRole("button", { name: COUNTRIES.GB[app.locale] })).toBeInViewport({
    ratio: 1,
  });
  await page.keyboard.press("Escape");
  // Safari can't keep a closing dialog on screen yet, so there it closes at once.
  if (await page.evaluate(() => CSS.supports("overlay: auto"))) {
    await expect.poll(() => moves(page, "translate")).toHaveLength(2);
  }
  await expect(dialog).toBeHidden();
});

test("a trending poster travels to its title page", async ({ app, page }) => {
  await app.open();
  const parts = await openFromTrending(page, TITLES.inception[app.locale]);
  const poster = parts.filter((p) => p.name === "::view-transition-group(poster-movie-101)");
  expect(poster).not.toHaveLength(0);
  for (const { ms } of parts) expect(ms).toBeLessThan(500);
});

test("nothing moves for visitors who asked for less motion", async ({ app, page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await app.open();
  await app.pickCountry("IL", "US");
  await app.pickCountry("US", "IL");
  await expect(page.getByRole("region").getByRole("link")).toHaveCount(3);
  const parts = await openFromTrending(page, TITLES.inception[app.locale]);
  await app.tab("rent").click();
  await expect.poll(() => moves(page, "rise")).not.toHaveLength(0);

  const all = [...parts, ...(await page.evaluate(() => window.motion.moves))];
  expect(all.filter((m) => m.ms > 1)).toEqual([]);
});
