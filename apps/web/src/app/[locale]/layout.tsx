import type { Metadata, Viewport } from "next";
import { Fraunces, Frank_Ruhl_Libre, Heebo, Inter } from "next/font/google";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getMessages, getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";

import { MyServicesProvider } from "@/components/MyServicesProvider";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { clientMessages } from "@/i18n/client-messages";
import { directionOf, LOCALE_CODES } from "@/i18n/locales";
import { routing } from "@/i18n/routing";
import { shareMetadata, SITE_NAME, THEME_COLOR } from "@/lib/share";
import { parseServices, SERVICES_COOKIE } from "@/lib/my-services";

import "../globals.css";

// Latin and Hebrew faces are paired in one stack per role (see globals.css). Each file
// only covers its own script, so the browser downloads a face only when the page uses it.
const fraunces = Fraunces({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-fraunces",
  display: "swap",
});
const frankRuhl = Frank_Ruhl_Libre({
  subsets: ["hebrew"],
  variable: "--font-frank-ruhl",
  display: "swap",
});
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const heebo = Heebo({ subsets: ["hebrew"], variable: "--font-heebo", display: "swap" });

const fontVariables = [fraunces, frankRuhl, inter, heebo].map((f) => f.variable).join(" ");

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";

type Props = { children: ReactNode; params: Promise<{ locale: string }> };

export function generateStaticParams() {
  return LOCALE_CODES.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }: Omit<Props, "children">): Promise<Metadata> {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) return {};
  const t = await getTranslations({ locale, namespace: "Metadata" });
  return {
    metadataBase: new URL(SITE_URL),
    title: t("title"),
    description: t("description"),
    alternates: {
      canonical: `/${locale}`,
      languages: Object.fromEntries(LOCALE_CODES.map((code) => [code, `/${code}`])),
    },
    manifest: `/${locale}/manifest.webmanifest`,
    icons: {
      icon: [
        { url: "/favicon.ico", sizes: "16x16 32x32 48x48" },
        { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      ],
      apple: "/icons/apple-touch-icon.png",
    },
    // iPhones: open full screen from the home screen, under our name.
    appleWebApp: { capable: true, title: SITE_NAME, statusBarStyle: "black" },
    // Drawn from the home page itself: `pnpm og:home` (scripts/render-home-cards.mjs).
    ...shareMetadata({
      locale,
      title: t("title"),
      description: t("description"),
      image: `/og/home-${locale}.jpg`,
      imageAlt: t("title"),
      url: `/${locale}`,
    }),
  };
}

export const viewport: Viewport = {
  themeColor: THEME_COLOR,
  colorScheme: "dark",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default async function LocaleLayout({ children, params }: Props) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const myServices = parseServices((await cookies()).get(SERVICES_COOKIE)?.value);

  return (
    <html lang={locale} dir={directionOf(locale)} className={fontVariables}>
      <body className="flex min-h-dvh flex-col">
        <div aria-hidden="true" className="ambient" />
        <NextIntlClientProvider messages={clientMessages(await getMessages())}>
          <MyServicesProvider initial={myServices}>
            <SiteHeader />
            {children}
            <SiteFooter />
          </MyServicesProvider>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
