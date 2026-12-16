# WhereToWatch: Architecture & Design Plan

> Living document: the approved architecture. Change it only when a decision changes, and log the change in `PROGRESS.md` under "Decisions".

## Context
WhereToWatch is a mobile-first web app. A user types a movie or show title, picks a country, and sees every platform where the title is available there, split into Stream, Rent and Buy, with links that go as close to the title as possible. The app supports English (LTR) and Hebrew (RTL), has a dark editorial "cinematic" look, and records anonymous usage events for later trending dashboards. The backend is Python. This plan sets the data sources, architecture, schema, i18n approach, UX and a phased build order.

**MVP scope decision:** the country selector offers only **Israel (IL), United States (US) and United Kingdom (ISO code `GB`)** at first. Countries are config-driven (see "Country registry" in §2), so adding one later is a config entry plus optional provider-link templates, with no code changes.

---

## 1. Data Sources & Direct-Linking Strategy

### Evaluation
| Provider | Search/metadata | Per-country availability | Direct (deep) links | Cost / terms |
|---|---|---|---|---|
| **TMDB API v3** | Excellent: `search/multi`, localized titles (`language=he-IL`), posters, backdrops | `/{movie|tv}/{id}/watch/providers` covers flatrate / rent / buy / ads / free in about 150 regions (data from JustWatch) | **No.** Only one TMDB "watch page" URL per country | Free for non-commercial use, commercial license on request. JustWatch attribution is **mandatory** |
| **Streaming Availability API** (Movie of the Night, via RapidAPI) | Basic | About 60 countries, includes prices, quality, expiry dates | **Yes**: per-service web deep links (and some app links) | Free tier is small, paid tiers scale. **Check Israel coverage before committing** |
| **Watchmode API** | Good | About 50 countries | **Yes**: web, iOS and Android deep links | Paid, with a limited free tier |
| JustWatch | — | Best coverage | Yes | No public API, partner/commercial agreement only |

### Decision (revised in Phase 4): TMDB backbone plus our own Israeli catalog
1. **TMDB is the source of truth** for search, autocomplete, metadata, images, and availability in every country it covers (data from JustWatch). It is free, covers the most countries, and handles Hebrew well.
2. **TMDB/JustWatch misses most Israeli services** (35 IL providers, but no yes, HOT, Sting+, Cellcom TV, Partner TV, Kan or FreeTV), and Israel is the app's focus. None of these services offers a public catalog API, so we **sync their catalogs ourselves** where that is open and permitted, and store them in Postgres (`catalog_items`):
   - A **source** is a small plugin (`app/catalog/sources/*.py`) with metadata (`SourceInfo`) and `fetch()`, returning `CatalogEntry`s (external id, type, Hebrew/English title, year, the title's page on the service, price).
   - The **sync runner** upserts entries by `(source, external_id)`, deactivates titles a source stopped listing, records every run in `sync_runs`, and refuses to deactivate anything when a run returns under half of the previous catalog (a sign the source changed, not that titles left).
   - The **matcher** links each item to a TMDB id via `search/movie` or `search/tv` in he-IL and en-US, scoring title similarity × year agreement. It accepts only a confident, unambiguous best candidate; everything else stays `unmatched` (stored, not shown). Wrong services on a page are worse than a missing one.
   - Rules for sources: public, unauthenticated endpoints only; `robots.txt` respected (checked by `PoliteHttp`); an honest User-Agent; one request per host at a time with a 1 s gap; no headless browsers to get past bot protection; no subscriber logins.
   - Status: **FreeTV** (stream) and **Lev VOD** (rent, with price) are live. **Cinematheque VOD** is next (HTML). **Disney+ is estimated, not read**: its `robots.txt` disallows crawlers and TMDB doesn't list it for IL, so the `disney_plus` source infers it from TMDB alone (Disney-owned titles that TMDB lists on Disney+ in all of GB, DE, FR, ES and PL). Estimated sources set `SourceInfo.estimated`; their offers are labeled "likely", have no link, and give way to TMDB's own data if TMDB ever lists the service there. Accuracy is checked by hand against a real subscription (`docs/disney-plus-israel-checklist.md`). **yes, HOT, Partner, Cellcom** need partial sources, manual curation or a partnership (labeled "partial catalog" in the UI via `SourceInfo.partial`).
   - The research on these endpoints builds on the open-source Eifo project (github.com/barakbl/eifo, MIT), credited in each source module.
3. **The title API merges both** into one `Offer` list: `key` (`tmdb:<id>` or `catalog:<source>`), `source`, optional `provider_id`, `url`, `price`, `partial`. Catalog offers also count for `has_offers` and `available_in`. Catalog reads fail open: if Postgres is down, TMDB data is still served.
4. **Links go only to the service itself.** A card links when we know the title's page on that service (catalog sources provide it). We never link to TMDB's or JustWatch's pages, which would only send users to a site doing the same job as ours. TMDB-sourced cards show no link.
5. Syncs run nightly from the `catalog-sync` Compose service (`python -m app.catalog schedule`: 04:30 Israel time, configurable; on start it catches up if any source's last success is over 20 h old; Saturdays also retry unmatched titles). `python -m app.catalog status` shows each source's last run and exits 1 if one is stale or failed (the service's health check). Manual runs: `python -m app.catalog sync all`. The API image runs `alembic upgrade head` on start.

(Superseded: the original `LinkResolver` chain, `provider_links.yaml` and `/go/{token}` click redirect. Search-URL templates and the TMDB watch page were dropped as link targets; click tracking returns with analytics in Phase 5 if links warrant it.)

---

## 2. Tech Stack & System Architecture

### Stack
- **Backend:** Python 3.12, **FastAPI**, Pydantic v2, `httpx2.AsyncClient` (pooled, with retries), `redis-py` asyncio, SQLAlchemy 2.0 async + `asyncpg`, Alembic, `slowapi` rate limiting, `structlog`, and Pillow for poster palettes. Managed with `uv`, tested with pytest, `httpx2.MockTransport` serving TMDB-shaped fixtures, and fakeredis.
- **Frontend: Next.js 16 (App Router) + TypeScript, on Node 26 LTS with pnpm.** It provides SSR and SEO for shareable title pages (`/he/title/movie/603`), mature i18n through `next-intl`, and `proxy.ts` (formerly middleware) for geo detection and locale routing. Supporting libraries: Tailwind CSS v4 (logical properties), Radix UI and `cmdk` for accessible comboboxes and sheets, Framer Motion for micro-interactions, and TanStack Query for client caching and request deduplication. Types are generated from FastAPI's OpenAPI spec with `openapi-typescript`, giving end-to-end type safety.
- **App language registry:** UI locales `en`, `he`; TMDB languages `en-US`, `he-IL`.
- **Data stores:** PostgreSQL 16 (analytics and title dimension), Redis (cache and rate-limit store).
- **Deploy (suggested):** web on Vercel, API on Fly.io or Render (Docker), Neon or Supabase Postgres, Upstash Redis.

### Country registry (MVP: IL, US, GB)
- One backend file, `app/config/countries.yaml`, is the single source of truth:
  ```yaml
  default: US
  countries:
    - { code: IL, enabled: true, default_locale: he, currency: ILS }
    - { code: US, enabled: true, default_locale: en, currency: USD }
    - { code: GB, enabled: true, default_locale: en, currency: GBP }
  ```
- `/v1/countries` returns only enabled countries, intersected with TMDB's supported regions, so a misconfigured code cannot appear. The frontend never hardcodes the list: it renders whatever the API returns.
- Every endpoint that takes `country` validates it against the registry and returns 422 for anything else. Analytics only ever records enabled codes.
- **Geo default:** if the detected country is enabled, use it. Otherwise fall back to `default` (or to IL when the UI locale is `he`). A small note in the selector says "More countries coming soon."
- Per-country provider search templates live in `provider_links.yaml`, keyed by country. The MVP curates only IL/US/GB providers (e.g. IL: Netflix, Disney+, Apple TV, yes+/STING+, HOT, Partner TV, Cellcom TV; GB: Sky/NOW, BBC iPlayer, ITVX, Channel 4; US: Max, Hulu, Peacock, Paramount+).
- **Expanding later:** add an entry to `countries.yaml` (and optionally its provider templates). The `countries` DB table is seeded and synced from the YAML on startup. The "available in other countries" empty state also lists only enabled countries.

### Request flow
```
Browser ──> Next.js (SSR, i18n, geo header -> default country)
              │  /api/* rewrite
              ▼
           FastAPI ──> Redis cache ──miss──> TMDB / DeepLink API
              │
              ├─ BackgroundTasks -> analytics insert (non-blocking)
              └─ /go/{token} -> log click -> 302 to provider
```

### API surface (v1)
- `GET /v1/search?q=&lang=&page=` returns autocomplete items: id, media_type, title, original_title, year, poster thumb (w92).
- `GET /v1/titles/{media_type}/{id}?lang=&country=` returns title details, ambient `palette`, and grouped offers `{stream[], rent[], buy[], free[]}`, each with provider, logo, link_type and `/go` URL. It also returns `available_in_countries[]` for the empty state.
- `GET /v1/countries?lang=` returns the **enabled** countries from the registry (MVP: IL, US, GB), with localized names.
- `GET /v1/geo` returns the detected country (from a CDN header: `CF-IPCountry` or `x-vercel-ip-country`).
- `POST /v1/events` (via sendBeacon) receives client-side events such as search-select and country-change.
- `GET /go/{token}` handles click tracking and redirect.
- `GET /v1/stats/trending?window=7d&country=` is internal and admin-keyed, for future dashboards.

### Caching strategy
| Data | Key | TTL |
|---|---|---|
| Autocomplete | `s:{lang}:{normalized_q}` | 24h |
| Title details + palette | `t:{type}:{id}:{lang}` | 7d |
| Watch providers (all countries, one TMDB call) | `wp:{type}:{id}` | 6h |
| Deep links | `dl:{type}:{id}:{country}` | 12h |
| Regions / provider catalog | `regions:{lang}` | 7d |

- One TMDB call per title returns availability for every country, so switching countries needs no new upstream call.
- The client debounces input (250 ms), requires at least 2 characters, cancels stale requests with `AbortController`, and TanStack Query keeps results for the session.
- Cache misses are protected against stampedes with a short Redis lock. Responses carry `Cache-Control` so the CDN can cache them.

### Project structure (monorepo)
```
wheretowatch/
  docker-compose.yml          # postgres, redis, api, web
  apps/api/
    app/main.py
    app/config/countries.yaml  # country registry (IL, US, GB)
    app/core/{config,countries,i18n,cache,deps,errors,rate_limit}.py
    app/clients/{tmdb,streaming_availability}.py
    app/services/{search,titles,countries,palette,links,analytics}.py   # geo lives in countries
    app/catalog/{base,runner,matcher,repository}.py  sources/{freetv,lev}.py
    app/db/{models,session}.py   migrations/ (Alembic)
    app/models/  (SQLAlchemy)   app/schemas/api.py (Pydantic contract)
    app/routers/{health,v1,events,go,stats}.py
    alembic/   tests/
  apps/web/
    src/app/[locale]/{page.tsx,title/[type]/[id]/page.tsx,layout.tsx}
    src/components/{SearchCombobox,CountrySelector,OfferGroup,ProviderCard,AmbientBackdrop}.tsx
    src/i18n/{routing.ts,request.ts}   messages/{en,he}.json
    src/lib/api/{schema.ts (generated), client.ts}  proxy.ts (Next 16's renamed middleware)
```

---

## 3. Database Schema & Analytics Design

**Engine:** PostgreSQL. It handles relational dimensions together with append-only event tables, monthly partitioning, materialized views, `pg_trgm` for query clustering, and JSONB. Event tables can move to TimescaleDB or ClickHouse later without changing the API.

### Dimensions
- `titles(id PK, tmdb_id, media_type ENUM('movie','tv'), original_title, title_en, title_he, year, poster_path, first_seen_at, UNIQUE(tmdb_id, media_type))`: upserted lazily when a title is viewed.
- `providers(id PK = tmdb_provider_id, name, logo_path, updated_at)`
- `countries(code CHAR(2) PK, name_en, name_he)`
- `visitors(id UUID PK, first_seen_at, ua_family, device_type)`: an anonymous ID from a first-party cookie. No IP is stored. If needed, an IP is stored only as a salted hash with a daily-rotating salt.

### Facts (append-only, `PARTITION BY RANGE (occurred_at)` monthly)
- `search_events(id BIGSERIAL, occurred_at TIMESTAMPTZ, visitor_id, session_id, query_raw, query_norm, query_lang, ui_locale, country_code, result_count, latency_ms)`
- `title_views(id, occurred_at, visitor_id, session_id, title_id FK, country_code, ui_locale, source ENUM('autocomplete','direct','share'), offers_count, available BOOL)`
- `country_changes(id, occurred_at, visitor_id, from_code, to_code, was_auto_detected BOOL)`
- `provider_clicks(id, occurred_at, visitor_id, session_id, title_id, provider_id, country_code, offer_type ENUM('stream','rent','buy','free','ads'), link_type ENUM('deep','search','tmdb'), position SMALLINT)`

Indexes: `(occurred_at)` BRIN on each fact table, `(title_id, occurred_at)`, `(country_code, occurred_at)`, and `GIN(query_norm gin_trgm_ops)`.

### Rollups for trending dashboards
- `mv_daily_title_stats(day, title_id, country_code, views, clicks, unique_visitors)` refreshed concurrently by a scheduled job every 15 minutes (APScheduler in-process, or a cron container).
- `mv_daily_provider_stats(day, provider_id, country_code, offer_type, clicks)`
- `mv_zero_result_queries(day, query_norm, count)` surfaces data gaps.
- Trending score: `views_24h * 1.0 + clicks_24h * 3.0`, time-decayed, computed from the daily MV plus a live delta.

**Writes** never block user responses. Events go through FastAPI `BackgroundTasks` into a small batched async writer. Redis Streams can be added later if volume requires it.

**Privacy:** anonymous IDs only, a cookie/consent banner (GDPR and Israel's Privacy Protection Law, Amendment 13), raw events kept for 13 months, aggregates kept indefinitely.

---

## 4. i18n & RTL/LTR Strategy

### Routing and direction
- Locale-prefixed routes `/en/...` and `/he/...` come from a `next-intl` routing config with one registry: `locales = [{code:'en', dir:'ltr', tmdb:'en-US'}, {code:'he', dir:'rtl', tmdb:'he-IL'}]`. Adding a language means adding one entry and one `messages/xx.json`.
- The root layout renders `<html lang={locale} dir={dir}>`. `proxy.ts` picks the locale from the cookie, then `Accept-Language`, then `en`.
- **Layout uses CSS logical properties only** (`ms-*`, `pe-*`, `start-*`, `text-start`, `inset-inline`), enforced by a lint rule that bans `ml-`, `pl-`, `left-` and similar. Directional icons (chevrons, back arrows) flip with `rtl:-scale-x-100`, while media/play icons do not.
- **Mixed-direction text:** titles render inside `<bdi>` or `dir="auto"` so English titles in a Hebrew UI, or the reverse, never scramble punctuation or years.
- **Fonts:** display uses Fraunces (editorial serif, Latin) with Frank Ruhl Libre (Hebrew serif) as the pairing. UI text uses Inter + Heebo. Both come through `next/font` with script-specific `unicode-range` subsets, so each locale loads only the glyphs it needs.
- Messages use ICU (plurals and gender). Numbers, prices and dates use `Intl.*`. Country names come from `Intl.DisplayNames(locale, {type:'region'})`, so no country translations need to be maintained.

### Search handling
- **Query script detection** on the backend: if the query contains Hebrew characters (`[\u0590-\u05FF]`), search TMDB with `language=he-IL`. Otherwise use the UI locale's TMDB language. TMDB matches translated and alternative titles, so "הסנדק" finds *The Godfather*.
- **Result display:** the localized title is the primary line. If it differs, the original title appears as a secondary line, and the original title is the fallback when no Hebrew translation exists.
- **Normalization for analytics and cache keys:** NFKC, lowercase, collapse whitespace, strip Hebrew niqqud (`\u0591-\u05C7`) and geresh/quote variants, so "ספיידרמן" and "ספיידר-מן" group together.
- The backend has its own small i18n layer only for a few server strings (error messages). All UI copy lives in the frontend.

---

## 5. UI/UX Concept

### Visual direction: "Midnight Cinema, editorial"
- Near-black base `#0B0B0F` with film grain (a subtle SVG noise overlay at 3% opacity). An oversized serif headline sets the editorial tone: "Where to watch *anything*." / "איפה לראות *הכל*."
- **Ambient color:** the backend extracts a 3-color palette from the poster (Pillow quantize on the w185 image, cached with the title). The frontend renders two blurred radial gradients from that palette behind the hero, crossfading over 600 ms. A contrast guard keeps text at WCAG AA.
- **Glass surfaces:** `backdrop-blur-xl`, `bg-white/5`, 1px `white/10` borders for the search panel, country sheet and offer cards. If `backdrop-filter` is unsupported, the solid fallback takes over.
- **Motion:** spring-based dropdown reveal, staggered card entry (40 ms), poster shared-element transition from autocomplete to the title hero, and haptic-feeling press states (scale 0.97). Everything respects `prefers-reduced-motion`.

### User flow
1. **Landing:** headline, a large search field, and a country "pill" next to it (🇮🇱 Israel ▾, auto-detected).
2. **Typing:** a glass dropdown with up to 8 suggestions, each with a poster thumbnail, title, year and a Movie/TV badge. It supports keyboard navigation, shows skeleton rows while loading, and highlights the matched part of the title.
3. **Select:** navigates to `/[locale]/title/movie/603?country=IL`, a shareable, SSR'd page with OG image.
4. **Title page:** blurred backdrop hero with ambient gradient, poster, title, year, runtime and genres. A sticky segmented control **Stream · Rent · Buy · Free** (empty tabs hidden), then a grid of provider cards (logo, name, price/quality if known, CTA "Open in Netflix ↗" or "Search on Netflix").
5. **Country switch on the title page** re-renders instantly, because all-country data is already cached.
6. **Empty state:** "Not streaming in Israel right now. Available in 🇺🇸 🇬🇧" (enabled countries only), with tap-to-switch.
7. The footer carries JustWatch/TMDB attribution, which is required.

### Key components
- `SearchCombobox`: ARIA combobox (cmdk). On mobile it opens full-screen with the input pinned to the top.
- `CountrySelector`: a bottom sheet on mobile and a popover on desktop. In the MVP it shows the three enabled countries as a simple list with flags and a "More countries coming soon" note. The component is already built with the search input, "Detected"/"Recent" sections and A–Z grouping, which turn on automatically once more than about 6 countries are enabled. **Flags use SVG (`circle-flags` / `flag-icons`) rather than emoji**, because Windows does not render flag emoji.
- `OfferGroup` / `ProviderCard`, `AmbientBackdrop`, `LocaleSwitch` (EN | עב), `Skeleton`.

### Mobile-first details
- Touch targets of at least 44 px and safe-area insets.
- The input uses `inputmode="search"` and `enterkeyhint="search"`.
- A PWA manifest makes the app installable. LCP is kept under 2 s on 4G through `next/image` with TMDB as the image loader.

---

## 6. Phased Roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **0. Foundations** | Monorepo, `docker-compose` (pg, redis), uv + pnpm, lint/format (ruff, eslint, prettier), CI (GitHub Actions), `.env.example`, TMDB key | `docker compose up` serves the API `/health` and the web hello page |
| **1. Backend core** | TMDB client, `/search`, `/titles`, `/countries`, `/geo`, Redis caching, rate limits, palette service, tests with recorded fixtures | pytest green; Hebrew and English searches return correct items |
| **2. Frontend shell + i18n** | Next.js app, `next-intl` routing, `dir` switching, design tokens, fonts, logical-property lint, OpenAPI type generation | `/en` and `/he` render mirrored layouts correctly |
| **3. Core experience** | SearchCombobox, CountrySelector with geo default and the IL/US/GB registry, title page with grouped offers, empty state, attribution | End-to-end: search → select → see providers for IL, US and GB; other codes rejected |
| **4. Israeli catalog** | Postgres catalog tables + Alembic, source plugins (FreeTV, Lev VOD), sync runner, TMDB matcher, merged offers in the title API; cards link only to the service itself, never to TMDB | A real sync fills the catalog; matched titles show Israeli services with links and prices |
| **4b. My services** | `/v1/services?country=` (catalog + TMDB services), picker on home and title pages, saved in a device cookie; title pages open on the visitor's tab, list their services first, badge them and summarize "On your services: …" | A visitor ticks Netflix + FreeTV once and every title page leads with them |
| **5. Analytics** | Alembic schema, partitions, batched event writer, client events via beacon, MVs + refresh job, `/stats/trending` | Events land in the DB; the trending query returns expected top titles |
| **6. Polish** | Ambient gradients, motion, shared transitions, PWA, OG images, a11y audit, Lighthouse ≥ 90 mobile | Design QA pass on iOS Safari, Android Chrome and desktop |
| **7. Launch** | Deploy, Sentry, uptime checks, consent banner, TMDB/JustWatch compliance review | Public URL live |

---

## Verification
- **Backend:** pytest with TMDB fixtures served through `httpx2.MockTransport`, covering the search language routing (a Hebrew query uses he-IL), country registry validation (IL/US/GB accepted, `DE` gets 422, a non-enabled geo country falls back to the default), offer grouping, resolver fallback order, `/go` logging and redirecting, and normalization. A smoke test runs against the live TMDB API with a real key in CI (nightly).
- **Frontend:** Vitest for utilities (locale registry, country list), and Playwright end-to-end in both `en` and `he` locales at mobile (390×844) and desktop viewports. It covers autocomplete keyboard navigation, country switching, offer tabs, RTL mirroring (screenshot diffs) and outbound links that hit `/go`.
- **Manual:** run `docker compose up`, then search "Inception" and "הסנדק" with the country set to IL, US and GB. Then add a fourth country to `countries.yaml` and confirm it appears with no code change. Check the provider lists against the TMDB website. Click a provider and confirm a `provider_clicks` row appears, then refresh the MVs and query `/v1/stats/trending`.
- **Performance and accessibility:** Lighthouse CI budget, plus an axe scan in Playwright.
