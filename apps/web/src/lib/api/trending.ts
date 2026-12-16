import { api, type Trending } from "./client";

/** Below this many titles the row isn't worth showing (little traffic yet). */
export const MIN_TRENDING_ITEMS = 3;

/** Trending titles for a country, from the browser (same-origin /api). Null on failure. */
export async function fetchTrending(
  country: string,
  lang: string,
  signal?: AbortSignal,
): Promise<Trending | null> {
  try {
    const { data } = await api.GET("/v1/trending", {
      params: { query: { country, lang } },
      signal,
    });
    return data ?? null;
  } catch {
    return null;
  }
}
