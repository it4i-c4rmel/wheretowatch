"use client";

import { useLocale } from "next-intl";
import { useEffect, useRef } from "react";

import { type TitleRef, track } from "@/lib/analytics";

type Props = { title: TitleRef; country: string; available: boolean; offersCount: number };

/** Records one anonymous title view per title + country shown (renders nothing). */
export function TitleViewBeacon({ title, country, available, offersCount }: Props) {
  const lang = useLocale();
  const sent = useRef("");
  const { media_type, id } = title;

  useEffect(() => {
    const key = `${lang}:${media_type}:${id}:${country}`;
    if (sent.current === key) return; // React may run effects twice in development
    sent.current = key;
    track(lang, country, {
      type: "title_view",
      title: { media_type, id },
      available,
      offers_count: offersCount,
    });
  }, [lang, media_type, id, country, available, offersCount]);

  return null;
}
