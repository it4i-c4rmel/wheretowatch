# WhereToWatch

Find where to stream, rent or buy any movie or show, by country. Mobile-first, English and Hebrew, with a focus on Israel: besides TMDB's data it keeps its own catalog of Israeli services (FreeTV, Lev VOD, Cinematheque VOD, Cellcom tv+, a Disney+ estimate), refreshed nightly.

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
```

## Data attribution

Streaming availability data is provided by JustWatch via TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB. Israeli catalog data comes from the services' own public pages; the Disney+ entries are an estimate and are labeled as such.
