# 07 AI System Audit

## Surfaces

| Feature | Provider/path | Evidence | Status |
|---|---|---|---|
| Backend gap/roadmap/mentor/interview/feedback/resume parsing | OpenRouter via `backend/ai/orchestrator.py` | code + tests | IMPLEMENTED, env-dependent |
| Voice interview (Next route) | Groq -> Gemini -> OpenRouter chain | `frontend/lib/llm.ts` | IMPLEMENTED BUT UNVERIFIED live |
| Interview opening question | LLM then deterministic fallback | `_fallback_question` in `backend/services/interviews.py` | VERIFIED fallback (code/smoke) |
| Interview follow-up | LLM; on failure preserves answer then API returns 502 | `submit_answer` + API handler | PARTIALLY WORKING (blocked by credits) |

## Findings

- **AI-001/LOGIC-005:** Follow-up has no fallback (by spec/test). Sandbox without credits returned 502 “quota/credits”. Opening question works via deterministic fallback.
- **AI-002:** Provider/quota dependency across features; fallbacks inconsistent.
- **AI-003:** No live provider eval in this audit (no paid calls).
- **AI-004:** Usage logging exists (`LLMUsageLog`); cost/limits depend on config/provider.
- **AI-009:** Degraded fallback is silent (no metadata flag to UI).
- **AI-006:** Model config drift risk not validated.

## Recommendations

- Add explicit degraded-mode response metadata for interview follow-ups (or deterministic follow-up bank compatible with spec).
- Add mocked integration tests for provider-unavailable paths per feature.
- Run staging smoke with funded low-cost model and budget cap.
- Keep usage logging and add per-user/day cap assertions.