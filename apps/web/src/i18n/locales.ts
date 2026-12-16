/**
 * The UI language registry. Adding a language: add an entry here, add
 * `messages/<code>.json` with the same keys as `en.json`, and add the locale to the
 * API's LOCALES (apps/api/app/core/i18n.py).
 */
export const LOCALES = {
  en: { dir: "ltr", tmdbLanguage: "en-US", nativeName: "English", shortName: "EN" },
  he: { dir: "rtl", tmdbLanguage: "he-IL", nativeName: "עברית", shortName: "עב" },
} as const;

export type Locale = keyof typeof LOCALES;
export type Direction = (typeof LOCALES)[Locale]["dir"];

export const LOCALE_CODES = Object.keys(LOCALES) as Locale[];
export const DEFAULT_LOCALE: Locale = "en";

export function directionOf(locale: Locale): Direction {
  return LOCALES[locale].dir;
}
