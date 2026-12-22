# 10 Remediation Roadmap

## Stage 1 — Critical blockers

- Issues: QA-001, FINAL-001, DB-008, OPS-012.
- Objective: make main lint-clean and CI-verifiable.
- Files: `backend/models/__init__.py`, `backend/services/interviews.py`, CI workflow if needed.
- Steps: remove unused import/f-string/unused var; run ruff+pytest; confirm GitHub Actions green.
- Verify: `python -m ruff check backend/`, `python -m pytest -q`.
- Exit: Ruff passes, CI green on main.

## Stage 2 — Build and CI stability

- Issues: FE-001, QA-016, QA-018, OPS-002.
- Objective: stable required gates.
- Files: `frontend/package.json`, workflows.
- Verify: lint/typecheck/test/build in CI.
- Exit: required checks block merges.

## Stage 3 — Database consistency

- Issues: DB-001/005/006/008/012.
- Objective: Alembic as prod source of truth.
- Files: alembic versions, backend startup, CI.
- Verify: clean Postgres `alembic upgrade head` + smoke.
- Exit: migration CI passes.

## Stage 4 — Core feature correctness

- Issues: AI-001/LOGIC-005/UX-001, QA-007/QA-012, LOGIC-004/006.
- Objective: complete interview/gap flows.
- Files: interview service/api/frontend, gap/profile/roadmap tests.
- Verify: sandbox interview start+answer+end without credits (degraded) or with provider; gap regression test.
- Exit: core workflows pass E2E.

## Stage 5 — AI reliability

- Issues: AI-002/003/004/005/006/008.
- Objective: predictable degraded behavior and cost control.
- Verify: mocked provider failures, staging live smoke with budget cap.

## Stage 6 — Frontend and UX improvements

- Issues: FE-002/FE-003/UX-001/002/003/006/013/016.
- Objective: clear states/errors and env alignment.
- Verify: Playwright smoke + manual UX pass.

## Stage 7 — Testing and regression coverage

- Issues: QA-002/003/005/007/008/011/012.
- Objective: prevent regressions.
- Verify: pytest+Playwright+contract tests in CI.

## Stage 8 — Performance improvements

- Issues: PERF-001/003/005/007/008.
- Objective: measure before tuning.
- Verify: Lighthouse/bundle budget/EXPLAIN.

## Stage 9 — Documentation cleanup

- Issues: DOC-001/002/003/006/007/008/013/015.
- Objective: one canonical status.
- Files: README/MEMORY/PHASE/docs index.
- Verify: docs match commands and known limits.

## Stage 10 — Production readiness

- Issues: OPS-001/003/008/009/014/021, SEC-001/003/004/005/011, API-002.
- Objective: safe deploy.
- Verify: staging+prod smoke, env checklist, migration check, rollback drill.