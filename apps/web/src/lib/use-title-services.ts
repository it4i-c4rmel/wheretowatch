"use client";

import { useEffect, useState } from "react";

import { fetchTitleServices, type TitleId, titleKey } from "@/lib/api/availability";
import type { TitleService } from "@/lib/api/client";

/** Answers for this browser session, keyed by country + language + title. */
const sessionCache = new Map<string, TitleService[]>();

/**
 * Looks up which services have the given titles (one request for all of them) and returns
 * a getter: `undefined` until known. A failed lookup stays silent, since it's only a hint.
 */
export function useTitleServices(
  titles: readonly TitleId[],
  country: string,
  locale: string,
  enabled: boolean,
): (title: TitleId) => TitleService[] | undefined {
  const [, setAnswered] = useState(0);
  const prefix = `${country}:${locale}:`;
  const missing = enabled
    ? titles
        .map(titleKey)
        .filter((key) => !sessionCache.has(prefix + key))
        .join(",")
    : "";

  useEffect(() => {
    if (!missing) return;
    const controller = new AbortController();
    fetchTitleServices(missing, country, locale, controller.signal)
      .then((answers) => {
        for (const a of answers) sessionCache.set(prefix + titleKey(a), a.services);
        if (!controller.signal.aborted) setAnswered((n) => n + 1);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [missing, country, locale, prefix]);

  return (title) => (enabled ? sessionCache.get(prefix + titleKey(title)) : undefined);
}
