import { globSync, readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { CLIENT_NAMESPACES } from "@/i18n/client-messages";
import { DEFAULT_LOCALE, directionOf, LOCALE_CODES, LOCALES } from "@/i18n/locales";
import { routing } from "@/i18n/routing";

import en from "../messages/en.json";
import he from "../messages/he.json";

const MESSAGES: Record<string, unknown> = { en, he };

/** Flatten nested messages to { "Home.headline": "..." }. */
function flatten(obj: unknown, prefix = ""): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(obj as Record<string, unknown>)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") out[path] = value;
    else Object.assign(out, flatten(value, path));
  }
  return out;
}

/** ICU placeholders and rich-text tags used in a message, e.g. ["{count}", "<em>"]. */
function tokens(message: string): string[] {
  return [...message.matchAll(/\{\s*(\w+)|<(\w+)>/g)].map((m) => m[1] ?? `<${m[2]}>`).sort();
}

describe("messages sent to the browser", () => {
  it("include every namespace a client component uses", () => {
    const used = globSync("src/**/*.tsx")
      .map((file) => readFileSync(file, "utf8"))
      .filter((code) => code.startsWith('"use client"'))
      .flatMap((code) => [...code.matchAll(/useTranslations\("(\w+)/g)].map((m) => m[1]));
    expect(used).toContain("Search");
    expect(CLIENT_NAMESPACES).toEqual(expect.arrayContaining(used));
  });
});

describe("locale registry", () => {
  it("has English (LTR) and Hebrew (RTL)", () => {
    expect(directionOf("en")).toBe("ltr");
    expect(directionOf("he")).toBe("rtl");
    expect(LOCALES.he.tmdbLanguage).toBe("he-IL");
  });

  it("routes every registered locale, defaulting to English", () => {
    expect([...routing.locales]).toEqual(LOCALE_CODES);
    expect(routing.defaultLocale).toBe(DEFAULT_LOCALE);
    expect(DEFAULT_LOCALE).toBe("en");
  });

  it("has a messages file for every locale", () => {
    for (const code of LOCALE_CODES) expect(MESSAGES[code], code).toBeDefined();
  });
});

describe("messages", () => {
  const reference = flatten(en);

  for (const code of LOCALE_CODES.filter((c) => c !== "en")) {
    const translated = flatten(MESSAGES[code]);

    it(`${code} has exactly the same keys as en`, () => {
      expect(Object.keys(translated).sort()).toEqual(Object.keys(reference).sort());
    });

    it(`${code} keeps every placeholder and rich-text tag`, () => {
      for (const [key, value] of Object.entries(reference)) {
        expect(tokens(translated[key] ?? ""), key).toEqual(tokens(value));
      }
    });

    it(`${code} has no empty strings`, () => {
      for (const [key, value] of Object.entries(translated)) expect(value.trim(), key).not.toBe("");
    });
  }
});
