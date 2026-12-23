"use client";

import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";

import { type TitleRef, track } from "@/lib/analytics";
import type { Offer, OfferGroups } from "@/lib/api/client";
import { mineFirst, preferredKind } from "@/lib/my-services";
import type { OfferKind } from "@/lib/title";

import { CheckIcon, ExternalIcon, PlusIcon } from "./icons";
import { useMyServices } from "./MyServicesProvider";

type Props = {
  offers: OfferGroups;
  /** Non-empty groups, in display order. */
  kinds: OfferKind[];
  /** The title and country shown, for anonymous click counts on service links. */
  context?: { title: TitleRef; country: string };
};

/** Stream · Rent · Buy · Free tabs (WAI-ARIA tabs, arrow keys follow reading direction). */
export function OfferTabs({ offers, kinds, context }: Props) {
  const t = useTranslations("Offers");
  const locale = useLocale();
  const id = useId();
  const { mine } = useMyServices();
  // Order and first tab follow the services the visitor had when the page loaded, so
  // cards don't jump while they tick services on and off.
  const [pinned] = useState(mine);
  const [selected, setSelected] = useState<OfferKind | undefined>(() =>
    preferredKind(kinds, offers, pinned),
  );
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
      <YourServicesSummary offers={offers} kinds={kinds} mine={mine} />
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
        // A new panel per tab, so its cards arrive again.
        key={current}
        role="tabpanel"
        id={`${id}-panel-${current}`}
        aria-labelledby={`${id}-tab-${current}`}
        className="rise-list mt-5 grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 lg:grid-cols-3"
      >
        {mineFirst(offers[current] ?? [], pinned).map((offer) => (
          <ProviderCard
            key={offer.key}
            offer={offer}
            onOpen={
              context &&
              (() =>
                track(locale, context.country, {
                  type: "service_click",
                  title: context.title,
                  offer_key: offer.key,
                  offer_type: current,
                }))
            }
          />
        ))}
      </div>
      {(offers[current] ?? []).some((offer) => offer.estimated) && (
        <p className="text-fg-subtle mt-3 text-xs">{t("estimatedNote")}</p>
      )}
    </div>
  );
}

function ProviderCard({ offer, onOpen }: { offer: Offer; onOpen?: () => void }) {
  const t = useTranslations("Offers");
  const tm = useTranslations("MyServices");
  const locale = useLocale();
  const { mine, toggle } = useMyServices();
  const isMine = mine.includes(offer.key);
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
          unoptimized
          className="size-12 shrink-0 rounded-xl"
        />
      ) : (
        <Monogram name={offer.name} />
      )}
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-2">
          <span className="line-clamp-2 font-medium">
            <bdi>{offer.name}</bdi>
          </span>
          {isMine && (
            <span className="text-accent border-accent/40 shrink-0 rounded-full border px-1.5 text-[0.6875rem] leading-4 font-medium">
              {tm("yours")}
            </span>
          )}
        </span>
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

  const inner = "flex min-w-0 flex-1 items-center gap-3 rounded-xl p-2";
  return (
    <div
      className={`glass flex min-h-[4.5rem] items-center gap-1 rounded-2xl p-1${
        offer.estimated ? " border-dashed!" : ""
      }${isMine ? " ring-accent/50 ring-1" : ""}`}
    >
      {/* Link only to the service itself (its page for this title), never to a listings site. */}
      {offer.url ? (
        <a
          href={offer.url}
          target="_blank"
          rel="noopener noreferrer"
          onClick={onOpen}
          className={`${inner} transition hover:bg-white/[0.06] active:scale-[0.98]`}
        >
          {body}
          <span className="sr-only">{t("opensNewTab")}</span>
        </a>
      ) : (
        <div className={inner}>{body}</div>
      )}
      <button
        type="button"
        onClick={() => toggle(offer.key)}
        aria-pressed={isMine}
        aria-label={tm(isMine ? "remove" : "add", { name: offer.name })}
        title={tm(isMine ? "remove" : "add", { name: offer.name })}
        className={`grid size-11 shrink-0 place-items-center rounded-full transition hover:bg-white/[0.08] ${
          isMine ? "text-accent" : "text-fg-subtle"
        }`}
      >
        {isMine ? <CheckIcon className="size-5" /> : <PlusIcon className="size-5" />}
      </button>
    </div>
  );
}

/** "On your services: Netflix, FreeTV" above the tabs, once the visitor picked some. */
function YourServicesSummary({
  offers,
  kinds,
  mine,
}: {
  offers: OfferGroups;
  kinds: OfferKind[];
  mine: string[];
}) {
  const t = useTranslations("MyServices");
  const locale = useLocale();
  if (mine.length === 0) {
    return <p className="text-fg-subtle mb-4 text-sm">{t("pickHint")}</p>;
  }
  const names = [
    ...new Map(
      kinds
        .flatMap((kind) => offers[kind] ?? [])
        .filter((o) => mine.includes(o.key))
        .map((o) => [o.key, o.name]),
    ).values(),
  ];
  return (
    <p
      className={`mb-4 flex items-center gap-2 text-sm ${names.length ? "text-fg" : "text-fg-muted"}`}
    >
      {names.length > 0 && <CheckIcon className="text-accent size-4 shrink-0" />}
      {names.length
        ? t("onYours", {
            names: new Intl.ListFormat(locale, { type: "conjunction" }).format(names),
          })
        : t("notOnYours")}
    </p>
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
