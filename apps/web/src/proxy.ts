import { type NextRequest, NextResponse } from "next/server";
import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";
import { clientIp } from "./lib/client-ip";

const intl = createMiddleware(routing);

/**
 * Next.js 16 "proxy" (formerly middleware).
 * - /api/*: passes through to the FastAPI rewrite with one clean `x-forwarded-for`
 *   (the visitor's IP), so the API rate-limits per visitor rather than per web server.
 * - everything else: next-intl sends "/" to /en or /he using the saved language
 *   cookie, then the browser's Accept-Language, then English.
 */
export default function proxy(request: NextRequest) {
  if (request.nextUrl.pathname.startsWith("/api/")) {
    const headers = new Headers(request.headers);
    const ip = clientIp(request.headers);
    if (ip) headers.set("x-forwarded-for", ip);
    else headers.delete("x-forwarded-for");
    return NextResponse.next({ request: { headers } });
  }
  return intl(request);
}

export const config = {
  // Skip Next internals and files with an extension.
  matcher: ["/((?!_next|_vercel|.*\\..*).*)"],
};
