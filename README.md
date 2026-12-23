# WhereToWatch

Find where to stream, rent or buy any movie or show, by country. Mobile-first, English and Hebrew, with a focus on Israel: besides TMDB's data it keeps its own catalog of Israeli services (FreeTV, Lev VOD, Cinematheque VOD, Cellcom tv+, a Disney+ estimate), refreshed nightly.

![A title page on a computer](docs/screenshots/title-desktop.jpg)

<p>
  <img src="docs/screenshots/search-phone.jpg" width="280" alt="Search on a phone, with titles on the visitor's own services marked">
  <img src="docs/screenshots/title-phone-hebrew.jpg" width="280" alt="A title page in Hebrew, laid out right to left">
</p>

**Status:** feature-complete and running locally in Docker; not deployed yet.

## Highlights

- **Merged data:** TMDB/JustWatch availability plus Israeli catalogs synced nightly from public pages (respecting `robots.txt`) and matched to TMDB titles, with a command-line tool for reviewing doubtful matches.
- **Two languages, two directions:** English and Hebrew, with right-to-left layout, Hebrew search and Hebrew preview images for shared links.
- **Privacy:** cookieless, anonymous analytics; a visitor's chosen services never leave their device.
- **Resilient:** responses are cached in Redis, and the API still works if Redis or the catalog database is down.
- **Tested:** 214 API, 109 web and 192 browser test runs (Chrome and Safari's engine, both languages, phone and desktop), including contrast and keyboard-focus checks. Lighthouse on a simulated phone, run locally: 90+ for speed, 100 for accessibility.

**Stack:** Python, FastAPI, PostgreSQL, Redis, Next.js, React, TypeScript, Tailwind CSS, Docker Compose, Playwright; GitHub Actions workflow included.

Built with AI: the code was written with [Claude Code](https://claude.com/claude-code), working from the plan, rules and decision log below.

Docs: `PLAN.md` (architecture), `PROGRESS.md` (status, decisions, next steps), `CLAUDE.md` (rules for working on the code).

```
apps/api   FastAPI backend (Python 3.12, uv)
apps/web   Next.js frontend (Node 26, pnpm)
```

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 26 LTS (see `.nvmrc`) with pnpm (`npm install -g pnpm`)
- Docker Desktop (for Postgres, Redis and the full stack)

## Setup

```sh
cp .env.example .env        # then add your TMDB_API_READ_TOKEN
```

### Run everything in Docker

```sh
docker compose up --build
```

- Web: http://localhost:3000
- API: http://localhost:8000/health (docs at `/docs`)
- `catalog-sync`: syncs the Israeli catalogs at 04:30 Israel time, and on start if the data is over 20 hours old. Check it with:

```sh
docker compose exec catalog-sync python -m app.catalog status
```

Check or fix how catalog titles were matched to TMDB (decisions survive every sync):

```sh
docker compose exec catalog-sync python -m app.catalog review list          # doubtful matches; --ties for close calls
docker compose exec catalog-sync python -m app.catalog review show 123       # one item + TMDB candidates (also: ok, set, not-title, clear)
```

### Local development (hot reload)

```sh
docker compose up -d postgres redis

cd apps/api
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
uv run python -m app.catalog sync all   # fill the Israeli catalog (first run ~20 min)

cd apps/web
pnpm install
pnpm dev
```

## Checks

```sh
cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run pytest
cd apps/web && pnpm lint && pnpm typecheck && pnpm format:check && pnpm test && pnpm build

# Browser tests (Chrome + Safari's engine, made-up data, about 2 minutes)
cd apps/web && pnpm exec playwright install webkit   # once
cd apps/web && pnpm test:e2e
```

## Data attribution

Streaming availability data is provided by JustWatch via TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB. Israeli catalog data comes from the services' own public pages; the Disney+ entries are an estimate and are labeled as such.
