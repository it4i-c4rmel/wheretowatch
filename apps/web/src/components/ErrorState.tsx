import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";

import { RetryButton } from "./RetryButton";

const KNOWN_CODES = [
  "provider_unavailable",
  "provider_error",
  "provider_not_configured",
  "rate_limited",
  "network_error",
] as const;
type KnownCode = (typeof KNOWN_CODES)[number];

/** Friendly, translated message for an API error code (codes are stable; see errors.py). */
export function ErrorState({ code }: { code: string }) {
  const t = useTranslations("Errors");
  const known = KNOWN_CODES.includes(code as KnownCode) ? (code as KnownCode) : null;

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-5 py-20 sm:px-8">
      <h1 className="font-display text-4xl">{t("title")}</h1>
      <p className="text-fg-muted mt-3 max-w-prose text-lg">{known ? t(known) : t("generic")}</p>
      <div className="mt-8 flex flex-wrap gap-3">
        <RetryButton label={t("retry")} />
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
