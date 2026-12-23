import type { MetadataRoute } from "next";
import { hasLocale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { directionOf } from "@/i18n/locales";
import { routing } from "@/i18n/routing";
import { SITE_NAME, THEME_COLOR } from "@/lib/share";

type Context = { params: Promise<{ locale: string }> };

/**
 * What a phone needs to install the site as an app. One per language, so the app opens in
 * the language it was installed from; the shared `id` keeps it a single app either way.
 */
export async function GET(_request: Request, { params }: Context) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) return new Response(null, { status: 404 });
  const t = await getTranslations({ locale, namespace: "Metadata" });

  const manifest: MetadataRoute.Manifest = {
    id: "/",
    name: SITE_NAME,
    short_name: SITE_NAME,
    description: t("description"),
    lang: locale,
    dir: directionOf(locale),
    start_url: `/${locale}`,
    scope: "/",
    display: "standalone",
    background_color: THEME_COLOR,
    theme_color: THEME_COLOR,
    categories: ["entertainment"],
    // Drawn by apps/api/scripts/render_icons.py.
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
  return Response.json(manifest, {
    headers: {
      "Content-Type": "application/manifest+json",
      "Cache-Control": "public, max-age=3600",
    },
  });
}
