"use client";

import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";

import type { Offer, OfferGroups } from "@/lib/api/client";
import type { OfferKind } from "@/lib/title";

import { ExternalIcon } from "./icons";

type Props = {
  offers: OfferGroups;
  /** Non-empty groups, in display order. */
  kinds: OfferKind[];
};

/** Stream · Rent · Buy · Free tabs (WAI-ARIA tabs, arrow keys follow reading direction). */
export function OfferTabs({ offers, kinds }: Props) {
  const t = useTranslations("Offers");
  const id = useId();
  const [selected, setSelected] = useState<OfferKind | undefined>(kinds[0]);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const current = selected && kinds.includes(selected) ? selected : kinds[0];

  function onKeyDown(e: React.KeyboardEvent) {
    if (!current) return;
    const rtl = getComputedStyle(e.currentTarget).direction === "rtl";
    const forward = rtl ? "ArrowLeft" : "ArrowRight";
    const back = rtl ? "ArrowRight" : "ArrowLeft";
    const index = kinds.indexOf(current);
    let next: number | null = null;
    if (e.key === forward) next = (index + 1) % kinds.length;
    else if (e.key === back) next = (index - 1 + kinds.length) % kinds.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = kinds.length - 1;
    if (next === null) return;
    e.preventDefault();
    const kind = kinds[next];
    if (!kind) return;
    setSelected(kind);
    tabRefs.current[kind]?.focus();
  }

  if (!current) return null;

  return (
    <div>
      <div
        role="tablist"
        aria-label={t("tabs")}
        onKeyDown={onKeyDown}
        className="glass sticky top-2 z-10 inline-flex max-w-full gap-1 overflow-x-auto rounded-full p-1"
      >
        {kinds.map((kind) => {
          const active = kind === current;
          return (
            <button
              key={kind}
              ref={(el) => {
                tabRefs.current[kind] = el;
              }}
              type="button"
              role="tab"
              id={`${id}-tab-${kind}`}
              aria-selected={active}
              aria-controls={`${id}-panel-${kind}`}
              tabIndex={active ? 0 : -1}
              onClick={() => setSelected(kind)}
              className={`flex min-h-10 items-center gap-2 rounded-full px-4 text-sm font-medium whitespace-nowrap transition ${
                active ? "bg-fg text-ink" : "text-fg-muted hover:text-fg"
              }`}
            >
              {t(kind)}
              <span className={`text-xs ${active ? "text-ink/60" : "text-fg-subtle"}`}>
                {offers[kind]?.length}
              </span>
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        id={`${id}-panel-${current}`}
        aria-labelledby={`${id}-tab-${current}`}
        className="mt-5 grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 lg:grid-cols-3"
      >
        {(offers[current] ?? []).map((offer) => (
          <ProviderCard key={offer.key} offer={offer} />
        ))}
      </div>
      {(offers[current] ?? []).some((offer) => offer.estimated) && (
        <p className="text-fg-subtle mt-3 text-xs">{t("estimatedNote")}</p>
      )}
    </div>
  );
}

function ProviderCard({ offer }: { offer: Offer }) {
  const t = useTranslations("Offers");
  const locale = useLocale();
  const price = offer.price
    ? new Intl.NumberFormat(locale, { style: "currency", currency: offer.price.currency }).format(
        offer.price.amount_minor / 100,
      )
    : null;
  const body = (
    <>
      {offer.logo_url ? (
        <Image
          src={offer.logo_url}
          alt=""
          width={48}
          height={48}
          className="size-12 shrink-0 rounded-xl"
        />
      ) : (
        <Monogram name={offer.name} />
      )}
      <span className="min-w-0 flex-1">
        <bdi className="line-clamp-2 font-medium">{offer.name}</bdi>
        {(price || offer.url || offer.partial || offer.estimated) && (
          <span className="text-fg-subtle mt-0.5 flex flex-wrap items-center gap-x-2 text-xs">
            {price && <span className="text-fg-muted">{t("price", { price })}</span>}
            {offer.estimated && <span className="text-fg-muted">{t("estimated")}</span>}
            {offer.partial && <span>{t("partial")}</span>}
            {offer.url && (
              <span className="flex items-center gap-1">
                {t("open")}
                <ExternalIcon className="size-3.5 rtl:-scale-x-100" />
              </span>
            )}
          </span>
        )}
      </span>
    </>
  );

  const className = `glass flex min-h-[4.5rem] items-center gap-3 rounded-2xl p-3${
    offer.estimated ? " border-dashed!" : ""
  }`;
  // Link only to the service itself (its page for this title), never to a listings site.
  if (!offer.url) return <div className={className}>{body}</div>;
  return (
    <a
      href={offer.url}
      target="_blank"
      rel="noopener noreferrer"
      className={`${className} transition hover:bg-white/[0.08] active:scale-[0.98]`}
    >
      {body}
      <span className="sr-only">{t("opensNewTab")}</span>
    </a>
  );
}

/** Stand-in logo for services we have no artwork for (we don't copy their logos). */
function Monogram({ name }: { name: string }) {
  const letters = name.replace(/[^\p{L}\p{N}]/gu, "").slice(0, 2);
  return (
    <span
      aria-hidden="true"
      className="bg-line text-fg flex size-12 shrink-0 items-center justify-center rounded-xl text-sm font-semibold"
    >
      {letters}
    </span>
  );
}
