// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { MyServicesProvider } from "@/components/MyServicesProvider";
import { SearchCombobox } from "@/components/SearchCombobox";
import { api, type TitleService } from "@/lib/api/client";
import { watchOnMine } from "@/lib/my-services";

import en from "../messages/en.json";
import he from "../messages/he.json";

vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, api: { GET: vi.fn() } };
});
const get = vi.mocked(api.GET);

const service = (
  key: string,
  name: string,
  offer_type: TitleService["offer_type"] = "stream",
  estimated = false,
): TitleService => ({ key, name, offer_type, estimated });

const NETFLIX = service("tmdb:8", "Netflix");
const FREETV = service("catalog:freetv", "FreeTV", "free");
const LEV = service("catalog:lev_vod", "Lev VOD", "rent");
const DISNEY = service("catalog:disney_plus", "Disney+", "stream", true);

describe("watchOnMine", () => {
  const all = [NETFLIX, FREETV, LEV, DISNEY, service("tmdb:2", "Apple TV", "buy")];
  it.each([
    [["tmdb:8", "catalog:freetv", "catalog:lev_vod"], { how: "on", names: ["Netflix", "FreeTV"] }],
    [["catalog:lev_vod", "catalog:disney_plus"], { how: "likely", names: ["Disney+"] }],
    [["catalog:lev_vod", "tmdb:2"], { how: "rent", names: ["Lev VOD"] }],
    [["tmdb:2"], { how: "buy", names: ["Apple TV"] }],
    [["tmdb:999"], null],
    [[], null],
  ])("%j", (mine, expected) => {
    expect(watchOnMine(all, mine)).toEqual(expected);
  });

  it("knows nothing before the answer arrives", () => {
    expect(watchOnMine(undefined, ["tmdb:8"])).toBeNull();
  });
});

/** Fake API: every search finds two films; `availability` answers the lookup. */
let nextId = 1000;
function fakeApi(availability: (ids: number[]) => Promise<unknown>) {
  const ids = [nextId++, nextId++]; // fresh ids: answers are kept for the session
  get.mockImplementation(((path: string) => {
    if (path === "/v1/availability") return availability(ids);
    const results = ids.map((id) => ({
      id,
      media_type: "movie",
      title: `Film ${id}`,
      original_title: `Film ${id}`,
      year: 2000,
      poster_url: null,
    }));
    return Promise.resolve({ data: { results }, response: { status: 200 } });
  }) as unknown as typeof api.GET);
  return ids;
}
const answer = (titles: unknown) =>
  Promise.resolve({ data: { titles }, response: { status: 200 } });
const lookups = () =>
  (get.mock.calls as unknown[][]).filter(([path]) => String(path) === "/v1/availability");

function ui(mine: string[], country = "IL", locale: "en" | "he" = "en") {
  return (
    <NextIntlClientProvider locale={locale} messages={locale === "he" ? he : en}>
      <MyServicesProvider initial={mine}>
        <SearchCombobox country={country} />
      </MyServicesProvider>
    </NextIntlClientProvider>
  );
}

let run = 0;
async function searchFor() {
  await userEvent.setup().type(screen.getByRole("combobox"), `film ${run++}`);
  return screen.findAllByRole("option");
}

beforeAll(() => {
  Element.prototype.scrollIntoView ??= () => {};
  window.matchMedia ??= (() => ({ matches: false })) as unknown as typeof window.matchMedia;
});
beforeEach(() => void get.mockReset());
afterEach(cleanup);

describe("search results on the visitor's services", () => {
  it("marks only the titles found there, without telling the API what they have", async () => {
    const ids = fakeApi(([a, b]) =>
      answer([
        { media_type: "movie", id: a, services: [NETFLIX, LEV] },
        { media_type: "movie", id: b, services: [LEV] },
      ]),
    );
    render(ui(["tmdb:8"]));
    const [first, second] = await searchFor();

    await waitFor(() => expect(first!.textContent).toContain("On Netflix"));
    expect(second!.textContent).not.toMatch(/Lev|Netflix/);
    expect(lookups()).toHaveLength(1);
    expect(lookups()[0]![1]).toMatchObject({
      params: { query: { titles: `movie:${ids[0]},movie:${ids[1]}`, country: "IL", lang: "en" } },
    });
    expect(JSON.stringify(lookups()[0])).not.toContain("tmdb:8");
  });

  it("asks nothing for visitors who saved no services", async () => {
    fakeApi(() => answer([]));
    render(ui([]));
    await searchFor();
    expect(lookups()).toHaveLength(0);
  });

  it("follows the country without showing the previous one's answer", async () => {
    fakeApi(([a]) => answer([{ media_type: "movie", id: a, services: [NETFLIX] }]));
    const view = render(ui(["tmdb:8"]));
    const [first] = await searchFor();
    await waitFor(() => expect(first!.textContent).toContain("On Netflix"));

    fakeApi(() => answer([]));
    view.rerender(ui(["tmdb:8"], "GB"));
    expect(screen.getAllByRole("option")[0]!.textContent).not.toContain("Netflix");
    await waitFor(() =>
      expect(lookups().at(-1)![1]).toMatchObject({
        params: { query: { country: "GB" } },
      }),
    );
  });

  it("keeps the results usable when the lookup fails", async () => {
    fakeApi(() => Promise.reject(new TypeError("offline")));
    render(ui(["tmdb:8"]));
    const options = await searchFor();
    await waitFor(() => expect(lookups()).toHaveLength(1));
    expect(options).toHaveLength(2);
    expect(screen.queryByText(en.Search.error)).toBeNull();
  });

  it("speaks Hebrew", async () => {
    fakeApi(([a]) => answer([{ media_type: "movie", id: a, services: [NETFLIX, FREETV] }]));
    render(ui(["tmdb:8", "catalog:freetv"], "IL", "he"));
    const [first] = await searchFor();
    await waitFor(() => expect(first!.textContent).toMatch(/אצלך: Netflix.*FreeTV/));
  });
});
