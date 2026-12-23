"use client";

import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";

import { LOCALE_CODES, LOCALES } from "@/i18n/locales";
import { Link, usePathname } from "@/i18n/navigation";

/**
 * EN | עב segmented control. Keeps the current page, including a title's `?country=`;
 * next-intl remembers the choice.
 */
export function LocaleSwitch() {
  const t = useTranslations("Header");
  const current = useLocale();
  const pathname = usePathname();
  const query = Object.fromEntries(useSearchParams());

  return (
    <nav aria-label={t("switchLanguage")} className="glass flex rounded-full p-1">
      {LOCALE_CODES.map((code) => {
        const active = code === current;
        return (
          <Link
            key={code}
            href={{ pathname, query }}
            locale={code}
            lang={code}
            hrefLang={code}
            aria-current={active ? "true" : undefined}
            title={LOCALES[code].nativeName}
            className={`grid min-h-9 min-w-11 place-items-center rounded-full px-3 text-sm font-medium transition ${
              active ? "bg-fg text-ink" : "text-fg-muted hover:text-fg"
            }`}
          >
            {LOCALES[code].shortName}
          </Link>
        );
      })}
    </nav>
  );
}
