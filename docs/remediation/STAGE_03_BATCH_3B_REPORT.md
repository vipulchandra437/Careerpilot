# Stage 3 Batch 3B Report (Gap Analysis + Roadmap E05-E09)

## Scope
E05-E09 only. No live AI calls. No Batch 3C.

## Contract discovery
See docs/remediation/evidence/stage-03/batch-3b-contracts.md.
- Gap: POST /api/gap/analyze -> run_gap_analysis() (deterministic + optional LLM feature=gap_analysis; fallback on LLM failure; upsert GapReport by snapshot+role). No match_score field in response.
- Roadmap: POST /api/roadmap/generate schedules _generate_roadmap_background; run_roadmap_generation() (feature=roadmap) falls back to deterministic milestones on provider/parse failure; _upsert_roadmap carries progress by (skill,action_type,action_id) and challenge saved-id; mark_generation_failed sets failed+error+version bump; PATCH milestone updates status/reorders.

## Results
- E05 PASS: real gap endpoint; provider unavailable mocked at orchestrator.call_llm (invoked). Deterministic fallback returned SQL/Docker missing, Python/Git not missing, no invented skills, persisted/reload OK.
- E06 PASS: mixed-case/duplicate skills satisfied requirements; no missing/invented gaps; persisted. Zero-gap roadmap generation returned ready (not failed) with no fake missing-skill milestones.
- E07 PASS: real run_roadmap_generation with valid mocked LLM JSON; mock invoked (feature=roadmap); ready roadmap persisted with ordered valid milestones; GET returned persisted state.
- E08 PASS: provider exception/malformed JSON/empty response/missing credentials all used deterministic fallback (ready, useful SQL milestone). E08b: unexpected background exception exercised real wrapper path -> failed terminal marker+error+version bump; GET returned failed (not pending/404).
- E09 PASS: completed milestone via PATCH survived regeneration failure (wrapper failure path) with preserved milestones/progress, failed status/error/version bump, no duplicates. Successful regeneration cleared failure, carried matching completed milestone by action key, new milestone not falsely completed; reload confirmed.

## Independent executions
- Run 1: pytest backend/tests/test_ai_evaluation_gap_roadmap.py -vv => 9 passed (4.21s)
- Run 2: same => 9 passed (4.17s)
- Combined 3A+3B: pytest backend/tests/test_ai_evaluation_resume_profile.py backend/tests/test_ai_evaluation_gap_roadmap.py -vv => 17 passed (8.29s)

## Provider mock evidence
- E05: gap_engine.orchestrator.call_llm awaited once, feature=gap_analysis.
- E07: roadmap orchestrator.call_llm awaited once, feature=roadmap.
- E08: provider exception/malformed/empty mocked call_llm invoked; missing-credentials path used no-key fallback.
- E09: call_llm mocked for initial/successful regeneration; background failure used mocked run_roadmap_generation raising.

## Defects
- Harness defects fixed: ruff semicolon/unused-var issues in new test file.
- Application defects discovered/fixed: none confirmed.

## Validation
- Related regressions: test_gap_report_staleness.py, test_analysis_refresh_journey.py, test_roadmap_generate_api.py, test_student_journey.py => 17 passed.
- ruff check backend/ => pass.
- pytest --collect-only -q => 332 collected.
- pytest -q => 332 passed, 2 warnings.
- coverage: 332 passed, 2 warnings, 84.14% (>=60%).
- validate_remediation_tracker.py => OK.
- git diff --check => no diff-check errors (only pre-existing LF warnings in unrelated files).

## Tracker
AI-002 remains PARTIALLY_RESOLVED (E01-E09 covered; E10-E20/browser/runtime reliability pending).
