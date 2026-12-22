# Batch 3C Contract Discovery (E10-E14)

## Mentor
- Endpoints: POST /api/mentor/messages {content, conversation_id?}; GET /api/mentor/conversations; GET /api/mentor/conversations/{id}/messages; POST /api/mentor/conversations; DELETE /api/mentor/conversations/{id}.
- Service: send_message(db,user_id,content,conversation_id) validates, finds/creates conversation, dedupes if last history msg is same user content with no assistant reply after it, saves user msg + commits before LLM call, calls orchestrator.call_llm(feature="mentor_chat"), saves assistant+usage+commits.
- Failure: LLM exception propagates; API catches, rolls back session (post-commit no-op), returns 502 with safe detail (no key/401/402/429/generic saved-message). No assistant fabricated.
- Ownership: conversation/message queries scoped by user_id.

## Text interviews
- Start: POST /api/interviews/sessions {type, target_role_id?, domain?}; returns transcript_out (session+turns). start_session creates session, generates opening question via _next_question; when call_llm fails and no turns exist, deterministic _fallback_question is used.
- Answer: POST /api/interviews/{session_id}/answer {content}; submit_answer persists student turn, commits/flushes, generates follow-up; on LLM failure returns deterministic fallback follow-up and degraded=True (answer already saved). API returns degraded flag+message.
- End: POST /api/interviews/{session_id}/end -> conclude_session() appends closing turn (LLM with deterministic fallback) sets ended.
- Feedback: POST /api/interviews/{session_id}/feedback -> generate_feedback() (must be ended). LLM feature communication_feedback; on failure/invalid/unusable uses _deterministic_feedback. Stores InterviewFeedback (clarity/overall/strengths/weaknesses/question_scores/weak_topics/items/referenced_turn_ids etc) and weak topics; replaces prior feedback for session.
- Read feedback: GET /api/interviews/{session_id}/feedback.
- Ownership: get_session filters by session_id+user_id.
