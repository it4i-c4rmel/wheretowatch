import { useTranslations } from "next-intl";

export function SiteFooter() {
  const t = useTranslations("Footer");

  // JustWatch attribution is required by TMDB's terms for watch-provider data.
  return (
    <footer className="border-line mx-auto w-full max-w-5xl border-t px-5 py-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:px-8">
      <p className="text-fg-subtle text-xs leading-relaxed">{t("attribution")}</p>
      <p className="text-fg-subtle mt-1 text-xs leading-relaxed">{t("tmdbNotice")}</p>
    </footer>
  );
}
