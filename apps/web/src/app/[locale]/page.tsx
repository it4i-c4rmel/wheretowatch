import { getTranslations, setRequestLocale } from "next-intl/server";

import { withFlags } from "@/components/Flag";
import { HomeSearch } from "@/components/HomeSearch";
import type { Locale } from "@/i18n/locales";
import { getTrending, resolveCountry } from "@/lib/api/server";

type Props = { params: Promise<{ locale: Locale }> };

export default async function HomePage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("Home");
  // Saved choice, else geo detection, else the registry default.
  const { country, countries, detected } = await resolveCountry(locale);
  const trending = await getTrending(country, locale);

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-5 pt-8 pb-20 sm:px-8">
      <p className="text-accent text-xs font-medium tracking-[0.3em] uppercase">{t("eyebrow")}</p>

      <h1 className="headline font-display mt-5 text-[clamp(2.75rem,10vw,6.75rem)] leading-[0.95] font-normal tracking-tight text-balance">
        {t.rich("headline", { em: (chunks) => <em>{chunks}</em> })}
      </h1>

      <p className="text-fg-muted mt-6 max-w-xl text-lg text-pretty sm:text-xl">{t("subtitle")}</p>

      <HomeSearch
        countries={withFlags(countries)}
        initialCountry={country}
        detected={detected}
        initialTrending={trending}
      />
    </main>
  );
}
