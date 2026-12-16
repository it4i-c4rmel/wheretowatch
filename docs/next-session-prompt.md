# Prompt for a new Claude session

Start a new session in this project folder and either say "Read `docs/next-session-prompt.md` and follow the prompt in it", or paste everything between the lines below. To do something other than the next step, swap the "Today" paragraph (see Variants at the bottom).

---

You're continuing work on **WhereToWatch** in this repository. Nothing is in your memory, so the files are the source of truth.

**Where things stand (2026-12-16, latest commit "Tell visitors which services we check and which they should check"):**
- Phases 0–4c are done: search, title pages in English and Hebrew, country picker, "My services", and Israeli catalogs synced nightly by the `catalog-sync` service.
- Phase 4d is done except the Disney+ tuning, which waits on me. It added the **Cinematheque VOD** source (93 films, rent ₪19.90, a ₪0 film shown as Free), a **match review CLI** (`python -m app.catalog review list|show|ok|set|not-title|clear`; decisions are `match_status = manual` and survive syncs), a **two-language tie-break** (Lev 309 → 353 matched), and **Cellcom tv+** (partial, from its public showcase: 735 titles, 331 shown, all checked by hand) with a **documentary rule** in the matcher (a source's documentary only matches a TMDB documentary).
- yes / Sting+ block our client (403 even for robots.txt), so they're not synced; no other Israeli service is open (see `PROGRESS.md` Next steps 3). Cellcom's showcase is only a sample of its library; a hand-kept title list was offered and declined for now.
- Israeli sources today: FreeTV (stream), Lev VOD (rent), Cinematheque VOD (rent), Cellcom tv+ (stream, partial), Disney+ (estimate, labeled "likely").
- Phase 5 analytics is done: cookieless daily visitor hash, raw events kept 90 days, search text normalized and filtered (my choices); the web app sends search / title-view / country-change / service-click beacons (not under GPC/DNT); `catalog-sync` rolls up days and deletes old events nightly; `GET /v1/stats/trending` and `/v1/stats/searches` need `X-Admin-Key` (`ANALYTICS_ADMIN_KEY` in `.env`). The home page shows "Trending in {country}" from the public `/v1/trending` (titles seen by 3+ visitors; hidden until there's enough traffic).
- Title pages have a "How complete is this?" note (checked / partly checked / not checked services; the not-checked list is `unchecked_services` in `countries.yaml`), and the empty state says "Not found on the services we check".
- Tests: API 188, web 92, all green.

**First, before changing anything:**
1. Read `CLAUDE.md` (rules), then `PLAN.md` (architecture as built + planned), then `PROGRESS.md` (status, Live data, Decisions, Next steps). Read `README.md` only if you need setup commands.
2. Run `git status` and `git log --oneline -5`. The tree should be clean and the latest commit should be "Tell visitors which services we check and which they should check" or newer; if not, tell me what's different before doing anything.
3. Check the stack is up: `docker compose ps` (postgres, redis, api, catalog-sync, web). If it isn't, start it with `docker compose up -d --build` and wait for health. Then run `docker compose exec catalog-sync python -m app.catalog status` and tell me in one line if any source is STALE or FAILED.
4. Give me a 3–5 line summary of where the project is and what you'll do, then start.

**Today:** the next unfinished item in `PROGRESS.md` Next steps that doesn't wait on me (item 1, Disney+, waits on my checklist). Show me a short plan first when it involves a product, privacy or cost decision. Ask me only if a decision is really mine (cost, legal/terms questions, accounts, privacy, what the product should do).

**How to work (from `CLAUDE.md`, the important bits):**
- One milestone at a time: build → tests → run the checks for every app you touched → verify for real in Docker and the browser pane (English + Hebrew, 375 px phone + desktop, no console errors) → update `PROGRESS.md` (tick tasks, add Decisions with the reason, refresh Next steps, update Live data numbers) and `PLAN.md` if the architecture changed → keep this prompt's "Where things stand" current → one commit with an imperative message.
- Before every commit: no `.env` staged, secret scan on the staged diff prints 0.
- Catalog sources: public pages/endpoints only, respect `robots.txt`, fetch only through `PoliteHttp`, no headless browsers, no logins, never my subscription accounts.
- Matching: a wrong service on a title page is worse than a missing one. Check new matches by hand; fix single titles with the `review` commands rather than loosening the matcher.
- Never print or commit the TMDB token. Never link cards to TMDB or JustWatch pages.
- I'm not a developer: explain choices simply, keep answers short, give PowerShell commands in their own code blocks.

**Waiting on me (don't block on it):** the Disney+ checklist (`docs/disney-plus-israel-checklist.md`). If I paste results, apply Next steps item 1 in `PROGRESS.md`.

**When you finish:** tell me what changed in plain words, what you verified, and what's next. If the conversation gets long, update `PROGRESS.md` and this prompt, and suggest I start a new session with it.

---

## Variants

- **I filled in the Disney+ checklist:** replace the "Today" paragraph with: "Today: I filled in the Disney+ checklist (my answers are below / in `docs/disney-plus-israel-checklist.md`). Apply Next steps item 1 in `PROGRESS.md`: decide keep / loosen / tighten / drop with me, then implement it." and paste your answers.
- **Clear the match review backlog:** replace "Today" with: "Work through `review list` and `review list --ties` (see the backlog under Live data in `PROGRESS.md`). Use each source's own page or description as evidence, confirm or fix with the `review` commands, and give me a short list of what you changed and why."
- **Something looks wrong on the site:** replace "Today" with what you saw (page URL, country, language, screenshot if you can), and ask Claude to find the cause before fixing.
- **Just a status check:** keep steps 1–4 and replace "Today" with "Don't change anything; tell me where the project stands and what you'd recommend next."
