import { api, ApiRequestError, errorCode, type MediaType, type TitleServices } from "./client";

export type TitleId = { media_type: MediaType; id: number };

/** "movie:27205", as the API's `titles` parameter spells it. */
export function titleKey({ media_type, id }: TitleId): string {
  return `${media_type}:${id}`;
}

/**
 * Every service that has each title in the country. The request never says which services
 * the visitor has: the browser picks theirs out of the answer.
 */
export async function fetchTitleServices(
  titles: string,
  country: string,
  lang: string,
  signal?: AbortSignal,
): Promise<TitleServices[]> {
  const { data, error, response } = await api.GET("/v1/availability", {
    params: { query: { titles, country, lang } },
    signal,
  });
  if (!data) throw new ApiRequestError(response.status, errorCode(error, response.status));
  return data.titles;
}
