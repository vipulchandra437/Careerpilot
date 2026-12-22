# Batch 3A Contract Discovery

## Resume upload (actual)
- Endpoint: POST /api/profile/resume (ackend/api/profile.py)
- Auth: Depends(get_current_user) (Bearer token)
- Upload: multipart/form-data, field name ile; types pdf/docx/txt; 10MB limit
- Response: {"status":"ok","data":{"skills":[...],"experience":[...],"education":[...],"projects":[...],"filename":...}}

## Parsing service
- parse_resume_with_ai(filename, content, user_id, db=None) in ackend/services/resume_ai.py
- Extracts text, computes regex skills (_extract_skills).
- If settings.openrouter_api_key is truthy: calls orchestrator.call_llm(feature="resume_parsing", prompt=..., user_id=user_id). Expects JSON with experience/education/projects; on usable JSON returns ParsedResume and logs LLMUsageLog. On exception/unusable JSON falls through to regex fallback.
- Fallback: parse_resume(filename, content) (deterministic regex parser). Returns ParsedResume.

## Profile/manual skills
- Save: PUT /api/profile/personal with PersonalInfoUpdate including skills, projects, education, experience (ackend/api/profile.py).
- Manual data stored in ProfileSnapshot.profile_data and mirrored into esume_data for compatibility (see 	est_profile_data_integrity.py).
- Merge: compute_merge(github_data, resume_data, linkedin_data, profile_data=None) in ackend/services/profile_merge.py; returns merged skills as objects with .name.

## Existing fixtures/patterns
- ackend/tests/test_profile_data_integrity.py: ASGITransport AsyncClient, _signup, _auth, DB schema via engine.begin/create_all, direct DB assertions via async_session.
