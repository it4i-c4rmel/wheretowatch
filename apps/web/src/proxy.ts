import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Next.js 16 "proxy" (formerly middleware): sends "/" to /en or /he using the saved
// language cookie, then the browser's Accept-Language, then English.
export default createMiddleware(routing);

export const config = {
  // Skip the FastAPI rewrite (/api), Next internals and files with an extension.
  matcher: ["/((?!api|_next|_vercel|.*\\..*).*)"],
};
