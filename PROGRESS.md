# Progress

Read with `PLAN.md`. Update after every milestone: tick tasks, log decisions, refresh next steps.

## Current status

- **Phase:** 3 — Core experience ✅ done; next is Phase 4 (links layer)
- **Last updated:** 2026-12-16
- **Blockers:** none. TMDB token is in `.env` (personal, non-commercial developer key).

## Roadmap

| Phase | Status |
|---|---|
| 0. Foundations | ✅ Done (2026-12-16) |
| 1. Backend core | ✅ Done (2026-12-16) |
| 2. Frontend shell + i18n | ✅ Done (2026-12-16) |
| 3. Core experience | ✅ Done (2026-12-16) |
| 4. Links layer | ⏳ |
| 5. Analytics | ⏳ |
| 6. Polish | ⏳ |
| 7. Launch | ⏳ |

## Phase 0 — Foundations ✅

- [x] Monorepo: `apps/api` (FastAPI, uv) and `apps/web` (Next.js, pnpm)
- [x] API `/health`, Settings from env/.env, CORS, pytest + ruff
- [x] Web placeholder page that shows API status; `/api/*` rewrite to FastAPI; standalone build
- [x] Dockerfiles (non-root users), `docker-compose.yml` with Postgres 16, Redis 7, health checks
- [x] `.env.example`, `.gitignore`, `.gitattributes` (LF), `.editorconfig`, CI workflow, README
- [x] Verified: `docker compose up --build` → all 4 services up; web shows "API online"; API reaches Postgres and Redis by service name

## Phase 1 — Backend core ✅

- [x] Country registry `app/config/countries.yaml` (IL, US, GB) validated on startup; `default` US, `locale_defaults` he → IL
- [x] TMDB client: bearer auth, 5 s timeout, 2 retries on 429/5xx/network errors (honors Retry-After ≤ 2 s), typed errors; image downloads never send the token
- [x] Redis cache: JSON, `wtw:v1:` prefix, TTLs per PLAN, stampede lock, fails open when Redis is down
- [x] `GET /v1/search`: Hebrew detection → he-IL, niqqud/geresh cleanup, grouping key for cache, movies + TV only, max 8, w92 posters
- [x] `GET /v1/titles/{movie|tv}/{id}?country=&lang=`: details, offers grouped stream/rent/buy/free (ads merged into free, de-duplicated, sorted by TMDB priority), TMDB watch-page link, `available_in` (enabled countries only), English overview fallback for Hebrew
- [x] `GET /v1/countries` (names from TMDB regions, localized; falls back to codes if TMDB is down) and `GET /v1/geo` (CF / Vercel / CloudFront headers)
- [x] Poster palette: Pillow median-cut, 3 distinct dominant colors, cached 30 days, best effort
- [x] Rate limit: 120/min per client on `/v1/*`, Redis fixed window, hashed IP keys, fails open, `Retry-After` + `X-RateLimit-*` headers
- [x] 82 tests (unit, endpoint, contract) on fakeredis and a mock TMDB transport; ruff clean; verified in Docker against real Redis
- [x] Live check against real TMDB: "Inception" and "הסנדק" searches, Inception offers for IL/US/GB, Hebrew title page, Game of Thrones, localized countries, 404 for unknown titles
- [x] Real TMDB responses recorded in `tests/fixtures/recorded/` (`scripts/record_fixtures.py`) with contract tests; hand-written scenario fixtures kept for edge cases
- [x] Fixed from live data: TV runtime falls back to the last episode (TMDB's `episode_run_time` is often empty); provider names trimmed

## Phase 2 — Frontend shell + i18n ✅

- [x] `next-intl` routing with `/en` and `/he` (`localePrefix: always`); locale registry `src/i18n/locales.ts` (dir, TMDB language, native name)
- [x] `src/proxy.ts` (Next 16's middleware) picks the locale: `NEXT_LOCALE` cookie → `Accept-Language` → `en`; skips `/api` and static files
- [x] `app/[locale]/layout.tsx` renders `<html lang dir>`, metadata with `hreflang` alternates; localized 404 for unknown paths
- [x] Messages `messages/{en,he}.json` (ICU, rich text); `t()` keys type-checked against `en.json`
- [x] Tailwind v4 design tokens (`globals.css` `@theme`): ink `#0B0B0F`, accent gold, glass utility with solid fallback, ambient gradient layer, film grain, reduced-motion
- [x] Fonts via `next/font`: Fraunces + Frank Ruhl Libre (display), Inter + Heebo (UI), paired per role so each script gets its face
- [x] Shell: header with logo + `EN | עב` switch (keeps the page, remembers the choice), home hero with a visual-only search bar, footer with JustWatch/TMDB attribution
- [x] Logical-property enforcement in `pnpm lint`: ESLint rule `logical/no-physical-classes` (className + `cn/clsx/cva/twMerge`) and `scripts/check-logical-css.mjs` for CSS
- [x] OpenAPI types: `apps/api/scripts/export_openapi.py` → `apps/web/openapi.json` → `pnpm gen:api` → `src/lib/api/schema.ts`; typed `openapi-fetch` client in `src/lib/api/client.ts`; CI fails if either file is stale
- [x] Vitest (36 tests): locale registry, message parity (keys, placeholders, tags), lint rule (ESLint RuleTester), CSS check, API client
- [x] Verified in Docker + browser: `/` redirects by cookie / Accept-Language; `/en` LTR and `/he` RTL mirror correctly at 375 px and 1280 px; switcher sets the cookie; no console errors

## Phase 3 — Core experience ✅

- [x] Search autocomplete (`SearchCombobox`): 250 ms debounce, 2+ characters, stale requests aborted, session cache, up to 8 suggestions with poster, highlighted match, year, Movie/TV badge and original title; WAI-ARIA combobox (arrows, Enter, Escape, live result count); spinner while the title page loads
- [x] Country picker (`CountryPicker`): pill with SVG flag → native modal `<dialog>` (bottom sheet on phones, panel on desktop), "Detected" badge, "More countries coming soon"; filter box appears automatically above 6 countries; choice saved in the `WTW_COUNTRY` cookie
- [x] Country resolution on the server (`src/lib/api/server.ts`): URL `?country=` → cookie → `/v1/geo` → registry default; the list always comes from `/v1/countries`
- [x] Title page `/[locale]/title/{movie|tv}/{id}?country=XX`: SSR, backdrop + poster, localized title with original title, year / runtime / seasons, genres, tagline, overview; poster-palette ambient light; SEO metadata + Open Graph
- [x] Offers: Stream · Rent · Buy · Free tabs (empty ones hidden, WAI-ARIA tabs, arrow keys follow reading direction); provider cards link to TMDB's watch page for the country until Phase 4; JustWatch/TMDB attribution under the offers
- [x] Empty state: "Not available in {country}" with chips for the enabled countries that have it
- [x] Switching country on a title page replaces the URL (shareable) without scrolling; unsupported/lower-case/missing country → 307 to the canonical URL; unknown titles and malformed URLs → real 404
- [x] API errors shown as translated messages by code, with retry; unexpected errors go to `[locale]/error.tsx`
- [x] Visitor IP: `proxy.ts` sends one clean `x-forwarded-for` on `/api/*`, and server-side API calls forward it plus CDN geo headers, so the API rate-limits per visitor (verified in Docker)
- [x] 63 Vitest tests (27 new): helpers + component tests in jsdom for search, country picker and offer tabs; mutation-checked
- [x] Verified end to end in Docker + browser (390 px and 1280 px, en + he): "הסנדק" → The Godfather → Netflix in IL → switch to US → 5/8/5 offers; Shtisel in GB → empty state with IL/US; no console errors

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-16 | TMDB as data backbone; deep-link API optional later (Phase 4) | Free, ~150 regions, good Hebrew; deep-link APIs are paid and coverage of IL is unverified |
| 2026-12-16 | MVP countries limited to IL, US, GB, config-driven | Leaner MVP; expanding is a YAML change |
| 2026-12-16 | Next.js 16.5.1 (not 15) | Current stable; 16.5.2 was newer than pnpm's minimum release age, so we chose not to bypass the policy |
| 2026-12-16 | Node 26 LTS everywhere (local, CI, Docker) | Matches the installed LTS; Node 25+ dropped corepack, so pnpm is installed via npm locally |
| 2026-12-16 | ESLint 9, TypeScript ~6.0 | Peer-dependency limits of Next's lint plugins / config |
| 2026-12-16 | `httpx2` for the API test client | Starlette deprecated `httpx` in its TestClient |
| 2026-12-16 | Web app is a standalone pnpm project (no workspace) | Simpler Docker builds; shared packages can come later if needed |
| 2026-12-16 | `httpx2` for the TMDB client too; tests mock it with `httpx2.MockTransport` (no respx) | respx only supports `httpx`; one HTTP library is simpler |
| 2026-12-16 | Country names come from TMDB `watch/providers/regions` | Localized names and the TMDB-support check in one cached call |
| 2026-12-16 | Overview falls back to English when the Hebrew one is empty | Many titles lack Hebrew synopses; English beats a blank page |
| 2026-12-16 | `available_in` and `/countries` only ever list enabled countries | Keeps the MVP's IL/US/GB scope consistent everywhere |
| 2026-12-16 | Stampede protection via a short Redis lock (waiters poll up to 3 s, then fetch themselves) | Matches PLAN; never blocks a request for long |
| 2026-12-16 | Validation errors keep FastAPI's 422 `detail` shape; upstream errors use `{"error": {code, message}}` | Standard tooling understands 422; the web app translates upstream errors by code |
| 2026-12-16 | TMDB key registered as personal / non-commercial (free developer plan) | Owner's choice; a revenue-generating launch needs TMDB's commercial license first (Phase 7) |
| 2026-12-16 | Two fixture sets: hand-written scenarios + recorded real responses | Scenarios test edge cases deliberately; recordings catch drift from TMDB's real shapes |
| 2026-12-16 | Root `app/layout.tsx` is a pass-through; `<html>` lives in `app/[locale]/layout.tsx` | `lang`/`dir` must come from the URL locale; next-intl's recommended setup |
| 2026-12-16 | Locale cookie only remembers an explicit switch; first visit uses Accept-Language | No guessing beyond what the browser tells us |
| 2026-12-16 | Logical-property lint is a small local ESLint rule + a CSS script, not a third-party plugin | Few dependencies; exact Tailwind v4 class names; tested with RuleTester |
| 2026-12-16 | Generated `openapi.json` and `schema.ts` are committed; CI checks they're current | Web builds don't need the API running; drift between API and web types fails CI |
| 2026-12-16 | `openapi-fetch` for API calls | Typed paths/params/responses from the generated schema, ~6 kB |
| 2026-12-16 | next-intl's optional build scripts (`@swc/core`, `@parcel/watcher`) are denied in `pnpm-workspace.yaml` | Only used by its message extractor, which we don't use; fewer install scripts |
| 2026-12-16 | No cmdk / Radix / TanStack Query: own combobox, native `<dialog>`, a session `Map` cache | Three small components didn't justify three dependencies; native dialog gives focus trap and Escape for free |
| 2026-12-16 | Title URLs carry the country (`?country=IL`); the cookie only sets the default | Shared links show the same offers; the URL stays canonical through redirects |
| 2026-12-16 | No `loading.tsx` on the title page | Streaming commits a 200 before the page can redirect or 404; the search box's spinner covers the wait |
| 2026-12-16 | Flags from `country-flag-icons`, rendered on the server and passed to client components | Works for any configured country without shipping the whole flag set to the browser |
| 2026-12-16 | Provider cards link to TMDB's per-country watch page until Phase 4 | It's the plan's guaranteed fallback link (`link_type: tmdb`) |
| 2026-12-16 | `next/image` with `unoptimized` for TMDB images | TMDB's CDN already serves the requested sizes; re-encoding only adds server load |
| 2026-12-16 | Expected API errors render in the page (by code), not via thrown errors | Next hides thrown error details in production, so the error boundary can't tell which message to show |
| 2026-12-16 | Basic poster-palette ambient light added now (near-black/near-white skipped) | Cheap with the palette already in the API; Phase 6 adds transitions and a contrast guard |
| 2026-12-16 | `apps/web/AGENTS.md` (written by `next dev`) is committed | Next regenerates it on every dev run; committing keeps the tree clean |

## Next steps

1. **Up next — Phase 4 (links layer):** `LinkResolver` chain, `provider_links.yaml` (IL/US/GB providers), `GET /go/{token}` redirect with click logging; add a per-offer `link`/`link_type` to the API's `Offer`, regenerate types (`export_openapi.py`, `pnpm gen:api`), and point `ProviderCard` at it.
2. Later polish (Phase 6), seen in live data: GB lists channel variants as separate streams ("Netflix Standard with Ads", "HBO Max Amazon Channel"), which could be collapsed; English copy says "in United Kingdom" (TMDB names have no article) — consider rephrasing; only send each page's message namespaces to the client.
3. Testing gap: PLAN's Playwright end-to-end suite (en + he, mobile + desktop) isn't set up yet; the flow was verified by hand. Add it before Phase 7.
4. Phase 7 (deploy): the visitor IP is only trustworthy behind a platform that overwrites `X-Forwarded-For` (Vercel, Cloudflare). If Next is ever exposed directly, clients can choose their rate-limit bucket. Keep `FORWARDED_ALLOW_IPS` limited to the web tier in production.
