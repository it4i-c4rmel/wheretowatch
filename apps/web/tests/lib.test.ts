import { describe, expect, it } from "vitest";

import { errorCode } from "@/lib/api/client";
import { clientIp, forwardedHeaders } from "@/lib/client-ip";
import { normalizeCountry, pickCountry } from "@/lib/country";
import { highlight } from "@/lib/highlight";
import tmdbImageLoader from "@/lib/image-loader";
import { ambientColors, nonEmptyKinds, parseTitleParams, splitRuntime } from "@/lib/title";

describe("clientIp", () => {
  it("takes the first address of a forwarded chain", () => {
    expect(clientIp(new Headers({ "x-forwarded-for": "203.0.113.7, 10.0.0.1" }))).toBe(
      "203.0.113.7",
    );
  });

  it("prefers the CDN's connecting-IP header", () => {
    const headers = new Headers({
      "cf-connecting-ip": "2001:db8::1",
      "x-forwarded-for": "1.2.3.4",
    });
    expect(clientIp(headers)).toBe("2001:db8::1");
  });

  it("ignores values that aren't IP addresses", () => {
    expect(clientIp(new Headers({ "x-forwarded-for": "<script>, 1.2.3.4" }))).toBeNull();
    expect(clientIp(new Headers())).toBeNull();
  });

  it("forwards one clean IP and the geo headers only", () => {
    const incoming = new Headers({
      "x-forwarded-for": "198.51.100.2, 10.0.0.1",
      "cf-ipcountry": "IL",
      cookie: "secret=1",
      authorization: "Bearer x",
    });
    expect(forwardedHeaders(incoming)).toEqual({
      "x-forwarded-for": "198.51.100.2",
      "cf-ipcountry": "IL",
    });
  });
});

describe("country choice", () => {
  const enabled = ["IL", "US", "GB"];

  it("normalizes codes", () => {
    expect(normalizeCountry(" il ")).toBe("IL");
    expect(normalizeCountry("ISR")).toBeNull();
    expect(normalizeCountry(undefined)).toBeNull();
  });

  it("takes the first enabled candidate in priority order", () => {
    expect(pickCountry(["gb", "IL"], enabled, "US")).toBe("GB");
    expect(pickCountry(["DE", "il"], enabled, "US")).toBe("IL");
  });

  it("falls back when nothing is enabled", () => {
    expect(pickCountry([null, "DE", "xx"], enabled, "US")).toBe("US");
  });
});

describe("highlight", () => {
  it("marks the first case-insensitive match", () => {
    expect(highlight("The Godfather", "god")).toEqual([
      { text: "The ", match: false },
      { text: "God", match: true },
      { text: "father", match: false },
    ]);
  });

  it("works for Hebrew", () => {
    expect(highlight("הסנדק: חלק שני", "הסנדק")).toEqual([
      { text: "הסנדק", match: true },
      { text: ": חלק שני", match: false },
    ]);
  });

  it("returns plain text when there is no match", () => {
    expect(highlight("Inception", "matrix")).toEqual([{ text: "Inception", match: false }]);
    expect(highlight("Inception", "  ")).toEqual([{ text: "Inception", match: false }]);
  });
});

describe("title helpers", () => {
  it("accepts only movie/tv with a positive numeric id", () => {
    expect(parseTitleParams("movie", "27205")).toEqual({ mediaType: "movie", tmdbId: 27205 });
    expect(parseTitleParams("tv", "1399")).toEqual({ mediaType: "tv", tmdbId: 1399 });
    for (const [type, id] of [
      ["person", "1"],
      ["movie", "0"],
      ["movie", "-5"],
      ["movie", "12abc"],
      ["movie", "99999999999"],
    ] as const) {
      expect(parseTitleParams(type, id), `${type}/${id}`).toBeNull();
    }
  });

  it("lists non-empty offer groups in display order", () => {
    const offer = {
      key: "tmdb:1",
      source: "tmdb" as const,
      name: "X",
      display_priority: 1,
      partial: false,
      estimated: false,
    };
    expect(nonEmptyKinds({ free: [offer], stream: [offer], rent: [] })).toEqual(["stream", "free"]);
    expect(nonEmptyKinds({})).toEqual([]);
  });

  it("splits runtimes", () => {
    expect(splitRuntime(148)).toEqual({ hours: 2, minutes: 28 });
    expect(splitRuntime(45)).toEqual({ hours: 0, minutes: 45 });
  });

  it("drops near-black/near-white poster colors and adds transparency", () => {
    expect(ambientColors(["#000000", "#c08040", "#ffffff", "#2a4d8f", "bad"], 0.2)).toEqual([
      "#c0804033",
      "#2a4d8f33",
    ]);
  });

  it("fades bright colors more, so text on them stays readable", () => {
    const alpha = (hex: string) => parseInt(ambientColors([hex])[0]!.slice(7), 16) / 255;
    expect(alpha("#2a4d8f")).toBeCloseTo(0.22, 2);
    expect(alpha("#fae15a")).toBeLessThan(0.16);
    expect(alpha("#fae15a")).toBeGreaterThan(0.05);
  });
});

describe("tmdbImageLoader", () => {
  const url = (size: string) => `https://image.tmdb.org/t/p/${size}/a.jpg`;

  it("asks TMDB for the size the screen needs", () => {
    expect(tmdbImageLoader({ src: url("w1280"), width: 780 })).toBe(url("w780"));
    expect(tmdbImageLoader({ src: url("w1280"), width: 500 })).toBe(url("w780"));
    expect(tmdbImageLoader({ src: url("w500"), width: 342 })).toBe(url("w342"));
  });

  it("never asks for more than the API chose, and leaves other images alone", () => {
    expect(tmdbImageLoader({ src: url("w500"), width: 1280 })).toBe(url("w500"));
    expect(tmdbImageLoader({ src: url("w92"), width: 185 })).toBe(url("w92"));
    expect(tmdbImageLoader({ src: "/icons/a.png", width: 780 })).toBe("/icons/a.png");
  });
});

describe("errorCode", () => {
  it("uses the API's code, or one derived from the status", () => {
    expect(errorCode({ error: { code: "title_not_found", message: "" } }, 404)).toBe(
      "title_not_found",
    );
    expect(errorCode({ detail: [] }, 422)).toBe("invalid_request");
    expect(errorCode(undefined, 429)).toBe("rate_limited");
    expect(errorCode(undefined, 500)).toBe("api_error");
  });
});
