# Progress

Read with `PLAN.md`. Update after every milestone: tick tasks, log decisions, refresh next steps.

## Current status

- **Phase:** 1 — Backend core (in progress)
- **Last updated:** 2026-12-16
- **Blockers:** `TMDB_API_READ_TOKEN` is empty in `.env`; needed for live TMDB checks (tests use recorded fixtures).

## Roadmap

| Phase | Status |
|---|---|
| 0. Foundations | ✅ Done (2026-12-16) |
| 1. Backend core | 🔄 In progress |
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

## Phase 1 — Backend core 🔄

- [ ] Country registry (`countries.yaml`) + validation
- [ ] TMDB client (auth, timeouts, retries, typed errors)
- [ ] Redis cache layer (graceful when Redis is down)
- [ ] `GET /v1/search` (Hebrew detection, normalization, autocomplete items)
- [ ] `GET /v1/titles/{media_type}/{id}` (details + offers grouped by stream/rent/buy/free for the country + available-in countries)
- [ ] `GET /v1/countries`, `GET /v1/geo`
- [ ] Poster palette service (ambient colors)
- [ ] Rate limiting
- [ ] Tests with recorded TMDB fixtures; live check with a real token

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

## Next steps

1. Finish Phase 1 (list above).
2. Add `TMDB_API_READ_TOKEN` to `.env` and run the live checks (search "Inception" and "הסנדק"; title providers for IL/US/GB).
3. Phase 2: `next-intl` locale routing, RTL/LTR, design tokens, fonts.
