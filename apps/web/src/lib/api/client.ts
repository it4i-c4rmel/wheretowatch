import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

/**
 * Typed client for the FastAPI service. Paths, query params and responses are checked
 * against src/lib/api/schema.ts, which is generated from the API (`pnpm gen:api`).
 *
 * Server-side code calls FastAPI directly; the browser goes through the same-origin
 * /api rewrite (next.config.ts), so no CORS and no API URL in client bundles.
 */
export function createApiClient(
  options: { baseUrl?: string; fetch?: typeof fetch; headers?: Record<string, string> } = {},
) {
  const baseUrl =
    options.baseUrl ??
    (typeof window === "undefined"
      ? (process.env.API_INTERNAL_URL ?? "http://localhost:8000")
      : "/api");
  return createClient<paths>({ baseUrl, fetch: options.fetch, headers: options.headers });
}

export const api = createApiClient();

/** A failed API call, carrying the API's stable error code (see apps/api errors.py). */
export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
  ) {
    super(`API request failed: ${status} ${code}`);
    this.name = "ApiRequestError";
  }
}

/** The stable error code from an API error body, or a generic one by status. */
export function errorCode(body: unknown, status: number): string {
  const code = (body as { error?: { code?: unknown } } | undefined)?.error?.code;
  if (typeof code === "string") return code;
  if (status === 422) return "invalid_request";
  if (status === 429) return "rate_limited";
  return status === 0 ? "network_error" : "api_error";
}

export type Schemas = components["schemas"];
export type SearchResponse = Schemas["SearchResponse"];
export type SearchItem = Schemas["SearchItem"];
export type TitleResponse = Schemas["TitleResponse"];
export type Offer = Schemas["Offer"];
export type OfferGroups = Schemas["OfferGroups"];
export type Country = Schemas["CountryOut"];
export type CountriesResponse = Schemas["CountriesResponse"];
export type GeoResponse = Schemas["GeoResponse"];
export type Service = Schemas["ServiceOut"];
export type TitleServices = Schemas["TitleServices"];
export type TitleService = Schemas["TitleServiceOut"];
export type ApiError = Schemas["ErrorResponse"];
export type MediaType = SearchItem["media_type"];
export type Coverage = Schemas["Coverage"];
export type CoverageService = Schemas["CoverageService"];
export type Trending = Schemas["PublicTrendingResponse"];
export type TrendingTitle = Schemas["PublicTrendingItem"];
