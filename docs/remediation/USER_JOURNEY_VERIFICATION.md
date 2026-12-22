# User Journey Verification (Stage 4, local)

## Automated synthetic journey (backend, isolated DB, mocked AI)
| Journey | Expected | Actual | Result |
|---|---|---|---|
| Signup -> manual profile -> resume evidence merge -> role -> gap analyze -> roadmap generate | No 500; gap report created; roadmap endpoint responds ready/failed/generating | Passed in `test_student_journey.py::test_synthetic_student_journey_gap_to_roadmap` | PASS |
| Mentor message when provider down | 502 clear message; user message persisted; no duplicate | Passed in `test_student_journey.py::test_mentor_failure_preserves_saved_message_api` and `test_mentor.py` | PASS |
| Roadmap polling state transitions | old same-version ignored; new ready/failed handled | Passed in `frontend/lib/roadmap-polling.test.ts` | PASS |

## Not executed (blocked/limited)
- Full browser E2E (no browser automation run in this pass).
- Live sandbox execution/submission.
- Live GitHub/LinkedIn/admin integrations.
- Voice interview end-to-end.
- Cross-surface FastAPI + Next/Prisma dashboard consistency.

## Integration boundaries
- Backend journey uses FastAPI ASGITransport + isolated SQLite test DB.
- Frontend polling test validates pure decision logic imported by roadmap page (not DOM render).
