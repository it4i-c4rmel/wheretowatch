# Progress

Read with `PLAN.md`. Update after every milestone: tick tasks, log decisions, refresh next steps.

## Current status

- **Phase:** 1 — Backend core ✅ done; next is Phase 2 (frontend shell + i18n)
- **Last updated:** 2026-12-16
- **Blockers:** none. TMDB token is in `.env` (personal, non-commercial developer key).

## Roadmap

| Phase | Status |
|---|---|
| 0. Foundations | ✅ Done (2026-12-16) |
| 1. Backend core | ✅ Done (2026-12-16) |
| 2. Frontend shell + i18n | ⏳ |
| 3. Core experience | ⏳ |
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

## Next steps

1. Later polish (Phase 4/6), seen in live data: GB lists channel variants as separate streams ("Netflix Standard with Ads", "HBO Max Amazon Channel"), which could be collapsed; posters with black borders put `#000000` in the palette, which could be skipped for ambient colors.
2. **Up next — Phase 2:** `next-intl` locale routing (`/en`, `/he`), RTL/LTR, design tokens, fonts, logical-property lint, OpenAPI type generation.
3. Phase 3 note: the Next.js `/api` rewrite does not forward the client IP (`X-Forwarded-For`), so all web traffic currently shares one rate-limit bucket. Forward it from `proxy.ts` (and keep `FORWARDED_ALLOW_IPS` limited to the proxy in production).
