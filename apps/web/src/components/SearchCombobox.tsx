"use client";

import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState, useTransition } from "react";

import { useRouter } from "@/i18n/navigation";
import { track } from "@/lib/analytics";
import { ApiRequestError, type SearchItem } from "@/lib/api/client";
import { MIN_QUERY_LENGTH, searchTitles } from "@/lib/api/search";
import { highlight } from "@/lib/highlight";
import { watchOnMine, type WatchOnMine } from "@/lib/my-services";
import { useTitleServices } from "@/lib/use-title-services";

import { ArrowIcon, CheckIcon, FilmIcon, SearchIcon, SpinnerIcon } from "./icons";
import { useMyServices } from "./MyServicesProvider";

const DEBOUNCE_MS = 250;

/** Results for this browser session, keyed by language + query (back/forward is instant). */
const sessionCache = new Map<string, SearchItem[]>();

type Fetched = { key: string; results: SearchItem[]; error?: string };

type Props = {
  /** Country for the title page link. */
  country: string;
  compact?: boolean;
};

/**
 * Title search with suggestions (WAI-ARIA combobox + listbox). Enter or a click opens the
 * title page in the chosen country. Titles on the visitor's own services say so.
 */
export function SearchCombobox({ country, compact = false }: Props) {
  const t = useTranslations("Search");
  const locale = useLocale();
  const router = useRouter();
  const id = useId();
  const listId = `${id}-list`;
  const inputRef = useRef<HTMLInputElement>(null);
  const [navigating, startNavigation] = useTransition();

  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [fetched, setFetched] = useState<Fetched | null>(null);
  const [activeState, setActiveState] = useState({ key: "", index: -1 });
  // The last search reported to analytics, so one search is counted once.
  const reported = useRef("");

  const trimmed = query.trim();
  const tooShort = trimmed.length < MIN_QUERY_LENGTH;
  const key = `${locale}:${trimmed.toLocaleLowerCase()}`;
  const cached = tooShort ? undefined : sessionCache.get(key);
  const current: Fetched | null = cached
    ? { key, results: cached }
    : fetched?.key === key
      ? fetched
      : null;
  const status = tooShort ? "idle" : !current ? "loading" : current.error ? "error" : "done";
  // While a new query loads, keep showing the previous results (dimmed) instead of flashing.
  const shown = current?.results ?? (status === "loading" ? (fetched?.results ?? []) : []);
  const active = activeState.key === key ? activeState.index : -1;
  const expanded = open && !tooShort;

  const { mine } = useMyServices();
  const servicesFor = useTitleServices(
    current?.results ?? [],
    country,
    locale,
    expanded && mine.length > 0,
  );

  // On a slow connection people type before this code has loaded: pick up what they typed.
  useEffect(() => {
    const input = inputRef.current;
    if (!input?.value) return;
    setQuery(input.value);
    setOpen(document.activeElement === input);
  }, []);

  useEffect(() => {
    if (tooShort || sessionCache.has(key)) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchTitles(trimmed, locale, controller.signal)
        .then((results) => {
          sessionCache.set(key, results);
          setFetched({ key, results });
        })
        .catch((err: unknown) => {
          if (controller.signal.aborted) return;
          const code = err instanceof ApiRequestError ? err.code : "network_error";
          setFetched({ key, results: [], error: code });
        });
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [key, tooShort, trimmed, locale]);

  function setActive(index: number) {
    setActiveState({ key, index });
  }

  /** One anonymous event per finished search: a result picked, or the box left. */
  function report(chosen?: SearchItem) {
    if (status !== "done" || reported.current === key) return;
    reported.current = key;
    track(locale, country, {
      type: "search",
      query: trimmed,
      result_count: shown.length,
      chosen: chosen ? { media_type: chosen.media_type, id: chosen.id } : null,
    });
  }

  function select(item: SearchItem | undefined) {
    if (!item) return;
    report(item);
    setOpen(false);
    inputRef.current?.blur();
    startNavigation(() => {
      router.push({
        pathname: `/title/${item.media_type}/${item.id}`,
        query: { country },
      });
    });
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    const count = status === "done" ? shown.length : 0;
    switch (e.key) {
      case "ArrowDown":
        e.preventDefault();
        setOpen(true);
        if (count) setActive(active + 1 >= count ? 0 : active + 1);
        break;
      case "ArrowUp":
        e.preventDefault();
        setOpen(true);
        if (count) setActive(active <= 0 ? count - 1 : active - 1);
        break;
      case "Escape":
        if (expanded) setOpen(false);
        else setQuery("");
        break;
    }
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (status === "done") select(shown[active >= 0 ? active : 0]);
  }

  const liveMessage =
    status === "loading"
      ? t("searching")
      : status === "error"
        ? t("error")
        : status === "done"
          ? shown.length
            ? t("results", { count: shown.length })
            : t("noResults", { query: trimmed })
          : "";

  return (
    <form role="search" onSubmit={onSubmit} className="relative w-full">
      <div
        className={`glass has-[input:focus-visible]:outline-accent flex items-center gap-3 rounded-2xl ps-4 has-[input:focus-visible]:outline-2 ${compact ? "p-1.5" : "p-2"}`}
      >
        {navigating || status === "loading" ? (
          <SpinnerIcon className="text-fg-subtle size-5 shrink-0" />
        ) : (
          <SearchIcon className="text-fg-subtle size-5 shrink-0" />
        )}
        <label htmlFor={`${id}-input`} className="sr-only">
          {t("label")}
        </label>
        <input
          ref={inputRef}
          id={`${id}-input`}
          type="search"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={expanded}
          aria-controls={listId}
          aria-activedescendant={expanded && active >= 0 ? `${id}-opt-${active}` : undefined}
          dir="auto"
          inputMode="search"
          enterKeyHint="search"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          value={query}
          placeholder={t("placeholder")}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onFocus={(e) => {
            setOpen(true);
            // Phones: lift the field to the top so suggestions aren't under the keyboard.
            if (window.matchMedia("(max-width: 639px)").matches) {
              e.currentTarget.scrollIntoView({ block: "start", behavior: "smooth" });
            }
          }}
          onBlur={() => {
            setOpen(false);
            // Switching to another window or tab isn't leaving the search.
            if (document.hasFocus()) report();
          }}
          onKeyDown={onKeyDown}
          className={`placeholder:text-fg-subtle min-w-0 flex-1 scroll-mt-4 bg-transparent outline-none ${
            compact ? "min-h-10 text-base" : "min-h-11 text-lg"
          }`}
        />
        <button
          type="submit"
          aria-label={t("submit")}
          className={`bg-accent text-ink grid shrink-0 place-items-center rounded-xl transition active:scale-95 ${
            compact ? "size-10" : "size-11"
          }`}
        >
          <ArrowIcon className="size-5 rtl:-scale-x-100" />
        </button>
      </div>

      <p role="status" aria-live="polite" className="sr-only">
        {expanded ? liveMessage : ""}
      </p>

      <ul
        id={listId}
        role="listbox"
        aria-label={t("label")}
        hidden={!expanded}
        className={`rise bg-ink-raised border-line absolute inset-x-0 top-full z-30 mt-2 max-h-[min(65vh,30rem)] overflow-y-auto rounded-2xl border p-1.5 shadow-2xl shadow-black/50 transition-opacity ${
          status === "loading" && shown.length ? "opacity-60" : ""
        }`}
      >
        {status === "loading" && !shown.length && <SkeletonRows />}
        {status === "error" && <li className="text-fg-muted p-3 text-sm">{t("error")}</li>}
        {status === "done" && !shown.length && (
          <li className="text-fg-muted p-3 text-sm">{t("noResults", { query: trimmed })}</li>
        )}
        {shown.map((item, i) => (
          <li
            key={`${item.media_type}-${item.id}`}
            id={`${id}-opt-${i}`}
            role="option"
            aria-selected={i === active}
            onMouseDown={(e) => e.preventDefault()}
            onMouseMove={() => i !== active && setActive(i)}
            onClick={() => select(item)}
            className={`flex cursor-pointer items-center gap-3 rounded-xl p-2 ${
              i === active ? "bg-white/[0.08]" : ""
            }`}
          >
            <Poster item={item} label={t("noPoster")} />
            {/* Room for the "your services" line, so rows don't move when it arrives. */}
            <div className={`min-w-0 flex-1 ${mine.length ? "min-h-[4.375rem]" : ""}`}>
              <p className="truncate font-medium">
                <bdi>
                  {highlight(item.title, trimmed).map((s, j) =>
                    s.match ? (
                      <mark key={j} className="text-accent bg-transparent">
                        {s.text}
                      </mark>
                    ) : (
                      <span key={j}>{s.text}</span>
                    ),
                  )}
                </bdi>
              </p>
              <p className="text-fg-subtle mt-0.5 flex items-center gap-2 text-sm">
                <span className="border-line rounded border px-1.5 text-xs leading-5">
                  {item.media_type === "movie" ? t("movie") : t("tv")}
                </span>
                {item.year && <span>{item.year}</span>}
                {item.original_title !== item.title && (
                  <bdi className="truncate">{item.original_title}</bdi>
                )}
              </p>
              <OnYourServices watch={watchOnMine(servicesFor(item), mine)} />
            </div>
          </li>
        ))}
      </ul>
    </form>
  );
}

const WATCH_LABEL = {
  on: "mineOn",
  likely: "mineLikely",
  rent: "mineRent",
  buy: "mineBuy",
} as const;

/** "On Netflix and FreeTV": shown only when we found it, since silence isn't a "no". */
function OnYourServices({ watch }: { watch: WatchOnMine | null }) {
  const t = useTranslations("Search");
  const locale = useLocale();
  if (!watch) return null;
  const names = new Intl.ListFormat(locale, { type: "conjunction" }).format(watch.names);
  return (
    <p
      className={`fade mt-0.5 flex items-center gap-1 text-sm ${
        watch.how === "on" ? "text-accent" : "text-fg-muted"
      }`}
    >
      {watch.how === "on" && <CheckIcon className="size-4 shrink-0" />}
      <span className="truncate">{t(WATCH_LABEL[watch.how], { names })}</span>
    </p>
  );
}

function Poster({ item, label }: { item: SearchItem; label: string }) {
  if (!item.poster_url) {
    return (
      <span
        role="img"
        aria-label={label}
        className="bg-ink border-line grid h-[60px] w-10 shrink-0 place-items-center rounded-md border"
      >
        <FilmIcon className="text-fg-subtle size-4" />
      </span>
    );
  }
  return (
    <Image
      src={item.poster_url}
      alt=""
      width={40}
      height={60}
      unoptimized
      className="bg-ink h-[60px] w-10 shrink-0 rounded-md object-cover"
    />
  );
}

function SkeletonRows() {
  return (
    <>
      {[0, 1, 2].map((i) => (
        <li key={i} aria-hidden="true" className="flex items-center gap-3 p-2">
          <span className="h-[60px] w-10 shrink-0 animate-pulse rounded-md bg-white/[0.06]" />
          <span className="flex-1 space-y-2">
            <span className="block h-4 w-2/3 animate-pulse rounded bg-white/[0.06]" />
            <span className="block h-3 w-1/3 animate-pulse rounded bg-white/[0.06]" />
          </span>
        </li>
      ))}
    </>
  );
}
