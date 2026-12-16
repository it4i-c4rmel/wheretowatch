"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import type { Trending } from "@/lib/api/client";

import { CountryPicker } from "./CountryPicker";
import type { CountryOption } from "./Flag";
import { MyServicesPicker } from "./MyServicesPicker";
import { SearchCombobox } from "./SearchCombobox";
import { TrendingRow } from "./TrendingRow";

type Props = {
  countries: CountryOption[];
  initialCountry: string;
  detected: string | null;
  initialTrending: Trending | null;
};

/** Home page search: the country pill and the search box share the chosen country. */
export function HomeSearch({ countries, initialCountry, detected, initialTrending }: Props) {
  const t = useTranslations("Country");
  const [country, setCountry] = useState(initialCountry);
  const countryName = countries.find((c) => c.code === country)?.name ?? country;

  return (
    <>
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
      <TrendingRow initial={initialTrending} country={country} countryName={countryName} />
    </>
  );
}
