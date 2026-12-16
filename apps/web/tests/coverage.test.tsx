// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { CoverageNote } from "@/components/CoverageNote";
import type { Coverage } from "@/lib/api/client";

import en from "../messages/en.json";
import he from "../messages/he.json";

const IL: Coverage = {
  checked: [{ name: "FreeTV", url: "https://www.freetv.tv/" }, { name: "Lev VOD" }],
  partial: [{ name: "Cellcom tv+", url: "https://cellcom.example/" }],
  unchecked: [
    { name: "yes", url: "https://www.yes.co.il/" },
    { name: "Sting+", url: "https://www.stingtv.co.il/" },
    { name: "HOT", url: "https://www.hot.net.il/" },
    { name: "Kan", url: "https://www.kan.org.il/" },
    { name: "Reshet 13", url: "https://13tv.co.il/" },
  ],
};

function wrap(ui: ReactNode, locale: "en" | "he" = "en") {
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : he}>
      {ui}
    </NextIntlClientProvider>,
  );
}

afterEach(cleanup);

describe("CoverageNote", () => {
  it("names the first unchecked services and counts the rest", () => {
    const { container } = wrap(<CoverageNote coverage={IL} />);
    const summary = container.querySelector("summary")!;
    expect(summary.textContent).toContain(
      "Also check yes, Sting+, HOT, and 2 more: we can't see their catalogs.",
    );
    expect(container.querySelector("details")!.open).toBe(false);
  });

  it("lists the three levels, linking partial and unchecked services to their sites", () => {
    wrap(<CoverageNote coverage={IL} open />);
    const terms = screen.getAllByRole("term").map((dt) => dt.textContent);
    expect(terms).toEqual(["Checked", "Partly checked", "Not checked"]);
    const checked = screen.getAllByRole("definition")[0]!;
    expect(checked.textContent).toContain(
      "FreeTV and Lev VOD, plus every service JustWatch tracks",
    );
    expect(within(checked).queryAllByRole("link")).toHaveLength(0);

    const links = screen.getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([
      "https://cellcom.example/",
      ...IL.unchecked!.map((s) => s.url),
    ]);
    expect(links[1]!.getAttribute("target")).toBe("_blank");
    expect(links[1]!.getAttribute("rel")).toContain("noopener");
  });

  it("countries without lists get the JustWatch note only", () => {
    const { container } = wrap(<CoverageNote coverage={{}} />);
    expect(container.querySelector("summary")!.textContent).toContain(
      "Based on JustWatch data: smaller or local services may be missing.",
    );
    expect(screen.getAllByRole("term").map((dt) => dt.textContent)).toEqual(["Checked"]);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("speaks Hebrew", () => {
    const { container } = wrap(<CoverageNote coverage={IL} />, "he");
    expect(container.querySelector("summary")!.textContent).toContain("כדאי לבדוק גם את");
    expect(container.querySelector("summary")!.textContent).toContain("עוד 2 שירותים");
  });
});
