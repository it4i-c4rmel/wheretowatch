import { useTranslations } from "next-intl";

import { ArrowIcon } from "@/components/icons";
import { Link } from "@/i18n/navigation";

export default function NotFound() {
  const t = useTranslations("NotFound");

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-5 py-20 sm:px-8">
      <p className="text-accent font-display text-7xl">404</p>
      <h1 className="font-display mt-4 text-4xl">{t("title")}</h1>
      <p className="text-fg-muted mt-3 text-lg">{t("body")}</p>
      <Link
        href="/"
        className="text-accent mt-8 inline-flex min-h-11 items-center gap-2 self-start font-medium"
      >
        <ArrowIcon className="size-4 -scale-x-100 rtl:scale-x-100" />
        {t("back")}
      </Link>
    </main>
  );
}
