// @vitest-environment jsdom
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { CountryPicker } from "@/components/CountryPicker";
import { OfferTabs } from "@/components/OfferTabs";
import { SearchCombobox } from "@/components/SearchCombobox";
import { TitleViewBeacon } from "@/components/TitleViewBeacon";
import { analyticsAllowed, countOffers, EVENTS_URL, track } from "@/lib/analytics";
import type { SearchItem } from "@/lib/api/client";
import { searchTitles } from "@/lib/api/search";

import en from "../messages/en.json";

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/",
}));
vi.mock("@/lib/api/search", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/search")>()),
  searchTitles: vi.fn(),
}));
const search = vi.mocked(searchTitles);

const beacon = vi.fn<(url: string, body: Blob) => boolean>(() => true);

/** The events sent so far, parsed from the beacons' JSON bodies. */
async function sent(): Promise<{ lang: string; country: string; events: unknown[] }[]> {
  return Promise.all(beacon.mock.calls.map(async ([, blob]) => JSON.parse(await blob.text())));
}

function setSignals(signals: { globalPrivacyControl?: boolean; doNotTrack?: string | null }) {
  Object.defineProperty(navigator, "globalPrivacyControl", {
    value: signals.globalPrivacyControl,
    configurable: true,
  });
  Object.defineProperty(navigator, "doNotTrack", {
    value: signals.doNotTrack ?? null,
    configurable: true,
  });
}

function wrap(ui: ReactNode) {
  return render(
    <NextIntlClientProvider locale="en" messages={en}>
      {ui}
    </NextIntlClientProvider>,
  );
}

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
    this.open = false;
  };
  Element.prototype.scrollIntoView ??= () => {};
  window.matchMedia ??= (() => ({ matches: false })) as unknown as typeof window.matchMedia;
});

beforeEach(() => {
  beacon.mockClear();
  search.mockReset();
  Object.defineProperty(navigator, "sendBeacon", { value: beacon, configurable: true });
  setSignals({});
  vi.spyOn(document, "hasFocus").mockReturnValue(true);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("track", () => {
  it("respects Global Privacy Control and Do Not Track", () => {
    expect(analyticsAllowed({})).toBe(true);
    expect(analyticsAllowed({ globalPrivacyControl: true })).toBe(false);
    expect(analyticsAllowed({ doNotTrack: "1" })).toBe(false);
    expect(analyticsAllowed({ doNotTrack: "0" })).toBe(true);
    expect(analyticsAllowed(undefined)).toBe(false);
  });

  it("sends one event as JSON with sendBeacon", async () => {
    track("he", "IL", { type: "country_change", from_country: "US", auto_detected: true });
    expect(beacon).toHaveBeenCalledTimes(1);
    expect(beacon.mock.calls[0]?.[0]).toBe(EVENTS_URL);
    expect(beacon.mock.calls[0]?.[1].type).toBe("application/json");
    expect(await sent()).toEqual([
      {
        lang: "he",
        country: "IL",
        events: [{ type: "country_change", from_country: "US", auto_detected: true }],
      },
    ]);
  });

  it("sends nothing when the browser opts out", () => {
    setSignals({ globalPrivacyControl: true });
    track("en", "US", { type: "country_change", from_country: null, auto_detected: false });
    setSignals({ doNotTrack: "1" });
    track("en", "US", { type: "country_change", from_country: null, auto_detected: false });
    expect(beacon).not.toHaveBeenCalled();
  });

  it("falls back to fetch with keepalive when the beacon is refused", () => {
    beacon.mockReturnValueOnce(false);
    const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));
    vi.stubGlobal("fetch", fetchMock);
    track("en", "US", { type: "country_change", from_country: null, auto_detected: false });
    expect(fetchMock).toHaveBeenCalledWith(
      EVENTS_URL,
      expect.objectContaining({ keepalive: true }),
    );
    vi.unstubAllGlobals();
  });

  it("counts offers across groups", () => {
    expect(countOffers({ stream: [1, 2], rent: [3], buy: undefined, free: [] })).toBe(3);
  });
});

const GODFATHER: SearchItem = {
  id: 238,
  media_type: "movie",
  title: "The Godfather",
  original_title: "The Godfather",
  year: 1972,
  poster_url: null,
};

describe("search events", () => {
  it("records the query and the chosen title once", async () => {
    search.mockResolvedValue([GODFATHER]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="IL" />);
    await user.type(screen.getByRole("combobox"), "godfather");
    await user.click(await screen.findByRole("option"));

    expect(await sent()).toEqual([
      {
        lang: "en",
        country: "IL",
        events: [
          {
            type: "search",
            query: "godfather",
            result_count: 1,
            chosen: { media_type: "movie", id: 238 },
          },
        ],
      },
    ]);
  });

  it("records a search left without a choice, once, and not while the window is away", async () => {
    search.mockResolvedValue([]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="US" />);
    const input = screen.getByRole("combobox");
    await user.type(input, "zzzz");
    await screen.findByText("No movies or shows match “zzzz”.", { selector: "li" });

    vi.mocked(document.hasFocus).mockReturnValue(false); // switched to another app
    act(() => input.blur());
    expect(beacon).not.toHaveBeenCalled();

    vi.mocked(document.hasFocus).mockReturnValue(true);
    act(() => input.focus());
    act(() => input.blur());
    act(() => input.focus());
    act(() => input.blur());
    const events = (await sent()).flatMap((b) => b.events);
    expect(events).toEqual([{ type: "search", query: "zzzz", result_count: 0, chosen: null }]);
  });

  it("records nothing for a query too short to search", async () => {
    const user = userEvent.setup();
    wrap(<SearchCombobox country="US" />);
    const input = screen.getByRole("combobox");
    await user.type(input, "g");
    act(() => input.blur());
    expect(beacon).not.toHaveBeenCalled();
  });
});

const COUNTRIES = [
  { code: "IL", name: "Israel", english_name: "Israel", flag: <span>il</span> },
  { code: "US", name: "United States", english_name: "United States", flag: <span>us</span> },
];

describe("country change events", () => {
  it("says whether the previous country was detected, then chosen", async () => {
    const user = userEvent.setup();
    const { rerender } = wrap(
      <CountryPicker options={COUNTRIES} value="IL" detected="IL" onChange={vi.fn()} />,
    );
    await user.click(screen.getByRole("button", { name: /Israel/ }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /States/ }));
    rerender(
      <NextIntlClientProvider locale="en" messages={en}>
        <CountryPicker options={COUNTRIES} value="US" detected="IL" onChange={vi.fn()} />
      </NextIntlClientProvider>,
    );
    await user.click(screen.getByRole("button", { name: /United States/ }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /Israel/ }));

    expect((await sent()).map((b) => [b.country, b.events[0]])).toEqual([
      ["US", { type: "country_change", from_country: "IL", auto_detected: true }],
      ["IL", { type: "country_change", from_country: "US", auto_detected: false }],
    ]);
  });
});

describe("title views and service clicks", () => {
  it("records one view per title and country", async () => {
    const title = { media_type: "movie" as const, id: 45269 };
    const { rerender } = wrap(
      <TitleViewBeacon title={title} country="IL" available offersCount={2} />,
    );
    rerender(
      <NextIntlClientProvider locale="en" messages={en}>
        <TitleViewBeacon title={{ ...title }} country="IL" available offersCount={2} />
      </NextIntlClientProvider>,
    );
    rerender(
      <NextIntlClientProvider locale="en" messages={en}>
        <TitleViewBeacon title={title} country="GB" available={false} offersCount={0} />
      </NextIntlClientProvider>,
    );
    expect((await sent()).map((b) => [b.country, b.events[0]])).toEqual([
      ["IL", { type: "title_view", title, available: true, offers_count: 2 }],
      ["GB", { type: "title_view", title, available: false, offers_count: 0 }],
    ]);
  });

  it("records a click on a service's own link, with its tab", async () => {
    const lev = {
      key: "catalog:lev_vod",
      source: "catalog" as const,
      provider_id: null,
      name: "Lev VOD",
      display_priority: 500,
      logo_url: null,
      url: "https://ticket.lev.co.il/feature/10",
      price: null,
      partial: false,
      estimated: false,
    };
    const user = userEvent.setup();
    wrap(
      <OfferTabs
        offers={{ rent: [lev] }}
        kinds={["rent"]}
        context={{ title: { media_type: "movie", id: 45269 }, country: "IL" }}
      />,
    );
    const link = screen.getByRole("link");
    link.addEventListener("click", (e) => e.preventDefault()); // jsdom can't open tabs
    await user.click(link);

    expect(await sent()).toEqual([
      {
        lang: "en",
        country: "IL",
        events: [
          {
            type: "service_click",
            title: { media_type: "movie", id: 45269 },
            offer_key: "catalog:lev_vod",
            offer_type: "rent",
          },
        ],
      },
    ]);
  });
});
