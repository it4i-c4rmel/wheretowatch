import { api, ApiRequestError, errorCode, type SearchItem } from "./client";

/** Same minimum as the API, which returns nothing for shorter queries. */
export const MIN_QUERY_LENGTH = 2;

/** Browser-side title search through the /api rewrite. */
export async function searchTitles(
  query: string,
  lang: string,
  signal?: AbortSignal,
): Promise<SearchItem[]> {
  const { data, error, response } = await api.GET("/v1/search", {
    params: { query: { q: query, lang } },
    signal,
  });
  if (!data) throw new ApiRequestError(response.status, errorCode(error, response.status));
  return data.results;
}
