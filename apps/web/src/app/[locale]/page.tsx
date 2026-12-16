import { useTranslations } from "next-intl";
import { setRequestLocale } from "next-intl/server";
import { use } from "react";

import { ArrowIcon, SearchIcon } from "@/components/icons";
import type { Locale } from "@/i18n/locales";

type Props = { params: Promise<{ locale: Locale }> };

export default function HomePage({ params }: Props) {
  const { locale } = use(params);
  setRequestLocale(locale);
  const t = useTranslations("Home");

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-5 pt-8 pb-20 sm:px-8">
      <p className="text-accent text-xs font-medium tracking-[0.3em] uppercase">{t("eyebrow")}</p>

      <h1 className="headline font-display mt-5 text-[clamp(2.75rem,10vw,6.75rem)] leading-[0.95] font-normal tracking-tight text-balance">
        {t.rich("headline", { em: (chunks) => <em>{chunks}</em> })}
      </h1>

      <p className="text-fg-muted mt-6 max-w-xl text-lg text-pretty sm:text-xl">{t("subtitle")}</p>

      {/* Visual shell only: the live autocomplete arrives in Phase 3. */}
      <form
        role="search"
        className="glass mt-10 flex max-w-2xl items-center gap-3 rounded-2xl p-2 ps-4"
      >
        <SearchIcon className="text-fg-subtle size-5 shrink-0" />
        <label htmlFor="q" className="sr-only">
          {t("searchLabel")}
        </label>
        <input
          id="q"
          name="q"
          type="search"
          dir="auto"
          inputMode="search"
          enterKeyHint="search"
          autoComplete="off"
          placeholder={t("searchPlaceholder")}
          className="placeholder:text-fg-subtle min-h-11 min-w-0 flex-1 bg-transparent text-lg outline-none"
        />
        <button
          type="submit"
          aria-label={t("searchSubmit")}
          className="bg-accent text-ink grid size-11 shrink-0 place-items-center rounded-xl transition active:scale-95"
        >
          <ArrowIcon className="size-5 rtl:-scale-x-100" />
        </button>
      </form>
      <p className="text-fg-subtle mt-3 text-sm">{t("comingSoon")}</p>
    </main>
  );
}
