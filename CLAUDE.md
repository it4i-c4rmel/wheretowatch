# WhereToWatch — guide for Claude

A mobile-first web app. A user searches a movie or TV show, picks a country, and sees every service where it can be streamed, rented, bought or watched free there. The focus is **Israel**: besides TMDB's data, the app keeps its own catalog of Israeli services (FreeTV, Lev VOD, Cinematheque VOD, Cellcom tv+ (partial), a Disney+ estimate). English (LTR) and Hebrew (RTL). Visitors can mark "My services" to see theirs first. Anonymous, cookieless usage analytics (Phase 5) feed admin-only trending and search stats.

The owner is not a developer: explain choices in plain language, give PowerShell commands they can run, and ask before anything outward-facing (accounts, purchases, sign-ups, legal/terms questions).

## Workflow rules (always)

1. **Before changing anything, read `PLAN.md` (architecture, as built + planned) and `PROGRESS.md` (status, decisions, next steps).** They outlive conversation context; trust them over memory. Phase sections in `PROGRESS.md` are history; the Decisions table and Next steps are current.
2. **After completing a milestone or logical feature:** update `PROGRESS.md` (move tasks to done, record any decision in "Decisions", refresh "Next steps"), then make a clean, descriptive Git commit.
3. If a decision changes the architecture, update `PLAN.md` too and log why in `PROGRESS.md`.
4. All changes are tracked in Git. One logical change per commit, message in the imperative ("Add TMDB client with retries"), with a short body explaining why when it isn't obvious. Never commit `.env` or secrets.
5. Run the checks for every app you touched before committing (see Commands).
6. **Before each commit:** check that no `.env` is staged and scan the staged diff for secrets (e.g. `git diff --cached | grep -cE 'eyJ[A-Za-z0-9_-]{20,}'` must print 0). End commit messages with the `Co-Authored-By` line the session gives you.
7. **Verify for real, not only with tests:** after a feature, run it in Docker (`docker compose up -d --build <service>`) and check it in the browser pane (en + he, 375 px and desktop), with no console errors. A mutation check (break the code on purpose, confirm a test fails, restore) is a good habit for new logic. Clean up any test cookies or data you leave in the browser.

## Architecture rules

- **Backend is Python** (FastAPI). All third-party calls (TMDB, catalog sources) happen server-side; the browser never sees API keys.
- **TMDB is the source of truth** for search, metadata, images and per-country availability. Show the JustWatch/TMDB attribution wherever availability data appears.
- **Countries are config-driven.** The MVP enables only **IL, US and GB** (GB is the ISO code for the UK) in `apps/api/app/config/countries.yaml`. Never hardcode a country list in code or in the frontend; validate every `country` parameter against the registry (422 otherwise). Adding a country is a YAML change only.
- **Locales are config-driven** too: `en` (LTR, TMDB `en-US`) and `he` (RTL, TMDB `he-IL`). Adding a language means a registry entry plus a messages file.
- **Hebrew search:** if a query contains Hebrew characters, search TMDB with `he-IL`; otherwise use the UI locale's TMDB language. Normalize queries (NFKC, lowercase, collapse whitespace, strip niqqud) for cache keys and analytics.
- **Caching:** Redis, keys and TTLs as in `PLAN.md` §2. One TMDB watch-providers call covers every country, so cache per title, not per country. If Redis is down, the API still serves, uncached.
- **Provider links go only to the service itself** (its page for the title, from our catalog). Never link to TMDB or JustWatch pages.
- **Israeli catalog:** sources in `app/catalog/sources/` sync public catalogs into Postgres; the matcher links them to TMDB ids. Sources respect `robots.txt` (no headless browsers, no logins, never a subscriber account) and fetch only through `app/clients/polite_http.py` (or TMDB). Inferred availability (Disney+) is an `estimated` source, always labeled "likely" in the UI. A title a source tags `extra.documentary` only matches a TMDB documentary. Catalog reads fail open. Match fixes made by hand (`review`) are `match_status = manual`, which the matcher and syncs never change.
- **Nightly sync:** the `catalog-sync` Compose service runs `python -m app.catalog schedule` (04:30 Asia/Jerusalem, catch-up on start, Saturdays retry unmatched). A new source only needs registering in `app/catalog/sources/__init__.py` (`SOURCES`) to be synced nightly.
- **Analytics writes never block a response** (`app/analytics/writer.py` queues and batches). No cookies and no raw IPs: a visitor is a daily-salted hash (`app/analytics/privacy.py`); GPC/DNT browsers and bots aren't recorded; raw events are deleted after 90 days (nightly, in `catalog-sync`). The privacy choices are the owner's: don't change them without asking. Web events go through `src/lib/analytics.ts` (`track`).
- **Pages load data through `src/lib/api/server.ts`** (forwards the visitor's IP and geo headers); the browser calls `/api/*`. Show API errors by their `code` using `Errors.<code>` messages.
- **Country choice order:** URL `?country=` → `WTW_COUNTRY` cookie → `/v1/geo` → registry default. Title URLs always carry a valid country.
- **My services** live only in the `WTW_SERVICES` cookie on the visitor's device (offer keys like `tmdb:8`, `catalog:freetv`); they are never sent to the API. The layout reads the cookie and `MyServicesProvider` shares it; `/v1/services?country=` lists what can be picked.
- **All UI text lives in `messages/*.json`** (no hardcoded strings in components); use `Link`/`useRouter` from `@/i18n/navigation`, not `next/link`.
- **Motion** lives in `globals.css` (`rise`, `fade`, `rise-list`, `.sheet`): under half a second, vertical only, and off under `prefers-reduced-motion`. New motion must keep `e2e/motion.spec.ts` passing.
- **Readability:** text over pictures or poster colors must pass `app.expectReadable()` and keyboard focus `app.expectFocusVisible()` (`e2e/accessibility.spec.ts`). Don't use `outline-none` without another focus ring. A client component's message namespace must be listed in `src/i18n/client-messages.ts`.
- **Frontend layout uses CSS logical properties only** (`ms-`, `pe-`, `start-`, `text-start`, `inset-inline`); never `ml-`, `pl-`, `left-` (`pnpm lint` enforces this). Titles render in `<bdi>`/`dir="auto"`. Flags are SVG, not emoji (Windows doesn't render flag emoji).

## Tech stack

| Area | Choice |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2 + pydantic-settings, httpx2 (async HTTP), redis-py asyncio, SQLAlchemy 2 async + asyncpg, Alembic, Pillow, python-bidi, PyYAML, tzdata, uv |
| API tests | pytest (+ anyio for async tests), `httpx2.MockTransport` serving TMDB fixtures, fakeredis, in-memory SQLite (aiosqlite) for catalog tests, ruff |
| Web | Next.js 16 App Router, React 19, TypeScript 6.0, next-intl 4, Tailwind CSS 4, openapi-fetch + openapi-typescript, Vitest, pnpm 12, Node 26 |
| Data | PostgreSQL 16 (Israeli catalog; analytics later), Redis 7 (cache, rate limits) |
| Infra | Docker Compose locally (postgres, redis, api, catalog-sync, web); GitHub Actions CI (`.github/workflows/ci.yml`) |

## Folder structure

```
apps/api/
  app/main.py              create_app(): middleware, routers, lifespan
  app/config/              countries.yaml (country registry)
  app/core/                config (Settings), countries (registry), i18n (locales, Hebrew text),
                           cache (Redis, fail-open), deps, errors, rate_limit
  app/clients/             tmdb.py (only place that talks to TMDB), polite_http.py (catalog syncs)
  app/catalog/             Israeli catalog: base (SourceInfo, CatalogEntry), sources/ (freetv, lev, cinematheque, cellcom, disney_plus),
                           runner (sync), matcher (TMDB ids), review (manual fixes), repository, scheduler, __main__ (CLI)
  app/db/                  SQLAlchemy models + async session;  migrations/ (Alembic)
  app/services/            business logic: search, titles (TMDB + catalog merge), countries (+ geo), providers (/v1/services), palette, card (preview images)
  app/schemas/api.py       Pydantic response models (the public API contract)
  app/routers/             thin HTTP layer: health.py, v1.py (validate -> service -> schema)
  tests/                   pytest; conftest.py has FakeTmdb; fixtures/ holds TMDB-shaped JSON + saved source pages;
                           e2e_server.py = the API on made-up data for the web app's browser tests
apps/web/
  src/proxy.ts             locale redirect (Next 16 "proxy" = middleware)
  src/i18n/                locales.ts (registry), routing, request, navigation (locale-aware Link)
  src/app/[locale]/        pages (home, title/[type]/[id]); layout.tsx renders <html lang dir> and fonts
  src/components/          UI: SearchCombobox, CountryPicker, OfferTabs, MyServicesPicker/Provider, Flag (server-only)...
  src/lib/api/             schema.ts (generated, don't edit), client.ts (typed openapi-fetch),
                           server.ts (page data: forwards visitor IP/geo, resolves country), search.ts
  src/lib/                 pure helpers: country, my-services, client-ip, title, highlight (unit-tested)
  messages/{en,he}.json    UI strings (ICU); keys must match across locales
  eslint-rules/            logical-property lint rule;  scripts/ CSS logical-property check
  tests/                   Vitest
  e2e/                     Playwright browser tests (fixtures.ts: the `app` helper); playwright.config.ts
PLAN.md  PROGRESS.md  docker-compose.yml  .env.example
```

Layering: routers → services → clients. Routers hold no business logic; only `clients/` make outbound HTTP calls.

## Coding conventions

- **API errors** use `{"error": {"code", "message"}}` with stable `code`s (the web app translates by code). Request-validation errors keep FastAPI's 422 `detail` shape.
- **Non-ASCII in Python source:** write characters as named escapes, e.g. `"\N{HEBREW LETTER ALEF}"`. (In this environment, `\uXXXX` escapes in tool input get decoded into raw characters before they reach the file.) Real Hebrew text is fine in tests and fixtures; ruff's RUF001 is disabled for `tests/`.
- **Tests** never hit the network, a real Redis or a real Postgres: build the app with `create_app(settings, tmdb_transport=..., redis=fakeredis.FakeAsyncRedis(), db_engine=...)` (see `tests/conftest.py`; test settings use `database_url=""`, catalog tests use in-memory SQLite). `FakeTmdb.add(path, json_body=..., ...)` registers responses. Async unit tests use `pytest.mark.anyio`. Web component tests need `// @vitest-environment jsdom` as the file's first line.
- **Catalog sources:** a class with `info: SourceInfo` and `async fetch(ctx: SyncContext) -> list[CatalogEntry]`; fetch only via `ctx.http` (PoliteHttp) or `ctx.tmdb`; use `ctx.known` to skip re-fetching details for items already stored. Parse functions are pure and tested with small saved fixtures. A new DB column needs an Alembic migration (`uv run alembic revision -m "..."`, then check `uv run alembic check`).
- TMDB fixtures follow `<endpoint>_<id>_<language>.json`. Hand-written scenario fixtures live in `tests/fixtures/`; real recordings in `tests/fixtures/recorded/` are only changed by re-recording (see its README).
- Every endpoint that accepts `country` or `lang` uses `CountryDep` / `LocaleDep` from `app/core/deps.py`.
- **Browser tests** (`apps/web/e2e`): use the `app` helper and its `t()` (text from `messages/*.json`, never hardcoded), so each test runs in both languages and sizes. Test data lives in `apps/api/tests/e2e_server.py`. Add a test for each new user flow.

## Commands

Run from the repo root on Windows (PowerShell) unless noted.

```powershell
docker compose up -d postgres redis          # infra only, for local dev
docker compose up --build                     # full stack: web :3000, api :8000, nightly catalog-sync
docker compose down
```

API (`apps/api`):
```powershell
uv sync
uv run uvicorn app.main:app --reload          # http://localhost:8000/docs
uv run ruff check . ; uv run ruff format --check . ; uv run pytest
uv run python scripts/record_fixtures.py     # re-record real TMDB responses (needs token)
uv run python scripts/render_icons.py        # redraw the app icons and favicon (apps/web/public)
uv run alembic upgrade head                   # apply DB migrations (Docker does this on start)
uv run python -m app.catalog sync all         # sync Israeli catalogs + match to TMDB (also: match, schedule)
uv run python -m app.catalog status           # last run per source; exit 1 if stale/failed
docker compose exec catalog-sync python -m app.catalog status   # same, in Docker
docker compose exec catalog-sync python -m app.catalog review list [--ties]   # check matches; also show/ok/set/not-title/clear
```

Web (`apps/web`):
```powershell
pnpm install
pnpm dev                                       # http://localhost:3000
pnpm lint ; pnpm typecheck ; pnpm format:check ; pnpm test ; pnpm build
pnpm test:e2e                                  # browser tests (Chrome + Safari's engine; own ports and fake data, ~2 min)
pnpm exec playwright install webkit            # once per computer: Safari's engine for them
pnpm og:home                                   # redraw the home page's preview images from the running site
pnpm gen:api                                   # regenerate API types from openapi.json
```

After changing API schemas or routes: `uv run python scripts/export_openapi.py` (in `apps/api`), then `pnpm gen:api` (in `apps/web`). CI fails if either generated file is stale.

## Environment

- Copy `.env.example` to `.env` (git-ignored). `TMDB_API_READ_TOKEN` is the TMDB v4 "API Read Access Token".
- pnpm enforces a minimum package age (supply-chain policy). Don't bypass it with `minimumReleaseAgeExclude`; pick a slightly older version instead.
- ESLint is pinned to 9 (Next's lint plugins don't support 10). TypeScript is pinned to `~6.0` (Next's ESLint config requires `<6.1`).
- The local Docker Postgres holds real synced catalog data (see `PROGRESS.md` → Live data); don't wipe the volume. A first Lev sync takes ~19 min (one detail request per film, 1 s apart); later syncs take seconds.
- Shell quirks on this machine: Bash is Git Bash. Python scripts that import `app` need to run from `apps/api` (or with `PYTHONPATH=.`). Write non-ASCII files with Python, not `sed`, and check the result (a `sed` edit once failed silently). Browser-pane screenshots are sometimes zoomed or cropped; confirm layout with `read_page` / JavaScript.
- On Windows, if Docker says the Virtual Machine Platform is disabled while a Windows update is pending, use **Update and restart**; a plain restart doesn't apply queued features.
