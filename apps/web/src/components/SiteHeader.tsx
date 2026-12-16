import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";

import { LocaleSwitch } from "./LocaleSwitch";

export function SiteHeader() {
  const t = useTranslations("Header");

  return (
    <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-5 pt-[max(1.25rem,env(safe-area-inset-top))] sm:px-8">
      {/* The brand name is always Latin, so pin it LTR inside Hebrew pages. */}
      <Link
        href="/"
        aria-label={t("home")}
        dir="ltr"
        className="font-display text-xl tracking-tight"
      >
        Where<span className="text-accent italic">To</span>Watch
      </Link>
      <LocaleSwitch />
    </header>
  );
}
