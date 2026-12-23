"use client";

import { useLocale, useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";

import { track } from "@/lib/analytics";
import { rememberCountry } from "@/lib/country";

import type { CountryOption } from "./Flag";
import { FlagFrame } from "./FlagFrame";
import { CheckIcon, ChevronDownIcon, CloseIcon } from "./icons";

/** Above this many countries the sheet gets a filter box (config-driven, not hardcoded). */
const FILTER_THRESHOLD = 6;

type Props = {
  options: CountryOption[];
  value: string;
  detected: string | null;
  onChange: (code: string) => void;
  pending?: boolean;
};

/**
 * Country pill that opens a bottom sheet (mobile) / centered panel (desktop). Uses a
 * native modal <dialog>: focus trap, Escape and inert background come for free.
 */
export function CountryPicker({ options, value, detected, onChange, pending = false }: Props) {
  const t = useTranslations("Country");
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [filter, setFilter] = useState("");
  const locale = useLocale();
  // Until the visitor picks one, the country was chosen for them (detected or default).
  const [autoChosen, setAutoChosen] = useState(detected !== null);

  const current = options.find((o) => o.code === value) ?? options[0];
  const needle = filter.trim().toLocaleLowerCase();
  const visible = needle
    ? options.filter((o) =>
        [o.name, o.english_name, o.code].some((s) => s.toLocaleLowerCase().includes(needle)),
      )
    : options;

  function open() {
    setFilter("");
    dialog.current?.showModal();
  }

  function choose(code: string) {
    dialog.current?.close();
    if (code === value) return;
    rememberCountry(code);
    track(locale, code, { type: "country_change", from_country: value, auto_detected: autoChosen });
    setAutoChosen(false);
    onChange(code);
  }

  if (!current) return null;

  return (
    <>
      <button
        type="button"
        onClick={open}
        aria-haspopup="dialog"
        aria-label={t("change", { country: current.name })}
        className={`glass inline-flex min-h-11 items-center gap-2 rounded-full ps-3 pe-2.5 text-sm font-medium transition active:scale-[0.97] ${
          pending ? "opacity-60" : ""
        }`}
      >
        <FlagFrame flag={current.flag} />
        <span>{current.name}</span>
        <ChevronDownIcon className="text-fg-subtle size-4" />
      </button>

      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()}
        className="sheet bg-ink-raised text-fg border-line m-0 mt-auto w-full max-w-none rounded-t-3xl border p-0 sm:m-auto sm:max-w-sm sm:rounded-3xl"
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

          {options.length > FILTER_THRESHOLD && (
            <input
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              aria-label={t("filter")}
              placeholder={t("filter")}
              className="border-line placeholder:text-fg-subtle min-h-11 rounded-xl border bg-transparent px-3"
            />
          )}

          <ul className="-mx-2 flex max-h-[50vh] flex-col overflow-y-auto">
            {visible.map((o) => {
              const selected = o.code === value;
              return (
                <li key={o.code}>
                  <button
                    type="button"
                    onClick={() => choose(o.code)}
                    aria-current={selected ? "true" : undefined}
                    autoFocus={selected}
                    className={`flex min-h-12 w-full items-center gap-3 rounded-xl px-3 text-start -outline-offset-2 transition hover:bg-white/5 ${
                      selected ? "bg-white/[0.07]" : ""
                    }`}
                  >
                    <FlagFrame flag={o.flag} size="lg" />
                    <span className="flex-1">{o.name}</span>
                    {o.code === detected && (
                      <span className="text-fg-subtle border-line rounded-full border px-2 py-0.5 text-xs">
                        {t("detected")}
                      </span>
                    )}
                    {selected && <CheckIcon className="text-accent size-5" />}
                  </button>
                </li>
              );
            })}
          </ul>

          <p className="text-fg-subtle text-sm">{t("comingSoon")}</p>
        </div>
      </dialog>
    </>
  );
}
