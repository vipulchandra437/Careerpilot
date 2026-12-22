# 08 API Inventory

Evidence: router inspection (`backend/api/*`, `backend/main.py`), OpenAPI paths observed during sandbox, smoke tests. Not all endpoints exercised.

| Method | Endpoint | Purpose | Consumer | Auth | Status | Notes |
|---|---|---|---|---:|---|---|
| GET | /api/health | health/db/sandbox | ops/frontend | no | VERIFIED | 200 in sandbox |
| POST | /api/auth/signup | register | frontend | no | VERIFIED | 201 |
| POST | /api/auth/login | login | frontend | no | VERIFIED | 200 |
| POST | /api/auth/refresh | refresh tokens | frontend | refresh token | UNVERIFIED | exists |
| POST | /api/auth/logout | logout | frontend | yes | UNVERIFIED | exists |
| GET | /api/profile/snapshot | full profile snapshot | frontend | yes | VERIFIED | 200 |
| PUT | /api/profile/personal | save personal + skills/projects | frontend | yes | VERIFIED | saves skills into resume_data (fixed) |
| POST | /api/profile/avatar | upload avatar | frontend | yes | UNVERIFIED | validation exists |
| GET | /api/profile/export | export data | frontend | yes | VERIFIED (smoke earlier) | 200 |
| DELETE | /api/profile/account | delete account | frontend | yes | UNVERIFIED | not executed |
| POST | /api/profile/resume | upload resume | frontend | yes | UNVERIFIED | parser/LLM deps |
| POST | /api/profile/resume/analyze | analyze resume | frontend | yes | UNVERIFIED | LLM dep |
| POST | /api/profile/github/connect | connect GitHub | frontend | yes | UNVERIFIED | OAuth |
| GET | /api/profile/github/data | GitHub data | frontend | yes | UNVERIFIED | |
| POST | /api/profile/linkedin/paste | import LinkedIn | frontend | yes | UNVERIFIED | |
| GET | /api/gap/roles | list roles | frontend | yes | VERIFIED | 200 |
| POST | /api/gap/analyze | run gap analysis | frontend | yes | VERIFIED | 200 |
| GET | /api/gap/report | get report | frontend | yes | VERIFIED | 200 |
| POST | /api/roadmap/generate | generate roadmap | frontend | yes | VERIFIED | 200, returns existing/ready |
| GET | /api/roadmap/{gap_report_id} | get roadmap | frontend | yes | VERIFIED | milestones returned |
| POST | /api/roadmap/{gap_report_id}/regenerate | regenerate | frontend | yes | UNVERIFIED | |
| PATCH | /api/roadmap/milestones/{id} | update milestone | frontend | yes | UNVERIFIED | |
| GET | /api/challenges | list challenges | frontend | yes | VERIFIED | 200 |
| GET | /api/challenges/practice/stats | stats | frontend | yes | VERIFIED earlier | 200 |
| POST | /api/challenges/{id}/run | run code | frontend | yes | UNVERIFIED | sandbox dep |
| POST | /api/challenges/{id}/submit | submit | frontend | yes | UNVERIFIED | |
| GET | /api/dsa/problems | list problems | frontend | yes | VERIFIED | 200 |
| GET | /api/dsa/topics | topics | frontend | yes | VERIFIED earlier | 200 |
| GET | /api/dsa/problems/{slug} | detail | frontend | yes | VERIFIED earlier | 200 |
| GET | /api/interviews/sessions | list sessions | frontend | yes | VERIFIED | 200 (fixed) |
| POST | /api/interviews/sessions | start interview | frontend | yes | VERIFIED | 200 with fallback |
| GET | /api/interviews/{session_id} | get session | frontend | yes | VERIFIED (IDOR blocked) | 404 for other user |
| POST | /api/interviews/{session_id}/answer | answer/follow-up | frontend | yes | PARTIAL | 502 when LLM unavailable; answer preserved |
| POST | /api/interviews/{session_id}/end | end session | frontend | yes | VERIFIED | 200 |
| POST/GET | /api/interviews/{session_id}/feedback | feedback | frontend | yes | UNVERIFIED | |
| GET | /api/interviews/weak-topics | weak topics | frontend | yes | UNVERIFIED | |
| POST | /api/mentor/messages | send mentor message | frontend | yes | VERIFIED | 200 |
| GET | /api/mentor/conversations | list conversations | frontend | yes | VERIFIED earlier | 200 |
| GET | /api/mentor/conversations/{id}/messages | messages | frontend | yes | UNVERIFIED | |
| DELETE | /api/mentor/conversations/{id} | delete conversation | frontend | yes | UNVERIFIED | |
| GET/POST | /api/admin/* | admin users/roles/topics/usage | admin UI | admin | UNVERIFIED | not role-tested |
| Next routes | /api/readiness, /api/interview/turn, /api/auth/github/callback | frontend server routes | frontend | mixed | PARTIAL | readiness env-sensitive; turn not live-verified |

## Contract notes

- No `/api/auth/me` endpoint (API-001). 
- Profile personal update is PUT; snapshot is GET.
- Error shapes vary (API-005). 422 deprecation warning observed.