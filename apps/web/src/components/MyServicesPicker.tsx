"use client";

import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";

import { api, type Service } from "@/lib/api/client";
import { mineFirst } from "@/lib/my-services";

import { ChevronDownIcon, CloseIcon, SpinnerIcon } from "./icons";
import { useMyServices } from "./MyServicesProvider";

/** Without a filter, show the most popular services (plus the visitor's own). */
const TOP = 24;

type Load = { state: "idle" | "loading" | "error" } | { state: "ready"; services: Service[] };

const loaded = new Map<string, Service[]>(); // per country + language, for the session

/**
 * "My services" pill and sheet: the visitor ticks the services they have. The list comes
 * from the API for the current country (our Israeli catalog first, then TMDB's order).
 */
export function MyServicesPicker({ country }: { country: string }) {
  const t = useTranslations("MyServices");
  const lang = useLocale();
  const { mine, toggle } = useMyServices();
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [load, setLoad] = useState<Load>({ state: "idle" });
  const [filter, setFilter] = useState("");
  const [showAll, setShowAll] = useState(false);
  // The order is fixed when the sheet opens, so ticking a box doesn't reshuffle the list.
  const [pinned, setPinned] = useState<string[]>([]);

  async function fetchServices() {
    const cacheKey = `${country}:${lang}`;
    const cached = loaded.get(cacheKey);
    if (cached) return setLoad({ state: "ready", services: cached });
    setLoad({ state: "loading" });
    try {
      const { data } = await api.GET("/v1/services", {
        params: { query: { country, lang } },
      });
      if (!data) throw new Error("no data");
      loaded.set(cacheKey, data.services);
      setLoad({ state: "ready", services: data.services });
    } catch {
      setLoad({ state: "error" });
    }
  }

  function open() {
    setFilter("");
    setShowAll(false);
    setPinned(mine);
    dialog.current?.showModal();
    void fetchServices();
  }

  const services = load.state === "ready" ? load.services : [];
  const needle = filter.trim().toLocaleLowerCase();
  let visible: Service[];
  if (needle) {
    visible = services.filter((s) => s.name.toLocaleLowerCase().includes(needle));
  } else if (showAll) {
    visible = services;
  } else {
    const top = new Set(services.slice(0, TOP).map((s) => s.key));
    visible = mineFirst(
      services.filter((s) => top.has(s.key) || pinned.includes(s.key)),
      pinned,
    );
  }

  return (
    <>
      <button
        type="button"
        onClick={open}
        aria-haspopup="dialog"
        className="glass inline-flex min-h-11 items-center gap-2 rounded-full ps-4 pe-2.5 text-sm font-medium transition active:scale-[0.97]"
      >
        <span>{mine.length ? t("buttonCount", { count: mine.length }) : t("button")}</span>
        <ChevronDownIcon className="text-fg-subtle size-4" />
      </button>

      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()}
        className="sheet bg-ink-raised text-fg border-line m-0 mt-auto w-full max-w-none rounded-t-3xl border p-0 sm:m-auto sm:max-w-md sm:rounded-3xl"
      >
        <div className="flex flex-col gap-4 p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
          <div aria-hidden="true" className="bg-line mx-auto h-1 w-10 rounded-full sm:hidden" />
          <div className="flex items-center justify-between">
            <h2 id={titleId} className="font-display text-2xl">
              {t("dialogTitle")}
            </h2>
            <button
              type="button"
              onClick={() => dialog.current?.close()}
              aria-label={t("close")}
              className="text-fg-muted hover:text-fg grid size-11 place-items-center rounded-full"
            >
              <CloseIcon className="size-5" />
            </button>
          </div>
          <p className="text-fg-muted text-sm">{t("hint")}</p>

          {load.state === "ready" && services.length > TOP && (
            <input
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              aria-label={t("filter")}
              placeholder={t("filter")}
              className="border-line placeholder:text-fg-subtle min-h-11 rounded-xl border bg-transparent px-3"
            />
          )}

          {(load.state === "loading" || load.state === "idle") && (
            <p role="status" className="text-fg-muted flex items-center gap-2 py-6 text-sm">
              <SpinnerIcon className="size-4 animate-spin" />
              {t("loading")}
            </p>
          )}
          {load.state === "error" && (
            <div role="alert" className="flex items-center justify-between gap-3 py-4 text-sm">
              <span className="text-fg-muted">{t("error")}</span>
              <button
                type="button"
                onClick={() => void fetchServices()}
                className="border-line min-h-11 rounded-full border px-4"
              >
                {t("retry")}
              </button>
            </div>
          )}

          {load.state === "ready" && (
            <ul className="-mx-2 flex max-h-[50vh] flex-col overflow-y-auto">
              {visible.length === 0 && (
                <li className="text-fg-subtle px-3 py-4 text-sm">{t("none")}</li>
              )}
              {visible.map((s) => {
                const checked = mine.includes(s.key);
                return (
                  <li key={s.key}>
                    <label
                      className={`flex min-h-12 w-full cursor-pointer items-center gap-3 rounded-xl px-3 transition hover:bg-white/5 ${
                        checked ? "bg-white/[0.07]" : ""
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggle(s.key)}
                        className="accent-accent size-5 shrink-0"
                      />
                      {s.logo_url ? (
                        <Image
                          src={s.logo_url}
                          alt=""
                          width={32}
                          height={32}
                          unoptimized
                          className="size-8 shrink-0 rounded-lg"
                        />
                      ) : (
                        <span
                          aria-hidden="true"
                          className="bg-line grid size-8 shrink-0 place-items-center rounded-lg text-xs font-semibold"
                        >
                          {s.name.replace(/[^\p{L}\p{N}]/gu, "").slice(0, 2)}
                        </span>
                      )}
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">
                          <bdi>{s.name}</bdi>
                        </span>
                        {(s.estimated || s.partial) && (
                          <span className="text-fg-subtle block text-xs">
                            {s.estimated ? t("estimated") : t("partial")}
                          </span>
                        )}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}

          <div className="flex items-center justify-between gap-3">
            {load.state === "ready" && !needle && !showAll && services.length > TOP ? (
              <button
                type="button"
                onClick={() => setShowAll(true)}
                className="text-fg-muted hover:text-fg min-h-11 text-sm underline underline-offset-2"
              >
                {t("showAll", { count: services.length })}
              </button>
            ) : (
              <span />
            )}
            <button
              type="button"
              onClick={() => dialog.current?.close()}
              className="bg-fg text-ink min-h-11 rounded-full px-5 text-sm font-medium"
            >
              {t("done")}
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
