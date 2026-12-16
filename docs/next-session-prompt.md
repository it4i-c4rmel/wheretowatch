# Prompt for a new Claude session

Copy everything between the lines below into a new session opened in this project folder. Change the "Today" paragraph if you want something other than the next step (see Variants at the bottom).

---

You're continuing work on **WhereToWatch** in this repository. Previous sessions built Phases 0–4c and part of 4d (Cinematheque VOD, the match review CLI, the two-language tie-break); nothing is in your memory, so the files are the source of truth.

**First, before changing anything:**
1. Read `CLAUDE.md` (rules), then `PLAN.md` (architecture as built + planned), then `PROGRESS.md` (status, Live data, Decisions, Next steps). Read `README.md` only if you need setup commands.
2. Run `git status` and `git log --oneline -5`. The tree should be clean; if it isn't, tell me what's uncommitted before doing anything.
3. Check the stack is up: `docker compose ps` (postgres, redis, api, catalog-sync, web). If it isn't, start it with `docker compose up -d --build` and wait for health. Then run `docker compose exec catalog-sync python -m app.catalog status` and tell me in one line if any source is STALE or FAILED.
4. Give me a 3–5 line summary of where the project is and what you'll do, then start.

**Today:** do **Next steps item 1 in `PROGRESS.md`** (research partial Israeli sources: Sting+/yes and Cellcom's public showcase). If item 1 is already done, do the next unfinished item. Ask me only if a decision is really mine (cost, legal/terms questions, accounts, what the product should do).

**How to work (from `CLAUDE.md`, the important bits):**
- One milestone at a time: build → tests → run the checks for every app you touched → verify for real in Docker and the browser pane (English + Hebrew, 375 px phone + desktop, no console errors) → update `PROGRESS.md` (tick tasks, add Decisions with the reason, refresh Next steps, update Live data numbers) and `PLAN.md` if the architecture changed → one commit with an imperative message.
- Before every commit: no `.env` staged, secret scan on the staged diff prints 0.
- Catalog sources: public pages/endpoints only, respect `robots.txt`, fetch only through `PoliteHttp`, no headless browsers, no logins, never my subscription accounts. If a site blocks us or disallows crawling, stop and tell me instead of working around it.
- Never print or commit the TMDB token. Never link cards to TMDB or JustWatch pages.
- I'm not a developer: explain choices simply, keep answers short, give PowerShell commands in their own code blocks.

**Waiting on me (don't block on it):** the Disney+ checklist (`docs/disney-plus-israel-checklist.md`). If I paste results, apply Next steps item 2 in `PROGRESS.md`.

**When you finish:** tell me what changed in plain words, what you verified, and what's next. If the conversation gets long, update `PROGRESS.md` and suggest I start a new session with this same prompt.

---

## Variants

- **I filled in the Disney+ checklist:** replace the "Today" paragraph with: "Today: I filled in the Disney+ checklist (my answers are below / in `docs/disney-plus-israel-checklist.md`). Apply Next steps item 2 in `PROGRESS.md`: decide keep / loosen / tighten / drop with me, then implement it." and paste your answers.
- **Something looks wrong on the site:** replace "Today" with what you saw (page URL, country, language, screenshot if you can), and ask Claude to find the cause before fixing.
- **Just a status check:** keep steps 1–4 and replace "Today" with "Don't change anything; tell me where the project stands and what you'd recommend next."
