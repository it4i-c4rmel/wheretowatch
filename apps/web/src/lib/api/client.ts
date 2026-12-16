import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

/**
 * Typed client for the FastAPI service. Paths, query params and responses are checked
 * against src/lib/api/schema.ts, which is generated from the API (`pnpm gen:api`).
 *
 * Server-side code calls FastAPI directly; the browser goes through the same-origin
 * /api rewrite (next.config.ts), so no CORS and no API URL in client bundles.
 */
export function createApiClient(options: { baseUrl?: string; fetch?: typeof fetch } = {}) {
  const baseUrl =
    options.baseUrl ??
    (typeof window === "undefined"
      ? (process.env.API_INTERNAL_URL ?? "http://localhost:8000")
      : "/api");
  return createClient<paths>({ baseUrl, fetch: options.fetch });
}

export const api = createApiClient();

export type Schemas = components["schemas"];
export type SearchResponse = Schemas["SearchResponse"];
export type SearchItem = Schemas["SearchItem"];
export type TitleResponse = Schemas["TitleResponse"];
export type Offer = Schemas["Offer"];
export type CountriesResponse = Schemas["CountriesResponse"];
export type GeoResponse = Schemas["GeoResponse"];
export type ApiError = Schemas["ErrorResponse"];
