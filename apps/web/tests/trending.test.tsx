// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TrendingRow } from "@/components/TrendingRow";
import type { Trending, TrendingTitle } from "@/lib/api/client";
import { fetchTrending } from "@/lib/api/trending";

import en from "../messages/en.json";

vi.mock("@/i18n/navigation", () => ({
  Link: ({
    href,
    children,
    ...rest
  }: AnchorHTMLAttributes<HTMLAnchorElement> & {
    href: { pathname: string; query: Record<string, string> };
  }) => (
    <a href={`${href.pathname}?${new URLSearchParams(href.query)}`} {...rest}>
      {children}
    </a>
  ),
}));
vi.mock("@/lib/api/trending", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/trending")>()),
  fetchTrending: vi.fn(),
}));
const fetchMock = vi.mocked(fetchTrending);

const item = (id: number, title: string, poster = true): TrendingTitle => ({
  media_type: "movie",
  id,
  title,
  year: 2010,
  poster_url: poster ? `https://image.tmdb.org/t/p/w342/${id}.jpg` : null,
});
const IL: Trending = {
  country: "IL",
  items: [item(27205, "Inception"), item(238, "The Godfather"), item(45269, "Tatami", false)],
};

function wrap(ui: ReactNode) {
  return render(
    <NextIntlClientProvider locale="en" messages={en}>
      {ui}
    </NextIntlClientProvider>,
  );
}

beforeEach(() => fetchMock.mockReset());
afterEach(cleanup);

describe("TrendingRow", () => {
  it("shows the server's titles linking to their pages in the country", () => {
    wrap(<TrendingRow initial={IL} country="IL" countryName="Israel" />);
    expect(screen.getByRole("heading", { name: "Trending now: Israel" })).toBeTruthy();
    const links = screen.getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([
      "/title/movie/27205?country=IL",
      "/title/movie/238?country=IL",
      "/title/movie/45269?country=IL",
    ]);
    expect(screen.getByRole("img", { name: "Poster for Inception" })).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled(); // no refetch for the server's country
  });

  it("stays hidden with too few titles or no data", () => {
    const { container, rerender } = wrap(
      <TrendingRow
        initial={{ country: "IL", items: IL.items.slice(0, 2) }}
        country="IL"
        countryName="Israel"
      />,
    );
    expect(container.querySelector("section")).toBeNull();
    fetchMock.mockResolvedValue(null);
    rerender(
      <NextIntlClientProvider locale="en" messages={en}>
        <TrendingRow initial={null} country="IL" countryName="Israel" />
      </NextIntlClientProvider>,
    );
    expect(container.querySelector("section")).toBeNull();
  });

  it("follows the country pill", async () => {
    fetchMock.mockResolvedValue({
      country: "US",
      items: [item(1, "One"), item(2, "Two"), item(3, "Three")],
    });
    const { rerender } = wrap(<TrendingRow initial={IL} country="IL" countryName="Israel" />);
    rerender(
      <NextIntlClientProvider locale="en" messages={en}>
        <TrendingRow initial={IL} country="US" countryName="United States" />
      </NextIntlClientProvider>,
    );
    // Israel's titles never show under the US heading while the US loads.
    expect(screen.queryByText("Inception")).toBeNull();
    await screen.findByRole("heading", { name: "Trending now: United States" });
    expect(fetchMock.mock.calls[0]?.slice(0, 2)).toEqual(["US", "en"]);
    await waitFor(() =>
      expect(screen.getAllByRole("link")[0]?.getAttribute("href")).toBe(
        "/title/movie/1?country=US",
      ),
    );
  });
});
