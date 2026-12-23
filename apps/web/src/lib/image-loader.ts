/**
 * `next/image` loader: asks TMDB's CDN for the size a screen needs (`/t/p/w1280/x.jpg` ->
 * `/t/p/w780/x.jpg` on phones), never larger than the one the API chose. The widths Next
 * asks for (next.config.ts) are TMDB's own. Other images are used as they are.
 */
const POSTER_WIDTHS = [185, 342, 500, 780];
const BACKDROP_WIDTHS = [780, 1280];

export default function tmdbImageLoader({ src, width }: { src: string; width: number }): string {
  const match = /^(https:\/\/image\.tmdb\.org\/t\/p\/)w(\d+)(\/.+)$/.exec(src);
  if (!match) return src;
  const [, base, size, file] = match;
  const largest = Number(size);
  const widths = largest === 1280 ? BACKDROP_WIDTHS : POSTER_WIDTHS;
  const best = widths.find((w) => w >= width) ?? largest;
  return `${base}w${Math.min(best, largest)}${file}`;
}
