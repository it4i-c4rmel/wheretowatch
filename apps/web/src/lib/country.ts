/**
 * Country choice helpers shared by server and client. The list of countries always
 * comes from the API (/v1/countries), never from code here.
 */

/** Cookie that remembers the visitor's country choice (not sensitive; readable by JS). */
export const COUNTRY_COOKIE = "WTW_COUNTRY";
const ONE_YEAR_SECONDS = 60 * 60 * 24 * 365;

/** "il " -> "IL"; anything that isn't two letters -> null. */
export function normalizeCountry(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const code = value.trim().toUpperCase();
  return /^[A-Z]{2}$/.test(code) ? code : null;
}

/**
 * The first candidate that is an enabled country, else `fallback`.
 * Order of candidates: explicit choice (URL), saved cookie, geo detection.
 */
export function pickCountry(
  candidates: readonly unknown[],
  enabled: readonly string[],
  fallback: string,
): string {
  for (const candidate of candidates) {
    const code = normalizeCountry(candidate);
    if (code && enabled.includes(code)) return code;
  }
  return fallback;
}

/** Saves the choice in the browser for a year. */
export function rememberCountry(code: string) {
  document.cookie = `${COUNTRY_COOKIE}=${encodeURIComponent(code)}; Path=/; Max-Age=${ONE_YEAR_SECONDS}; SameSite=Lax`;
}
