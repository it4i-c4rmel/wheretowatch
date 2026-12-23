/**
 * "My services": the streaming services a visitor has, saved in a cookie on their
 * device (no account, never sent to the API). Keys are the API's `Offer.key` values:
 * `tmdb:<provider id>`, or `catalog:<source>` for a service TMDB doesn't know.
 */

export const SERVICES_COOKIE = "WTW_SERVICES";
export const MAX_SERVICES = 40;
const ONE_YEAR_SECONDS = 60 * 60 * 24 * 365;
const KEY = /^(tmdb:\d{1,7}|catalog:[a-z0-9_]{1,40})$/;

/** Services saved under an id we no longer use: our Disney+ estimate now shares TMDB's. */
const RENAMED: Readonly<Record<string, string>> = { "catalog:disney_plus": "tmdb:337" };

/** Cookie value -> valid, unique, current keys (anything else is dropped). */
export function parseServices(value: string | null | undefined): string[] {
  if (!value) return [];
  let decoded: string;
  try {
    decoded = decodeURIComponent(value);
  } catch {
    return [];
  }
  const keys = decoded
    .split(",")
    .filter((key) => KEY.test(key))
    .map((key) => RENAMED[key] ?? key);
  return [...new Set(keys)].slice(0, MAX_SERVICES);
}

export function serializeServices(keys: readonly string[]): string {
  return encodeURIComponent(keys.join(","));
}

/** Adds the key if missing, removes it if present. */
export function toggleService(keys: readonly string[], key: string): string[] {
  if (!KEY.test(key)) return [...keys];
  return keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key].slice(-MAX_SERVICES);
}

export function saveServices(keys: readonly string[]) {
  document.cookie = keys.length
    ? `${SERVICES_COOKIE}=${serializeServices(keys)}; Path=/; Max-Age=${ONE_YEAR_SECONDS}; SameSite=Lax`
    : `${SERVICES_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax`;
}

/** The visitor's services first, everything else in its original order. */
export function mineFirst<T extends { key: string }>(
  items: readonly T[],
  mine: readonly string[],
): T[] {
  return [
    ...items.filter((i) => mine.includes(i.key)),
    ...items.filter((i) => !mine.includes(i.key)),
  ];
}

/** The first offer group that has one of the visitor's services, else the first group. */
export function preferredKind<K extends string>(
  kinds: readonly K[],
  offers: Partial<Record<K, readonly { key: string }[]>>,
  mine: readonly string[],
): K | undefined {
  return kinds.find((kind) => offers[kind]?.some((o) => mine.includes(o.key))) ?? kinds[0];
}

type ServiceHit = {
  key: string;
  name: string;
  offer_type: "stream" | "free" | "rent" | "buy";
  estimated: boolean;
};
export type WatchOnMine = { how: "on" | "likely" | "rent" | "buy"; names: string[] };

/**
 * The best way to watch a title on the visitor's own services, or null. Included or free
 * beats an estimate ("likely"), which beats paying to rent, then to buy.
 */
export function watchOnMine(
  services: readonly ServiceHit[] | undefined,
  mine: readonly string[],
): WatchOnMine | null {
  const hits = { on: [], likely: [], rent: [], buy: [] } as Record<WatchOnMine["how"], string[]>;
  for (const s of services ?? []) {
    if (!mine.includes(s.key)) continue;
    const paid = s.offer_type === "rent" || s.offer_type === "buy" ? s.offer_type : null;
    hits[s.estimated ? "likely" : (paid ?? "on")].push(s.name);
  }
  const how = (["on", "likely", "rent", "buy"] as const).find((h) => hits[h].length > 0);
  return how ? { how, names: hits[how] } : null;
}
