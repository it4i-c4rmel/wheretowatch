# Progress

Read with `PLAN.md` (architecture). Update after every milestone: tick tasks, log decisions, refresh next steps. Newest decisions go at the end of the Decisions table. Phase sections are history: they record what was true when each phase finished (later phases may have replaced details; the Decisions table says when).

## Current status

- **Phase:** 0–6 are done; 7 (launch) is next, starting with a hosting comparison, which the owner put off on 2026-12-23. (Phase 4: Disney+ estimate kept as is, 2026-12-23.)
- **Last updated:** 2026-12-26 (latest commit: "Note that the project is on GitHub")
- **Waiting on the owner:** when to start the hosting comparison. The Disney+ checklist is dropped (the owner can't do it).
- **Blockers:** none. TMDB token is in `.env` (personal, non-commercial developer key; never print or commit it).
- **GitHub:** public at https://github.com/it4i-c4rmel/wheretowatch (since 2026-12-26). CI passed there on the first run. Everything pushed is public, so ask the owner before pushing.
- **New session?** Paste `docs/next-session-prompt.md` (keep it current when the workflow changes).
- **Tests:** API 214 · web 109 · browser 192 (32 tests × en/he × desktop/phone in Chrome + iPhone size in WebKit), all green; lint, typecheck, format and build clean.

### Live data (local Docker Postgres, 2026-12-23)
| Source | Active items | Matched | Manual (by hand) | Unmatched |
|---|---|---|---|---|
| `freetv` | 6,059 | 1,471 | 3 | 4,585 (mostly clips, news and episodes, not TMDB titles) |
| `lev_vod` | 369 | 354 | 0 | 15 (9 genuine ties, e.g. the Hebrew title matches one film and the English another) |
| `cinematheque_vod` | 93 | 76 | 6 (5 set, 1 "not a title") | 11 (lectures, very local titles) |
| `cellcom_tv` (partial) | 737 | 333 | 3 (set) | 401 (mostly small documentaries and ties; no years to tell them apart) |
| `disney_plus` (estimate) | 820 | 820 | — | — |

New matches from the 2026-12-23 sync haven't been checked by hand. Review backlog as of 2026-12-16 (`review list` / `review list --ties`): doubtful matches freetv 233 (almost all without a year), lev 6, cinematheque 2, cellcom_tv 328 (every one is without a year; all checked by hand on 2026-12-16, so only new ones need a look); close calls freetv 45, lev 9, cellcom_tv 35. Manual decisions live only in this database (see Next steps 6).

Good titles for manual checks: *Tatami* `movie/1084066` (FreeTV + Cinematheque ₪19.90 in IL, no TMDB IL offers), *The King's Speech* `movie/45269` (Apple TV + Lev VOD ₪19.90), *Everybody Loves Touda* `movie/1246211` (Cinematheque, Free: priced ₪0 as a pre-premiere), *Love* `movie/1228685` (Cinematheque, linked by hand), *Moonlight* `movie/376867` (Lev, matched by the two-language tie-break; Cellcom tv+ under Stream), *Bluey* `tv/82728` (Cellcom tv+ is its only IL service), *Turning Red* (Disney+ "likely" card), Shtisel in GB (empty state).

## Roadmap

| Phase | Status |
|---|---|
| 0. Foundations | ✅ Done (2026-12-16) |
| 1. Backend core | ✅ Done (2026-12-16) |
| 2. Frontend shell + i18n | ✅ Done (2026-12-16) |
| 3. Core experience | ✅ Done (2026-12-16) |
| 4. Israeli catalog (replaces "Links layer") | ✅ Done (2026-12-16): FreeTV, Lev VOD, Disney+ estimate |
| 4b. My services | ✅ Done (2026-12-16) |
| 4c. Nightly catalog sync | ✅ Done (2026-12-16) |
| 4d. More Israeli sources + matcher review | ✅ Cinematheque VOD ✅, review CLI ✅, Cellcom tv+ ✅; Disney+ estimate kept as is (2026-12-23) |
| 5. Analytics | ✅ Done (2026-12-16) |
| 6. Polish | 🔄 Browser tests ✅, preview images ✅, installable app ✅, motion ✅ |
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
- [x] `GET /v1/titles/{movie|tv}/{id}?country=&lang=`: details, offers grouped stream/rent/buy/free (ads merged into free, de-duplicated, sorted by TMDB priority), TMDB watch-page link (removed in Phase 4), `available_in` (enabled countries only), English overview fallback for Hebrew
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
- [x] Offers: Stream · Rent · Buy · Free tabs (empty ones hidden, WAI-ARIA tabs, arrow keys follow reading direction); provider cards linked to TMDB's watch page for the country (removed in Phase 4); JustWatch/TMDB attribution under the offers
- [x] Empty state: "Not available in {country}" with chips for the enabled countries that have it
- [x] Switching country on a title page replaces the URL (shareable) without scrolling; unsupported/lower-case/missing country → 307 to the canonical URL; unknown titles and malformed URLs → real 404
- [x] API errors shown as translated messages by code, with retry; unexpected errors go to `[locale]/error.tsx`
- [x] Visitor IP: `proxy.ts` sends one clean `x-forwarded-for` on `/api/*`, and server-side API calls forward it plus CDN geo headers, so the API rate-limits per visitor (verified in Docker)
- [x] 63 Vitest tests (27 new): helpers + component tests in jsdom for search, country picker and offer tabs; mutation-checked
- [x] Verified end to end in Docker + browser (390 px and 1280 px, en + he): "הסנדק" → The Godfather → Netflix in IL → switch to US → 5/8/5 offers; Shtisel in GB → empty state with IL/US; no console errors

## Phase 4 — Israeli catalog ✅

Why: TMDB/JustWatch lists 35 providers for Israel but none of the local services (yes, HOT, Sting+, Cellcom TV, Partner TV, Kan, FreeTV), and linking cards to TMDB only sent users to a site doing the same job. So the app now keeps **its own catalog** of Israeli services next to TMDB's data. See PLAN §1.

- [x] Researched every Israeli service for open, permitted catalog data (robots.txt + public endpoints; built on the Eifo project's research): FreeTV and Lev VOD are open JSON APIs; Cinematheque is open HTML (next); Disney+ disallows crawlers (excluded); yes/HOT/Partner/Cellcom are behind logins
- [x] Postgres tables `catalog_sources`, `catalog_items`, `sync_runs` (SQLAlchemy 2 async + asyncpg, Alembic migration `0001_catalog`); the API image runs `alembic upgrade head` on start
- [x] Sync framework (`app/catalog/`): source plugins → runner (upsert by source + external id, deactivate titles that left, refuse when a run loses over half the catalog, every run logged) → CLI `python -m app.catalog sync|match|status`
- [x] `PoliteHttp` client (`app/clients/polite_http.py`): honest User-Agent, robots.txt checked, one request per host at a time, 1 s gap, retries
- [x] TMDB matcher: `search/movie` / `search/tv` in he-IL and en-US; score = title similarity × year agreement; needs ≥ 0.86 and a 0.06 lead over the runner-up, else `unmatched` (stored, not shown); series may be dated by a later season; incremental (only new or changed titles)
- [x] Sources: **FreeTV** (stream; 6,043 titles, 1,476 matched — most of the rest are clips, news items and episodes that aren't TMDB titles) and **Lev VOD** (rent, with price; 368 films, 309 matched; year and price fetched once per film, so the first sync took 19 min and later ones only fetch new films)
- [x] Title API merges catalog offers into `offers` (new `Offer` fields `key`, `source`, `url`, `price`, `partial`; `provider_id` optional; `watch_page_url` removed); catalog countries count for `available_in`; fails open without Postgres
- [x] Web: provider cards no longer link to TMDB; they link only to the service's own page for the title (catalog offers), show the price ("From ₪19.90"), a "Partial catalog" label where relevant, and a monogram when there's no logo; attribution now names the Israeli catalogs too
- [x] Tests: API 105 (23 catalog tests: sync rules, matcher, source parsers, Disney+ estimate, API merge on SQLite, DB-down fail-open); web 65 (OfferTabs tests rewritten for the new link rules + estimate label)
- [x] **Disney+ estimate** (`disney_plus` source, TMDB only): 851 Disney-owned titles on Disney+ in all of GB, DE, FR, ES, PL (1,252 in at least one). Shown as a dashed "Likely available" card with no link and a note explaining the estimate; TMDB's own Disney+ data would replace it. Migration `0002` adds `estimated` and `tmdb_provider_id` to sources; sources now get a `SyncContext` (http, tmdb, known)
- [ ] **Disney+ checklist** (`docs/disney-plus-israel-checklist.md`): 25 estimated titles + 8 controls for the owner to check in the Disney+ app. **Dropped 2026-12-23:** the owner can't do it; the estimate stays as is
- [x] Verified with a real sync into Docker Postgres and in the browser: *Tatami* (no IL offers on TMDB) now shows FreeTV linking to its FreeTV page (he, RTL, 375 px); *The King's Speech* in IL shows Apple TV (plain card) and Lev VOD "From ₪19.90" linking to Lev; Inception in US has no links at all; spot check of 25 non-exact matches: ~23 correct (see Next steps)

## Phase 4b — My services ✅

- [x] `GET /v1/services?country=&lang=`: services a visitor can pick, our catalog's first (FreeTV, Lev, Disney+ estimate), then TMDB's in its per-country display order (IL 38, GB 184, US 339 TMDB entries); a catalog service TMDB also lists appears once, as TMDB's; works without Postgres; 422 for unknown countries
- [x] Saved services: `WTW_SERVICES` cookie (offer keys, validated, max 40, one year), read by the layout and shared by `MyServicesProvider`; never sent to the API
- [x] `MyServicesPicker` (home page next to the country pill, title page next to "Where to watch"): sheet with checkboxes, the top 24 + the visitor's own, filter box and "Show all"; order fixed while open; loading/error/retry
- [x] Title pages: open on the first tab that has one of the visitor's services, list theirs first (order fixed at page load, so cards don't jump), "Yours" badge + accent ring, "On your services: …" / "Not on your services here." summary, and an add/remove toggle on every card
- [x] Fixed mixed-direction names: Latin names in RTL now align with the page (isolation is inline `<bdi>` inside a block)
- [x] Tests: API 109 (4 new for `/v1/services`); web 74 (9 new: cookie parsing, ordering, tab choice, card toggle, picker list/filter/save/retry); mutation-checked
- [x] Verified in Docker + browser (he 375 px, en desktop): tick FreeTV + Netflix on the home page → *Tatami* shows "בשירותים שלך: FreeTV" with the badge; adding Lev VOD from a card on *The King's Speech* updates the button, summary and cookie at once; no console errors

## Phase 4c — Nightly catalog sync ✅

- [x] `python -m app.catalog schedule`: syncs every source nightly at `CATALOG_SYNC_TIME` (default 04:30) in `CATALOG_SYNC_TIMEZONE` (default Asia/Jerusalem), then matches new titles; Saturdays also retry unmatched titles
- [x] Catch-up: on start, syncs at once if any source never succeeded or last succeeded over 20 h ago (laptops are often off at night); waits in 15-minute steps against the wall clock, so a machine that slept past 04:30 runs on wake; a crash or failed source never stops the scheduler (it waits for the next night)
- [x] `python -m app.catalog status`: last run per source (time, ok/FAILED + error), item counts, STALE flag; exit code 1 if anything is stale or failed
- [x] Compose service `catalog-sync` (same image as the API; starts after the API has applied migrations; health check = `status`; restarts unless stopped)
- [x] Tests: API 115 (6 new: time parsing, next run incl. the March DST change, staleness, catch-up + nightly + Saturday retry with a fake clock, crash resilience); mutation-checked
- [x] Verified in Docker: the service starts, sees fresh data and schedules 04:30 without a needless run; a Lev sync inside the container took 15 s (first run: 19 min), `status` exits 0

## Phase 4d — More Israeli sources ✅

- [x] **Cinematheque VOD** (`cinematheque_vod`, rent): robots.txt on cinema.co.il disallows only `/wp-admin`; the ticketing host has none (404). One request for `/vod/` (every film on offer as a card), parsed with the standard library's `html.parser`; VOD cards told apart from cinema screenings by the `-vod` page slug; cards without an order link (retired films) skipped; cut headings rebuilt from the slug. Price from the ticketing system's public JSON (same system as Lev), one request per film, only for films without a stored price. ₪0 → a **free** offer (the lecture's page says "ללא תשלום"). Linked to the film's page on cinema.co.il, not the checkout. Research credit: Eifo
- [x] Real sync (via the scheduler's catch-up): 93 films, 76 matched (82%); all 76 checked by hand against TMDB, all correct; the 17 unmatched are lectures, very local titles, and exact-title ties
- [x] `status` output: the source column fits the longest key
- [x] Tests: API 120 (5 new: card parsing from a trimmed real page, cut titles, metadata line, a page without cards, prices/free/known prices with a fake client); mutation-checked
- [x] Verified in Docker + browser: *Tatami* (he, 375 px) shows a new Rent tab with "סינמטק VOD · החל מ-‏19.90 ₪" linking to its cinema.co.il page; *Everybody Loves Touda* (en, desktop) shows Cinematheque under Free with no price; Cinematheque leads the IL My services list; no console errors
- [x] **Matcher review:** `python -m app.catalog review list [--ties] [--source] [--limit]`, `show <id>`, `ok <id>...`, `set <id> <tmdb id>`, `not-title <id>...`, `clear <id>...`. Decisions are `match_status = manual` (the status already existed and title pages already showed it); syncs no longer reset a manual row when the source renames it or claims another TMDB id. The matcher was split (`search_candidates`, `rank`) so the review shows the same scores it used
- [x] Used for real: the two matches PROGRESS called doubtful (FreeTV "משחק מסוכן" → *Relay*, "לא מושלמת" → *Strife*) are **correct** (FreeTV's own descriptions name Riz Ahmed / Lily James and Asher Keddie's Evelyn Jones) and are confirmed; Cinematheque ties set by country + year: *Dreams*, *Love*, *Sex* (Haugerud, Norway), *Shepherds* (Canada/France), *Redress* (France/Taiwan, TMDB dates it 2025: the top-scoring exact-year candidate, *The Fix*, would have been wrong); the Fellini lecture marked "not a title"; a re-sync kept every decision
- [x] Tests: API 128 (8 new: syncs keep manual rows, the matcher skips them, shown vs hidden, which rows the lists pick, list/show output, `set` checks TMDB, ok/not-title/clear); mutation-checked
- [x] Verified in Docker + browser: *Love* (he, 375 px) and *Redress* (en, desktop) now show Cinematheque ₪19.90 linking to its page; *The Fix* has no Cinematheque offer; no console errors
- [x] **Two-language tie-break:** when the top candidates tie, the matcher accepts the one contender whose titles match both the source's Hebrew and English names (≥ 0.95 each); with no such candidate, or two, it stays unmatched. Only sources with both names benefit (Lev); Hebrew-only sources (FreeTV, Cinematheque) are unchanged
- [x] Re-matched for real (`match --retry-unmatched`, 18 s): 44 new Lev matches, all 44 checked by hand against TMDB and all correct (*The Artist*, *Moonlight*, *Arrival*, *Past Lives*, *Aftersun*, *Cold War*...; year-off ones like *Disobedience* and *Asia* are festival vs release years); Lev matched 309 → 353, close calls 53 → 9
- [x] Tests: API 130 (2 new: ties settled by both languages incl. *The Artist*, *Amy*, *Julieta*; ties kept with one language (*Redress*), two agreeing candidates, or a weak agreeing candidate); 3 mutations caught
- [x] Verified in Docker + browser: *Moonlight* (he, 375 px) and *Past Lives* (en, desktop) now show Lev VOD ₪19.90; no console errors
- [x] **Researched partial sources (2026-12-16):** `yes.co.il` and `stingtv.co.il` answer our honest client with 403, even for robots.txt: they block non-browser clients, so we stop there (same as Kan / Reshet 13). Cellcom's robots.txt allows its TV pages, and its showcase is open
- [x] **Cellcom tv+** (`cellcom_tv`, stream, `partial`): the showcase page "כל התוכן כל הזמן" is a JavaScript app; its public content API (`contentepi.cellcom.co.il`, no robots.txt) names the 7 rails (films, new series, Disney, kids' series, dubbed films, docs, binge series) and a public catalog API (`digital-api.cellcom.co.il/api/TvContent/<rail>/0/<size>/<page>`, no robots.txt) lists each rail (page 0 is a 30-title preview; pages 1.. hold the rail). ~30 requests per sync. Hebrew titles only, no year, price or per-title page (a title opens a pop-up), so cards have no link. "- מדובב" (dubbed) is stripped from titles; descriptions are kept (trimmed) for the review CLI
- [x] Real sync: 735 titles (589 films, 146 series). First match: 345; checked all by hand: 329 right, 16 wrong, **all 16 in the docs rail** (small documentaries named like well-known features: "שלוש עשרה" → *13* (2010), "לימבו" → *Limbo* (2020)...)
- [x] **Documentary rule** in the matcher: a source can tag a title `extra.documentary`; it may then only match a TMDB documentary (genre 99, from the search results' `genre_ids`). Cellcom tags the docs rail. Re-matched: docs went from 25 matches (16 wrong) to 8, all right (*Intelligence Rising* is new); `review set` fixed 3 by hand (*In the Name of the Father*, which the description identifies; *Clarkson's Farm* and the TMZ Reiner special, which TMDB doesn't file as documentaries). Result: 328 matched + 3 manual, all checked
- [x] Attribution names Cellcom tv+ (en + he)
- [x] Tests: API 137 (7 new: rail discovery, entries incl. dubbed/series/inactive, unknown shapes, paging without the preview page + de-duplication + docs tag, documentary rule, genres parsed, `match_pending` keeps docs to docs); 5 mutations caught
- [x] Verified in Docker + browser: *Moonlight* (he, 375 px) shows "סלקום tv+ · קטלוג חלקי" under Stream (no link) and Lev under Rent; *Bluey* (en, desktop) shows Cellcom tv+ as its only IL service; the My services picker leads with Cellcom tv+ (after the browser's 1-hour cache of the list expires); no console errors

## Phase 5 — Analytics ✅

Privacy choices made by the owner before building (2026-12-16): cookieless daily visitor hash, raw events kept 90 days, search text stored normalized and filtered. See PLAN §3.

- [x] **Milestone 1: tables + batched writer + `POST /v1/events`.** Migration `0003_analytics`: `search_events`, `title_views`, `country_changes`, `service_clicks` (no IPs, no cookies; `visitor_hash` from a daily Redis salt; device type from the User-Agent). `app/analytics/privacy.py` (opt-outs: GPC/DNT; bots; query filter drops emails and 6+ digit runs; daily salt; hash), `app/analytics/writer.py` (in-memory queue, batches every 2 s or 200 rows, drops on database errors or a full queue, flushes on shutdown). The endpoint validates country/lang (422), skips opted-out browsers and bots, and always answers 204. Settings `ANALYTICS_ENABLED`, `ANALYTICS_RETENTION_DAYS`
- [x] Tests: API 170 (33 new: query filter cases, device/bot/opt-out, salt per day, hash, writer batches/full queue/outage/stop, endpoint rows, same-visitor hash, GPC/DNT/bot skipped, invalid batches, no database); 2 mutations caught (GPC ignored, query stored unfiltered)
- [x] Verified in Docker: migration applied on start (`alembic check` clean); events posted through the web proxy (`localhost:3000/api/v1/events`) landed with a hashed visitor and `device = mobile`; a GPC request stored nothing; `country=FR` → 422. Test rows deleted
- [x] **Milestone 2: events from the web app.** `src/lib/analytics.ts` sends one event per `navigator.sendBeacon` (fetch with `keepalive` as fallback) to `/api/v1/events`, and nothing when the browser sends GPC or DNT. **Search:** one event per finished search, when a result is picked (with the title) or the box is left (not when the window loses focus), never twice for the same query, nothing under 2 characters. **Title view:** `TitleViewBeacon` on the title page, once per title + country (a country switch counts as a new view; React's dev double-effect guarded). **Country change:** from the `CountryPicker`, with "was the previous country picked for the visitor" (detected/default) until they choose. **Service click:** links on catalog cards (`OfferTabs` gets the title + country as `context`), with the tab's offer type
- [x] Tests: web 85 (11 new: opt-out signals, beacon body, fetch fallback, offer count, search with choice / left once / window blur ignored / too short, country change auto→chosen, one view per title+country, service click); search de-duplication mutation caught
- [x] Verified in Docker + browser: *The King's Speech* (en, desktop): view IL, Lev click (`catalog:lev_vod`, rent), switch to UK (view GB + change IL→GB), a zero-result search; *הסנדק* from the Hebrew home page at 375 px (search with `he-IL` + chosen 238, view, `device = mobile`); all with one daily hash; every beacon 204; no console errors. Test rows and the test `WTW_COUNTRY` cookie removed
- [x] **Milestone 3: rollups, retention, admin stats.** Migration `0004_analytics_rollups` (`analytics_daily`, `title_daily`, `search_daily`). `app/analytics/rollup.py` rolls up finished UTC days (catch-up for missed nights, yesterday always rebuilt, idempotent), then deletes raw events older than 90 days; `catalog-sync` runs it after each nightly sync (failures logged, never stopping the scheduler) and `python -m app.catalog analytics` runs it by hand. `GET /v1/stats/trending` (views + 3 × clicks over 72 h, weighted 1 / 0.5 / 0.25 by day, optional country, titles from cached TMDB details) and `GET /v1/stats/searches` (top and zero-result queries), both behind `X-Admin-Key` = `ANALYTICS_ADMIN_KEY` (else 401 `unauthorized`; 503 `stats_unavailable` without a database). New `ApiError` for coded errors raised from dependencies
- [x] Tests: API 179 (9 new: per-day/title/query rollups with distinct visitors, repeatable + catch-up, retention after rollup, 401 without/wrong/unconfigured key, trending weights + recency + country filter + TMDB failure, search demand and gaps, no database); 2 mutations caught (click weight, yesterday not rebuilt)
- [x] Verified in Docker: migrations applied; events posted through the web proxy; trending for IL in Hebrew listed *נאום המלך* (4.0: a view + a click) above *טאטאמי* (1.0); search stats listed the zero-result query; no key → 401; `python -m app.catalog analytics` ran in `catalog-sync`; `status` still exit 0. Test rows deleted. An admin key was generated into the local `.env`
- [x] **Trending row on the home page** (owner's request, 2026-12-16): public `GET /v1/trending` (cached 10 min, no scores; a title needs ≥ 3 different visitors in 72 h; fails open to an empty list) and `TrendingRow` ("Trending in Israel" / "פופולרי עכשיו בישראל"), poster cards linking to the title in the country, follows the country pill, hidden under 3 titles. Scores refactored so admin and public share them
- [x] Tests: API 183 (4 new: visitor threshold, country filter, TMDB failure left out, no scores, cache, no database, database down, country validation); web 88 (3 new: links carry the country, hidden with too little data, follows the pill without showing another country's titles); 2 mutations caught (threshold 1, stale country)
- [x] Verified in Docker + browser with temporary demo views (deleted afterwards, cache cleared): he 375 px "פופולרי עכשיו בישראל" with 5 posters, RTL scroll, no page overflow; en desktop "Trending in United States" → switch to Israel → Israeli titles; no console errors

## Coverage note ("How complete is this?") ✅

Owner's request (2026-12-16): be upfront about which services we know well, which we only partly see, and which we can't see at all, so visitors check those themselves.

- [x] `countries.yaml` gets `unchecked_services` per country (IL: yes, Sting+, HOT, Partner TV, Kan, Reshet 13, Keshet 12 (mako), each with its homepage, https only); `app/services/coverage.py` builds `availability.coverage` (checked = full catalog sources, partial = partial/estimated sources, unchecked = config) in the UI language, with no database dependency
- [x] Web `CoverageNote` under the offers: a summary line ("Also check yes, Sting+, HOT, and 4 more: we can't see their catalogs. How complete is this?") that opens to the three levels, with links to the partly checked and unchecked services' own sites; opened by default when nothing was found. The empty state now says "Not found on the services we check in {country}" instead of "Not available"
- [x] Tests: API 188 (5 new: Israel's levels, Hebrew names, other countries empty, config-only with https check, title response); web 92 (4 new: summary with "N more", the three levels + links, JustWatch-only countries, Hebrew); 2 mutations caught (estimate treated as checked, summary count)
- [x] Verified in Docker + browser: *Life Is Beautiful* in IL (he, 375 px): "לא מצאנו אותו בשירותים שאנחנו בודקים בישראל", note open, links wrap right-to-left inside the screen; *Tatami* in IL (en, desktop): note closed, opens to the three levels; *Tatami* in GB: JustWatch-only note; no console errors. Page-view rows from the check deleted

## Search results on the visitor's services ✅

- [x] `GET /v1/availability?titles=movie:1,tv:2&country=&lang=` (up to 8 titles): every service that has each title, once, by the cheapest way (stream, free, rent, buy). Same offer merging and `wp:` cache as title pages, one catalog query for all titles. A title TMDB can't answer for is left out (and the response isn't cached); works without Postgres
- [x] Search box: each suggestion found on one of the visitor's services gets a line: "On Netflix" (gold, tick), else "Likely on …", "Rent on …", "Buy on …" (he: "אצלך: …"). Nothing is shown when we didn't find it. Only asked when services are saved; rows keep a fixed height so they don't move when the line arrives; failures stay silent
- [x] Tests: API 201 (13 new), web 104 (12 new); 6 mutations caught
- [x] Verified in Docker + browser: "king's speech" (en, 1280 px) → "Rent on Lev VOD", another result "On Netflix"; "ספיידרמן" (he, 375 px) → Netflix and Disney Plus lines, no overflow; without saved services no lookup is sent; no console errors

## Phase 6 — Polish (done)

- [x] **Browser tests** (Playwright, `pnpm test:e2e` in `apps/web`, about a minute): 20 tests in English and Hebrew, desktop and 375 px phone. They build the web app and run it against the real API on made-up data (`apps/api/tests/e2e_server.py`: fake TMDB, fakeredis, in-memory SQLite with a small Israeli catalog) on ports 3100/8100, so Docker, the real database and TMDB aren't touched. Covered: language redirect + direction, search by keyboard and in Hebrew, trending, offer tabs and links, country switch, empty state, unsupported country, language switch, data outage, 404, My services (search labels, title pages, reload, old Disney+ choice, nothing sent to the API), and automatic accessibility checks (axe, WCAG 2.1 A/AA) of the main screens. Every test also fails on a console error or a request to an outside site. New CI job `e2e`
- [x] **Bug found by them, fixed:** switching language on a title page dropped `?country=`, so a visitor looking at the UK could land on Israel. `LocaleSwitch` now keeps the query
- [x] Planted bugs (wrong arrow direction in Hebrew, country not remembered, low-contrast text, old Disney+ choice ignored) are each caught; a stale trending row is caught by the unit test only
- [x] **Preview images for shared links:** `GET /v1/titles/{type}/{id}/card.jpg?lang=` draws a 1200 × 630 JPEG (poster, title, original title, year, our name, on the poster's own blurred colors; mirrored for Hebrew), about 60–90 KB. Hebrew is put in reading order with `python-bidi`; titles in scripts our fonts lack (e.g. Japanese) are left off the picture. The home page has fixed cards (`public/og/home-{en,he}.jpg`, redrawn with `pnpm og:home`). `src/lib/share.ts` writes the Open Graph / X tags; a shared title keeps the sharer's country
- [x] Verified in Docker with real titles (en + he) and by reading the tags a crawler gets; 13 API tests + 2 browser tests; planted bugs caught (brackets backwards, wrong direction, poster on the wrong side, missing letters, incomplete card cached). **Not checked in WhatsApp itself:** that needs the site online
- [x] **Installable as an app:** `/{en,he}/manifest.webmanifest` (name, language, direction, opens full screen on that language's home page), app icons and favicon (a "W" with the headline's gold dot, drawn by `apps/api/scripts/render_icons.py`), iPhone home-screen icon and name. The site had no icon at all before
- [x] Tests: 2 browser tests (manifest, real icon sizes, Chrome's own installability check); planted faults caught (missing name, wrong iPhone icon). **Not checked on a real phone:** installing needs the site online over HTTPS
- [x] **Motion** (`globals.css`, no library): offer cards arrive one after another when the tab or country changes (not when ticking services), the country and services sheets slide in and out, the search list and "On Netflix" lines ease in, and a trending poster travels to its place on the title page (React `<ViewTransition>`; other browsers just change page). Everything is under half a second; with "reduce motion" nothing moves and spinners stand still
- [x] Tests: 4 browser tests that record what really animates, incl. reduced motion; planted faults caught. Checked mid-movement on the running site (en + he, phone + desktop). The poster transition was only seen in tests: the local site has too few visits for a trending row
- [x] **Rare failed requests fixed:** the web server reuses idle API connections for 5 s and uvicorn dropped them at 5 s, so a request sent at that moment got a 500 (seen once in a browser test). The API now keeps them 65 s (`--timeout-keep-alive` in its Dockerfile). Shown with Next's proxy code on a small stand-in server: 4 of 720 failed before, 0 after. **Keep this at launch:** anything in front of the API needs the same rule (the side that reuses connections must let go first)
- [x] **Accessibility and speed audit** (Lighthouse 13.8 on the Docker site, simulated slow phone, en + he). Before: home 99–100, title 90 for speed, 100 for accessibility, best practices and SEO. After: home 100, title 90–93 (largest picture 3.6 s → 3.1–3.3 s); desktop 98–100
- [x] **Found by our own checks, not by Lighthouse, and fixed:** faint text over bright backdrops and posters (down to about 1:1 on a white picture), no focus ring on the search field and the sheets' filter boxes, focus rings cut off in the country list and trending row, a half-visible trending poster not scrolling into view on focus
- [x] Phones load smaller TMDB pictures (`src/lib/image-loader.ts`); the page's texts sent to the browser leave out four server-only namespaces (`src/i18n/client-messages.ts`); English no longer says "in United Kingdom"
- [x] Tests: `expectReadable` (text against the real pixels behind it), `expectFocusVisible`, and no sideways scroll at 320 px; the checks failed on the old design, and a planted cut-off ring is caught. axe now also runs WCAG 2.2 AA and best-practice rules. **Not checked:** a real screen reader
- [x] **Safari's engine** (Playwright WebKit 27.2, iPhone size): all browser tests also run in it (`en-iphone`, `he-iphone`; once per computer: `pnpm exec playwright install webkit`). Walked through the Docker site in it, en + he. Only difference left: the sheets close at once instead of sliding out (Safari has no `overlay` transition). **Not checked:** a real iPhone (launch list)
- [x] **Bug found by it, fixed (all browsers):** text typed in the search box before the page's code had loaded stayed there but never searched. `SearchCombobox` now picks it up; a test holds the code back and types

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-16 | TMDB as data backbone; deep-link API optional later (superseded: Phase 4 builds our own Israeli catalog instead) | Free, ~150 regions, good Hebrew; deep-link APIs are paid and coverage of IL is unverified |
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
| 2026-12-16 | Provider cards link to TMDB's per-country watch page until Phase 4 (superseded: no TMDB links) | It's the plan's guaranteed fallback link (`link_type: tmdb`) (superseded in Phase 4) |
| 2026-12-16 | `next/image` with `unoptimized` for TMDB images | TMDB's CDN already serves the requested sizes; re-encoding only adds server load |
| 2026-12-16 | Expected API errors render in the page (by code), not via thrown errors | Next hides thrown error details in production, so the error boundary can't tell which message to show |
| 2026-12-16 | Basic poster-palette ambient light added now (near-black/near-white skipped) | Cheap with the palette already in the API; Phase 6 adds transitions and a contrast guard |
| 2026-12-16 | `apps/web/AGENTS.md` (written by `next dev`) is committed | Next regenerates it on every dev run; committing keeps the tree clean |
| 2026-12-16 | Phase 4 changed from "links layer" to "Israeli catalog": we sync open catalogs of Israeli services ourselves | Owner's priority is Israeli coverage (yes/HOT/FreeTV...); TMDB has none of them and no service offers a public API |
| 2026-12-16 | No links to TMDB or JustWatch pages; link only to the service's own page for the title | Owner: sending users to a site that does the same job is odd; no link beats that |
| 2026-12-16 | Dropped `LinkResolver`, `provider_links.yaml` and `/go/{token}` from the plan | Search-URL templates and TMDB pages were the only link sources for TMDB offers; click tracking can return with analytics |
| 2026-12-16 | Sources: public endpoints only, robots.txt respected, no headless browsers or logins | Stay within each site's stated rules; Kan and Reshet 13 block non-browser clients, so they wait |
| 2026-12-16 | Disney+ not scraped | Its robots.txt disallows all crawlers except named search/social bots |
| 2026-12-16 | Disney+ shown as an estimate from TMDB data (Disney-owned + on Disney+ in all 5 reference countries), labeled "likely" | No source has Israeli Disney+ data (TMDB/JustWatch and the Streaming Availability API both lack it); Disney's own titles are on Disney+ almost everywhere; requiring all five countries drops local and regionally licensed titles |
| 2026-12-16 | Nightly sync runs in its own Compose service with an in-process scheduler, not host cron / Task Scheduler | Works the same on Windows, Mac and a server; travels with `docker compose up`; one place for logs |
| 2026-12-16 | Catch up on start when data is over 20 h old; a failed source waits for the next night | Laptops miss 04:30; retrying a broken source in a loop would hammer it |
| 2026-12-16 | "My services" saved in a cookie on the device, no account; never sent to the API | Nothing to sign up for, nothing personal stored server-side; the server still renders the personalized page (no flash) |
| 2026-12-16 | Offer order and default tab follow the services saved at page load, not live ticks | Cards moving under the visitor's finger while they tick is disorienting; the badge and summary update live |
| 2026-12-16 | Picker shows the top 24 services + the visitor's own, with a filter and "Show all" | US has 339 TMDB entries; most visitors want the big few |
| 2026-12-16 | No scraping through the owner's Disney+ subscription | Subscription terms forbid automated access; the owner checks a small sample by hand instead |
| 2026-12-16 | Matcher prefers "unmatched" over a guess (threshold 0.86 + margin 0.06) | A wrong service on a title page misleads; a missing one only under-reports |
| 2026-12-16 | A sync returning under half of the previous catalog changes nothing and is logged as failed | A broken or changed source shouldn't wipe the catalog |
| 2026-12-16 | No logos for catalog services (monogram instead) | We don't copy services' artwork; can add licensed logos later |
| 2026-12-16 | `tzdata` added to the API | Windows and slim Docker images have no time-zone database; Lev's dates are Asia/Jerusalem |
| 2026-12-16 | Catalog reads hit Postgres per title request (no Redis layer) | One indexed lookup; keeps catalog changes visible immediately |
| 2026-12-16 | PLAN.md rewritten to describe the system as built (planned parts marked **Planned**) | Earlier sections still described the dropped links layer; a fresh session must not rebuild it |
| 2026-12-16 | Cinematheque parsed with the standard library (`html.parser`), no parser dependency | One page with a simple, stable card shape; Eifo used selectolax, but a dependency wasn't needed |
| 2026-12-16 | Cinematheque cards link to the film's page on cinema.co.il, not the ticketing checkout | Visitors see the synopsis and trailer first; the page has the same order button |
| 2026-12-16 | A Cinematheque film priced ₪0 is a "free" offer; a price we couldn't read stays "rent" without a price | ₪0 is what the checkout charges (one page confirms "free of charge"); not knowing a price isn't the same as free |
| 2026-12-16 | Manual match decisions are a `match_status` in the catalog table, edited through a CLI, not a file of overrides | The status and its display already existed; a CLI checks TMDB ids and shows candidates; export for deploy is a later step |
| 2026-12-16 | Syncs never change a manual row, even when the source renames the title or names another TMDB id | A person checked it; a source tweak shouldn't silently undo that |
| 2026-12-16 | Review lists use stored scores (score < 0.95 = doubtful; unmatched ≥ 0.86 = close call), no new margin column | A no-year match scores ≤ 0.9, so one threshold covers both; candidates and the runner-up are fetched live when listing |
| 2026-12-16 | No automatic "exact year beats one year off" rule | *Redress* (Cinematheque 2024, TMDB 2025) would have gone to the wrong film; close calls stay for a person, or for the two-language rule below |
| 2026-12-16 | A tie is settled by the one candidate that matches the source's Hebrew **and** English titles; no popularity or exact-year tie-break | Two independent names agreeing is strong evidence (44/44 new matches correct); popularity or "exact year wins" would have picked *The Fix* over *Redress* |
| 2026-12-16 | No English titles for Cinematheque (would need one more request per film) | Hebrew title + year already matched 82%, all correct; the misses are ties that an English title wouldn't settle |
| 2026-12-16 | yes / Sting+ not synced | Their sites answer our honest User-Agent with 403 even for robots.txt; we don't disguise the client |
| 2026-12-16 | Cellcom tv+ is a `partial` stream source from its public showcase, rails discovered from the page | It's the only open, permitted Cellcom data; discovering rails means new ones sync without a code change |
| 2026-12-16 | Cellcom cards have no link | The showcase has no page per title (a pop-up), and linking every card to a page of 700 titles doesn't help the visitor |
| 2026-12-16 | No hand-kept title list for now | Owner's choice after the Cellcom showcase turned out to miss titles (*Avatar: The Last Airbender*); revisit with HOT/Partner |
| 2026-12-16 | A source's documentary may only match a TMDB documentary | Without a year, 16 of 25 Cellcom documentary matches were same-named feature films; the rule removes them and costs only titles TMDB doesn't file as documentaries (fixed by hand) |
| 2026-12-16 | Analytics are cookieless: a visitor is a hash of IP + User-Agent with a random salt that changes daily (kept only in Redis) | Owner's choice: counts unique visitors per day without storing IPs or anything on the device, so no consent banner is planned (Phase 7 legal review to confirm) |
| 2026-12-16 | Raw analytics events are kept 90 days; daily rollups are kept | Owner's choice: enough for trends and data gaps, less stored data |
| 2026-12-16 | Search text is stored only as the normalized query, and not when it has an `@` or 6+ digits or is over 100 characters | Owner's choice: popular and zero-result queries without keeping emails, phone or ID numbers |
| 2026-12-16 | GPC / DNT browsers and bots are not recorded at all | Respect an explicit opt-out; bots would skew trending |
| 2026-12-16 | Events are queued in memory and written in batches by a background task; lost on errors rather than retried | Analytics must never slow down or break a page; a few lost events don't change trends |
| 2026-12-16 | No title/visitor dimension tables and no monthly partitions (yet) | TMDB ids identify titles; cookieless means no visitor rows; a nightly delete by `occurred_at` is enough at this scale |
| 2026-12-16 | The web app sends one event per beacon, no client-side batching | A page sends only a few events; `sendBeacon` already survives leaving the page, and the server batches the writes |
| 2026-12-16 | A search is counted when a result is picked or the box is left, once per query | Counting every debounced request would record prefixes ("inc", "ince"...) as searches |
| 2026-12-16 | Rollups and the retention delete run in `catalog-sync` after the nightly sync, on UTC days | One scheduler already runs nightly with catch-up; UTC days match the visitor salt's rotation |
| 2026-12-16 | Admin stats read raw events (≤ 90 days); rollups are for longer history | Trending must include today; raw events cover any window the endpoints offer |
| 2026-12-16 | Trending weights days 1 / 0.5 / 0.25 over 72 h (not an exponential per event) | Simple, explainable, and portable SQL (SQLite tests, Postgres) |
| 2026-12-16 | Scores and search stats are admin-only (`X-Admin-Key`); visitors see only the public trending row below | Owner-facing numbers; visitors don't need counts |
| 2026-12-16 | Home page "Trending in {country}" row from a public endpoint: titles only, each seen by ≥ 3 different visitors in 72 h, cached 10 min, hidden under 3 titles | Owner asked for it; the visitor minimum keeps one person's viewing off the page and filters noise; the cache keeps the home page fast; the row follows the chosen country (config-driven, not hardcoded to Israel) |
| 2026-12-16 | Title pages show what we check, partly check and can't check per country; the empty state says "not found on the services we check" | Owner: be upfront so visitors check the services we can't see; "not available" claimed more than we know |
| 2026-12-16 | The "not checked" list is config (`countries.yaml`), the "partly checked" list comes from source flags | Adding a service we can't see is a one-line change; partial/estimated is already known per source |
| 2026-12-23 | Disney+ estimate kept as is; the checklist is dropped | Owner's choice. TMDB now lists Disney+ in Israel itself (provider 337, 2,512 titles), and its data already wins per title: checked title by title after that day's sync, it confirms 737 of our 820 estimated titles; the other 83 still show as "Likely available" |
| 2026-12-23 | Search results are marked through a separate batch lookup, not inside `/v1/search`, and it returns every service | Suggestions stay as fast as before; "My services" never leaves the device (the browser does the comparing); only visitors with saved services cause the extra TMDB calls (up to 8 per new search, cached 6 h) |
| 2026-12-23 | An unmarked search result says nothing (no "not on your services") | We can't see every service, so silence is honest; the title page explains coverage |
| 2026-12-23 | A catalog source with a `tmdb_provider_id` uses `tmdb:<id>` as its offer key; the web app reads an old saved `catalog:disney_plus` as `tmdb:337` | Same service, one id: saved Disney+ choices match both TMDB's cards and our "likely" ones, and nobody has to tick it again |
| 2026-12-23 | Browser tests run against the real API with fake TMDB data and an in-memory database, not mocked API responses or the Docker stack | Tests the whole path (web + API + catalog merge) with fixed answers; needs no token in CI and can't touch real data |
| 2026-12-23 | Browser tests use the installed Google Chrome (`channel: "chrome"`), no Playwright browser download | Already on this computer and on GitHub's runners; Safari (WebKit) can be added before launch |
| 2026-12-23 | Preview cards are drawn by the API with Pillow, not by Next's `ImageResponse` | `ImageResponse` doesn't lay out Hebrew and only makes PNGs, which get too large for WhatsApp with a poster in them; the API already handles posters |
| 2026-12-23 | Cards show the title, not services or prices | Apps keep a preview for days, so availability on it would go stale; the link's text names the country |
| 2026-12-23 | Two of the site's fonts (Fraunces, Frank Ruhl Libre; SIL OFL, licences included) are copied into `apps/api/app/assets/fonts` | The API needs font files to draw with |
| 2026-12-23 | One manifest per language with a shared `id` | The app opens in the language it was installed from, and stays one app |
| 2026-12-23 | No service worker (no offline mode) | Not needed to install; the app is useless offline, and a cached copy could show old availability |
| 2026-12-23 | Things move only up or down | Same in Hebrew and English, nothing to mirror |
| 2026-12-23 | Only trending posters travel to the title page, not search results | Two posters of one title on a page can't share a transition name; from search the page crossfades |
| 2026-12-23 | `next/image` uses our own loader that picks one of TMDB's sizes (replaces `unoptimized`) | Phones get smaller pictures, still straight from TMDB's CDN with no server work |
| 2026-12-23 | Contrast is guarded for the worst case (white backdrop, bright poster): solid-looking glass, an earlier backdrop fade, bright poster colors toned down, slightly lighter grey text | Works for any title without analyzing each picture |
| 2026-12-23 | Browser tests also run in WebKit, at iPhone size only | Most Safari visitors will be on iPhones; it's the closest check possible without one |
| 2026-12-26 | The code is public on GitHub; commits use the owner's GitHub private address | Owner's choice, to show in job applications; the old address in this computer's Git settings wasn't theirs |

## Next steps

In order. Each is one milestone: build, test, verify in Docker + browser, update this file, commit.

1. **Disney+ estimate:** decided, kept as is (2026-12-23); don't ask again about the checklist or removing it.
2. **Other Israeli services:** none left that we can sync. yes/Sting+, Kan and Reshet 13 block non-browser clients; HOT and Partner are behind logins. Options are the owner's: ask them for a feed or permission, user reports, or a partnership. Cellcom's showcase is only a sample of its library (e.g. *Avatar: The Last Airbender* is on Cellcom tv+ but not on the showcase; the full library needs a login). A **hand-kept list** (titles the owner has seen on a service, shown as partial) would fill such gaps and suit HOT/Partner too; the owner declined it for now (2026-12-16). Optional cleanup: Cellcom's 35 close calls (`review list --ties --source cellcom_tv`).
3. **Later product options:** group TMDB channel variants ("Netflix Standard with Ads", "… Amazon Channel") under their parent service in the picker and on cards.
4. **Phase 6 polish:** done (2026-12-23). Run `pnpm test:e2e` after each design change and add a test for new flows.
5. **Phase 7 (deploy):** set `ANALYTICS_ADMIN_KEY`; set `NEXT_PUBLIC_SITE_URL` to the public address when building `web` (preview images and links use it), then share a title in WhatsApp to check its card, and install the app on an Android phone and an iPhone; the legal review should confirm the cookieless analytics need no consent banner; manual match decisions (`match_status = manual`) live only in the local database: add a `review export` / `import` (or copy the rows) before moving to a hosted Postgres. the visitor IP is only trustworthy behind a platform that overwrites `X-Forwarded-For` (Vercel, Cloudflare); keep `FORWARDED_ALLOW_IPS` limited to the web tier. Deploy `catalog-sync` next to the API. TMDB's commercial license is needed before any revenue.
