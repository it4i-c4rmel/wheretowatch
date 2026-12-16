import * as Flags from "country-flag-icons/react/3x2";
import type { ReactNode } from "react";

import type { Country } from "@/lib/api/client";

type FlagComponent = (props: { className?: string; "aria-hidden"?: boolean }) => ReactNode;
const FLAGS = Flags as unknown as Record<string, FlagComponent | undefined>;

/**
 * A country's flag as inline SVG (Windows doesn't render flag emoji). Server component:
 * the whole flag set stays on the server; pages pass rendered flags to client components.
 * Fills its parent, so size it with the wrapper.
 */
export function Flag({ code }: { code: string }) {
  const Svg = FLAGS[code.toUpperCase()];
  if (!Svg) return <span aria-hidden="true" className="bg-line block size-full" />;
  return <Svg aria-hidden className="block size-full object-cover" />;
}

export type CountryOption = Country & { flag: ReactNode };

/** Attaches a rendered flag to each country, for passing to client components. */
export function withFlags(countries: Country[]): CountryOption[] {
  return countries.map((c) => ({ ...c, flag: <Flag code={c.code} /> }));
}
