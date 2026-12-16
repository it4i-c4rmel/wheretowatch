"use client";

import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";

/**
 * Unexpected errors (e.g. the API is down while loading the home page). In production
 * Next hides the error details from the browser, so this shows a generic message;
 * expected API errors are handled in the pages with specific messages.
 */
export default function LocaleError({ reset }: { error: Error; reset: () => void }) {
  const t = useTranslations("Errors");

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-5 py-20 sm:px-8">
      <h1 className="font-display text-4xl">{t("title")}</h1>
      <p className="text-fg-muted mt-3 max-w-prose text-lg">{t("generic")}</p>
      <div className="mt-8 flex flex-wrap gap-3">
        <button
          type="button"
          onClick={reset}
          className="bg-accent text-ink inline-flex min-h-11 items-center rounded-xl px-5 font-medium transition active:scale-[0.97]"
        >
          {t("retry")}
        </button>
        <Link
          href="/"
          className="text-fg-muted hover:text-fg inline-flex min-h-11 items-center px-2"
        >
          {t("home")}
        </Link>
      </div>
    </main>
  );
}
