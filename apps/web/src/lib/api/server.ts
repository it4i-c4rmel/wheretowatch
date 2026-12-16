import { cookies, headers } from "next/headers";
import { cache } from "react";

import { forwardedHeaders } from "@/lib/client-ip";
import { COUNTRY_COOKIE, pickCountry } from "@/lib/country";

import {
  ApiRequestError,
  type Country,
  createApiClient,
  errorCode,
  type MediaType,
} from "./client";

/**
 * Server-only data access for pages. Each call forwards the visitor's IP and CDN geo
 * headers to the API, and React's cache() dedupes calls within one render (e.g. a page
 * and its generateMetadata both asking for the same title).
 */
async function serverClient() {
  return createApiClient({ headers: forwardedHeaders(await headers()) });
}

export const getCountries = cache(async (lang: string) => {
  const { data, error, response } = await (
    await serverClient()
  ).GET("/v1/countries", {
    params: { query: { lang } },
  });
  if (!data) throw new ApiRequestError(response.status, errorCode(error, response.status));
  return data;
});

/** Geo detection is a nicety: if it fails, callers fall back to the API's default. */
export const getGeo = cache(async (lang: string) => {
  try {
    const { data } = await (await serverClient()).GET("/v1/geo", { params: { query: { lang } } });
    return data ?? null;
  } catch {
    return null;
  }
});

export type CountryContext = {
  /** The country to show. Always one of `countries`. */
  country: string;
  countries: Country[];
  /** What geo detection found, if anything (may be an unsupported country). */
  detected: string | null;
};

/**
 * Which country to show: the explicit choice (e.g. `?country=` on a title page) if it's
 * enabled, else the saved cookie, else geo detection, else the registry default.
 */
export const resolveCountry = cache(
  async (lang: string, requested?: string | null): Promise<CountryContext> => {
    const { countries, default: fallback } = await getCountries(lang);
    const enabled = countries.map((c) => c.code);
    const saved = (await cookies()).get(COUNTRY_COOKIE)?.value;

    let country = pickCountry([requested, saved], enabled, "");
    let detected: string | null = null;
    if (!country) {
      const geo = await getGeo(lang);
      detected = geo?.detected ?? null;
      country = pickCountry([geo?.country], enabled, fallback);
    }
    return { country, countries, detected };
  },
);

export const getTitle = cache(
  async (mediaType: MediaType, id: number, country: string, lang: string) => {
    const { data, error, response } = await (
      await serverClient()
    ).GET("/v1/titles/{media_type}/{tmdb_id}", {
      params: { path: { media_type: mediaType, tmdb_id: id }, query: { country, lang } },
    });
    if (!data) throw new ApiRequestError(response.status, errorCode(error, response.status));
    return data;
  },
);

/** The home page's trending row. A nicety: on any failure the row is just left out. */
export const getTrending = cache(async (country: string, lang: string) => {
  try {
    const { data } = await (
      await serverClient()
    ).GET("/v1/trending", { params: { query: { country, lang } } });
    return data ?? null;
  } catch {
    return null;
  }
});
