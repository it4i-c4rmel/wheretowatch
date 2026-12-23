# WhereToWatch: Architecture & Design Plan

> Living document: the architecture as built, plus what's planned (marked **Planned**). Change it when a decision changes, and log the change in `PROGRESS.md` under "Decisions". Status and next steps live in `PROGRESS.md`.

## Context
WhereToWatch is a mobile-first web app. A user searches a movie or show, picks a country, and sees every service where it can be streamed, rented, bought or watched free there. English (LTR) and Hebrew (RTL), dark editorial "cinematic" look. The backend is Python (FastAPI), the frontend Next.js.

**Focus: Israel.** TMDB/JustWatch covers the big international services but none of Israel's own (FreeTV, Lev, yes, HOT, Cellcom, Partner, Kan). Adding those, from their own public catalogs, is what makes the app more than a copy of TMDB.

**MVP countries: Israel (IL), United States (US), United Kingdom (ISO code `GB`).** Countries are config-driven (§2), so adding one is a YAML entry with no code change.

---

## 1. Data Sources & Linking

### Evaluation (researched 2026-12)
| Source | What it gives | Links | Cost / terms | Verdict |
|---|---|---|---|---|
| **TMDB API v3** | Search, metadata, images, per-country availability for ~150 regions (data from JustWatch; one `watch/providers` call covers every country) | Only TMDB's own watch page | Free for non-commercial use (our key is personal/non-commercial); commercial license needed before revenue. JustWatch attribution **mandatory** | ✅ Backbone |
| **Israeli services' own catalogs** | Titles, often prices and the title's page on the service | ✅ The service's own page | Public pages / JSON only, `robots.txt` respected | ✅ Our catalog layer (below) |
| **Streaming Availability API** (Movie of the Night) | ~70 countries incl. Israel, but **no Disney+ in its Israel list**; free tier 1,000 requests/month; caching and commercial use allowed | Deep links | Attribution required | ❌ Not useful for IL gaps |
| **Watchmode API** | ~54 countries; Israel coverage unconfirmed | Deep links | Paid, small free tier | Not evaluated further |
| **JustWatch** | Best coverage | Yes | No public API (partner deals only) | ❌ |

### Decision: TMDB backbone plus our own Israeli catalog
1. **TMDB is the source of truth** for search, autocomplete, metadata, images, and availability in every country it covers.
2. **Our catalog layer** (`apps/api/app/catalog/`) syncs Israeli services' public catalogs into Postgres (`catalog_items`):
   - A **source** is a small plugin (`app/catalog/sources/*.py`) with metadata (`SourceInfo`: key, names, country, website, `partial`, `estimated`, `tmdb_provider_id`) and `fetch(ctx: SyncContext)`, returning `CatalogEntry`s (external id, type, Hebrew/English title, year, the title's page on the service, price, optionally a known TMDB id).
   - The **sync runner** upserts entries by `(source, external_id)`, deactivates titles a source stopped listing, records every run in `sync_runs`, and refuses to deactivate anything when a run returns under half of the previous catalog (a sign the source changed, not that titles left).
   - The **matcher** links each item to a TMDB id via `search/movie` or `search/tv` in he-IL and en-US, scoring title similarity × year agreement (a series may be dated by a later season). It accepts only a confident, unambiguous best candidate (≥ 0.86 with a 0.06 lead). A tie is settled only when the source gives both a Hebrew and an English title and exactly one contender's titles match both (≥ 0.95 each): a famous film carries its Israeli release title on TMDB, a same-named obscure one usually doesn't. A title a source lists as a **documentary** (`extra.documentary`) may only match a TMDB documentary (genre 99): small documentaries often share a name with a well-known feature, and without a year nothing else tells them apart. Everything else stays `unmatched` (stored, not shown). A wrong service on a page is worse than a missing one.
   - **Review by hand** (`python -m app.catalog review list|show|ok|set|not-title|clear`): lists doubtful automatic matches (score < 0.95, which includes every match without a year) and close calls (unmatched, best candidate ≥ 0.86 but tied), each with TMDB's top candidates. A decision is stored as `match_status = manual` (with a TMDB id: shown; without: "not a title", hidden); the matcher and syncs never change it. `set` checks the TMDB id exists first.
   - **Rules for sources:** public, unauthenticated endpoints only; `robots.txt` respected (checked by `app/clients/polite_http.py`); an honest User-Agent; one request per host at a time with a 1 s gap; no headless browsers to get past bot protection; never a subscriber login (including the owner's own subscriptions).
   - **Sources today:**
     | Source | Kind | How | Status |
     |---|---|---|---|
     | FreeTV (`freetv`) | stream | Public JSON API of its web app | ✅ ~6,000 titles, ~1,500 matched (the rest are mostly clips/episodes) |
     | Lev VOD (`lev_vod`) | rent, with price | Ticketing system's JSON API | ✅ ~370 films, ~310 matched, ₪19.90 |
     | Disney+ (`disney_plus`) | stream, **estimated** | Inferred from TMDB only: Disney-owned titles that TMDB lists on Disney+ in all of GB, DE, FR, ES, PL | ✅ ~850 titles; kept as is (owner, 2026-12-23); TMDB now lists Disney+ in Israel and confirms ~740 of ~820 |
     | Cinematheque VOD (`cinematheque_vod`) | rent, with price (free when priced ₪0) | Public `/vod/` page (HTML, standard-library parser) + the ticketing system's public price JSON per film | ✅ ~93 films, ~76 matched, mostly ₪19.90 |
     | Cellcom tv+ (`cellcom_tv`) | stream, **partial** | Public showcase page ("כל התוכן כל הזמן"): its content API names the rails, a public catalog API lists each rail's titles (Hebrew title, film/series, description; no year, price or title page, so no link) | ✅ ~735 titles, ~330 matched; documentaries rail tagged |
     | yes / Sting+ | — | `yes.co.il` and `stingtv.co.il` answer our client with 403, even for robots.txt (checked 2026-12-16) | Ask them, or skip |
     | HOT, Partner | — | Behind logins: manual curation, user reports or a partnership | Open question |
     | Kan, Reshet 13 | — | Block non-browser clients; we won't get around it | Ask them, or skip |
   - Disney+ is estimated because its `robots.txt` disallows crawlers and, when it was built, no data provider covered it in Israel (TMDB does since 2026-12-23 or earlier). Estimated sources set `SourceInfo.estimated`: their offers say "Likely available", have no link, and give way to TMDB's own data if TMDB ever lists the service there.
   - The research on these endpoints builds on the open-source Eifo project (github.com/barakbl/eifo, MIT), credited in each source module.
3. **The title API merges both** into one `Offer` list per group: `key` (`tmdb:<provider_id>`, also for a catalog source with a `tmdb_provider_id`, else `catalog:<source>`), `source` (`tmdb`/`catalog`), optional `provider_id`, `name`, `logo_url`, `url`, `price` (`amount_minor`, `currency`), `partial`, `estimated`. Catalog offers count for `has_offers` and `available_in`. Catalog reads fail open: if Postgres is down, TMDB data is still served.
4. **Links go only to the service itself.** A card links when we know the title's page on that service (catalog sources provide it). We never link to TMDB's or JustWatch's pages (that sends users to a site doing the same job). TMDB-sourced cards have no link; estimated ones neither.
5. **Syncs run nightly** from the `catalog-sync` Compose service (`python -m app.catalog schedule`): 04:30 Israel time (`CATALOG_SYNC_TIME`, `CATALOG_SYNC_TIMEZONE`); on start it catches up if any source's last success is over 20 h old; it waits in 15-minute wall-clock steps (survives sleep); Saturdays it also retries unmatched titles; a failed source waits for the next night. `python -m app.catalog status` shows each source's last run and exits 1 if one is stale or failed (the service's health check).

(Superseded in Phase 4: the original `LinkResolver` chain, `provider_links.yaml` search-URL templates, the TMDB watch-page fallback and the `/go/{token}` click redirect. Click tracking may return with analytics, for catalog links only.)

---

## 2. Tech Stack & System Architecture

### Stack
- **Backend:** Python 3.12, FastAPI, Pydantic v2 + pydantic-settings, `httpx2` (async HTTP, retries), `redis-py` asyncio, SQLAlchemy 2 async + `asyncpg`, Alembic, Pillow (poster palettes), PyYAML, `tzdata`. Own small rate limiter (Redis, per visitor IP). Managed with `uv`; tested with pytest + anyio, `httpx2.MockTransport` serving TMDB-shaped fixtures, fakeredis, and in-memory SQLite (`aiosqlite`) for the catalog.
- **Frontend:** Next.js 16 (App Router) + TypeScript ~6.0 on Node 26 with pnpm; React 19; `next-intl` 4; Tailwind CSS 4 (logical properties only); `openapi-fetch` with types generated by `openapi-typescript` from FastAPI's OpenAPI spec; `country-flag-icons` (SVG). Deliberately **no** cmdk / Radix / TanStack Query / Framer Motion: own ARIA combobox, native `<dialog>` sheets, a session `Map` cache. Tests: Vitest + Testing Library (jsdom).
- **Data stores:** PostgreSQL 16 (catalog, analytics events), Redis 7 (cache, rate limits).
- **Infra:** Docker Compose (postgres, redis, api, catalog-sync, web); GitHub Actions CI (`.github/workflows/ci.yml`: API lint/format/tests + OpenAPI freshness; web lint/typecheck/format/tests + types freshness + build; browser tests; `docker compose build`).
- **Deploy (Planned, Phase 7):** web on Vercel, API + catalog-sync on Fly.io/Render (Docker), Neon/Supabase Postgres, Upstash Redis.

### Country registry (MVP: IL, US, GB)
- `apps/api/app/config/countries.yaml` is the single source of truth: `default` (US), `locale_defaults` (`he: IL`), and `countries` with `code` + `enabled` (+ optional `unchecked_services`: name_en, name_he, https url).
- `/v1/countries` returns enabled countries intersected with TMDB's regions, named in the UI language (from TMDB's region list). The frontend never hardcodes the list.
- Every endpoint that takes `country` validates it against the registry (422 otherwise), via `CountryDep`.
- **Country choice order (web):** URL `?country=` → `WTW_COUNTRY` cookie → `/v1/geo` (CDN header, falling back to the locale default, then `default`). Title URLs always carry a valid country.
- Catalog sources declare their own country (all IL today).

### Request flow
```
Browser ──> Next.js (SSR, i18n, locale routing in proxy.ts)
  │           │ pages: src/lib/api/server.ts (forwards visitor IP + geo headers)
  │           ▼
  └─ /api/* ─> rewrite ─> FastAPI ──> Redis cache ──miss──> TMDB
                            │
                            └─> Postgres (catalog: offers, services)  ◀── catalog-sync (nightly)
                                                                           ├─ Israeli sources (PoliteHttp)
                                                                           └─ TMDB (matching, Disney+ estimate)
```

### API surface (v1)
- `GET /health`: liveness.
- `GET /v1/search?q=&lang=&page=`: autocomplete items (id, media_type, title, original_title, year, poster). Hebrew queries search TMDB in he-IL.
- `GET /v1/titles/{media_type}/{id}?lang=&country=`: details, `palette`, `availability` (`country`, `has_offers`, `offers {stream, rent, buy, free}`, `available_in`), `attribution`.
- `GET /v1/titles/{media_type}/{id}/card.jpg?lang=`: the preview picture for shared links (1200 × 630 JPEG, `app/services/card.py`; not cached in Redis, `Cache-Control` 7 days, `no-store` if the poster didn't load).
- `GET /v1/availability?titles=movie:1,tv:2&country=&lang=`: which services have each of up to 8 titles (key, name, cheapest offer type, estimated), for marking search results. Never told which services the visitor has.
- `GET /v1/countries?lang=`: enabled countries with names, plus `default`.
- `GET /v1/geo?lang=`: detected country and the country to preselect.
- `GET /v1/services?country=&lang=`: services a visitor can mark as theirs: our catalog's for that country first, then TMDB's in its per-country display order (a catalog estimate TMDB also lists appears once).
- `POST /v1/events`: anonymous usage events (§3), always 204.
- `GET /v1/trending?country=&lang=&limit=`: public trending titles for the home page (§3).
- `GET /v1/stats/trending`, `GET /v1/stats/searches`: admin only (`X-Admin-Key`), §3.
- Errors: `{"error": {"code", "message"}}` with stable codes; request validation keeps FastAPI's 422 `detail`.

### Caching (Redis, prefix `wtw:v1:`, fail-open)
| Data | Key | TTL |
|---|---|---|
| Autocomplete | `s:{language}:{page}:{normalized_q}` | 24h |
| Title details | `t:{type}:{id}:{language}` | 7d |
| Watch providers (all countries, one TMDB call) | `wp:{type}:{id}` | 6h |
| Regions (country names) | `regions:{language}` | 7d |
| Provider list per country | `providers:{type}:{country}:{language}` | 24h |
| Poster palette | `pal:{poster_path}` | 30d |

- Catalog offers are read from Postgres per request (indexed lookup), not cached, so syncs show up immediately.
- Cache misses are protected against stampedes with a short Redis lock. Responses carry `Cache-Control`. If Redis is down, the API serves uncached.
- Client: 250 ms debounce, ≥ 2 characters, stale requests aborted, session cache.

### Project structure
```
docker-compose.yml        postgres, redis, api, catalog-sync, web
apps/api/
  app/main.py             create_app(settings, tmdb_transport=, redis=, db_engine=)
  app/config/countries.yaml
  app/core/               config, countries, i18n, cache, deps, errors, rate_limit
  app/clients/            tmdb.py (only TMDB caller), polite_http.py (catalog syncs)
  app/services/           search, titles (TMDB + catalog merge), availability (batch, for search results), countries (+ geo), providers (/v1/services), events, stats, palette
  app/catalog/            base, runner, matcher, review (manual decisions), repository, scheduler, __main__ (CLI), sources/{freetv,lev,cinematheque,cellcom,disney_plus}
  app/analytics/          privacy (daily visitor hash, opt-outs, query filter), writer (batched inserts), rollup (nightly)
  app/db/                 models (catalog_sources, catalog_items, sync_runs; analytics events), session
  app/schemas/api.py      public API contract
  app/routers/            health, v1
  migrations/             Alembic (0001_catalog, 0002_estimated_sources, 0003_analytics, 0004_analytics_rollups)
  scripts/                export_openapi.py, record_fixtures.py
  tests/                  pytest; fixtures/ (hand-written) and fixtures/recorded/ (real TMDB)
apps/web/
  src/proxy.ts            locale routing; clean x-forwarded-for on /api/*
  src/app/[locale]/       layout (html lang/dir, MyServicesProvider), page (home), title/[type]/[id]/page, error
  src/components/         SearchCombobox, HomeSearch, CountryPicker, TitleCountryPicker, MyServicesPicker,
                          MyServicesProvider, OfferTabs, Flag/FlagFrame, ErrorState, LocaleSwitch, SiteHeader/Footer
  src/lib/                country, my-services, client-ip, title, highlight;  api/{schema (generated), client, server, search}
  src/i18n/               locales, routing, request, navigation
  messages/{en,he}.json   all UI text
docs/                     disney-plus-israel-checklist.md (dropped, not in use), next-session-prompt.md
```

---

## 3. Database

### Catalog (built, Phase 4)
- `catalog_sources(key PK, name_en, name_he, country, website_url, partial, estimated, tmdb_provider_id, last_sync_at, last_sync_ok)`: upserted from each source's `SourceInfo` on sync.
- `catalog_items(id, source_key FK, external_id, media_type, offer_type, title_he, title_en, year, url, price_minor, currency, extra JSON, active, first_seen_at, last_seen_at, match_status ('pending'|'matched'|'unmatched'|'manual'), tmdb_id, match_score, matched_at)`; UNIQUE(source_key, external_id); index (media_type, tmdb_id).
- `sync_runs(id, source_key FK, started_at, finished_at, ok, fetched, created, updated, deactivated, error)`.
- Migrations: Alembic in `apps/api/migrations/`; the API container runs `alembic upgrade head` on start.

### Analytics (Phase 5, built)
Anonymous and append-only. Privacy choices are the owner's (2026-12-16): **cookieless**, raw events kept **90 days**, search text stored only **normalized and filtered**.
- **Visitor:** no cookie and no IP stored. `visitor_hash = sha256(daily salt | IP | User-Agent)[:16]`; the salt is random, kept only in Redis (`wtw:v1:analytics:salt:<date>`, expires after 2 days), so hashes count unique visitors per day and can't link days. Without Redis the hash is null. Because nothing is stored on the device and no one is identifiable, no consent banner is planned (to be confirmed in the Phase 7 legal review).
- **Not recorded at all:** browsers sending Global Privacy Control (`Sec-GPC: 1`) or Do Not Track (`DNT: 1`), and bot/headless User-Agents. "My services" is never collected.
- **Ingest:** `POST /v1/events` (≤ 20 events per batch, validated; `country`/`lang` checked against the registries; always 204). Rows go to an in-memory queue (`app/analytics/writer.py`) that a background task writes in batches every 2 s (or at 200 rows); a database error drops the batch, a full queue (10,000) drops new events. Responses never wait on the database.
- **Tables** (`migrations/0003_analytics`), each with `occurred_at` (server time), `visitor_hash`, `ui_locale`, `country_code`, `device` (mobile/tablet/desktop from the User-Agent):
  - `search_events(query_norm, query_language, result_count, chosen_media_type, chosen_tmdb_id)`: one per finished search. `query_norm` is the grouping key (`query_key`), null when the text looks personal (an `@`, a run of 6+ digits) or is over 100 characters.
  - `title_views(media_type, tmdb_id, available, offers_count)`
  - `country_changes(from_code, was_auto_detected)` (`country_code` is the new country)
  - `service_clicks(media_type, tmdb_id, offer_key, offer_type)`: only for links we show (catalog services).
  - No title or visitor dimension tables: TMDB ids are enough, and names come from the cached TMDB details.
- **Web (`src/lib/analytics.ts`):** one event per `navigator.sendBeacon` (fetch `keepalive` fallback), nothing under GPC/DNT. Search: when a result is picked or the box is left, once per query. Title view: `TitleViewBeacon`, once per title + country. Country change: from `CountryPicker`. Service click: catalog card links in `OfferTabs`.
- **Nightly maintenance** (`app/analytics/rollup.py`, run by `catalog-sync` after the catalog sync, or by hand: `python -m app.catalog analytics`): rolls up every finished UTC day that has raw events and no rollup (yesterday is always rebuilt; re-running replaces a day's rows) into `analytics_daily` (visitors, searches, zero-result searches, views, clicks, country changes), `title_daily` (per title + country: views, clicks, visitors) and `search_daily` (per normalized query + language: searches, zero results; filtered queries aren't listed). Then deletes raw events older than `ANALYTICS_RETENTION_DAYS` (90) whole days. Rollups are kept. A failure is logged and never stops the catalog scheduler.
- **Admin stats** (header `X-Admin-Key` = `ANALYTICS_ADMIN_KEY`; unset key → always 401; no database → 503 `stats_unavailable`), read from raw events so today counts:
  - `GET /v1/stats/trending?country=&lang=&limit=`: score = views + 3 × clicks over 72 h, weighted 1 / 0.5 / 0.25 for the last 24 h / the day before / the day before that; titles and posters from cached TMDB details (null if TMDB fails).
  - `GET /v1/stats/searches?days=&limit=`: totals, most searched queries and queries that most often found nothing (data gaps).
- **Public trending row** (home page, "Trending in {country}"): `GET /v1/trending?country=&lang=&limit=` (public, no scores, cached 10 min in Redis as `trend:{country}:{language}:{limit}`, `Cache-Control` 5 min). Same score as the admin view, but a title needs views from **≥ 3 different visitors** (daily hashes) in the window, so no single visitor's viewing shows up; titles TMDB can't name are left out; empty without a database or on errors. The web row (`TrendingRow`, inside `HomeSearch`) gets the first country's data from the server, refetches when the pill changes, and stays hidden below 3 titles.
- No monthly partitions for now: at this scale an `occurred_at` index and a nightly delete are enough.

---

## 4. i18n & RTL/LTR

- Locale-prefixed routes `/en/...` and `/he/...` (`next-intl`, `localePrefix: always`), one registry in `src/i18n/locales.ts` (`en` ltr / TMDB `en-US`; `he` rtl / TMDB `he-IL`). Adding a language: a registry entry plus `messages/xx.json` (keys must match across locales; a test checks it).
- `<html lang dir>` comes from `app/[locale]/layout.tsx`. First visit uses `Accept-Language`; the locale cookie only remembers an explicit switch.
- **Logical CSS properties only** (`ms-`, `pe-`, `start-`, `text-start`, `inset-inline`), enforced by a local ESLint rule plus a CSS check (`pnpm lint`). Directional icons flip with `rtl:-scale-x-100`.
- **Mixed-direction text:** names and titles in inline `<bdi>` (or `dir="auto"`) inside blocks that follow the page direction, so Latin names align with Hebrew ones in RTL.
- Fonts: Fraunces + Frank Ruhl Libre (display), Inter + Heebo (UI), via `next/font`, per-script subsets.
- Country names come from TMDB's region list in the UI language. Prices and lists use `Intl.NumberFormat` / `Intl.ListFormat`.
- **Search:** a query containing Hebrew searches TMDB in he-IL, otherwise in the UI's TMDB language. Queries are normalized (NFKC, lowercase, collapse whitespace, strip niqqud and geresh variants) for cache keys and (later) analytics. Python source writes non-ASCII as `\N{...}` escapes.

---

## 5. UI/UX

### Visual direction: "Midnight Cinema, editorial"
- Near-black base, oversized serif headline ("Where to watch *anything*." / Hebrew equivalent), glass surfaces (`.glass`: translucent fill, 1 px line, backdrop blur, solid fallback).
- Ambient light from a 3-colour poster palette (API) behind the title hero. Motion ✅ (`globals.css`): staggered offer cards, sliding sheets, press states, and a shared poster transition from the trending row (`posterTransition` in `src/lib/title.ts`), all off with `prefers-reduced-motion`. Contrast guard ✅: glass, backdrop fade and `ambientColors` keep text at WCAG AA even over a white picture (`expectReadable` in the browser tests).

### User flow (built)
1. **Home:** headline, search box, the country pill (SVG flag, auto-detected) and the **My services** button; below them a "Trending in {country}" poster row (scrolls sideways; hidden until there's enough traffic).
2. **Typing:** dropdown with up to 8 suggestions (poster, highlighted match, year, Movie/TV badge, original title); full keyboard support. Titles on one of the visitor's services say so ("On Netflix", "Rent on Lev VOD"); others say nothing.
3. **Select:** `/[locale]/title/{movie|tv}/{id}?country=IL`, SSR, shareable, with metadata.
4. **Title page:** backdrop + poster hero, facts, tagline, overview; "Where to watch" with country and My services pickers; tabs **Stream · Rent · Buy · Free** (empty ones hidden). Provider cards show logo (or a two-letter badge), name, price ("From ₪19.90"), "Partial catalog" / dashed "Likely available" labels, and link only to the service's own page. Attribution names JustWatch/TMDB and the Israeli catalogs.
5. **My services:** the visitor ticks the services they have (saved in the `WTW_SERVICES` cookie on the device, never sent to the API). Title pages then open on the first tab with one of theirs, list theirs first with a "Yours" badge, and show "On your services: …" / "Not on your services here."; each card has an add/remove toggle. Order is fixed at page load so cards don't jump.
6. **Country switch** on a title page replaces the URL without scrolling (all countries' data is cached).
7. **Empty state:** "Not found on the services we check in {country}" (not "not available": we can't see every service), with chips for other enabled countries that have it.
8. **How complete is this?** (`CoverageNote`, under the offers; opened by default on the empty state): three levels for the country. *Checked*: our full catalog syncs plus everything JustWatch tracks. *Partly checked*: catalog sources marked `partial` or `estimated` (absence there means little). *Not checked*: `unchecked_services` from `countries.yaml` (services that block us or need a login), each linking to its own website so visitors can check. The summary line names the first three unchecked services ("Also check yes, Sting+, HOT and 4 more"); countries without lists say "Based on JustWatch data: smaller or local services may be missing." The API sends it as `availability.coverage` (`checked`, `partial`, `unchecked`), built from source code + config, never the database.

### Components
`SearchCombobox`, `CountryPicker` (native `<dialog>`: bottom sheet on phones, panel on desktop; filter box above 6 countries), `MyServicesPicker` (top 24 + the visitor's own, filter, "Show all"), `OfferTabs` (WAI-ARIA tabs, arrow keys follow reading direction), `Flag` (server-only SVG), `LocaleSwitch`, `ErrorState`.

### Mobile-first details
Touch targets ≥ 44 px, safe-area insets, `inputmode="search"`. Installable: a manifest per language (`[locale]/manifest.webmanifest`), no service worker. Lighthouse mobile ≥ 90 ✅ (home 100, title 90–93); pictures come from TMDB's CDN in the size the screen needs (`src/lib/image-loader.ts`).

---

## 6. Phased Roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **0. Foundations** ✅ | Monorepo, Docker Compose, uv + pnpm, lint/format, CI, `.env.example`, TMDB key | `docker compose up` serves `/health` and the web page |
| **1. Backend core** ✅ | TMDB client, search/titles/countries/geo, Redis cache, rate limits, palette, recorded fixtures | Hebrew and English searches correct; pytest green |
| **2. Frontend shell + i18n** ✅ | Next.js, next-intl routing, RTL, tokens, fonts, logical-property lint, generated API types | `/en` and `/he` render mirrored layouts |
| **3. Core experience** ✅ | Search combobox, country picker with geo default, title page with offer tabs, empty state, attribution | search → select → providers for IL/US/GB |
| **4. Israeli catalog** ✅ | Catalog tables + Alembic, source plugins, sync runner, TMDB matcher, merged offers, platform-only links; FreeTV, Lev VOD, Disney+ estimate | Israeli services appear on title pages with links/prices |
| **4b. My services** ✅ | `/v1/services`, picker, device cookie, title pages lead with the visitor's services | Tick once, every title page leads with them |
| **4c. Nightly sync** ✅ | `catalog-sync` service, catch-up, `status` health check | Catalogs refresh without manual runs |
| **4d. More Israeli sources** ✅ | Cinematheque VOD ✅; matcher overrides + review CLI ✅; Cellcom tv+ showcase ✅ (yes/Sting+ block our client); Disney+ estimate kept as is | More Israeli titles, fewer wrong matches |
| **5. Analytics** ✅ | Event tables, batched writer, beacon events, rollups, `/v1/stats/trending` | Events land; trending returns expected titles |
| **6. Polish** | Playwright E2E ✅; OG images ✅; installable app ✅; motion ✅; a11y audit ✅; Lighthouse ≥ 90 ✅; WebKit run ✅ | Design QA on iOS Safari, Android Chrome, desktop |
| **7. Launch** | Deploy (incl. catalog-sync), Sentry, uptime, consent banner, TMDB commercial-license / JustWatch compliance review, production XFF trust | Public URL live |

---

## Verification
- **API:** `uv run ruff check . ; uv run ruff format --check . ; uv run pytest` (no network, no real Redis or Postgres: fake TMDB transport, fakeredis, SQLite). Covers search language routing, country validation, offer grouping and merging, catalog sync rules, matcher, source parsers, Disney+ estimate, `/v1/services`, scheduler (fake clock), fail-open paths.
- **Web:** `pnpm lint ; pnpm typecheck ; pnpm format:check ; pnpm test ; pnpm build` (Vitest helpers + component tests in jsdom).
- **Browser:** `pnpm test:e2e` in `apps/web` (Playwright + axe; `en` + `he`, desktop + 375 px). `playwright.config.ts` builds the web app and starts it on :3100 with the real API on :8100 (`apps/api/tests/e2e_server.py`: fake TMDB, fakeredis, seeded in-memory SQLite). Uses the installed Chrome.
- **Contract:** after API schema changes, `uv run python scripts/export_openapi.py` then `pnpm gen:api`; CI fails on stale files.
- **Manual:** `docker compose up --build`; search "Inception" and "הסנדק" in IL/US/GB; a FreeTV + Cinematheque title (*Tatami*, movie/1084066), a Lev title (*The King's Speech*, movie/45269) and a free Cinematheque film (*Everybody Loves Touda*, movie/1246211), a Cellcom tv+ title (*Bluey*, tv/82728) in IL; tick services in My services; `docker compose exec catalog-sync python -m app.catalog status`.
