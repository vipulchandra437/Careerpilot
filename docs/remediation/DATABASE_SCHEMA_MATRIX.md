# Database Schema Matrix (Stage 2)

Scope: active backend SQLAlchemy models + key Prisma models. Status is evidence-based (local sqlite migration + tests + code inspection). Postgres runtime/prod state unverified where noted.

| Model | Table | DB system | Metadata registration | Migration responsibility | Active consumers | Verification status | Discrepancies |
|---|---|---|---|---|---|---|---|
| User | users | SQLAlchemy/Postgres (dev sqlite) | `backend/models/user.py`, exported in `__init__` | Alembic 001 baseline + 014/016 columns; create_all compat | auth, profile, admin, all user-owned features | Verified in sqlite migration/tests | Startup create_all masks migration discipline (DB-001) |
| LLMUsageLog | llm_usage_log | SQLAlchemy | model + `__init__` | 001 baseline | orchestrator, admin usage | Verified by metadata/migration tests | none known |
| ProfileSnapshot | profile_snapshots | SQLAlchemy | model + `__init__` | 001 baseline + 008/009 columns + 020 profile_data | profile API/service, gap, resume, dashboard | Verified (incl 020 legacy upgrade test) | DB-003 fixed by explicit `profile_data`; manual data also merged to resume_data for compat |
| GitHubToken | github_tokens | SQLAlchemy | model + `__init__` | 001 baseline | GitHub connect service | Metadata present; runtime E2E unverified | none known |
| TargetRoleProfile | target_role_profiles | SQLAlchemy | model + `__init__` | 001 baseline; seeded | roles/gap/roadmap | Verified by tests/smoke | none |
| GapReport | gap_reports | SQLAlchemy | model + `__init__` | 001 baseline + 014 unique | gap/roadmap | Verified by tests | none |
| Roadmap | roadmaps | SQLAlchemy | model + `__init__` | 001 baseline + 014 unique + 015 status/error | roadmap API/service | Verified by migration tests | none |
| RoadmapMilestone | roadmap_milestones | SQLAlchemy | model + `__init__` | 001 baseline + 013 action_id TEXT | roadmap | Verified by migration tests | none |
| Challenge | challenges | SQLAlchemy | model + `__init__` | 001 baseline + 012 language + 017 DSA fields | challenges API, dsa service, seed_dsa | Verified by migration tests | dual practice systems (Challenge vs Problem) by design/legacy |
| ChallengeAttempt | challenge_attempts | SQLAlchemy | model + `__init__` | 001 baseline | challenges API | Metadata present | none |
| ChallengeProgress | challenge_progress | SQLAlchemy | model + `__init__` | 001 baseline + 014 unique | challenges API | Verified by migration tests | none |
| Bookmark | bookmarks | SQLAlchemy | model in challenge.py (not in __init__ export) | 001 baseline + 017 idempotent create | challenges/dsa? (limited) | Table in metadata; export not in __init__ | not exported in __init__ (but imported via models package modules) |
| UserProblemProgress | user_problem_progress | SQLAlchemy | model in challenge.py | 001 baseline + 017 | dsa/progress | Table in metadata | same export note |
| DailyChallenge | daily_challenges | SQLAlchemy | model in challenge.py | 001 baseline + 017 | dsa | Table in metadata | same export note |
| InterviewSession | interview_sessions | SQLAlchemy | model + `__init__` | 001 baseline + 006/007 no-op history | interviews API/service | Verified by tests | separate from Prisma InterviewSession concept |
| InterviewTurn | interview_turns | SQLAlchemy | model + `__init__` | 001 baseline | interviews | Verified | none |
| InterviewWeakTopic | interview_weak_topics | SQLAlchemy | model + `__init__` | 001 baseline | interviews/feedback | Verified | none |
| InterviewFeedback | interview_feedback | SQLAlchemy | model + `__init__` | 001 baseline | interviews/feedback | Verified | none |
| MentorConversation | mentor_conversations | SQLAlchemy | model + `__init__` | 001 baseline + 011 | mentor API | Verified | none |
| MentorMessage | mentor_messages | SQLAlchemy | model + `__init__` | 001 baseline + 010/011 | mentor API | Verified | none |
| Problem | problem (NOT registered) | SQLAlchemy model file only | `backend/models/problem.py` exists but NOT imported by `backend/models/__init__.py` and NOT imported by services/api/seed | no active migration (001/create_all registers only metadata-imported models) | none found (rg: no service/api/seed imports) | **NOT in Base.metadata** (clean import check: 19 tables total, no problem/topic/problem_topic/submission) | ORPHAN/EXPERIMENTAL model file; active DSA uses Challenge tables |
| Topic (problem.py) | topic (NOT registered) | SQLAlchemy model file only | defined in `backend/models/problem.py`, not exported/registered | no active migration | none found | **NOT in Base.metadata** | orphan; active topics come from Challenge.skill / challenge_topics |
| ProblemTopic | problem_topic (NOT registered) | SQLAlchemy model file only | defined in `backend/models/problem.py`, not exported/registered | no active migration | none found | **NOT in Base.metadata** | orphan |
| Submission (problem.py) | submission (NOT registered) | SQLAlchemy model file only | defined in `backend/models/problem.py`, not exported/registered | no active migration | none found | **NOT in Base.metadata** | orphan; active submissions are challenge_attempts / grading via challenges |
| ChallengeTopic | challenge_topics | SQLAlchemy | model + `__init__` (Stage 1 export) | 001 baseline | admin/topics | Verified (Stage 1 + tests) | none |
| InterviewSession (Prisma) | InterviewSession | Prisma sqlite/prod postgres | `frontend/prisma/schema*.prisma` | Prisma migrations | Next interview actions/API | Schema parity reviewed; no DB commands run | separate system from SQLAlchemy interview_sessions |
| InterviewMessage (Prisma) | InterviewMessage | Prisma | schema*.prisma | Prisma migrations | Next interview | Parity reviewed | none |
| CareerTarget (Prisma) | CareerTarget | Prisma | schema*.prisma | Prisma migrations | target/actions/readiness | Parity reviewed | none |
| FeatureProgress (Prisma) | FeatureProgress | Prisma | schema*.prisma | Prisma migrations | dashboard/readiness | Parity reviewed | none |
