# Batch 3B Contract Discovery (E05-E09)

## Gap analysis
- Endpoint: POST /api/gap/analyze body {target_role_id} (auth required). GET /api/gap/report?target_role_id=.
- Service: 
un_gap_analysis(db, snapshot_id, target_role, merged, user_id, use_llm=True) in ackend/services/gap_engine.py.
- Flow: deterministic_pass() always runs; LLM called only when settings.openrouter_api_key truthy and use_llm; prompt built outside try; LLM transport/parse failures fall back to deterministic-only (no 500). Usage logged only when LLM call returns.
- Merge rule: deterministic hard-miss required skills never dropped by LLM; LLM may refine severity/reason/resource; present skills only surfaced if LLM flags depth gap.
- Persistence: _upsert_report one row per (snapshot_id,target_role_id), updates gaps+created_at.
- Response schema: id, snapshot_id, target_role_id, target_role_name, gaps[], created_at, stale, stale_reason. No match_score field.

## Roadmap
- Endpoints: POST /api/roadmap/generate?gap_report_id= (202-like JSON {status:"generating"}) schedules background task; GET /api/roadmap/{gap_report_id} returns roadmap+milestones or 404; POST /api/roadmap/{gap_report_id}/regenerate; PATCH /api/roadmap/milestones/{milestone_id} body {status}.
- Background: _generate_roadmap_background() loads gap report, calls 
un_roadmap_generation(), on exception logs and calls mark_generation_failed().
- Service: 
un_roadmap_generation() builds prompt, calls orchestrator.call_llm(feature="roadmap") when key+use_llm; on exception/unusable output falls back to _fallback_milestones(); validates milestones against gaps/action types/resource URL; _upsert_roadmap() creates/updates roadmap, bumps version, deletes/recreates milestones while carrying progress for matching (skill,action_type,action_id) and challenge saved-id carryover.
- Failure marker: mark_generation_failed() creates or updates roadmap to status="failed", stores error, bumps version when existing.
- Milestone status: update_milestone_status() validates status, updates, reorders (active first, done last), commits.
- Terminal states: ready/failed (status field); generating is API response only.

## Test patterns
- Async ASGITransport+AsyncClient, create_access_token, direct DB seeding via async_session, monkeypatch/patch for provider boundary.
