"use client";

import { useTransition } from "react";

import { usePathname, useRouter } from "@/i18n/navigation";

import { CountryPicker } from "./CountryPicker";
import type { CountryOption } from "./Flag";

type Props = { options: CountryOption[]; value: string; detected: string | null };

/**
 * On a title page the country lives in the URL (`?country=IL`), so links are shareable.
 * Switching replaces the URL; the API already has every country's offers cached.
 */
export function TitleCountryPicker({ options, value, detected }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  return (
    <CountryPicker
      options={options}
      value={value}
      detected={detected}
      pending={pending}
      onChange={(code) =>
        startTransition(() => {
          router.replace({ pathname, query: { country: code } }, { scroll: false });
        })
      }
    />
  );
}
