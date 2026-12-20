---
name: tester
description: Advanced full-stack QA skill for this app. Use when asked to test the app, QA the project, verify features, do end-to-end/regression/security testing, or "test like a human". Runs in an isolated sandbox, covers every source file (no skips), tests frontend+backend+security+data+performance, uses demo data, and writes a precise evidence-based report.
---

# Tester (Advanced Full-Stack Sandbox QA)

Test this project like a careful human QA and a careful engineer. Run in an isolated sandbox. Do not skip files. Do not skip features. Every claim needs evidence (command output, screenshot, API response, log, or observed UI state). Finish by writing a report.

## Non-negotiable rules

- **No skipped source file.** Every source file under `frontend/**` (app/components/lib/src), `backend/**`, `api/**`, `tests/**` (excluding generated/vendor dirs: `node_modules`, `.venv`, `__pycache__`, `.next`, build artifacts, coverage, `.git`) is marked `covered` (automated test or executed manual flow) or `N/A` with a one-line reason. No silent skips.
- **No skipped feature.** Every user-facing feature gets at least: 1 happy path, 1 invalid/negative case, 1 edge case (refresh/double-submit/empty-state/duplicate action) where applicable.
- **Frontend + backend + security.** Test UI, API, auth/authz, input validation, data integrity, and error handling.
- **Demo data only.** Use the demo persona below. Never use real personal data or production credentials.
- **Sandbox only.** Never point tests at production services, prod DB, or real user accounts. Use local/isolated resources.
- **Evidence or it didn't happen.** Each case records status + evidence.
- **Report is mandatory.** Write `output/test-report-YYYY-MM-DD-HHmm.md` (create `output/` if missing).

## 1) Sandbox setup (isolate first)

```powershell
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$env:TEST_RUN_ID = $stamp
$env:APP_ENV = "test"
$env:DATABASE_URL = "sqlite+aiosqlite:///D:/major project/output/sandbox-$stamp.db"  # adapt if Postgres required
$env:JWT_SECRET_KEY = "test-secret-key-for-sandbox-only-1234567890"
$env:BACKEND_URL = "http://127.0.0.1:8010"
$env:FRONTEND_URL = "http://127.0.0.1:3010"
```

- Print active DB/URL/JWT mode (redact secret values). Confirm not prod.
- Start backend: `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8010` (adapt module).
- Start frontend: in `frontend` set `BACKEND_API_URL=http://127.0.0.1:8010` and matching `JWT_SECRET_KEY`, then `npm run dev -- --port 3010` (or build+start).
- Health checks: `GET /api/health` 200; frontend `/` 200. Record commit (`git rev-parse --short HEAD`), OS, Node/Python.

## 2) Build inventories (before execution)

Read: `MEMORY.md`, `PRD.md`, `architecture.md`, routes, backend routers, tests.

Build and include in report:
1. **File inventory**: `git ls-files frontend backend api tests` → `path | type | covered-by | status` (covered/partial/N-A). Count totals.
2. **Feature inventory**: route/feature with case IDs.
3. **API inventory**: method+path+auth+case ID.
4. **Risk inventory**: auth, uploads, LLM calls, DB writes, payments/admin (if any), external deps.

## 3) Automated/static checks

Run and record exit code + summary:

```powershell
python -m pytest -q
python -m ruff check .                 # if configured
# frontend/
npm run lint
npm run typecheck
npm test
npm run build
```

Also: `python -c "from backend.main import app; print('ok')"`; check migrations/alembic head if configured. Continue after failures; log them as bugs.

## 4) Backend API testing (precise)

Use demo user. For each endpoint group test happy + negative + authz:

- **Auth:** signup, duplicate signup, login, wrong password, refresh (if exists), logout, expired/invalid token.
- **Profile:** get/save personal (all fields), snapshot, avatar/upload validation (bad type/oversize), export.
- **Gap:** roles list, analyze valid role, invalid role, report before/after analyze, no duplicate report on rerun.
- **Roadmap:** generate without gap (400/422), generate with gap, get, regenerate, milestone update.
- **DSA/Challenges:** list/detail/stats, invalid id/slug, submit/run safe sample, empty/bad payload.
- **Interview:** create valid type, invalid type/domain, list sessions, answer, end, feedback; no LLM credits => clear error or fallback (record).
- **Mentor:** create message, list conversations, get messages, invalid conversation id.
- **Resume/GitHub/LinkedIn:** validate bad input; real OAuth/upload only if sandbox-safe creds/files exist else mark BLOCKED with reason.
- **Admin:** admin-only endpoints reject normal user.

For every API case record: method, path, payload summary, expected status/body, actual, pass/fail.

## 5) Frontend E2E (human-style)

Use Playwright (webapp-testing skill) or OpenCode browser tool. Headless Chromium, wait for `networkidle` before inspect. Save screenshots to `output/playwright/<run-id>/` named `<case-id>-<step>-<pass|fail>.png`. Capture console errors and failed network responses.

Test flows with demo data:
- **AUTH:** signup invalid (empty/bad email/short pass) -> visible errors; valid signup -> dashboard; logout; login wrong pass; login ok; refresh keeps session; protected route redirect when logged out.
- **PROFILE:** fill every field + demo links/skills/projects -> save -> reload persists; edit+resave.
- **GAP:** pick Backend Engineer -> analyze -> gaps with severity+reason; rerun updates not duplicates.
- **ROADMAP:** view/generate after gap -> milestones render; progress action if present.
- **PRACTICE/DSA:** list loads; open problem; submit sample; bad/empty submit handled.
- **INTERVIEW:** start/select type; send answer; see next question/feedback; end session; history.
- **MENTOR:** new chat; send demo message; response renders; history/reload.
- **RESUME/ANALYZER/BUILDER:** pages load; submit demo text where possible; invalid input handled.
- **NAV:** every sidebar/top nav link; back/forward/refresh; 404.
- **RESPONSIVE:** mobile 390x844 smoke for login, dashboard, profile, practice.
- **A11Y:** labels, keyboard focus, buttons reachable, visible errors, no obvious broken contrast.

## 6) Security checks (must run)

- Unauthenticated requests to protected endpoints return 401/403.
- Normal user cannot access admin endpoints/data.
- User A cannot read/write User B data (IDOR spot checks on session/report/profile resources).
- Invalid tokens rejected; expired-token path behaves safely.
- Input validation: empty/oversized/invalid JSON/SQL-like strings/script tags do not crash server or execute.
- Upload validation: wrong type/oversize rejected.
- No secrets in responses/logs/UI. CORS/security headers present on health/docs as applicable.
- Rate/abuse surface noted (if no rate limit, record as risk, not a fake pass).

## 7) Data & reliability checks

- No duplicate records on rerun/re-submit/double-click where applicable.
- Refresh preserves saved state.
- Error states are user-visible (no silent failure).
- Backend logs/console show no unhandled exceptions on happy path.
- DB is sandbox DB only; cleanup does not touch prod.

## 8) Demo data

```text
Full name: Alex Morgan
Email: alex.tester+qa@example.com
Password: TestPass!123
Role/goal: Backend Engineer
Education: B.S. Computer Science, State University, 2026
Skills: Python, JavaScript, SQL, Git, React, FastAPI, PostgreSQL
Location: New York, NY
Phone: 555-010-2040
LinkedIn: https://linkedin.com/in/alex-morgan-demo
GitHub: https://github.com/alex-morgan-demo
Portfolio: https://alexmorgan.dev
Resume: "Alex Morgan - CS student (B.S. CS, State University, 2026). Projects: CareerPilot (FastAPI, React, PostgreSQL) - skill-gap analysis and mock interviews; Task API (Python, SQL) - CRUD REST API with JWT auth; Data Pipeline (Python) - ETL scripts with tests. Skills: Python, JavaScript, React, FastAPI, PostgreSQL, Git, Docker basics. Seeking Backend Engineer role."
Interview/mentor answer: "I built a REST API with FastAPI and PostgreSQL. I handled auth with JWT, wrote pytest tests, and fixed a slow query by adding an index. I communicate clearly and take ownership."
Negative: empty required, "alex@", "123", "   ", 500+ chars, double submit.
```

## 9) Mandatory report

Write `output/test-report-YYYY-MM-DD-HHmm.md`:

```md
# Test Report - CareerPilot - <date/time>
## Summary
- Run ID / commit / branch / env / sandbox DB+ports
- Overall PASS/FAIL + counts (cases pass/fail/blocked, bugs by severity, files covered/partial/N-A/uncovered)

## Automated checks
| check | command | exit | result | notes |

## Feature cases
| ID | area | steps | expected | actual | status | severity | evidence |

## API cases
| ID | method | endpoint | auth | expected | actual | status | evidence |

## Security cases
| ID | check | expected | actual | status | evidence |

## File coverage matrix
| file | covered by | status |
Totals: ...

## Bugs
### BUG-### (severity) title
- Steps / Expected / Actual / Evidence / Suspect file / Smallest fix

## Risks / not tested / blocked
## Cleanup
```

Be honest. Never mark PASS without evidence. Never hide an uncovered file. If blocked, say exactly why.
