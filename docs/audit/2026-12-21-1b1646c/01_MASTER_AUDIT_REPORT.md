# 01 Master Audit Report

## Audit metadata

- Project: CareerPilot (`https://github.com/vipulchandra437/Careerpilot`)
- Local dir: `D:\major project`
- Date: 2026-12-21
- Branch: `main`
- Commit: `1b1646c` (“Add project skills, reports, and production checklist”)
- Auditor mode: read-only, evidence-based. No source/config/DB/deploy/branch changes.

## Evidence summary

- Git: `git status` clean except `.reticle/issues.json` and local frontend tool dirs (`frontend/.claude/.codex/.gemini/.github/.windsurf`). Remote branches present: `main, master, master1, app-theme, hero-login, merge-careerpilot, practice-studio, practice-ui, welcome-clean, welcome-page, copilot/fix-frontend-job-failure`.
- Backend: `python -m pytest -q` => **249 passed, 1 warning**. `python -m ruff check backend/` => **3 errors**.
- Frontend: `npm run lint` => pass (Next lint deprecation notice). `npm run typecheck` => pass. `npm test` => **27 passed**. `npm run build` => pass (28 routes).
- Sandbox API smoke (isolated, this session): signup/login/dup/wrong-pass, profile save+skills, gap analyze/report, roadmap generate/get milestones, DSA/challenges list, mentor message, interview sessions list, interview start fallback, IDOR session blocked.
- Not verified: production DB/Vercel, real OpenRouter-funded follow-ups, real OAuth/GitHub/LinkedIn/Judge0/S3, full browser visual/a11y regression.

## Phase 0 — Discovery

- Stack: FastAPI + SQLAlchemy + Alembic backend; Next.js 15 + React/TS/Tailwind frontend; Prisma interview DB schema; OpenRouter/Groq/Gemini integrations.
- Root docs present: AGENTS/README/MEMORY/PHASE/PRD/RULES/DESIGN/architecture/PROMPT/CAREERPILOT_AUDIT/PROJECT_AUDIT_REPORT/REPORT/M2/M3/DEPLOYMENT/DB_OPERATIONS/PERFORMANCE/SECRETS.
- Active code: `backend/`, `frontend/`, `alembic/`, `api/`, `tests/`. Historical/generated/local: `output/`, `graphify-out/`, root DB/log files, many root reports.

## Phase 1 — Git/branch

- Main is current. Diverged remote histories: `main...origin/master` = `159 20` (same for master1). Multiple feature branches exist remotely. Risk: unmerged work/conflicts. See `05_GIT_AND_BRANCH_REPORT.md`.

## Phase 2 — Architecture

- Split architecture: FastAPI backend API + Next frontend; Next also has server actions/routes and Prisma DB for interview/targets/progress. This is functional but creates dual auth/DB config surface (ARCH-001/ARCH-002).
- LLM access is centralized in backend orchestrator for backend features; frontend has separate LLM chain for voice interview (documented by rules amendment historically).
- Background work exists for roadmap generation.

## Phase 3 — Frontend

- Build/lint/typecheck/tests pass. Large practice chunk (147 kB) noted. Dashboard previously failed on env mismatch; fallback added in code (FE-002 fixed in code). Signup validation improved (`noValidate`). Resume analyzer hook dep warning fixed.
- Unverified: full browser/a11y/mobile regression, all form edge states, prod env.

## Phase 4 — Backend/API

- pytest 249 passed. Ruff fails with 3 errors (QA-001/FINAL-001): unused `ChallengeTopic` import (`backend/models/__init__.py:12`), f-string no placeholder (`backend/services/interviews.py:84`), unused `total` (`backend/services/interviews.py:487`).
- API smoke confirmed core endpoints. Interview follow-up still returns 502 when LLM unavailable (AI-001/UX-001/LOGIC-005) but answer is preserved.

## Phase 5 — Database/migrations

- Alembic revisions 001-019 present. 018/019 no-op (confirmed). 006 converted to no-op (matches baseline decision) — fixed in this session, but Postgres historical-stamp verification still needed (DB-005/DB-008).
- Startup uses `create_all` + narrow helper (DB-006) — pragmatic but can mask drift.
- Prisma schemas exist for interview/target/progress (`frontend/prisma/schema.prisma`, `schema.prod.prisma`).

## Phase 6 — AI/LLM

- Backend orchestrator handles LLM calls with usage logging. Interview opening question now has deterministic fallback when LLM unavailable (fixed). Follow-up has no fallback (by test/spec). OpenRouter credits blocked live follow-up in sandbox (402) (AI-001).
- Frontend voice interview has provider chain (Groq/Gemini/OpenRouter) not live-verified.

## Phase 7 — Core workflows

| Workflow | Status | Evidence |
|---|---|---|
| Onboarding/signup/login | VERIFIED WORKING (sandbox/API) | signup 201, login 200, wrong pass 401, dup 409 |
| Profile save/snapshot | VERIFIED WORKING | profile save 200, snapshot returns skills |
| Gap analysis | VERIFIED WORKING (with caveat) | analyze 200, matched saved skills; presentation needs review (LOGIC-006) |
| Roadmap generation | VERIFIED WORKING (sandbox) | generate 200, get milestones=5; prior “500 first gen” not reproduced |
| Coding practice/DSA | PARTIALLY VERIFIED | list endpoints 200, counts returned; run/submit not fully E2E |
| AI mentor | VERIFIED WORKING (sandbox) | message 200 |
| Mock interview | PARTIALLY WORKING | start 200 (fallback), sessions list 200, answer 502 without LLM credits, end 200 |
| Readiness/dashboard | PARTIALLY VERIFIED | readiness route/auth depends on env; dashboard fallback added; no full prod-like UI E2E |
| Admin operations | UNVERIFIED | routes exist; no admin-role smoke in this pass |

## Phase 8 — Security (defensive)

- Positive: auth required on protected endpoints (401 observed), invalid token rejected, duplicate signup blocked, basic validation present, IDOR interview session check blocked (404). No secrets printed.
- Gaps/unknowns: rate limiting/throttling not verified (SEC-005/SEC-011), refresh replay semantics unverified (SEC-002), dependency/secret scanning not run (SEC-003/SEC-004), CORS/prod headers unverified (SEC-007/SEC-010), localStorage token tradeoff (SEC-017). See CSV.

## Phase 9 — Tests/QA

- pytest 249 passed / 1 warning. ruff 3 errors. Frontend lint/typecheck/vitest/build pass.
- Missing: Ruff gate green, follow-up fallback/degraded-mode tests decision, Playwright CI, Postgres migration CI, dependency audit.

## Phase 10 — Performance

- No load tests. Build shows practice chunk 147 kB / shared 103 kB. AI endpoints latency/cost depend on provider. (PERF-001..008 unverified/low.)

## Phase 11 — Deployment/DevOps

- Vercel config, deploy docs, Docker/Judge0 artifacts present. GitHub push succeeded for `1b1646c`. Vercel/GitHub Actions/production state not confirmed. (OPS-003/008/009/012/014.)

## Phase 12 — Docs/progress

- README stale (226 tests/Ruff clean claim). MEMORY/PHASE need dated update for fixes. Prior audits conflict with HEAD. (DOC-001/002/003/006/013/015.)

## Phase 13 — Prior findings reverification

| Prior finding | Status | Evidence |
|---|---|---|
| Ruff errors in backend/models/__init__.py and services/interviews.py | CONFIRMED | `ruff check backend/` shows F401 in models/__init__.py and F541 in services/interviews.py (plus F841 total) |
| Roadmap frontend not handling failed generation status | UNVERIFIED | not re-tested in browser this pass |
| Roadmap regeneration polling timeout/misleading empty state | UNVERIFIED | not re-tested |
| Alembic 018/019 no-op | CONFIRMED | both files return/pass no-op |
| DSA Studio models missing from SQLAlchemy metadata registration | UNVERIFIED | not proven in this pass; models imported in app/models |
| Mocked AI tests require nonempty OPENROUTER_API_KEY | UNVERIFIED | full suite passed in local env; env-specific case not isolated |
| README test counts outdated | CONFIRMED | README says 226; actual 249 passed |
| GitHub Actions may fail due to backend lint errors | CONFIRMED (likely) | ruff fails locally |
| main and master independent histories | CONFIRMED | divergence 159/20 |
| Vite alternative features absent from main | UNVERIFIED | not fully compared |
| Multiple audit reports inconsistent | CONFIRMED | root reports conflict with current HEAD |
| Production deployment docs may not reflect latest commit | UNVERIFIED | no prod verification |
| Frontend local setup may omit Prisma DB init | PARTIALLY CONFIRMED | Prisma required for interview/dashboard; setup burden exists |
| Production readiness claims exceed evidence | CONFIRMED | lint fails, env/provider deps remain, prod not verified |

## Root-cause themes

- Environment/config drift across two stacks (JWT/DB/provider). 
- Lint/CI gate not enforced on pushed code.
- Dual DB architecture increases operational complexity.
- Documentation lag after rapid fixes.

## Audit limitations

- No production access, no paid LLM calls, no live OAuth/S3/Judge0, no full browser a11y/mobile sweep, no Postgres migration CI, no dependency/secret scan. 
- Findings are evidence-based where noted; many items marked UNVERIFIED.

## Final verdict

**CONDITIONAL GO** for MVP staging/dev with env alignment; **not fully verified production-ready** until QA-001 fixed, CI green, Postgres migration verified, provider/env staging smoke passes, and docs updated.
