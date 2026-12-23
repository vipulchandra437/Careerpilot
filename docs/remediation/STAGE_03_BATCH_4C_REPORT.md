# Stage 3 Batch 4C Report — AI Usage Persistence, Cost Accounting and Idempotency

- Date: 2026-12-23
- Project: CareerPilot (`D:\major project`, `vipulchandra437/Careerpilot`, `main`)
- HEAD at start: `422b0ad`
- Scope: RB-06, RB-07, RB-08, RB-09, audit findings A4/A5, evaluation case E20, corrective challenge-retry accounting.
- Environment: disposable local PostgreSQL 16.8 on `127.0.0.1` only, mocked providers, synthetic users, no production access, no paid calls.
- Batch 4D was not started.

## Summary

| Item | Result |
|---|---|
| Usage persistence + idempotency | IMPLEMENTED (operation/attempt unique key, savepoint-safe helper) |
| Unknown usage/cost representation | IMPLEMENTED (`usage_status`, `cost_status`; legacy stays NULL/ambiguous) |
| Quota seeding anti-inflation | IMPLEMENTED (distinct logical operations) |
| Voice/cross-runtime quota | IMPLEMENTED (admit + record endpoints, voice route wired, fails closed) |
| Migration 022 | ADDITIVE, tested fresh SQLite + genuine legacy PG + repeat upgrade |
| Backend regression with PG | **544 passed, 0 skipped, 0 failed, 3 warnings** (baseline 519) |
| Coverage | **88.70%** (baseline 88.26%) |
| Frontend | lint/typecheck PASS, **146 tests PASS** (baseline 140), build PASS |
| Unified AI eval x2 | 45/45 execution PASS; **38 VERIFIED / 7 PARTIAL** (E20 now VERIFIED) |
| Corrective-retry policy | RECORDED (2 admissions) - owner approval required to change |

## Accounting policy (M2)

Documented in `docs/remediation/AI_USAGE_ACCOUNTING_POLICY.md`. The five concepts are kept separate: logical admission, provider attempt, provider usage/charge, replayed operation, deterministic fallback. Preserved guarantees: 200/user/UTC-day default, atomic reservation before dispatch, no dispatch after rejection, no extra slot for internal retries, no refund after admission, user isolation.

The quota unit remains one `call_llm` invocation. Challenge generation's corrective retry invokes `call_llm` twice, so one user action can consume two admissions. This batch records the behavior (U08) and proposes a one-admission policy for owner approval; the semantics were not changed.

## Confirmed defects and fixes (M3/M4/M7)

| ID | Defect | Root cause | Fix |
|---|---|---|---|
| B4C-D01 | No durable usage identity or duplicate protection | Callers inserted rows directly | `operation_id`/`attempt_index` + unique constraint + idempotent `record_usage` |
| B4C-D02 | Missing usage metadata / unknown pricing indistinguishable from true zero | Numeric-only `LLMResponse` | `usage_status`/`cost_status`; aggregates exclude unknown/legacy and count them |
| B4C-D03 | Quota seeding counted provider attempts as admissions | `COUNT(*)` seed SQL | `COUNT(DISTINCT COALESCE(operation_id, 'legacy:' || id))` |
| B4C-D04 | Voice path bypassed quota and usage accounting | Next.js chain dispatched directly | `/api/ai/quota/admit` + `/api/ai/usage/record`; voice route admits before dispatch, records after, fails closed |

## Idempotency and replay (M3)

- `record_usage` is idempotent per `(operation_id, attempt_index)`: sequential replay (U10) and PostgreSQL concurrent finalization (U20) both leave exactly one row.
- Distinct operations get distinct rows (U12).
- Operation ids are owned by one user; a cross-user replay raises `PermissionError` (U14; API returns 409).
- Concurrent conflict recovery uses a savepoint, so the caller's transaction stays usable (U13/U20).
- Q15 remains a single-invocation test and is **not** claimed as replay idempotency (A4 reconciled).

## Token and cost accuracy (M4)

- `known` + `estimated`: provider usage present and model priced.
- `unknown`: missing usage metadata or unknown model price - never presented as zero.
- `zero_known`: provider usage known to be zero.
- Legacy rows (NULL status) are excluded from known totals and reported as `legacy_calls`; admin UI labels incomplete accounting.
- No provider prices were invented; all cost uses the documented `llm_pricing` table.

## Voice and cross-runtime accounting (M6)

- Admission: `POST /api/ai/quota/admit` reserves atomically on the shared `llm_daily_usage` counter (429 at limit).
- Recording: `POST /api/ai/usage/record` takes provider-derived tokens, computes cost server-side, validates bounds, and is idempotent per operation.
- Voice route: admission before any provider dispatch; on 429/500 it does not dispatch (fail closed) and the existing bank fallback keeps the interview usable; successful provider usage is recorded with the operation id.
- The same user cannot bypass the daily limit through voice (V08 proves one shared counter).
- No credentials are exposed to the client; the route forwards the existing JWT.
- Physical microphone/browser lifecycle remains Batch 5.

## Migration verification (M5)

`022_llm_usage_accounting` (down_revision `021_llm_daily_usage_quota`) adds nullable columns, a unique `(operation_id, attempt_index)` constraint and an operation index.

- Fresh SQLite: columns and head revision present.
- Legacy SQLite at 021 with existing usage/quota rows: rows and counters preserved, metadata NULL, repeat upgrade safe.
- Genuine legacy PostgreSQL (columns/constraint/index dropped at 021): upgrade re-adds them, existing row preserved with NULL metadata.
- Read-only schema verification at head passes (new columns are required by `scripts/verify_db_schema.py`).
- No historical data loss.

## U01-U20 matrix

| Case | Result |
|---|---|
| U01 known usage/pricing | PASS |
| U02 missing usage metadata | PASS (unknown, not zero) |
| U03 unknown model pricing | PASS (unknown cost) |
| U04 genuine zero | PASS (`zero_known`) |
| U05 timeout after admission | REFERENCED Q12 |
| U06 provider failure | REFERENCED Q11 |
| U07 retry then success | PASS (attempt 2, one row) |
| U08 corrective challenge retry | PASS as recorded (2 admissions; policy decision pending) |
| U09 quota rejection | PASS (no dispatch, no row) |
| U10 sequential replay | PASS (1 row) |
| U11 concurrent duplicate | PASS via U20 (PostgreSQL) |
| U12 distinct requests | PASS |
| U13 persistence conflict recovery | PASS |
| U14 user isolation | PASS |
| U15 UTC rollover | REFERENCED Q10 |
| U16 exhausted quota | REFERENCED Q02 |
| U17 voice usage accounting | PASS (V04-V09) |
| U18 shared backend/voice limit | PASS (V08) |
| U19 legacy totals/seed | PASS |
| U20 SQLite/PostgreSQL transaction consistency | PASS (PostgreSQL duplicate finalization; SQLite U10/U13) |

## AI evaluation (M8)

| Run | Execution | Acceptance |
|---|---|---|
| `batch4c-final-run1` | 45/45 PASS | 38 VERIFIED / 7 PARTIAL / 0 UNVERIFIED / 0 FAILED |
| `batch4c-final-run2` | 45/45 PASS | 38 VERIFIED / 7 PARTIAL / 0 UNVERIFIED / 0 FAILED |

Both runs: 146 backend + 22 frontend mapped tests passed, 0 issues. E20 moved to VERIFIED. Carried cases: E17/E18 (PARTIAL, narrowed limitations), E14 -> 4D, E15/E16 -> 5, E01/E03 -> 6.

## Remaining blockers

- Corrective challenge-retry quota policy: owner approval needed (currently 2 admissions).
- Voice cost remains `unknown` for provider models not in the backend pricing table (honest, not fabricated).
- Pillow `CVE-2026-137940` dependency audit (separate release blocker).
- DB-004 production database verification (separate release blocker).
- Remote CI verification of these changes (not pushed in this batch).

## Files changed

Backend: `backend/ai/orchestrator.py`, `backend/models/llm_usage.py`, `backend/services/usage.py` (new), `backend/services/{interviews,resume_analysis,resume_ai,roadmap,gap_engine,coding_challenges,mentor}.py`, `backend/api/ai_usage.py` (new), `backend/api/admin_usage.py`, `backend/main.py`, `alembic/versions/022_llm_usage_accounting.py` (new), `scripts/verify_db_schema.py`.

Tests: `backend/tests/test_ai_usage_accounting.py` (new), `backend/tests/test_voice_quota_api.py` (new), `backend/tests/test_migration_022_usage_accounting.py` (new), `backend/tests/test_admin_users_usage.py`, `backend/tests/test_resume_ai.py`, `tests/evaluation/{run_ai_evaluation.py,ai_evaluation_registry.json}`.

Frontend: `frontend/lib/llm.ts`, `frontend/app/api/interview/turn/route.ts`, `frontend/app/admin/usage/page.tsx`, `frontend/lib/llm-quota.test.ts` (new).

Docs: `docs/remediation/AI_USAGE_ACCOUNTING_POLICY.md` (new), `STAGE_03_BATCH_4C_REPORT.md` (this file), `evidence/stage-03/batch-4c-results.json` (new), `CURRENT_PROGRESS.md`, `AI_RELIABILITY_BACKLOG.md`, `REMEDIATION_TRACKER.md`, `AI_DAILY_QUOTA_POLICY.md`.

## Verdict

**PASS (local)** for Batch 4C scope, with the corrective-retry policy decision, voice cost coverage and CI verification outstanding.

## Readiness for Batch 4D

**READY** on owner go-ahead. Batch 4D was not started.

## External audit / roadmap / phase tracker reconciliation

- Audit: A4 (Q15 is not replay idempotency) is reconciled - replay idempotency is now proven by U10/U20; A5 (unknown cost as zero) is reconciled by explicit statuses. RB-06/RB-07/RB-08/RB-09 main gaps are implemented with remaining policy items listed above.
- Roadmap: mark Batch 4C complete locally; Batch 4D next; corrective-retry policy approval is a pending decision.
- Phase tracker: Stage 3 remains incomplete until 4D/5/6 and the release blockers; update AI-002 evidence to include Batch 4C.

## Batch 4C targeted closure

A7/A8 trust-boundary findings were corrected (durable admissions, internal-auth recording, server-computed cost, stored-record responses). Backend with PG: 552 passed. Coverage: 88.62% (-0.08, explained). Frontend: 147 tests, lint/typecheck/build PASS. Unified eval x2: 45/45 execution, 38 VERIFIED / 7 PARTIAL. Corrective-retry quota policy remains unchanged pending owner approval. Evidence: `batch-4c-closure-results.json`.

## Attempt accounting and recovery (final)

`_persist_attempt` traces every dispatched attempt (outcome + unknown usage on failure) under one operation id; caller success persistence is idempotent against it. Recovery: admission consumption and usage insert are one transaction; unrelated integrity errors propagate; the voice runtime retries recording once. Backend with PG: 558 passed; coverage 88.76%; frontend 148 tests + build; eval x2 45/45 execution, 38 VERIFIED / 7 PARTIAL. Migration 024 verified. Evidence: `batch-4c-attempt-results.json`.
