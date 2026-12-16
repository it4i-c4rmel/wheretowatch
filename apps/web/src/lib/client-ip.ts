/**
 * Which visitor made this request, as far as the web tier can tell.
 *
 * Next.js fills `x-forwarded-for` from the socket only when the request has none, so a
 * client talking to Next directly can set it. That's fine in production, where the host
 * platform (Vercel, Cloudflare...) overwrites these headers; when self-hosting Next
 * without such a proxy in front, treat the IP as a hint, not an identity.
 */
const IP_HEADERS = ["cf-connecting-ip", "x-real-ip", "x-forwarded-for"] as const;

/** Geo headers set by CDNs; the API's /v1/geo reads these. */
export const GEO_HEADERS = ["cf-ipcountry", "x-vercel-ip-country", "cloudfront-viewer-country"];

const IP_PATTERN = /^[0-9a-f.:]{2,45}$/i;

export function clientIp(headers: Headers): string | null {
  for (const name of IP_HEADERS) {
    // For a chain "client, proxy1, proxy2" the original client is first.
    const first = headers.get(name)?.split(",")[0]?.trim();
    if (first && IP_PATTERN.test(first)) return first;
  }
  return null;
}

/**
 * Headers to send with a server-side API request on behalf of a visitor: one clean
 * client IP (for the API's rate limit) plus the CDN geo headers (for /v1/geo).
 */
export function forwardedHeaders(incoming: Headers): Record<string, string> {
  const out: Record<string, string> = {};
  const ip = clientIp(incoming);
  if (ip) out["x-forwarded-for"] = ip;
  for (const name of GEO_HEADERS) {
    const value = incoming.get(name);
    if (value) out[name] = value;
  }
  return out;
}
