# Stage 3 Report - AI Reliability and Fallback Handling

## Objectives
- Fix AI-001/API-001 interview follow-up failure when LLM unavailable.
- Improve AI-002 fallback consistency where low-risk.
- Add/repair regression tests (QA-002 partial).
- Preserve Stage 1/2/2.1 fixes.

## Root causes (confirmed)
- `submit_answer()` propagated LLM exceptions after preserving student answer; API converted missing follow-up/exception to 502.
- Frontend roadmap treated empty milestones as zero-gap success and did not surface `status=failed`.

## Implemented
- **Interview degraded mode (AI-001/API-001):** `backend/services/interviews.py` now catches LLM follow-up failure, preserves answer, generates deterministic `_fallback_question()`, stores interviewer turn, returns `(session, follow_up, degraded=True)`. `backend/api/interviews.py` returns 200 transcript + `degraded` + user-safe message.
- **Roadmap failure state (frontend):** `frontend/app/(dashboard)/roadmap/page.tsx` shows failed generation state/error when `roadmap.status==="failed"` (not "No gaps" zero-gap message), and polling stops on failed/ready.
- **Tests:** updated `test_failed_follow_up_preserves_student_turn` to assert preserved answer + deterministic fallback follow-up + degraded flag; added `test_start_session_falls_back_when_llm_unavailable`; Stage 2.1 profile/gap integrity tests remain.

## API compatibility
- Interview answer response remains transcript-shaped; adds backward-compatible `degraded` boolean and optional `message` on degraded path.

## Fallback behavior
- Interview opening: deterministic fallback (existing).
- Interview follow-up: deterministic fallback (new).
- Interview feedback: deterministic fallback (existing).
- Resume parsing: deterministic parser fallback (existing).
- Gap analysis: deterministic pass before/without LLM (existing).
- Roadmap: server-side fallback/failure marker exists; frontend now surfaces failure.
- Mentor/voice: still provider-dependent (not changed).

## Validation
- Ruff: PASS.
- Backend tests: 265 passed, 1 warning.
- Coverage: 78.75% (>=60%), 265 passed.
- Frontend lint: PASS.
- Frontend typecheck: build passed; `tsc --noEmit` showed stale `.next/types` reference after build (source build typecheck passed).
- Frontend tests: 27 passed.
- Frontend build: PASS.

## Limitations
- No paid/live provider calls. Live AI quality unverified.
- Mentor/voice still need explicit degraded UX.
- Orchestrator lacks structured error-class taxonomy (minimal change only).
- DB-001/002/004 still pending external verification.
