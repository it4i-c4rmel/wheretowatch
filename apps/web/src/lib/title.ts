import type { MediaType, OfferGroups } from "@/lib/api/client";

const MEDIA_TYPES: readonly MediaType[] = ["movie", "tv"];

/** Validates `/title/[type]/[id]` route params. Null means "not a title URL" (404). */
export function parseTitleParams(
  type: string,
  id: string,
): { mediaType: MediaType; tmdbId: number } | null {
  if (!MEDIA_TYPES.includes(type as MediaType)) return null;
  if (!/^[1-9]\d{0,9}$/.test(id)) return null;
  return { mediaType: type as MediaType, tmdbId: Number(id) };
}

/**
 * Props for a <ViewTransition> around a title's poster: the same name on two pages makes
 * the poster travel between them. "none" keeps it still in every other update. Use it at
 * most once per title on a page (names must be unique).
 */
export function posterTransition(mediaType: MediaType, id: number) {
  return { name: `poster-${mediaType}-${id}`, share: "poster", default: "none" } as const;
}

/** Tab order on the title page (PLAN §5). Empty groups are hidden. */
export const OFFER_KINDS = ["stream", "rent", "buy", "free"] as const;
export type OfferKind = (typeof OFFER_KINDS)[number];

export function nonEmptyKinds(offers: OfferGroups): OfferKind[] {
  return OFFER_KINDS.filter((kind) => (offers[kind]?.length ?? 0) > 0);
}

export function splitRuntime(totalMinutes: number): { hours: number; minutes: number } {
  return { hours: Math.floor(totalMinutes / 60), minutes: totalMinutes % 60 };
}

/**
 * Poster colors for the ambient background. Skips near-black and near-white colors
 * (letterbox borders, white title cards) and adds transparency.
 */
export function ambientColors(palette: readonly string[], alpha = 0.22): string[] {
  const alphaHex = Math.round(alpha * 255)
    .toString(16)
    .padStart(2, "0");
  return palette
    .filter((hex) => /^#[0-9a-f]{6}$/i.test(hex))
    .filter((hex) => {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as [
        number,
        number,
        number,
      ];
      const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      return luminance > 0.06 && luminance < 0.9;
    })
    .map((hex) => `${hex}${alphaHex}`);
}
