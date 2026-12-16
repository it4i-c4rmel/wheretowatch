import { useLocale, useTranslations } from "next-intl";

import type { Coverage, CoverageService } from "@/lib/api/client";

import { ChevronDownIcon, ExternalIcon, InfoIcon } from "./icons";

/** Unchecked services named in the one-line summary before "and N more". */
const SUMMARY_NAMES = 3;

type Props = {
  coverage: Coverage | undefined;
  /** Open the details at once (e.g. when nothing was found). */
  open?: boolean;
};

/**
 * Says how much we can see in this country: services we check fully, ones we only
 * partly see, and ones we can't see at all (with links, so visitors can check them).
 */
export function CoverageNote({ coverage, open = false }: Props) {
  const t = useTranslations("Offers");
  const locale = useLocale();
  const list = (items: string[]) =>
    new Intl.ListFormat(locale, { type: "conjunction" }).format(items);

  const { checked: checkedServices = [], partial = [], unchecked = [] } = coverage ?? {};
  const shown = unchecked.slice(0, SUMMARY_NAMES).map((s) => s.name);
  const rest = unchecked.length - shown.length;
  const summary = unchecked.length
    ? t("coverageCheck", {
        names: list(rest > 0 ? [...shown, t("coverageMore", { count: rest })] : shown),
      })
    : t("coverageJustWatchOnly");
  const checked = checkedServices.map((s) => s.name);

  return (
    <details open={open} className="group border-line mt-6 rounded-2xl border">
      <summary className="flex min-h-11 cursor-pointer list-none items-start gap-3 p-3 text-sm [&::-webkit-details-marker]:hidden">
        <InfoIcon className="text-accent mt-0.5 size-5 shrink-0" />
        <span className="flex-1">
          <span className="text-fg">{summary}</span>{" "}
          <span className="text-fg-muted underline underline-offset-2">{t("coverageDetails")}</span>
        </span>
        <ChevronDownIcon className="text-fg-subtle mt-0.5 size-4 shrink-0 transition group-open:rotate-180" />
      </summary>

      <dl className="text-fg-muted grid gap-4 px-3 pb-4 ps-11 text-sm">
        <div>
          <dt className="text-fg font-medium">{t("coverageChecked")}</dt>
          <dd className="mt-0.5">
            {checked.length
              ? t("coverageCheckedList", { names: list(checked) })
              : t("coverageCheckedJustWatch")}
            . {t("coverageCheckedBody")}
          </dd>
        </div>
        {partial.length > 0 && (
          <div>
            <dt className="text-fg font-medium">{t("coveragePartial")}</dt>
            <dd className="mt-0.5">
              {t("coveragePartialBody")} <ServiceLinks services={partial} />
            </dd>
          </div>
        )}
        {unchecked.length > 0 && (
          <div>
            <dt className="text-fg font-medium">{t("coverageUnchecked")}</dt>
            <dd className="mt-0.5">
              {t("coverageUncheckedBody")} <ServiceLinks services={unchecked} />
            </dd>
          </div>
        )}
      </dl>
    </details>
  );
}

function ServiceLinks({ services }: { services: CoverageService[] }) {
  const t = useTranslations("Offers");
  return (
    <span className="mt-2 flex flex-wrap gap-2">
      {services.map((s) =>
        s.url ? (
          <a
            key={s.name}
            href={s.url}
            target="_blank"
            rel="noopener noreferrer"
            className="glass text-fg inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-xs font-medium transition hover:bg-white/[0.08]"
          >
            <bdi>{s.name}</bdi>
            <ExternalIcon className="size-3.5 rtl:-scale-x-100" />
            <span className="sr-only">{t("opensNewTab")}</span>
          </a>
        ) : (
          <span key={s.name} className="glass text-fg rounded-full px-3 py-1.5 text-xs">
            <bdi>{s.name}</bdi>
          </span>
        ),
      )}
    </span>
  );
}
