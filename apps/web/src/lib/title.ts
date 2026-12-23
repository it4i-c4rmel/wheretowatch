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

type Rgb = [number, number, number];
const INK: Rgb = [11, 11, 15]; // --color-ink
/** The brightest a colored page may get with our faintest text (--color-fg-subtle) on it. */
const MAX_GLOW = 0.02;

function luminance(rgb: Rgb): number {
  const [r, g, b] = rgb.map((c) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  }) as Rgb;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/**
 * Poster colors for the ambient background. Skips near-black and near-white colors
 * (letterbox borders, white title cards) and adds transparency: more for bright colors,
 * so text on the page keeps its contrast.
 */
export function ambientColors(palette: readonly string[], maxAlpha = 0.22): string[] {
  return palette.flatMap((hex) => {
    if (!/^#[0-9a-f]{6}$/i.test(hex)) return [];
    const color = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb;
    const [r, g, b] = color;
    const brightness = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    if (brightness <= 0.06 || brightness >= 0.9) return [];
    let alpha = maxAlpha;
    const onPage = () => color.map((c, i) => c * alpha + INK[i]! * (1 - alpha)) as Rgb;
    while (luminance(onPage()) > MAX_GLOW) alpha -= 0.01;
    const alphaHex = Math.round(alpha * 255)
      .toString(16)
      .padStart(2, "0");
    return [`${hex}${alphaHex}`];
  });
}
