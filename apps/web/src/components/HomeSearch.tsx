"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CountryPicker } from "./CountryPicker";
import type { CountryOption } from "./Flag";
import { MyServicesPicker } from "./MyServicesPicker";
import { SearchCombobox } from "./SearchCombobox";

type Props = { countries: CountryOption[]; initialCountry: string; detected: string | null };

/** Home page search: the country pill and the search box share the chosen country. */
export function HomeSearch({ countries, initialCountry, detected }: Props) {
  const t = useTranslations("Country");
  const [country, setCountry] = useState(initialCountry);

  return (
    <div className="mt-10 flex max-w-2xl flex-col gap-3">
      <SearchCombobox country={country} />
      <div className="text-fg-muted flex flex-wrap items-center gap-2 text-sm">
        <span>{t("label")}</span>
        <CountryPicker
          options={countries}
          value={country}
          detected={detected}
          onChange={setCountry}
        />
        <MyServicesPicker country={country} />
      </div>
    </div>
  );
}
