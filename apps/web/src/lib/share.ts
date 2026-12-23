import type { Metadata } from "next";

import { LOCALE_CODES, LOCALES, type Locale } from "@/i18n/locales";

import type { MediaType } from "./api/client";

export const SITE_NAME = "WhereToWatch";
/** The page background (`--color-ink`), for the browser bar and the installed app. */
export const THEME_COLOR = "#0b0b0f";
const CARD = { width: 1200, height: 630, type: "image/jpeg" };

/** The API draws each title's preview card; crawlers fetch it through our /api rewrite. */
export function titleCardUrl(mediaType: MediaType, id: number, locale: Locale): string {
  return `/api/v1/titles/${mediaType}/${id}/card.jpg?lang=${locale}`;
}

type Share = {
  locale: Locale;
  title: string;
  description: string;
  /** Path of the 1200 x 630 card. */
  image: string;
  imageAlt: string;
  /** Path of the page the link stands for. */
  url: string;
  type?: "website" | "video.movie" | "video.tv_show";
};

/** What WhatsApp, Facebook, X and others show for a shared link. */
export function shareMetadata({
  locale,
  title,
  description,
  image,
  imageAlt,
  url,
  type = "website",
}: Share): Pick<Metadata, "openGraph" | "twitter"> {
  const images = [{ url: image, alt: imageAlt, ...CARD }];
  const ogLocale = (code: Locale) => LOCALES[code].tmdbLanguage.replace("-", "_");
  return {
    openGraph: {
      title,
      description,
      url,
      type,
      images,
      siteName: SITE_NAME,
      locale: ogLocale(locale),
      alternateLocale: LOCALE_CODES.filter((code) => code !== locale).map(ogLocale),
    },
    twitter: { card: "summary_large_image", title, description, images },
  };
}
