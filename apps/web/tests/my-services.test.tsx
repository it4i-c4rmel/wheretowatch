// @vitest-environment jsdom
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { MyServicesPicker } from "@/components/MyServicesPicker";
import { MyServicesProvider } from "@/components/MyServicesProvider";
import { OfferTabs } from "@/components/OfferTabs";
import { api, type Offer, type Service } from "@/lib/api/client";
import {
  MAX_SERVICES,
  mineFirst,
  parseServices,
  preferredKind,
  SERVICES_COOKIE,
  serializeServices,
  toggleService,
} from "@/lib/my-services";

import en from "../messages/en.json";

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, api: { GET: vi.fn() } };
});
const get = vi.mocked(api.GET);

function wrap(ui: ReactNode, initial: string[] = []) {
  return render(
    <NextIntlClientProvider locale="en" messages={en}>
      <MyServicesProvider initial={initial}>{ui}</MyServicesProvider>
    </NextIntlClientProvider>,
  );
}

function cookieValue(): string | undefined {
  return document.cookie
    .split("; ")
    .find((c) => c.startsWith(`${SERVICES_COOKIE}=`))
    ?.slice(SERVICES_COOKIE.length + 1);
}

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
    this.open = false;
  };
});

beforeEach(() => {
  document.cookie = `${SERVICES_COOKIE}=; Path=/; Max-Age=0`;
  get.mockReset();
});

afterEach(cleanup);

describe("saved services", () => {
  it("parses only valid, unique keys", () => {
    const raw = serializeServices(["tmdb:8", "catalog:freetv", "tmdb:8", "evil<script>", "tmdb:x"]);
    expect(parseServices(raw)).toEqual(["tmdb:8", "catalog:freetv"]);
    expect(parseServices("%E0%A4%A")).toEqual([]); // malformed encoding
    expect(parseServices(undefined)).toEqual([]);
    const many = Array.from({ length: MAX_SERVICES + 5 }, (_, i) => `tmdb:${i}`);
    expect(parseServices(serializeServices(many))).toHaveLength(MAX_SERVICES);
  });

  it("carries over a Disney+ choice saved under the old id, once", () => {
    expect(parseServices("tmdb%3A8%2Ccatalog%3Adisney_plus")).toEqual(["tmdb:8", "tmdb:337"]);
    expect(parseServices("tmdb:337,catalog:disney_plus")).toEqual(["tmdb:337"]);
  });

  it("toggles keys and ignores invalid ones", () => {
    expect(toggleService(["tmdb:8"], "catalog:lev_vod")).toEqual(["tmdb:8", "catalog:lev_vod"]);
    expect(toggleService(["tmdb:8", "catalog:lev_vod"], "tmdb:8")).toEqual(["catalog:lev_vod"]);
    expect(toggleService(["tmdb:8"], "nonsense")).toEqual(["tmdb:8"]);
  });

  it("orders the visitor's services first and picks their tab", () => {
    const a = { key: "tmdb:1" };
    const b = { key: "tmdb:2" };
    const c = { key: "catalog:lev_vod" };
    expect(mineFirst([a, b, c], ["catalog:lev_vod", "tmdb:2"])).toEqual([b, c, a]);
    const offers = { stream: [a], rent: [b, c] };
    expect(preferredKind(["stream", "rent"], offers, ["catalog:lev_vod"])).toBe("rent");
    expect(preferredKind(["stream", "rent"], offers, [])).toBe("stream");
  });
});

const offer = (key: string, name: string, extra: Partial<Offer> = {}): Offer => ({
  key,
  source: key.startsWith("tmdb") ? "tmdb" : "catalog",
  name,
  display_priority: 1,
  partial: false,
  estimated: false,
  ...extra,
});

describe("OfferTabs with saved services", () => {
  const offers = {
    stream: [offer("tmdb:8", "Netflix")],
    rent: [
      offer("tmdb:2", "Apple TV"),
      offer("catalog:lev_vod", "Lev VOD", { url: "https://ticket.lev.co.il/feature/10" }),
    ],
  };

  it("opens on the visitor's tab, lists their service first and says so", () => {
    wrap(<OfferTabs offers={offers} kinds={["stream", "rent"]} />, ["catalog:lev_vod"]);

    expect(screen.getAllByRole("tab")[1]!.getAttribute("aria-selected")).toBe("true");
    const cards = [...screen.getByRole("tabpanel").children];
    expect(cards[0]!.textContent).toContain("Lev VOD");
    expect(cards[0]!.textContent).toContain("Yours");
    expect(cards[1]!.textContent).not.toContain("Yours");
    expect(screen.getByText("On your services: Lev VOD")).toBeTruthy();
  });

  it("adds a service from its card and remembers it", async () => {
    const user = userEvent.setup();
    wrap(<OfferTabs offers={offers} kinds={["stream", "rent"]} />);
    expect(screen.getByText(/Mark the services you have/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Add Netflix to my services" }));

    expect(screen.getByText("On your services: Netflix")).toBeTruthy();
    expect(
      screen
        .getByRole("button", { name: "Remove Netflix from my services" })
        .getAttribute("aria-pressed"),
    ).toBe("true");
    expect(parseServices(cookieValue())).toEqual(["tmdb:8"]);
  });

  it("says when none of the visitor's services has the title", () => {
    wrap(<OfferTabs offers={offers} kinds={["stream", "rent"]} />, ["tmdb:337"]);
    expect(screen.getByText("Not on your services here.")).toBeTruthy();
  });
});

describe("MyServicesPicker", () => {
  const service = (key: string, name: string): Service => ({
    key,
    source: key.startsWith("tmdb") ? "tmdb" : "catalog",
    name,
    partial: false,
    estimated: false,
  });
  const services = [
    service("catalog:freetv", "FreeTV"),
    ...Array.from({ length: 30 }, (_, i) => service(`tmdb:${i + 1}`, `Service ${i + 1}`)),
  ];

  function respond(list: Service[]) {
    get.mockResolvedValue({ data: { country: "IL", services: list } } as never);
  }

  it("loads the country's services, shows the top ones and the visitor's own", async () => {
    respond(services);
    const user = userEvent.setup();
    wrap(<MyServicesPicker country="IL" />, ["tmdb:30"]);

    await user.click(screen.getByRole("button", { name: /My services \(1\)/ }));
    const dialog = screen.getByRole("dialog");
    await waitFor(() => expect(within(dialog).getAllByRole("checkbox").length).toBeGreaterThan(0));

    expect(get).toHaveBeenCalledWith("/v1/services", {
      params: { query: { country: "IL", lang: "en" } },
    });
    const labels = within(dialog)
      .getAllByRole("checkbox")
      .map((box) => box.closest("label")!.textContent);
    expect(labels[0]).toMatch(/Service 30$/); // theirs first, though not in the top 24
    expect(labels).toHaveLength(25);

    await user.click(within(dialog).getByRole("button", { name: "Show all 31" }));
    expect(within(dialog).getAllByRole("checkbox")).toHaveLength(31);
  });

  it("filters and saves ticks", async () => {
    respond(services);
    const user = userEvent.setup();
    wrap(<MyServicesPicker country="US" />);

    await user.click(screen.getByRole("button", { name: "My services" }));
    const dialog = screen.getByRole("dialog");
    await user.type(await within(dialog).findByRole("searchbox"), "free");
    const boxes = within(dialog).getAllByRole("checkbox");
    expect(boxes).toHaveLength(1);

    await user.click(boxes[0]!);
    expect(parseServices(cookieValue())).toEqual(["catalog:freetv"]);
    expect(screen.getByRole("button", { name: /My services \(1\)/ })).toBeTruthy();
  });

  it("offers a retry when loading fails", async () => {
    get.mockRejectedValueOnce(new Error("down"));
    const user = userEvent.setup();
    wrap(<MyServicesPicker country="GB" />);

    await user.click(screen.getByRole("button", { name: "My services" }));
    const alert = await screen.findByRole("alert");
    respond(services.slice(0, 3));
    await act(async () => user.click(within(alert).getByRole("button", { name: "Try again" })));
    await waitFor(() => expect(screen.getAllByRole("checkbox")).toHaveLength(3));
  });
});
