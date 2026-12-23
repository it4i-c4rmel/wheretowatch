"use client";

import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useState, ViewTransition } from "react";

import { Link } from "@/i18n/navigation";
import type { Trending } from "@/lib/api/client";
import { fetchTrending, MIN_TRENDING_ITEMS } from "@/lib/api/trending";
import { posterTransition } from "@/lib/title";

import { FilmIcon } from "./icons";

type Props = {
  /** Rendered on the server for the page's first country (null if that failed). */
  initial: Trending | null;
  country: string;
  countryName: string;
};

/**
 * "Trending now: Israel": titles visitors in the chosen country looked at lately (anonymous
 * totals from the API). Follows the home page's country pill; hidden when there are too
 * few titles to be meaningful.
 */
export function TrendingRow({ initial, country, countryName }: Props) {
  const t = useTranslations("Home");
  const locale = useLocale();
  const headingId = useId();
  const [loaded, setLoaded] = useState<Trending | null>(initial);
  const data = loaded?.country === country ? loaded : null;

  useEffect(() => {
    if (loaded?.country === country) return;
    const controller = new AbortController();
    void fetchTrending(country, locale, controller.signal).then((result) => {
      if (!controller.signal.aborted) setLoaded(result ?? { country, items: [] });
    });
    return () => controller.abort();
  }, [country, locale, loaded?.country]);

  if (!data || data.items.length < MIN_TRENDING_ITEMS) return null;

  return (
    <section key={country} aria-labelledby={headingId} className="fade mt-14">
      <h2 id={headingId} className="font-display text-2xl sm:text-3xl">
        {t("trending", { country: countryName })}
      </h2>
      <p className="text-fg-subtle mt-1 text-sm">{t("trendingNote")}</p>
      <ol className="-mx-5 mt-3 flex snap-x snap-mandatory scroll-px-5 gap-3 overflow-x-auto px-5 py-2 sm:-mx-8 sm:scroll-px-8 sm:px-8">
        {data.items.map((item) => (
          <li key={`${item.media_type}-${item.id}`} className="w-32 shrink-0 snap-start sm:w-36">
            <Link
              href={{ pathname: `/title/${item.media_type}/${item.id}`, query: { country } }}
              className="group block rounded-2xl outline-offset-4"
              onFocus={(e) => {
                // Browsers don't scroll to a poster that's already partly on screen.
                if (e.currentTarget.matches(":focus-visible")) {
                  e.currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" });
                }
              }}
            >
              {item.poster_url ? (
                <ViewTransition {...posterTransition(item.media_type, item.id)}>
                  <Image
                    src={item.poster_url}
                    alt={t("trendingPoster", { title: item.title })}
                    width={342}
                    height={513}
                    sizes="(min-width: 640px) 9rem, 8rem"
                    className="bg-ink-raised aspect-[2/3] w-full rounded-2xl object-cover shadow-lg shadow-black/40 transition group-hover:opacity-85 group-active:scale-[0.98]"
                  />
                </ViewTransition>
              ) : (
                <span className="glass grid aspect-[2/3] w-full place-items-center rounded-2xl">
                  <FilmIcon className="text-fg-subtle size-6" />
                </span>
              )}
              <p className="mt-2 line-clamp-2 text-sm font-medium">
                <bdi>{item.title}</bdi>
              </p>
              {item.year && <p className="text-fg-subtle text-xs">{item.year}</p>}
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
