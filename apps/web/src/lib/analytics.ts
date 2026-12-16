import type { components } from "./api/schema";

/**
 * Anonymous usage events (see PLAN.md §3). Nothing is stored on the device and nothing
 * identifies the visitor; the API hashes IP + browser with a salt that changes daily.
 * Browsers that ask not to be tracked (Global Privacy Control or Do Not Track) send
 * nothing. Sending never blocks the page and failures are ignored.
 */
export type AnalyticsEvent = components["schemas"]["EventsRequest"]["events"][number];
export type TitleRef = components["schemas"]["TitleRef"];

export const EVENTS_URL = "/api/v1/events";

type PrivacySignals = { globalPrivacyControl?: boolean; doNotTrack?: string | null };

/** False when the browser sends an opt-out signal (GPC or DNT). */
export function analyticsAllowed(nav: PrivacySignals | undefined): boolean {
  if (!nav) return false;
  return nav.globalPrivacyControl !== true && nav.doNotTrack !== "1";
}

/** Send one event for the page's UI language and country. Safe to call during SSR (no-op). */
export function track(lang: string, country: string, event: AnalyticsEvent): void {
  if (typeof window === "undefined") return;
  const nav = navigator as Navigator & PrivacySignals;
  if (!analyticsAllowed(nav)) return;
  const body = JSON.stringify({ lang, country, events: [event] });
  try {
    // sendBeacon survives the page being closed or left (e.g. a click to a service).
    const blob = new Blob([body], { type: "application/json" });
    if (nav.sendBeacon?.(EVENTS_URL, blob)) return;
    void fetch(EVENTS_URL, {
      method: "POST",
      body,
      headers: { "content-type": "application/json" },
      keepalive: true,
    }).catch(() => undefined);
  } catch {
    // Analytics must never break the page.
  }
}

/** Total offers across the Stream / Rent / Buy / Free groups. */
export function countOffers(offers: Record<string, unknown[] | undefined>): number {
  return Object.values(offers).reduce((n, group) => n + (group?.length ?? 0), 0);
}
