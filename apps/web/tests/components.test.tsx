// @vitest-environment jsdom
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { CountryPicker } from "@/components/CountryPicker";
import { OfferTabs } from "@/components/OfferTabs";
import { SearchCombobox } from "@/components/SearchCombobox";
import { ApiRequestError, type SearchItem } from "@/lib/api/client";
import { searchTitles } from "@/lib/api/search";

import en from "../messages/en.json";

const push = vi.fn();
vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
  usePathname: () => "/",
}));
vi.mock("@/lib/api/search", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/search")>()),
  searchTitles: vi.fn(),
}));
const search = vi.mocked(searchTitles);

function wrap(ui: ReactNode) {
  return render(
    <NextIntlClientProvider locale="en" messages={en}>
      {ui}
    </NextIntlClientProvider>,
  );
}

beforeAll(() => {
  // jsdom has no modal dialogs or layout.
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
  push.mockReset();
  search.mockReset();
});
afterEach(cleanup);

const GODFATHER: SearchItem = {
  id: 238,
  media_type: "movie",
  title: "The Godfather",
  original_title: "The Godfather",
  year: 1972,
  poster_url: null,
};
const GOT: SearchItem = {
  id: 1399,
  media_type: "tv",
  title: "Game of Thrones",
  original_title: "Game of Thrones",
  year: 2011,
  poster_url: null,
};

describe("SearchCombobox", () => {
  it("waits for 2+ characters, then shows suggestions", async () => {
    search.mockResolvedValue([GODFATHER, GOT]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="IL" />);
    const input = screen.getByRole("combobox");

    await user.type(input, "g");
    await new Promise((r) => setTimeout(r, 350));
    expect(search).not.toHaveBeenCalled();

    await user.type(input, "o");
    const options = await screen.findAllByRole("option");
    expect(options).toHaveLength(2);
    expect(search).toHaveBeenCalledTimes(1);
    expect(search.mock.calls[0]?.slice(0, 2)).toEqual(["go", "en"]);
    expect(input).toHaveProperty("ariaExpanded", "true");
    expect(screen.getByRole("status").textContent).toMatch(/2 results/);
    expect(within(options[0]!).getByText("Movie")).toBeTruthy();
  });

  it("debounces fast typing into one request", async () => {
    search.mockResolvedValue([GODFATHER]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="US" />);
    await user.type(screen.getByRole("combobox"), "godfa");
    await screen.findAllByRole("option");
    expect(search).toHaveBeenCalledTimes(1);
    expect(search.mock.calls[0]?.[0]).toBe("godfa");
  });

  it("selects with the keyboard and opens the title in the chosen country", async () => {
    search.mockResolvedValue([GODFATHER, GOT]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="GB" />);
    const input = screen.getByRole("combobox");
    await user.type(input, "game");
    await screen.findAllByRole("option");

    await user.keyboard("{ArrowDown}{ArrowDown}");
    const second = screen.getAllByRole("option")[1]!;
    expect(second.getAttribute("aria-selected")).toBe("true");
    expect(input.getAttribute("aria-activedescendant")).toBe(second.id);

    await user.keyboard("{Enter}");
    expect(push).toHaveBeenCalledWith({ pathname: "/title/tv/1399", query: { country: "GB" } });
  });

  it("Enter without a highlighted row opens the first result", async () => {
    search.mockResolvedValue([GODFATHER, GOT]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="IL" />);
    await user.type(screen.getByRole("combobox"), "god");
    await screen.findAllByRole("option");
    await user.keyboard("{Enter}");
    expect(push).toHaveBeenCalledWith({ pathname: "/title/movie/238", query: { country: "IL" } });
  });

  it("shows a no-results message", async () => {
    search.mockResolvedValue([]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="IL" />);
    await user.type(screen.getByRole("combobox"), "zzzz");
    expect(
      await screen.findByText("No movies or shows match “zzzz”.", { selector: "li" }),
    ).toBeTruthy();
  });

  it("shows a friendly error when the API fails", async () => {
    search.mockRejectedValue(new ApiRequestError(503, "provider_unavailable"));
    const user = userEvent.setup();
    wrap(<SearchCombobox country="IL" />);
    await user.type(screen.getByRole("combobox"), "inception");
    expect(await screen.findByText(en.Search.error, { selector: "li" })).toBeTruthy();
  });

  it("Escape closes the list, a second Escape clears the query", async () => {
    search.mockResolvedValue([GODFATHER]);
    const user = userEvent.setup();
    wrap(<SearchCombobox country="IL" />);
    const input = screen.getByRole<HTMLInputElement>("combobox");
    await user.type(input, "godfather");
    await screen.findAllByRole("option");
    await user.keyboard("{Escape}");
    expect(input.getAttribute("aria-expanded")).toBe("false");
    await user.keyboard("{Escape}");
    expect(input.value).toBe("");
  });
});

const COUNTRIES = [
  { code: "IL", name: "Israel", english_name: "Israel", flag: <span>il</span> },
  { code: "US", name: "United States", english_name: "United States", flag: <span>us</span> },
  { code: "GB", name: "United Kingdom", english_name: "United Kingdom", flag: <span>gb</span> },
];

describe("CountryPicker", () => {
  beforeEach(() => {
    document.cookie = "WTW_COUNTRY=; Max-Age=0; Path=/";
  });

  it("shows the current country and lets the user pick another", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    wrap(<CountryPicker options={COUNTRIES} value="IL" detected="IL" onChange={onChange} />);

    await user.click(screen.getByRole("button", { name: "Change country. Current: Israel" }));
    const dialog = screen.getByRole("dialog", { name: "Choose your country" });
    expect(within(dialog).getByText("Detected")).toBeTruthy();
    expect(
      within(dialog)
        .getByRole("button", { name: /Israel/ })
        .getAttribute("aria-current"),
    ).toBe("true");
    // Three countries: no filter box yet.
    expect(within(dialog).queryByRole("searchbox")).toBeNull();

    await user.click(within(dialog).getByRole("button", { name: /United Kingdom/ }));
    expect(onChange).toHaveBeenCalledWith("GB");
    expect(document.cookie).toContain("WTW_COUNTRY=GB");
    expect((dialog as HTMLDialogElement).open).toBe(false);
  });

  it("choosing the current country changes nothing", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    wrap(<CountryPicker options={COUNTRIES} value="US" detected={null} onChange={onChange} />);
    await user.click(screen.getByRole("button", { name: /Change country/ }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: /United States/ }),
    );
    expect(onChange).not.toHaveBeenCalled();
  });

  it("adds a filter box once there are many countries (config-driven)", async () => {
    const many = ["IL", "US", "GB", "DE", "FR", "ES", "IT"].map((code) => ({
      code,
      name: `Country ${code}`,
      english_name: `Country ${code}`,
      flag: null,
    }));
    const user = userEvent.setup();
    wrap(<CountryPicker options={many} value="IL" detected={null} onChange={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: /Change country/ }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByRole("searchbox"), "fr");
    await waitFor(() =>
      expect(
        within(dialog)
          .getAllByRole("listitem")
          .map((li) => li.textContent),
      ).toEqual(["Country FR"]),
    );
  });
});

describe("OfferTabs", () => {
  const tmdb = (id: number, name: string) => ({
    key: `tmdb:${id}`,
    source: "tmdb" as const,
    provider_id: id,
    name,
    display_priority: id,
    logo_url: null,
    url: null,
    price: null,
    partial: false,
    estimated: false,
  });
  const lev = {
    key: "catalog:lev_vod",
    source: "catalog" as const,
    provider_id: null,
    name: "Lev VOD",
    display_priority: 500,
    logo_url: null,
    url: "https://ticket.lev.co.il/feature/10",
    price: { amount_minor: 1990, currency: "ILS" },
    partial: false,
    estimated: false,
  };
  const offers = {
    stream: [tmdb(8, "Netflix")],
    rent: [tmdb(2, "Apple TV"), lev],
  };

  it("shows only non-empty groups and switches with arrow keys", async () => {
    const user = userEvent.setup();
    wrap(<OfferTabs offers={offers} kinds={["stream", "rent"]} />);

    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Stream1", "Rent2"]);
    expect(screen.getByRole("tabpanel").textContent).toContain("Netflix");

    await act(async () => tabs[0]!.focus());
    await user.keyboard("{ArrowRight}");
    expect(screen.getAllByRole("tab")[1]!.getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(screen.getAllByRole("tab")[1]);
  });

  it("links only to the service's own page, never to TMDB", async () => {
    const user = userEvent.setup();
    wrap(<OfferTabs offers={offers} kinds={["stream", "rent"]} />);
    expect(within(screen.getByRole("tabpanel")).queryByRole("link")).toBeNull();

    await user.click(screen.getAllByRole("tab")[1]!);
    const panel = screen.getByRole("tabpanel");
    const links = within(panel).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([
      "https://ticket.lev.co.il/feature/10",
    ]);
    expect(links[0]!.getAttribute("rel")).toBe("noopener noreferrer");
    expect(links[0]!.textContent).toContain("Lev VOD");
    expect(links[0]!.textContent).toMatch(/19\.90/);
    expect(panel.textContent).toContain("Ap"); // monogram stands in for a missing logo
  });

  it("labels estimated offers and explains them, without a link", () => {
    const disney = {
      ...tmdb(337, "Disney+"),
      key: "catalog:disney_plus",
      source: "catalog" as const,
      estimated: true,
    };
    wrap(<OfferTabs offers={{ stream: [tmdb(8, "Netflix"), disney] }} kinds={["stream"]} />);
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).queryByRole("link")).toBeNull();
    expect(panel.textContent).toContain("Likely available");
    expect(screen.getByText(/we estimate it/)).toBeTruthy();
  });

  it("shows no estimate note when nothing is estimated", () => {
    wrap(<OfferTabs offers={offers} kinds={["stream", "rent"]} />);
    expect(screen.queryByText(/we estimate it/)).toBeNull();
  });
});
