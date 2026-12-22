# Stage 3 Batch 3F Report (Unified AI Evaluation & Evidence Reconciliation)

## Identity
- Project: `D:\major project` (`vipulchandra437/Careerpilot`, `main`)
- No prod DB, no live AI calls, no paid API usage, no .env changes.

## What changed
- Replaced broken static harness `tests/evaluation/run_ai_evaluation.py` with registry-driven unified runner.
- Added machine-readable case registry: `tests/evaluation/ai_evaluation_registry.json` (E01-E20, required subcases, code paths, test mappings, limitations).
- Added runner regression tests: `tests/evaluation/test_run_ai_evaluation.py`.

## Unified runner
- Command: `.\.venv\Scripts\python.exe tests/evaluation/run_ai_evaluation.py`
- Runs backend eval pytest files + frontend voice/llm vitest files in fresh subprocesses.
- Captures JUnit XML + stdout/stderr + JSON/MD report per run.
- Maps results to E01-E20; detects missing/duplicate/skipped/invalid/stale/missing-junit issues.
- Exit code: 1 on execution/infra/mapping failure; 0 on execution pass; `--strict-acceptance` returns 2 when any case not VERIFIED.

## Independent executions
- Run 1 (`run1`): 20/20 execution PASS. 11 VERIFIED / 9 PARTIAL / 0 UNVERIFIED / 0 FAILED. Backend 41 passed, frontend 13 passed. Issues: none.
- Run 2 (`run2`): identical summary. Issues: none.
- Repeatability: consistent.

## Acceptance reconciliation (honest)
- VERIFIED: E03,E04,E05,E06,E07,E08,E09,E10,E11,E12,E13.
- PARTIAL: E01,E02,E14,E15,E16,E17,E18,E19,E20 (tests pass but policy/architecture/edge/browser/concurrency gaps remain).
- FAILED/UNVERIFIED: none.

## Key gaps carried to Batch 4
See `docs/remediation/AI_RELIABILITY_BACKLOG.md` (RB-01..RB-12): backend timeout config, SDK retry control, Retry-After/backoff, atomic daily limit, Postgres concurrency proof, usage persistence/duplicate prevention, unknown/missing usage representation, voice usage accounting, cross-runtime quota consistency, text feedback source labeling, voice edge-case coverage.

## Runner regression tests
- `tests/evaluation/test_run_ai_evaluation.py`: 11 passed.

## Validation (fresh)
- `python -m ruff check backend/` PASS
- `python -m pytest --collect-only -q` 367 collected
- `python -m pytest -q` 367 passed, 2 warnings
- `python -m pytest backend/tests/ --cov=backend --cov-report=term-missing --cov-fail-under=60 -q` 367 passed, 2 warnings, 85.25%
- Frontend: `npm run lint` PASS, `npm run typecheck` PASS, `npm test` PASS (133 tests), `npm run build` PASS, `npm run typecheck` PASS
- `python scripts/validate_remediation_tracker.py` PASS
- `git diff --check` PASS

## Tracker
- AI-002 remains PARTIALLY_RESOLVED.
- Original 28-issue IDs unchanged.
