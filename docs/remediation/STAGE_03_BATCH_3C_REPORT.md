# Stage 3 Batch 3C Report (Mentor + Text Interview E10-E14)

## Scope
E10-E14 + connected journey. No live AI calls. No Batch 3D.

## Contract discovery
See docs/remediation/evidence/stage-03/batch-3c-contracts.md.
- Mentor: POST /api/mentor/messages saves user message before LLM call; on LLM exception returns 502 safe message; dedupes same user content when last turn is user with no assistant reply.
- Interviews: start falls back to deterministic opening question when LLM unavailable; submit_answer saves student answer then falls back to deterministic follow-up with degraded=true on LLM failure; conclude_session uses deterministic closer on failure; generate_feedback falls back to deterministic per-turn feedback on LLM/parse failure.

## Results
- E10 PASS: provider unavailable/missing config produced safe 502; user message persisted once, no assistant fabricated; history reload/fresh DB showed message; other user unaffected.
- E11 PASS: failed attempts preserved single user message; retry reused message and stored one assistant reply; two failures then success no duplicates; new message after success added; identical text after successful turn added as legitimate new message.
- E12 PASS: missing credentials/provider unavailable/empty response/malformed output all created session with deterministic non-empty opening question, correct ownership/status, persisted/listed.
- E13 PASS: follow-up failure kept answer saved once, returned degraded=true+message, deterministic follow-up persisted, ordering preserved, session active, reload/recovery worked, consecutive failures/empty/malformed follow-up degraded safely.
- E14 PASS: evaluation fallback deterministic/safe for provider failure, missing config, empty response, invalid JSON, missing fields, invalid scores; scores bounded 1-5; items reference real turns/quotes; persisted/reload; no duplicate feedback rows; transcript unchanged; short/no-student-answer cases safe.
- Connected journey PASS: mentor fail/retry + interview fallback start/answer/complete/feedback + reloads all consistent.

## Application defect fixed
- ackend/services/interviews.py clean_question() returned empty string for fence-only/malformed LLM output (e.g. `), causing empty opening question or 502 instead of deterministic fallback. Fixed by raising when cleaned text is empty; _next_question() also falls back on unusable cleaned output for opening questions.

## Limitation documented
- InterviewFeedback has no explicit fallback/source indicator field; deterministic fallback is verifiable by runtime behavior/tests but not labeled in stored record. Minimal correction deferred (would require schema migration).

## Independent executions
- Run 1: pytest backend/tests/test_ai_evaluation_mentor_interviews.py -vv => 16 passed
- Run 2: same => 16 passed
- Combined 3A+3B+3C: 33 passed

## Validation
- Existing regressions: test_mentor.py test_interviews.py test_student_journey.py => 24 passed
- ruff check backend/ => pass
- pytest --collect-only -q => 348 collected
- pytest -q => 348 passed, 2 warnings
- coverage: 348 passed, 2 warnings, 84.97% (>=60%)
- validate_remediation_tracker.py => OK
- git diff --check => pass

## Tracker
AI-002 remains PARTIALLY_RESOLVED (E01-E14 covered; E15-E20/browser/runtime reliability pending).
