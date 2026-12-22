# 04 Test and Build Report

## Environment

- OS: Windows (win32)
- Python: 3.12.10 (`.venv` present; ruff run via `.venv`)
- Node: v24.22.0
- npm: 11.19.1
- Branch/commit: `main@1b1646c`

## Commands executed (evidence)

| Command | Status | Exit | Result |
|---|---|---:|---|
| `git rev-parse --short HEAD` / `git status` / `git branch -a` | pass | 0 | main@1b1646c; clean except .reticle/issues.json + local frontend tool dirs; remotes include master/master1/practice/welcome/app-theme |
| `.\.venv\Scripts\python.exe -m pytest -q` | pass | 0 | **249 passed, 1 warning** in 44.67s (StarletteDeprecationWarning HTTP_422_UNPROCESSABLE_ENTITY) |
| `.\.venv\Scripts\python.exe -m ruff check backend/` | fail | 1 | **3 errors**: F401 `ChallengeTopic` unused import (`backend/models/__init__.py:12`), F541 f-string no placeholders (`backend/services/interviews.py:84`), F841 unused `total` (`backend/services/interviews.py:487`) |
| `cd frontend; npm run lint` | pass | 0 | `✔ No ESLint warnings or errors` (note: `next lint` deprecated warning) |
| `cd frontend; npm run typecheck` | pass | 0 | `tsc --noEmit` clean |
| `cd frontend; npm test` | pass | 0 | **5 files passed, 27 tests passed** (vitest 3.2.7) |
| `cd frontend; npm run build` | pass | 0 | Production build succeeded; 28 routes (static/dynamic as shown by Next) |
| Isolated sandbox API smoke (httpx/uvicorn, temp sqlite) | pass/partial | 0 | Auth/profile/gap/roadmap/DSA/mentor/challenges/sessions passed; interview start 200 with fallback; interview follow-up 502 when OpenRouter 402 quota; IDOR blocked |

## Coverage

- Coverage report not generated in this pass (`pytest --cov` not run). Prior README claims 226 tests; actual suite is 249.

## Failed tests

- No pytest failures. Lint failed (ruff).

## Build results

- Frontend production build: PASS.

## Environment limitations

- No production DB/Neon. No real OpenRouter credits for paid follow-ups. No live GitHub/LinkedIn OAuth, S3, Judge0 staging/prod.
- Ruff not installed in system Python; `.venv` used.

## Missing tests (high value)

- Regression: profile skills saved -> gap analyze marks skills matched (QA-007).
- Regression: interview start fallback when LLM raises (QA-012).
- Integration: save skills -> analyze gap -> roadmap generate.
- Admin/non-admin authorization matrix.
- Postgres `alembic upgrade head` on clean DB.
- Playwright E2E for auth/dashboard/gap/roadmap/interview.