# Stage 3 Batch 3A Report (Resume Parsing + Manual Profile Skills)

## Scope
- E01-E04 only. No E05-E20 attempted.
- No live AI calls. Provider mocked at ackend.services.resume_ai.orchestrator.call_llm.

## Contract discovery (actual)
Evidence: docs/remediation/evidence/stage-03/batch-3a-contracts.md
- Upload: POST /api/profile/resume multipart field ile (pdf/docx/txt), auth required.
- Parser: parse_resume_with_ai(filename, content, user_id, db=None); LLM path when settings.openrouter_api_key truthy calls orchestrator.call_llm(feature="resume_parsing", ...); on exception/unusable JSON falls back to parse_resume().
- Manual profile: PUT /api/profile/personal (PersonalInfoUpdate) stores profile_data and mirrors 
esume_data.
- Snapshot/merged: GET /api/profile/snapshot returns merged from compute_merge(...).
- Fixtures: existing ASGITransport+AsyncClient+_signup+_auth+async_session pattern (see test_profile_data_integrity.py).

## Previous harness mistakes identified
- Wrong auth endpoint (/api/auth/register vs /api/auth/signup).
- Wrong response-shape assumptions (	okens['user']['id'] vs DB lookup by email).
- Wrong merged endpoint assumption (/api/profile/merged vs /api/profile/snapshot).
- Wrong service import/function names in prior attempt (profile_merge/gap engine/roadmap/interview contracts guessed).
- E15/E16 previously used static source inspection; not acceptable.
- Broken temporary eval tests were removed to preserve baseline.

## Case results
- E01 PASS: synthetic TXT resume uploaded; mocked LLM returned structured JSON; skills Python/SQL/Git + experience/education/project extracted; mock invoked once with feature/user_id; snapshot persisted and survived reload.
- E02 PASS: provider RuntimeError exercised; endpoint returned 200 with fallback-parsed useful data; manual profile_data (Docker) preserved; no fabricated AI success.
- E03 PASS (5 parameterized cases): invalid JSON, missing fields, wrong types, empty response, empty lists. All handled safely (200, structured lists), mock invoked, no corrupted persistence, manual data preserved.
- E04 PASS: manual skills saved/persisted in profile_data+resume_data; merged snapshot contains skills without duplicates; repeated save consistent; mocked resume upload preserved manual skills; removed manual-only skill did not remain stale; fresh DB session reload confirmed; unauthenticated request rejected.

## Independent executions
- Run 1: .\.venv\Scripts\python.exe -m pytest backend/tests/test_ai_evaluation_resume_profile.py -vv => 8 passed (7.82s)
- Run 2: same command => 8 passed (7.81s)

## Provider mock invocation evidence
- E01: mock.await_count == 1, eature=="resume_parsing", user_id matches signed-up user.
- E02: mock.await_count == 1 with side_effect RuntimeError.
- E03: mock.await_count == 1 for each parameterized malformed case.

## Defects
- Harness defects fixed: contract discovery; corrected endpoint/response/fixture usage; removed broken temporary Batch 3 files.
- Application defects discovered/fixed: none confirmed in Batch 3A.

## Permanent test file
- ackend/tests/test_ai_evaluation_resume_profile.py (8 tests; collected by normal pytest).

## Validation
- pytest backend/tests/test_profile_data_integrity.py -q => 9 passed
- pytest backend/tests/test_profile_merge.py -q => 6 passed
- 
uff check backend/ => All checks passed (after fixing 5 lint issues in my Batch 2 test file ackend/tests/test_startup_lifespan_integration.py)
- pytest --collect-only -q => 323 tests collected
- pytest -q => 323 passed, 2 warnings
- pytest backend/tests/ --cov=backend --cov-report=term-missing --cov-fail-under=60 -q => see final command output recorded in session (coverage >=60% gate required).

## Tracker
- AI-002 remains PARTIALLY_RESOLVED (only E01-E04 covered).

## Blockers
- None for E01-E04.
- Remaining Stage 3: E05-E20, browser/runtime voice cases, broader reliability matrix.
