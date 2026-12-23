import type { Metadata } from "next";
import Image from "next/image";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type CSSProperties, ViewTransition } from "react";

import { CoverageNote } from "@/components/CoverageNote";
import { ErrorState } from "@/components/ErrorState";
import { Flag, withFlags } from "@/components/Flag";
import { FlagFrame } from "@/components/FlagFrame";
import { MyServicesPicker } from "@/components/MyServicesPicker";
import { OfferTabs } from "@/components/OfferTabs";
import { SearchCombobox } from "@/components/SearchCombobox";
import { TitleCountryPicker } from "@/components/TitleCountryPicker";
import { TitleViewBeacon } from "@/components/TitleViewBeacon";
import type { Locale } from "@/i18n/locales";
import { Link, redirect } from "@/i18n/navigation";
import { countOffers } from "@/lib/analytics";
import { ApiRequestError, type TitleResponse } from "@/lib/api/client";
import { getTitle, resolveCountry } from "@/lib/api/server";
import { shareMetadata, titleCardUrl } from "@/lib/share";
import {
  ambientColors,
  nonEmptyKinds,
  parseTitleParams,
  posterTransition,
  splitRuntime,
} from "@/lib/title";

type Params = { locale: Locale; type: string; id: string };
type Props = {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

/** Loads the title for the country in the URL; null if that fails (page handles it). */
async function load(params: Params, requested: string | null) {
  const parsed = parseTitleParams(params.type, params.id);
  if (!parsed) return null;
  const ctx = await resolveCountry(params.locale, requested);
  try {
    const title = await getTitle(parsed.mediaType, parsed.tmdbId, ctx.country, params.locale);
    return { ctx, title, error: null };
  } catch (err) {
    if (err instanceof ApiRequestError) return { ctx, title: null, error: err };
    throw err;
  }
}

function requestedCountry(searchParams: Record<string, string | string[] | undefined>) {
  const value = searchParams.country;
  return typeof value === "string" ? value : null;
}

export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  const p = await params;
  const loaded = await load(p, requestedCountry(await searchParams)).catch(() => null);
  if (!loaded?.title) return {};
  const { title, ctx } = loaded;
  const t = await getTranslations({ locale: p.locale, namespace: "Title" });
  const countryName = ctx.countries.find((c) => c.code === ctx.country)?.name ?? ctx.country;
  const name = title.year
    ? t("metaTitleYear", { title: title.title, year: title.year })
    : t("metaTitle", { title: title.title });
  const description = t("metaDescription", { title: title.title, country: countryName });
  return {
    title: name,
    description,
    alternates: { canonical: `/${p.locale}/title/${title.media_type}/${title.id}` },
    ...shareMetadata({
      locale: p.locale,
      title: name,
      description,
      type: title.media_type === "movie" ? "video.movie" : "video.tv_show",
      image: titleCardUrl(title.media_type, title.id, p.locale),
      imageAlt: t("poster", { title: title.title }),
      // Keeps the sharer's country: the description names it.
      url: `/${p.locale}/title/${title.media_type}/${title.id}?country=${ctx.country}`,
    }),
  };
}

export default async function TitlePage({ params, searchParams }: Props) {
  const p = await params;
  setRequestLocale(p.locale);
  const requested = requestedCountry(await searchParams);

  const loaded = await load(p, requested);
  if (!loaded) notFound();
  const { ctx, title, error } = loaded;

  // Keep the URL canonical: always an enabled country, upper-case. Unsupported or
  // missing codes are replaced by the saved / detected / default country.
  if (requested !== ctx.country) {
    redirect({
      href: { pathname: `/title/${p.type}/${p.id}`, query: { country: ctx.country } },
      locale: p.locale,
    });
  }

  if (error?.status === 404) notFound();
  if (!title) return <ErrorState code={error?.code ?? "api_error"} />;

  const t = await getTranslations("Title");
  const tSearch = await getTranslations("Search");
  const options = withFlags(ctx.countries);
  const countryName = ctx.countries.find((c) => c.code === ctx.country)?.name ?? ctx.country;
  const [ambient1, ambient2] = ambientColors(title.palette ?? []);
  const titleRef = { media_type: title.media_type, id: title.id };

  return (
    <main className="relative w-full flex-1">
      <TitleViewBeacon
        title={titleRef}
        country={ctx.country}
        available={title.availability.has_offers}
        offersCount={countOffers(title.availability.offers)}
      />
      {ambient1 && (
        <div
          aria-hidden="true"
          className="ambient"
          style={
            {
              "--ambient-1": ambient1,
              "--ambient-2": ambient2 ?? ambient1,
            } as CSSProperties
          }
        />
      )}

      {title.backdrop_url && (
        <div className="backdrop-fade fade pointer-events-none absolute inset-x-0 top-0 -z-10 h-[min(70vh,40rem)] overflow-hidden">
          <Image
            src={title.backdrop_url}
            alt=""
            fill
            preload
            fetchPriority="high"
            // Dimmed and faded, so on phones a smaller file looks the same and shows sooner.
            sizes="(max-width: 640px) 60vw, 100vw"
            className="object-cover opacity-35"
          />
        </div>
      )}

      <div className="mx-auto w-full max-w-5xl px-5 pt-6 pb-16 sm:px-8">
        <div className="max-w-xl">
          <SearchCombobox country={ctx.country} compact />
        </div>

        <section className="mt-10 grid gap-6 sm:mt-16 sm:grid-cols-[minmax(0,13rem)_1fr] sm:gap-10">
          <div className="w-32 sm:w-full">
            {title.poster_url ? (
              <ViewTransition {...posterTransition(title.media_type, title.id)} enter="auto">
                <Image
                  src={title.poster_url}
                  alt={t("poster", { title: title.title })}
                  width={500}
                  height={750}
                  sizes="(min-width: 640px) 13rem, 8rem"
                  preload
                  fetchPriority={title.backdrop_url ? "auto" : "high"}
                  className="aspect-[2/3] w-full rounded-2xl object-cover shadow-2xl shadow-black/60"
                />
              </ViewTransition>
            ) : (
              <div className="glass aspect-[2/3] w-full rounded-2xl" />
            )}
          </div>

          <div className="min-w-0">
            <h1 className="font-display text-[clamp(2.25rem,7vw,4.5rem)] leading-[1.02] tracking-tight text-balance">
              <bdi>{title.title}</bdi>
            </h1>
            {title.original_title !== title.title && (
              <p className="text-fg-muted mt-2">
                <span className="sr-only">{t("originalTitle")}: </span>
                <bdi>{title.original_title}</bdi>
              </p>
            )}
            <Facts title={title} labels={{ movie: tSearch("movie"), tv: tSearch("tv") }} />
            {title.tagline && (
              <p className="tagline font-display text-fg-muted mt-5 text-xl">
                <bdi>{title.tagline}</bdi>
              </p>
            )}
            {title.overview && (
              <p className="text-fg-muted mt-4 max-w-prose text-base leading-relaxed sm:text-lg">
                {title.overview}
              </p>
            )}
          </div>
        </section>

        <section aria-labelledby="where" className="mt-14">
          <div className="mb-5 flex flex-wrap items-center gap-3">
            <h2 id="where" className="font-display text-3xl">
              {t("whereToWatch")}
            </h2>
            <TitleCountryPicker options={options} value={ctx.country} detected={ctx.detected} />
            <MyServicesPicker country={ctx.country} />
          </div>

          {title.availability.has_offers ? (
            <OfferTabs
              key={ctx.country}
              offers={title.availability.offers}
              kinds={nonEmptyKinds(title.availability.offers)}
              context={{ title: titleRef, country: ctx.country }}
            />
          ) : (
            <NoOffers
              title={title}
              countryName={countryName}
              countries={ctx.countries}
              path={`/title/${title.media_type}/${title.id}`}
            />
          )}

          <CoverageNote
            coverage={title.availability.coverage}
            open={!title.availability.has_offers}
          />
          <Attribution />
        </section>
      </div>
    </main>
  );
}

async function Facts({ title, labels }: { title: TitleResponse; labels: Record<string, string> }) {
  const t = await getTranslations("Title");
  const facts: string[] = [labels[title.media_type] ?? title.media_type];
  if (title.year) facts.push(String(title.year));
  if (title.media_type === "tv" && title.number_of_seasons) {
    facts.push(t("seasons", { count: title.number_of_seasons }));
  }
  if (title.runtime_minutes) {
    const { hours, minutes } = splitRuntime(title.runtime_minutes);
    facts.push(hours ? t("runtimeHours", { hours, minutes }) : t("runtimeMinutes", { minutes }));
  }

  return (
    <div className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
      <p className="text-fg-muted flex flex-wrap items-center gap-x-2">
        {facts.map((fact, i) => (
          <span key={fact} className="flex items-center gap-2">
            {i > 0 && <span aria-hidden="true">·</span>}
            {fact}
          </span>
        ))}
      </p>
      {(title.genres ?? []).map((genre) => (
        <span key={genre} className="border-line text-fg-muted rounded-full border px-2.5 py-0.5">
          {genre}
        </span>
      ))}
    </div>
  );
}

async function NoOffers({
  title,
  countryName,
  countries,
  path,
}: {
  title: TitleResponse;
  countryName: string;
  countries: { code: string; name: string }[];
  path: string;
}) {
  const t = await getTranslations("Offers");
  const elsewhere = countries.filter((c) => title.availability.available_in?.includes(c.code));

  return (
    <div className="glass rounded-3xl p-6 sm:p-8">
      <p className="font-display text-2xl">{t("noneTitle", { country: countryName })}</p>
      <p className="text-fg-muted mt-2">{elsewhere.length ? t("noneBody") : t("nowhere")}</p>
      {elsewhere.length > 0 && (
        <div className="mt-5 flex flex-wrap items-center gap-2">
          <span className="text-fg-muted text-sm">{t("elsewhere")}</span>
          {elsewhere.map((c) => (
            <Link
              key={c.code}
              href={{ pathname: path, query: { country: c.code } }}
              replace
              scroll={false}
              className="glass inline-flex min-h-11 items-center gap-2 rounded-full px-3.5 text-sm font-medium transition hover:bg-white/[0.08]"
            >
              <FlagFrame flag={<Flag code={c.code} />} />
              {c.name}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

async function Attribution() {
  const t = await getTranslations("Offers");
  const link = (href: string) => {
    function AttributionLink(chunks: React.ReactNode) {
      return (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="text-fg-muted hover:text-fg underline underline-offset-2"
        >
          {chunks}
        </a>
      );
    }
    return AttributionLink;
  };
  return (
    <p className="text-fg-subtle mt-6 text-xs">
      {t.rich("attribution", {
        justwatch: link("https://www.justwatch.com"),
        tmdb: link("https://www.themoviedb.org"),
      })}
    </p>
  );
}
