# Stage 3.1 Report - AI Reliability Completion (Local)

## Scope
Complete remaining locally feasible Stage 3 items: TS validation, interview degraded frontend integration, roadmap polling fix, mentor failure handling, credential-independent test evidence, regression tests, docs.

## Previous Stage 3 gaps
- Standalone `tsc --noEmit` after build was reported as stale-validator issue (needed confirmation/fix).
- Backend returned interview degraded response but frontend did not surface `degraded`/`message`.
- Roadmap polling could accept old ready roadmap as completion of a new regeneration (version not compared correctly for old-ready case).
- Mentor provider failure rolled back saved user message and returned generic 502; retry could duplicate UX confusion.
- No mentor provider-failure regression test; no credential-absent full-suite evidence recorded.

## Root causes
- TS: prior roadmap page type error (`Roadmap.error` missing) left stale `.next/types` until rebuild; after fix, clean build+typecheck passes. No tsconfig/route defect found.
- Interview UI: response handler ignored `degraded`/`message`.
- Roadmap polling: break condition included `next.status === "ready"` even when version unchanged (old ready).
- Mentor: `send_message()` flushed user msg but only committed at end after LLM call; API rolled back on exception.

## Changes implemented
- **TypeScript:** verified clean `npm run typecheck` before and after `npm run build` (after clean `.next`). Root cause was stale generated types after source type error; fixed by source correction (Stage 3) + rebuild. No validation weakening.
- **Interview frontend:** `frontend/app/(dashboard)/mock-interview/page.tsx` shows non-blocking amber notice when API returns `degraded`+`message`; transcript (including fallback question) still renders; answer preserved.
- **Roadmap polling:** `frontend/app/(dashboard)/roadmap/page.tsx` only treats generation complete when version changed to a new non-generating result; failed current generation still stops and shows error; old ready same-version response no longer stops polling.
- **Mentor reliability:** `backend/services/mentor.py` persists user message before LLM call; on retry of same last user message with no assistant reply it reuses message (no duplicate insert); logs usage only on success. `backend/api/mentor.py` returns clear "message was saved; please try again" error. `frontend/app/(dashboard)/mentor/page.tsx` keeps/reloads saved message on server-saved failure and restores input on network failure.
- **Tests:** added `backend/tests/test_mentor.py` (provider failure preserves user message, retry no duplicate, success path).

## Validation (actual)
- Ruff: PASS (`All checks passed!`)
- Backend tests (credential-absent env): `268 passed, 1 warning` (`pytest -q` with OPENROUTER/GROQ/GEMINI/OPENAI empty)
- Coverage (credential-absent env): `79.63%` (268 passed, `--cov-fail-under=60`)
- Stage 2.1/AI targeted: `42 passed` (DSA schema/profile integrity/migrations/profile merge/mentor/interviews)
- Frontend lint: PASS
- Frontend tests: `27 passed` (5 files)
- Frontend build: PASS
- Frontend typecheck before build: PASS
- Frontend typecheck after build: PASS

## Credential-independent evidence
Ran full backend suite with `OPENROUTER_API_KEY='' GROQ_API_KEY='' GEMINI_API_KEY='' OPENAI_API_KEY=''`; result 268 passed. Mocked AI tests do not require real keys.

## Remaining limitations
- No live OpenRouter/Groq/Gemini verification (no paid calls).
- Voice interview degraded mode not fully implemented (separate Next.js/Prisma flow; needs product/UX decisions and browser evidence).
- No browser E2E for degraded banner/mentor retry UI.
- Orchestrator still lacks formal error taxonomy class objects; behavior handled at service/API level.
- DB-001/DB-002/DB-004 external verification pending.
