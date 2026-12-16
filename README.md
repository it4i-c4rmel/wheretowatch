# WhereToWatch

Find where to stream, rent or buy any movie or show, by country. Mobile-first, English and Hebrew.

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

### Local development (hot reload)

```sh
docker compose up -d postgres redis

cd apps/api
uv sync
uv run uvicorn app.main:app --reload

cd apps/web
pnpm install
pnpm dev
```

## Checks

```sh
cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run pytest
cd apps/web && pnpm lint && pnpm typecheck && pnpm format:check && pnpm build
```

## Data attribution

Streaming availability data is provided by JustWatch via TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB.
