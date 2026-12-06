# App test & repair — 2026-12-06

## Checks (logs in this folder)

| Check | Command | Result | Log |
|---|---|---|---|
| Backend lint | `ruff check backend` | exit 0 | `ruff.log` |
| Backend tests | `pytest -q` | **241 passed** | `backend_tests.log` |
| Frontend types | `npm run typecheck` | exit 0 | `typecheck.log` |
| Frontend lint | `npm run lint` | exit 0 (no warnings/errors) | `lint.log` |
| Frontend unit tests | `npm test` | **27 passed** | `unit_tests.log` |
| Production build | `npm run build` | exit 0, **30/30 pages** | `build.log` |

## Live smoke test (real uvicorn + SQLite DB + real Next dev server)

Recorded in `live_smoke.json`, `backend_server.log`, `frontend_server.log`.

- `GET /api/health` → 200, `judge0.status = ok` (v1.14.0).
- Signup → login token; then:
  - `GET /api/dsa/problems` → **41 curated problems** (seeded `challenges` table).
  - `GET /api/dsa/topics` → **14 topics**.
  - `GET /api/challenges/practice/stats` → real `problemCount`, `attempts`, `solveRate`, `difficultyStats`, `heatmap`, `dailyChallenge`.
  - `GET /api/dsa/problems/{slug}` → detail with public samples + hints.
  - `POST /api/dsa/problems/{slug}/bookmark` → toggles and persists.
- Frontend pages `/login`, `/practice`, `/bookmarks`, `/company-sets`, `/dashboard` → all **200**.

## Issues found and fixed

### Blocking
- **Backend could not start.** `backend/api/challenges.py` contained literal `\n\n` text instead of newlines (syntax error at import), plus duplicate, half-written `practice_run`/`practice_submit` routes and a block importing a non-existent `backend.dashboard`. Trimmed to the working routes.
- **Migrations 018/019 crashed `alembic upgrade head`** (`table topic already exists`) and referenced the wrong table name. `001_initial` already builds the current schema (FIX-1), so both are now schema no-ops.

### DSA Studio backend
- `list_problems` queried the never-populated `problem` table → Problems list always empty. Now lists curated rows from the seeded `challenges` table (LOCKED D1/D2).
- `get_problem` read `problem.topic_ids`, a column `Challenge` has no such column → 500 on open. Topics now derive from `skill`.
- `get_problem` returned no samples; now returns **public test cases only** (hidden expected output stays server-side).
- Removed a rate limiter importing a non-existent `RateLimit` model (the in-memory 20/min limiter remains).
- `UserProblemProgress` was never written → Solved/Attempted never appeared. `submit_solution` now upserts it.
- `practice_stats` did one query per attempt and returned attempts as `problemCount`. Now one query, real curated count, `attempts` separate, plus real 7-day `heatmap` and a deterministic `dailyChallenge` from the seeded bank.
- Removed dead `run_code_harness`/`submit_code_harness` and a duplicate `companies` column on the `Problem` model.

### Sandbox / Piston (opt-in)
- Piston client used the wrong API shape (top-level `code`, single run reused for every test) and let connection errors escape as **HTTP 500**. Rewritten for the v2 API (`files`, per-test runs) and now raises `SandboxRunError` → the route returns **503 "Code was not executed"**.
- Default Piston base URL pointed at `piston.sandbox.sh` (NXDOMAIN). Now `http://localhost:2000/api/v2`; public Piston API is whitelist-only, so self-hosting is required. **Judge0 remains the default runner.**

### Frontend
- **Dashboard tab was unreachable** (view state never set). Now `/practice?view=dashboard`, view derived from URL/problem.
- Dashboard used wrong difficulty keys (`Easy`/`Medium`/`Hard` vs `beginner`/…), so bars were always zero; labels mismatched. Fixed; fake `285/365`, fake countdown and `Math.random()` heatmap replaced with real stats/7-day heatmap and a real daily challenge.
- `/bookmarks` and `/company-sets` nav links 404'd. Added the two routes.
- Bookmarks read a localStorage key nothing wrote; now loads from `GET /api/dsa/problems?bookmarked=true`.
- **There was no way to bookmark anything**: the page told you to click a star the workspace never had. Added the toggle in the workspace header (uses the existing `POST /api/dsa/problems/{slug}/bookmark`).
- Company Sets rendered random stars and an `alert()` over hardcoded data; now groups the real seeded problems by their `companies` tags.

## Real-browser verification (Reticle, in-app)

Reticle SDK was installed in `frontend/` (approved), the dev server restarted, and flows driven against the live app + live backend.

| Flow | Verdict | Evidence |
|---|---|---|
| Register a new student → lands on `/dashboard` | **verified: yes** | route changed to `/dashboard`; `POST /api/auth/signup 201`; tokens stored |
| Open curated problem from the list | **verified: yes** | route `?problem=largest-element`; `GET /api/dsa/problems/largest-element 200`; workspace rendered |
| Dashboard tab (`/practice?view=dashboard`) | **verified: yes** | "Daily Challenge" present; "Attempts by difficulty", "Last 7 days", "Solve rate" all present |
| Bookmark a problem from the workspace | **verified: yes** | `POST /api/dsa/problems/largest-element/bookmark 200`; button flips to pressed |
| Bookmarked problem appears on `/bookmarks` | **verified: yes** | "Largest Element" shown after navigation |
| Company Sets page | rendered real data | seeded companies grouped (Aster Research, Atlas Cloud, Bridgeworks, …) |

Screenshots/artifacts live in `frontend/.reticle/visual/runs/`.

## Not tested here
- **Code execution per language**: Judge0's public CE returned HTTP 502 during the smoke test (external outage), and Piston needs self-hosting. Both paths now fail cleanly with 503; grading logic is covered by unit tests (`test_sandbox_grading.py`, `test_piston_runner.py`).
- **AI 20-request/day cap / 429** and hint endpoints: need a live OpenRouter call (out of scope; no key spent).
- **Real-browser flow via Reticle**: the Reticle SDK is not installed in the app (that adds a dependency, which requires approval), so no live browser verdict was produced.

No commits were made.
